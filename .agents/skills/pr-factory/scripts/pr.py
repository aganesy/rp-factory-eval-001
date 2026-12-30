"""Stateless PR-Factory operations. GitHub owns all shared state."""
import argparse
import discovery
import limits
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import monitor
import json
import os
import re
import secrets
import sessions
import shlex
import subprocess
import sys
import tempfile
import time
from time import monotonic
from pathlib import Path
from urllib.parse import quote, urlencode


MARK = "pr-factory"
# Five workers by default. A run can start with up to ten.
SLOTS = tuple(range(1, 6))
EVERY = tuple(sessions.SLOTS)
# Drafts one worker may hold at once, all but one with tests running in the background.
PARALLEL = 2
PRIORITIES = ("P0", "P1", "P2", "P3")
WORK = "working"
ASK = "needs-input"
BLOCK = "blocked"
REVIEW = "review:pending"
VERIFY = "verify:pending"
DEP = "dependency:pending"
WATCH = "review:watch"
DISPATCH = "ci:dispatch"
STATIC = "pr-factory/static"
REFUSED = "merge:refused"
MERGE_HOLDS = {BLOCK, ASK, DEP, WORK, REFUSED}
LABELS = {
    MARK: "116329", WORK: "0969da", ASK: "fbca04", BLOCK: "b60205",
    DEP: "d4c5f9", WATCH: "bfdadc", DISPATCH: "5319e7",
    REVIEW: "8250df", VERIFY: "bf8700", REFUSED: "b60205",
    **{f"slot:{s}": "c5def5" for s in EVERY},
    **dict(zip(PRIORITIES, ("b60205", "d93f0b", "fbca04", "c2e0c6"))),
}
PREFIX = "pr-factory/"
KEY = re.compile(r"[a-z0-9][a-z0-9_-]{0,79}")
SHA = re.compile(r"[0-9a-f]{40,64}")
HEADER = re.compile(r"^<!-- pr-factory deps=([0-9,]*) -->\r?\n")
WORKFLOW = "pr-factory-static.yml"
SKILL_DIR = Path(__file__).resolve().parent.parent


class Error(RuntimeError):
    pass


class RateLimited(Error):
    """Stop this invocation instead of automatically replaying writes."""

    until = None


class CreationLimited(RateLimited):
    """GitHub accepts no new PR, issue or comment for now. Reads, labels and merges still work."""


LIMITED = ("GitHub accepts no new PR or comment for now (500 an hour for one account); do not retry before {}. "
           "Merges, reviews, verification and local work go on. Keep findings and patches in local files until then")


class IncompleteWorktree(Error):
    """Fetch saw an invalid HEAD while Git was registering a worktree."""


def check(condition, message):
    if not condition:
        raise Error(message)


def cloud():
    """Claude Code cloud sessions authenticate through a proxy and refuse GraphQL."""
    return os.getenv("CLAUDE_CODE_REMOTE") == "true"


def codex_auth():
    return bool(os.getenv("CODEX_ENVIRONMENT_ID") and
                (os.getenv("GH_TOKEN") or os.getenv("HTTPS_PROXY") or os.getenv("https_proxy")))


def process_env(tool):
    """Pass only the platform settings this subprocess needs. No bulk copy."""
    # Keep names literal so the complete set of possible reads is inspectable.
    values = {
        "PATH": os.getenv("PATH"),
        "HOME": os.getenv("HOME"),
        "USERPROFILE": os.getenv("USERPROFILE"),
        "APPDATA": os.getenv("APPDATA"),
        "LOCALAPPDATA": os.getenv("LOCALAPPDATA"),
        "SYSTEMROOT": os.getenv("SYSTEMROOT"),
        "COMSPEC": os.getenv("COMSPEC"),
        "PATHEXT": os.getenv("PATHEXT"),
        "WINDIR": os.getenv("WINDIR"),
        "TEMP": os.getenv("TEMP"),
        "TMP": os.getenv("TMP"),
        "TMPDIR": os.getenv("TMPDIR"),
        "LANG": os.getenv("LANG"),
        "LC_ALL": os.getenv("LC_ALL"),
        "LC_CTYPE": os.getenv("LC_CTYPE"),
        "XDG_CONFIG_HOME": os.getenv("XDG_CONFIG_HOME"),
        "SSL_CERT_FILE": os.getenv("SSL_CERT_FILE"),
    }
    if tool == "git":
        values.update(
            GIT_AUTHOR_NAME=os.getenv("GIT_AUTHOR_NAME"),
            GIT_AUTHOR_EMAIL=os.getenv("GIT_AUTHOR_EMAIL"),
            GIT_COMMITTER_NAME=os.getenv("GIT_COMMITTER_NAME"),
            GIT_COMMITTER_EMAIL=os.getenv("GIT_COMMITTER_EMAIL"),
            GIT_CONFIG_GLOBAL=os.getenv("GIT_CONFIG_GLOBAL"),
            GIT_CONFIG_NOSYSTEM=os.getenv("GIT_CONFIG_NOSYSTEM"),
            GIT_SSL_CAINFO=os.getenv("GIT_SSL_CAINFO"),
            SSH_AUTH_SOCK=os.getenv("SSH_AUTH_SOCK"),
        )
    elif tool == "gh":
        values.update(
            GH_CONFIG_DIR=os.getenv("GH_CONFIG_DIR"),
            XDG_RUNTIME_DIR=os.getenv("XDG_RUNTIME_DIR"),
            DBUS_SESSION_BUS_ADDRESS=os.getenv("DBUS_SESSION_BUS_ADDRESS"),
        )
    elif tool == "test":
        values.update(
            VIRTUAL_ENV=os.getenv("VIRTUAL_ENV"), JAVA_HOME=os.getenv("JAVA_HOME"),
            GOROOT=os.getenv("GOROOT"), CARGO_HOME=os.getenv("CARGO_HOME"),
            RUSTUP_HOME=os.getenv("RUSTUP_HOME"),
        )
    if (cloud() or codex_auth()) and tool in ("git", "gh"):
        values.update(HTTPS_PROXY=os.getenv("HTTPS_PROXY"), NO_PROXY=os.getenv("NO_PROXY"),
                      https_proxy=os.getenv("https_proxy"), no_proxy=os.getenv("no_proxy"))
        if tool == "gh":
            # gh requires a nonempty token before it will contact the Cloud proxy.
            # The proxy authenticates the request. Never copy a launcher token to a worker.
            values["GH_TOKEN"] = (os.getenv("GH_TOKEN") or
                                  ("managed-proxy" if codex_auth() else os.getenv("GITHUB_TOKEN")))
    env = {name: value for name, value in values.items() if value is not None}
    env.update(GIT_TERMINAL_PROMPT="0", GH_PROMPT_DISABLED="1")
    return env


def run(*args, cwd=None, data=None, timeout=120):
    env = process_env(args[0])
    if args[:2] == ("git", "fetch"):
        env["LC_ALL"] = "C"  # Match Git's diagnostic independently of the user's locale.
    result = subprocess.run(args, cwd=cwd, input=data or "", capture_output=True,
                            encoding="utf-8", errors="replace", timeout=timeout,
                            env=env)
    if result.returncode:
        # Classify before redaction. A branch named worktrees/.../HEAD or
        # an authentication failure must never trigger the retry loop.
        if args[:2] == ("git", "fetch"):
            bad = re.search(r"^fatal: bad object (worktrees/[^/\r\n]+/HEAD)\r?$", result.stderr, re.M)
            if bad:
                path = "a worktree HEAD" if cloud() else bad[1]
                raise IncompleteWorktree(f"git fetch failed: bad object at {path}")
        if args[:2] == ("gh", "api"):
            headers = result.stdout.partition("\n\n")[0]
            if re.match(r"HTTP/\S+ 304\b", headers):
                return headers
            fields = {k.strip().lower(): v.strip() for k, _, v in
                      (line.partition(":") for line in headers.splitlines()[1:])}
            retry = fields.get("retry-after", "")
            exhausted = fields.get("x-ratelimit-remaining") == "0"
            if (retry or exhausted or "rate limit" in result.stderr.lower()
                    or re.match(r"HTTP/\S+ 429\b", headers)):
                now = int(time.time())
                reset = fields.get("x-ratelimit-reset", "")
                due = max(now + (int(retry) if retry.isdigit() else 0),
                          int(reset) if exhausted and reset.isdigit() else 0)
                due = due + 1 if due > now else now + 60
                if "content creation" in (result.stdout + result.stderr).lower():
                    exc = CreationLimited(LIMITED.format(monitor.iso(due)))
                else:
                    exc = RateLimited("GitHub rate limit; do not retry before " + monitor.iso(due))
                exc.until = due
                raise exc
        if (cloud() or codex_auth()) and args[0] in ("git", "gh"):
            # A failed transport may print a credentialed URL. Report only a status.
            code = re.search(r"HTTP/\S+ (\d{3})", result.stdout[:100])
            status = " HTTP " + code[1] if code else ""
            hint = ("Check the attached repository, GitHub connection and permissions. "
                    "For a local inventory use setup --offline.")
            if args[0] == "git" and args[1] not in ("fetch", "push", "ls-remote"):
                hint = "This command needs no connection. Check the folder and that the commit exists there."
            if args[:2] == ("gh", "api") and any("/ccr/" in a for a in args):
                hint = ("Cloud PR transition not confirmed. Check the PR before retrying. "
                        "If this host lacks the transition route, use a local session.")
            host = "Claude cloud" if cloud() else "Codex"
            raise Error(f"{args[0]} {args[1]} failed in {host}{status}. " + hint)
        raise Error(f"{args[0]} {args[1]} failed: {result.stderr.strip()[-700:]}")
    return result.stdout.strip()


@contextmanager
def worktree_guard(cwd, fetching):
    """Keep git fetch from seeing an incomplete worktrees/<id>/HEAD.

    Kernel locks span separate workers and disappear on exit. No work state
    or owner information is stored locally. Only Git metadata needs protection.
    """
    common = Path(run("git", "rev-parse", "--path-format=absolute", "--git-common-dir", cwd=cwd))
    if os.name == "nt":
        import msvcrt
        # Windows has no directory flock. The OS removes this empty handle
        # when the last process closes it, including after a crash.
        lock = common / "pr-factory-worktrees.lock"
        check(not lock.is_symlink(), "unsafe Git worktree lock")
        fd = os.open(lock, os.O_CREAT | os.O_RDWR | os.O_TEMPORARY, 0o600)
        try:
            deadline = time.monotonic() + 180
            while True:
                try:
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise Error("Git worktree operation busy; retry after checkout")
                    time.sleep(0.1)
            yield
        finally:
            os.close(fd)
    else:
        import fcntl
        fd = os.open(common, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_SH if fetching else fcntl.LOCK_EX)
            yield
        finally:
            os.close(fd)


def git(*args, cwd=None):
    if args[:1] == ("fetch",) or args[:2] in (("worktree", "add"), ("worktree", "remove")):
        with worktree_guard(cwd, fetching=args[0] == "fetch"):
            return run("git", *args, cwd=cwd)
    return run("git", *args, cwd=cwd)


def fetch(ref):
    # External Git processes do not share the workers' worktree guard.
    for delay in (0.1, 0.2, 0.4, 0.8, 1.6, None):
        try:
            return git("fetch", "--no-tags", "--no-write-fetch-head", "origin", ref)
        except IncompleteWorktree:
            if delay is None:
                raise
            time.sleep(delay)


def detect_repo(cwd=None):
    root = Path(git("rev-parse", "--show-toplevel", cwd=cwd)).resolve()
    check(Path(cwd or ".").resolve() == root, "run from the checkout root")
    names = []
    for flags in ((), ("--push",)):
        urls = git("remote", "get-url", *flags, "--all", "origin", cwd=cwd).splitlines()
        check(len(urls) == 1, "expected one origin for fetch and push")
        prefixes = ("https://github.com/", "git@github.com:", "ssh://git@github.com/")
        base = next((x for x in prefixes if urls[0].isascii() and urls[0].lower().startswith(x)), None)
        check(base, "expected a GitHub.com origin")
        match = re.fullmatch(r"([A-Za-z0-9-]+)/([\w.-]+?)(?:\.git)?/?",
                             urls[0][len(base):], re.ASCII | re.I)
        check(match and match[2] not in (".", ".."), "expected a GitHub.com origin")
        names.append(f"{match[1]}/{match[2]}")
    check(names[0].lower() == names[1].lower(), "origin fetch and push differ")
    return names[0]


def origin(repo, cwd=None):
    check(detect_repo(cwd).lower() == repo.lower(), "origin changed since target selection")


written = None


def pace():
    """GitHub asks clients to leave a second between writes. A burst from one operation can trip its secondary limit."""
    global written
    if written is not None:
        rest = written + 1 - time.monotonic()
        if rest > 0:
            time.sleep(rest)
    written = time.monotonic()


store, budget = None, {}
spent = dict(counted=0, free=0)


def cached(path):
    """File of an earlier answer. GitHub does not count a repeated read that it answers with 304 Not Modified."""
    global store
    if store is None:
        try:
            store = Path(run("git", "rev-parse", "--path-format=absolute", "--git-common-dir"), "pr-factory-answers")
            store.mkdir(mode=0o700, exist_ok=True)
            old = sorted(store.iterdir(), key=lambda x: x.stat().st_mtime)
            for x in old[:-5000]:
                x.unlink(missing_ok=True)
        except (Error, OSError):
            store = False
    return store and store / hashlib.sha256(path.encode()).hexdigest()


def keep_answer(file, tag, body):
    try:
        fd, name = tempfile.mkstemp(dir=file.parent)
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump([tag, body], out)
        os.replace(name, file)
    except OSError:
        pass


def recall(key):
    """A fact that never changes again, such as a merged PR. It costs no request the second time."""
    file = cached("fact " + key)
    try:
        return json.loads(file.read_text(encoding="utf-8"))[1] if file else None
    except (OSError, ValueError, IndexError, TypeError):
        return None


def remember(key, value):
    file = cached("fact " + key)
    if file:
        keep_answer(file, "", value)
    return value


def request(path, method="GET", payload=None):
    until = recall("rate limit")
    if until and time.time() < until <= time.time() + 3700:
        # Asking an exhausted API again only prolongs the wait.
        raise RateLimited("GitHub rate limit; do not retry before " + monitor.iso(until))
    creates = method == "POST" and path.endswith(("/pulls", "/issues", "/comments"))
    if creates and creation_limit():
        raise CreationLimited(LIMITED.format(monitor.iso(creation_limit())))
    try:
        return exchange(path, method, payload)
    except RateLimited as exc:
        if creates and isinstance(exc, CreationLimited):
            # Refused attempts of ten slots can keep the limit alive, so each slot asks less and less often.
            last = recall("creation wait") or [0, 0]
            wait = min(1800, 2 * last[1]) if time.time() - last[0] < 3600 and last[1] else 300
            exc.until = max(exc.until, int(time.time()) + wait)
            remember("creation wait", [time.time(), wait])
            remember("creation limit", exc.until)
            raise CreationLimited(LIMITED.format(monitor.iso(exc.until))) from None
        if exc.until:
            remember("rate limit", exc.until)
        raise


def creation_limit():
    until = recall("creation limit")
    return until if until and time.time() < until <= time.time() + 3700 else None


def exchange(path, method, payload):
    # The only GraphQL call is a query, a read that uses POST.
    if method != "GET" and path != "graphql":
        pace()
    cmd = ["gh", "api", "--include", "--hostname", "github.com", "--method", method,
           "-H", "Accept: application/vnd.github+json", path]
    if payload is not None:
        cmd.extend(("--input", "-"))
    file = cached(path) if method == "GET" else None
    tag = body = None
    if file:
        try:
            tag, body = json.loads(file.read_text(encoding="utf-8"))
            # A cloud session keeps its account and repository. Every helper call starts with these two reads.
            if (cloud() and re.fullmatch(r"user|repos/[^/]+/[^/?]+", path)
                    and 0 <= time.time() - file.stat().st_mtime < 600):
                return body
            cmd.extend(("-H", "If-None-Match: " + tag))
        except (OSError, ValueError, TypeError):
            tag = None
    output = run(*cmd, data=json.dumps(payload) if payload is not None else None)
    if output.startswith("HTTP/"):
        headers, _, output = output.partition("\n\n")
        fields = {k.strip().lower(): v.strip() for k, _, v in (x.partition(":") for x in headers.splitlines()[1:])}
        if fields.get("x-ratelimit-resource") == "core" and fields.get("x-ratelimit-remaining", "").isdigit():
            budget.update(remaining=int(fields["x-ratelimit-remaining"]), resets=int(fields.get("x-ratelimit-reset", 0)))
        spent["free" if re.match(r"HTTP/\S+ 304\b", headers) else "counted"] += 1
        if tag and re.match(r"HTTP/\S+ 304\b", headers):
            os.utime(file)
            return body
        if file and output and fields.get("etag"):
            keep_answer(file, fields["etag"], json.loads(output))
    return json.loads(output) if output else None


def capacity(limit=1500):
    """Tell workers in time that the shared hourly limit runs out, and that GitHub accepts nothing new."""
    until = creation_limit()
    if until:
        return dict(creation=dict(resumes=monitor.iso(until), advice="GitHub accepts no new PR or comment until then. "
                    "Merge, review, verify and finish claimed work. Keep findings in local files and propose them later."))
    if budget and budget["remaining"] < limit:
        return dict(api=dict(remaining=budget["remaining"], resets=monitor.iso(budget["resets"]),
                             advice="Few GitHub requests are left for all slots. Finish merges first. Then investigate, "
                                    "edit and test locally until the reset."))
    return {}


def tags(pr):
    return {item["name"] for item in pr["labels"]}


def slot(pr):
    names = [s for s in EVERY if f"slot:{s}" in tags(pr)]
    return names[0] if len(names) == 1 else None


def priority(pr):
    found = [i for i, p in enumerate(PRIORITIES) if p in tags(pr)]
    return found[0] if len(found) == 1 else None


def deps(pr):
    m = HEADER.match(pr.get("body") or "")
    check(m, "missing PR-Factory header")
    return [int(x) for x in m[1].split(",") if x]


def head(pr):
    return pr["head"]["sha"]


def summary(pr):
    return dict(number=pr["number"], url=pr["html_url"], title=pr["title"],
                labels=sorted(tags(pr)), draft=pr.get("draft"), slot=slot(pr),
                sha=pr.get("head", {}).get("sha"), state=pr["state"])


def load_slot(prs, slots=SLOTS):
    def cost(s):
        assigned = [p for p in prs if slot(p) == s and p.get("draft")]
        return (any(WORK in tags(p) for p in assigned),
                sum(4 - priority(p) for p in assigned if priority(p) is not None), s)
    return min(slots, key=cost)


def active_slots(raw):
    values = tuple(int(x) for x in raw.split(","))
    if not values or len(set(values)) != len(values) or not set(values) <= set(EVERY):
        raise argparse.ArgumentTypeError("list distinct live worker numbers from 1 to 10")
    return tuple(sorted(values))


def mentioned(text):
    """Names of the files a finding is about."""
    return {x.removeprefix("./").lstrip("/") for x in re.findall(r"[\w@()\[\].-]+(?:/[\w@()\[\].-]+)+\.\w{1,5}\b|[\w-]+\.(?:test|spec)\.\w+", text)}


RECORD = re.compile(r"^<!-- pr-factory (?:tests|review|verify) [0-9a-f]{40,64} -->$", re.M)


def request_text(p):
    """The description without the records that the helper appends to it."""
    return RECORD.split(p.get("body") or "", maxsplit=1)[0]


def same_file(a, b):
    return a == b or a.endswith("/" + b) or b.endswith("/" + a)


def draft_job(p):
    return (p["draft"] and slot(p) and priority(p) is not None
            and not tags(p) & {ASK, BLOCK, DEP, WORK}
            and not p["head"]["ref"].startswith("pr-factory/setup-"))


def order(p):
    # At equal priority favor operator requests and verified incident intake.
    auto = (p.get("body") or "").splitlines()[1:2] == ["<!-- pr-factory discovery -->"]
    return priority(p), auto, p["number"]


def undecided(p):
    """An autonomous Draft never waits for the user. A question left by intake may."""
    return (p["draft"] and slot(p) and priority(p) is not None and ASK in tags(p)
            and not tags(p) & {BLOCK, WORK} and order(p)[1])


def busy(prs):
    return {slot(p) for p in prs if p["draft"] and WORK in tags(p)}


def held(prs, s):
    return [p for p in prs if p["draft"] and slot(p) == s and WORK in tags(p)]


def vacant(prs, s, testing):
    """A worker can take a second Draft while the tests of its first one run in the background."""
    owned = held(prs, s)
    return len(owned) < PARALLEL and all(p["number"] in testing for p in owned)


def minor_lanes(active):
    """The highest half of the roster also takes P3 work. The rest stays free for more important changes."""
    return tuple(sorted(active, reverse=True)[:max(1, len(active) // 2)])


def minor_work(prs):
    """P3 work in progress, also of an absent slot, whose worker may still be at it. A held Draft occupies no lane."""
    return sum(p["draft"] and WORK in tags(p) and BLOCK not in tags(p) and priority(p) == 3 for p in prs)


def reviewer(pr, active=SLOTS):
    owner = slot(pr)
    return next((i for i in EVERY[owner:] + EVERY[:owner - 1] if i in active), None) if owner else None


def delegate(p, active):
    return slot(p) if slot(p) in active else active[(p["number"] - 1) % len(active)]


def plan(prs, s, active=SLOTS, skip=(), testing=()):
    """Keep the highest priority implementation runnable even with a review backlog."""
    check(s in active, "worker is not active")
    occupied = busy(prs)
    owned = [p for p in held(prs, s) if p["number"] not in testing]
    if owned:
        return dict(action="recover", drafts=[summary(p) for p in owned])
    if vacant(prs, s, testing):
        occupied.discard(s)
    asked = sorted((p for p in prs if undecided(p) and delegate(p, active) == s), key=order)
    if asked:
        return dict(action="decide", **summary(asked[0]))
    available = [i for i in active if i not in occupied]
    queue = sorted((p for p in prs if draft_job(p)), key=order)
    assigned = {}
    lanes, minor = minor_lanes(active), minor_work(prs)
    for p in queue:
        if not available:
            break
        if priority(p) == 3:
            free = [i for i in lanes if i in available]
            if not free or minor >= len(lanes):
                continue
            minor += 1
            worker = slot(p) if slot(p) in free else free[0]
        else:
            worker = slot(p) if slot(p) in available else available[0]
        available.remove(worker)
        assigned[worker] = p
    job = assigned.get(s)
    tasks = []
    for p in prs:
        if p["draft"] or not slot(p) or priority(p) is None or p["number"] in skip:
            continue
        if VERIFY in tags(p) and p.get("merged_at") and delegate(p, active) == s:
            tasks.append((0, priority(p), p["number"], "verify", p))
        if REVIEW in tags(p) and reviewer(p, active) == s:
            tasks.append((1, priority(p), p["number"], "review", p))
    # Let a free worker race an unstarted urgent task. The branch CAS arbitrates.
    if not job and queue and priority(queue[0]) == 0 and s not in occupied:
        job = queue[0]
    # Reserve implementation capacity when every lane has reviews. The last
    # eligible lanes can still drain reviews, and free slots investigate the repository.
    ranked = [i for i, p in assigned.items() if priority(p) < 3]
    reserve = max(1, len(active) - len(occupied) - 2)
    if job and (not tasks or priority(job) == 0 or s in ranked[:reserve]):
        return dict(action="implement", **summary(job))
    if tasks:
        _, _, _, kind, p = min(tasks)
        return dict(action=kind, **summary(p))
    return {"action": "discover"}


def require_text(value, name, limit=8000):
    check(isinstance(value, str) and value.strip() and len(value) <= limit,
          f"expected nonempty {name} (limit {limit})")
    return value.strip()


class Factory:
    def __init__(self, repo):
        origin(repo)
        self.early = {}
        self.finishing = False
        self.repo = repo
        actor = request("user")
        check(isinstance(actor, dict) and actor.get("login"), "cannot verify the GitHub account")
        self.me = actor["login"]
        info = self.api("")
        check(info["full_name"].lower() == repo.lower() and (info.get("permissions") or {}).get("push")
              and not info["archived"], "expected a writable repository")
        self.authentication = ("Claude cloud" if cloud() else
                               "Codex session" if codex_auth() else "stored GitHub CLI login")
        self.active = SLOTS
        self.ticket = None
        self.landed = set()  # Merged dependencies never change.
        self.info = info
        self.base = info["default_branch"]
        self.workflow_url = "/actions/workflows/" + WORKFLOW

    def confirm_session(self, grown=False):
        if self.ticket:
            now = tuple(sessions.check_in(self, self.ticket))
            check(now == self.active or grown and set(self.active) <= set(now), "roster changed; refresh")

    def ahead(self, suffixes):
        """Read in parallel what the next steps need. An answer serves one read soon after. A write drops them all."""
        paths = [x for x in dict.fromkeys(suffixes) if x not in self.early]
        if len(paths) < 2:
            return
        def read(path):
            try:
                return path, (monotonic(), request(f"repos/{self.repo}{path}"))
            except RateLimited:
                raise
            except (Error, OSError, subprocess.TimeoutExpired):
                return path, None  # The regular read reports it.
        cached("")  # Create the store once, before the threads.
        with ThreadPoolExecutor(6) as pool:
            self.early.update((path, answer) for path, answer in pool.map(read, paths) if answer)

    def reuse(self, p):
        """Serve the next read of a PR from this one, read a moment ago. For two reads without a wait between them."""
        self.early[f"/pulls/{p['number']}"] = monotonic(), p
        return p

    def coordination(self, n):
        """The run's Draft, read before every operation. Every push changes a PR's answer, but not that of its issue,
        which is enough to see a stop or a new roster. The rest is checked again every ten minutes."""
        key = f"{self.repo} run {n}"
        known = recall(key)
        if known and 0 <= time.time() - known["at"] < 600:
            issue = self.api(f"/issues/{n}")
            return dict(known["pr"], **{k: issue[k] for k in ("state", "draft", "body", "user")})
        p = self.api(f"/pulls/{n}")
        remember(key, dict(at=time.time(), pr=p))
        return p

    def merged(self, n):
        """Merged is final, so ask only until then."""
        if n not in self.landed:
            if not recall(f"{self.repo} merged {n}"):
                p = self.api(f"/pulls/{n}")
                if not p.get("merged_at"):
                    return False
                remember(f"{self.repo} merged {n}", p)
            self.landed.add(n)
        return True

    def api(self, suffix, method="GET", payload=None):
        if method != "GET":
            self.early.clear()
        else:
            stamp, answer = self.early.pop(suffix, (0, None))
            if stamp and monotonic() - stamp < 20:
                return answer
        return request(f"repos/{self.repo}{suffix}", method, payload)

    def set_draft(self, n, draft):
        if cloud():
            self.api(f"/pulls/{n}/ccr/" + ("convert_to_draft" if draft else "ready_for_review"), "POST")
        else:
            run("gh", "pr", "ready", str(n), *(["--undo"] if draft else []), "--repo", "github.com/" + self.repo)

    def confirm_transition(self, n, sha, draft):
        # The host may return before the state is visible. Do not clear labels
        # or dispatch checks on the assumption that a successful POST is enough.
        for delay in (0, 1, 2, 4):
            if delay:
                time.sleep(delay)
            p = self.get(n)
            check(head(p) == sha and p["state"] == "open", "head or PR changed during transition")
            if p["draft"] == draft:
                self.reuse(p)
                return
        raise Error("transition not confirmed; reconcile the PR and preserve unsent work")

    @staticmethod
    def page(path, page=1, **filters):
        return f"{path}?" + urlencode(dict(filters, page=page, per_page=100))

    def pages(self, path, **filters):
        page = 1
        while True:
            batch = self.api(self.page(path, page, **filters))
            check(isinstance(batch, list), "unexpected GitHub collection")
            yield from batch
            if len(batch) < 100:
                return
            page += 1

    def setup(self):
        names = {x["name"] for x in self.pages("/labels")}
        added = []
        for name, color in LABELS.items():
            if name not in names:
                self.api("/labels", "POST", dict(name=name, color=color))
                added.append(name)
        return dict(repo=self.repo, actor=self.me, base=self.base, created=added)

    def managed(self, p, marked=True):
        branch = p["head"]["ref"]
        return (p["user"]["login"] == self.me
                and (p["head"]["repo"] or {}).get("full_name", "").lower() == self.repo.lower()
                and p["base"]["ref"] == self.base
                and branch.startswith(PREFIX) and KEY.fullmatch(branch[len(PREFIX):])
                and HEADER.match(p.get("body") or "")
                and (not marked or MARK in tags(p)))

    def get(self, n):
        p = self.api(f"/pulls/{n}")
        check(self.managed(p), "not an owned, same-repository PR-Factory PR")
        check(slot(p) and priority(p) is not None, "ambiguous slot or priority")
        return p

    def opens(self, marked=True):
        return [p for p in self.pages("/pulls", state="open", base=self.base)
                if self.managed(p, marked)]

    def status(self):
        opened = self.opens()
        pending = {name: set() for name in (REVIEW, VERIFY, WATCH)}
        for label, numbers in pending.items():
            for issue in self.pages("/issues", state="closed", labels=f"{MARK},{label}"):
                if issue.get("pull_request", {}).get("merged_at") and issue["user"]["login"] == self.me:
                    numbers.add(issue["number"])
            if label == REVIEW:
                numbers.update(p["number"] for p in opened if not p["draft"] and label in tags(p))
        oldest = {}
        for rank in (0, 1):
            queue = [p for p in opened if p["draft"] and priority(p) == rank and WORK not in tags(p)]
            if queue:
                first = min(queue, key=lambda p: p["number"])
                created = first.get("created_at")
                oldest[PRIORITIES[rank]] = dict(number=first["number"], created=created,
                    age_minutes=int((time.time() - monitor.epoch(created)) // 60) if created else None,
                    holds=sorted(tags(first) & {ASK, DEP, BLOCK}))
        return dict(open=[summary(p) for p in opened], oldest_waiting=oldest,
                    refused=sorted(p["number"] for p in opened if REFUSED in tags(p)),
                    pending={k: sorted(v) for k, v in pending.items()},
                    counts={k: len(v) for k, v in pending.items()})

    def pending(self, s):
        seen = set()
        for label in (REVIEW, VERIFY, WATCH):
            for item in self.pages("/issues", state="closed", labels=f"{MARK},{label}"):
                n = item["number"]
                if (n in seen or not item.get("pull_request", {}).get("merged_at")
                        or item["user"]["login"] != self.me or slot(item) is None):
                    continue
                if reviewer(item, self.active) == s or delegate(item, self.active) == s:
                    # Only the labels of a merged PR still change, and the list has them.
                    p = recall(f"{self.repo} merged {n}")
                    if p:
                        p = dict(p, labels=item["labels"])
                    else:
                        p = self.api(f"/pulls/{n}")
                        if p.get("merged_at"):
                            remember(f"{self.repo} merged {n}", p)
                    if self.managed(p) and p.get("merged_at"):
                        seen.add(n)
                        yield p

    def labels(self, n, add=(), remove=()):
        current = None
        if add:
            answer = self.api(f"/issues/{n}/labels", "POST", {"labels": list(add)})
            if isinstance(answer, list):
                current = {x["name"] for x in answer}
        if remove:
            if current is None:
                current = tags(self.api(f"/pulls/{n}"))
            for name in sorted(set(remove) & current):
                self.api(f"/issues/{n}/labels/{quote(name, safe='')}", "DELETE")

    def comment(self, n, text):
        return self.api(f"/issues/{n}/comments", "POST", {"body": text})["html_url"]

    def by_branch(self, branch):
        owner = self.repo.split("/")[0]
        return next(self.pages("/pulls", head=f"{owner}:{branch}", state="all"), None)

    def push_child(self, branch, parent, message, create=False):
        """Cloud proxies refuse Git writes through REST. Push one empty child, never by force."""
        try:
            git("cat-file", "-e", parent + "^{commit}")
        except Error:
            fetch(parent)
        child = git("commit-tree", parent + "^{tree}", "-p", parent, "-m", message)
        # The empty lease only accepts a branch that does not exist yet. An update
        # is a plain push, so a sibling claim is refused as a non-fast-forward.
        lease = [f"--force-with-lease=refs/heads/{branch}:"] if create else []
        git("push", *lease, "origin", f"{child}:refs/heads/{branch}")
        return child

    def settle(self, n, before):
        # GitHub updates a PR shortly after a Git push. Stop at any new head and
        # leave its validation to the caller's guard.
        for delay in (0, 1, 2, 4, 8, 15):
            time.sleep(delay)
            p = self.get(n)
            if head(p) != before:
                return self.reuse(p)

    def untouched(self, old, new, files):
        """A finding still holds on a newer base if no file that it names has changed since."""
        if old == new:
            return True
        try:
            fetch("refs/heads/" + self.base)
            git("merge-base", "--is-ancestor", old, new)
        except Error:
            return False
        changed = git("diff", "--name-only", "--no-renames", old, new).splitlines()
        return bool(files) and not any(same_file(x, y) for x in files for y in changed)

    def seed(self, branch, key, expected=None, files=frozenset()):
        # A stable ref makes an interrupted create retryable from another session.
        self.ahead(["/git/matching-refs/heads/" + branch, "/commits/" + quote(self.base, safe="")])
        refs = self.api("/git/matching-refs/heads/" + branch)
        if any(x["ref"] == f"refs/heads/{branch}" for x in refs):
            tip = self.api("/commits/" + branch)
            check(tip["commit"]["message"] == f"Draft {key} [pr-factory]",
                  "unexpected pre-existing branch")
            if expected:
                check(tip.get("parents") and self.untouched(expected, tip["parents"][0]["sha"], files),
                      "interrupted discovery branch has a different base; inspect it")
            return
        base = self.api("/commits/" + quote(self.base, safe=""))
        check(not expected or self.untouched(expected, base["sha"], files),
              "default branch moved and changed a file of this finding, or the finding names no file; recheck it")
        message = f"Draft {key} [pr-factory]"
        if cloud():
            self.push_child(branch, base["sha"], message, create=True)
            return
        commit = self.api("/git/commits", "POST", dict(
            message=message, parents=[base["sha"]],
            tree=base["commit"]["tree"]["sha"]))
        self.api("/git/refs", "POST", dict(ref=f"refs/heads/{branch}", sha=commit["sha"]))

    def propose(self, s, step, sha, spec, keep=False):
        check(s in self.active, "slot is not active")
        check(isinstance(spec, dict) and "event" not in spec, "expected a discovery finding")
        check("question" not in spec,
              "autonomous work never waits for an answer; take the recommended option and record it in decision")
        check(isinstance(sha, str) and re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", sha),
              "expected a full commit SHA")
        source = dict(area=discovery.focus(s, step)[0], sha=sha,
                      evidence=require_text(spec.get("evidence"), "evidence", 3000),
                      impact=require_text(spec.get("impact"), "impact", 1000),
                      decision=require_text(spec["decision"], "decision", 3000) if "decision" in spec else "")
        out = self.draft(spec, source, s if keep else None)
        prs = out.pop("others", None)
        if out["created"]:
            # Another slot may have proposed the same cause under another key a moment ago.
            out["overlaps"] = self.overlaps(prs, out["number"], " ".join(str(spec.get(k, "")) for k in
                                                                 ("title", "goal", "done", "evidence")))
        return out

    def failure(self, spec):
        """Slots that see the same scheduled failure at once get one branch, whatever words they choose."""
        found = spec["failure"]
        check(isinstance(found, dict) and set(found) == {"test", "sha"} and isinstance(found["test"], str)
              and re.fullmatch(r"[0-9a-f]{40}", str(found["sha"])),
              "failure takes the path of the failed test file and the full head SHA of the failed run")
        path = found["test"].strip().removeprefix("./")
        try:
            git("cat-file", "-e", found["sha"] + "^{commit}")
        except Error:
            fetch("refs/heads/" + self.base)
        check(path and git("ls-tree", "--full-tree", "--name-only", found["sha"], "--", path) == path,
              "failure.test is no file of that commit")
        return dict(spec, fix=True, key="failure-" + hashlib.sha256(path.encode()).hexdigest()[:16])

    def fixed_since(self, pr, sha):
        """The failed run did not contain the merged fix yet, so it is no new failure."""
        for c in self.notes(pr["number"]):
            other = re.match(r"<!-- pr-factory duplicate (\d+) -->", c["body"])
            if other:
                pr = self.get(int(other[1]))
                if pr["state"] == "open":
                    return True
        if not pr.get("merged_at"):
            return False
        merge = self.get(pr["number"])["merge_commit_sha"]
        return self.api(f"/compare/{merge}...{sha}")["status"] not in ("ahead", "identical")

    @staticmethod
    def overlaps(prs, n, text):
        files = mentioned(text)
        found = []
        for p in prs:
            theirs = mentioned(p["title"] + " " + request_text(p)) if p["number"] != n else ()
            shared = {x for x in files if any(same_file(x, y) for y in theirs)}
            if shared and 2 * len(shared) >= len(files):
                found.append(dict(number=p["number"], title=p["title"], shared=sorted(shared)))
        return found[:5]

    def duplicate(self, n, s, of):
        """Close a Draft without changes in favor of the PR that covers the same cause."""
        p, kept = self.get(n), self.get(of)
        check(self.managed(p) and p["state"] == "open" and p["draft"] and p["changed_files"] == 0
              and (WORK not in tags(p) or slot(p) == s),
              "only a Draft without changes that no other slot works on can be closed as a duplicate")
        check(self.managed(kept) and n != of and (kept["state"] == "open" or kept.get("merged_at")),
              "the other PR is neither open nor merged")
        check(kept.get("merged_at") or of < n or WORK in tags(kept) or not kept["draft"],
              "keep the older Draft and close the newer one")
        self.note_once(n, f"duplicate {of}", f"Closed by slot {s} as a duplicate of #{of}.")
        self.api(f"/pulls/{n}", "PATCH", dict(state="closed"))
        check(self.get(n)["state"] == "closed", "close not confirmed")
        return dict(number=n, closed=True, kept=of)

    def draft(self, spec, source=None, owner=None):
        check(isinstance(spec, dict), "expected JSON object")
        if "failure" in spec:
            spec = self.failure(spec)
        key = spec.get("key")
        check(isinstance(key, str) and KEY.fullmatch(key), "invalid request key")
        check(not key.startswith("setup-"), "reserved setup branch")
        check(PREFIX + key != sessions.BRANCH, "reserved session branch")
        title = require_text(spec.get("title"), "title", 180)
        goal = require_text(spec.get("goal"), "goal")
        done = require_text(spec.get("done"), "done")
        ask = spec.get("question", "")
        if ask:
            ask = require_text(ask, "question")
        check(isinstance(spec.get("fix", False), bool), "fix must be a boolean; describe the change in goal or decision")
        event = spec.get("event")
        if event is not None:
            check(spec.get("fix") and isinstance(event, str) and re.fullmatch(r"[0-9a-f]{32}", event),
                  "event requires a fix and a scan event key")
        depends = spec.get("depends", [])
        check(isinstance(depends, list) and all(type(x) is int and x > 0 for x in depends),
              "depends must be an array of PR numbers")
        rank = spec.get("priority", "P2")
        check(rank in PRIORITIES, "expected P0-P3")
        check(len(set(depends)) == len(depends), "repeated dependency")
        check("\n" not in title and "\r" not in title, "single-line title required")
        branch = PREFIX + key
        pr = self.by_branch(branch)
        failed = (spec.get("failure") or {}).get("sha")
        if source and pr and self.managed(pr) and not (failed and pr["state"] == "closed"):
            # Discoveries sharing a key converge even when workers use different prose.
            # Repeated observation alone is never evidence of a new regression.
            return dict(created=False, duplicate=True, **summary(pr))
        previous = None
        # Each recurrence is anchored to the last closed PR. Retrying the same
        # occurrence always resolves to the same branch, including after a crash.
        while spec.get("fix") and pr and pr["state"] == "closed":
            check(self.managed(pr), "unexpected closed PR for fix")
            if event and self.has_event(pr, event) or failed and self.fixed_since(pr, failed):
                return dict(created=False, handled=True, **summary(pr))
            previous = pr["number"]
            suffix = f"-again-{previous}"
            digest = hashlib.sha256(key.encode()).hexdigest()[:12]
            key_part = key if len(key + suffix) <= 80 else key[:80-len(suffix)-13] + "-" + digest
            branch = PREFIX + key_part + suffix
            pr = self.by_branch(branch)
        if failed and pr and self.managed(pr):
            if event and not self.has_event(pr, event):
                self.note_once(pr["number"], "event " + event, "Detected again · " + goal)
            return dict(created=False, duplicate=True, **summary(pr))
        created = False
        if not pr:
            for dep in depends:
                self.api(f"/pulls/{dep}")
            self.seed(branch, branch[len(PREFIX):], source["sha"] if source else None,
                      mentioned(" ".join((title, goal, done, source["evidence"],
                                          (spec.get("failure") or {}).get("test", "")))) if source else frozenset())
            body = (f"<!-- pr-factory deps={','.join(map(str, depends))} -->\n"
                    + ("<!-- pr-factory discovery -->\n" if source else "")
                    + f"## Goal\n\n{goal}\n\n## Acceptance criteria\n\n{done}\n")
            if source:
                body += (f"\n## Discovery evidence\n\n{source['area']} at `{source['sha']}`\n\n"
                         f"{source['evidence']}\n\n## Impact\n\n{source['impact']}\n")
                if source["decision"]:
                    body += f"\n## Decision\n\n{source['decision']}\n"
            if event:
                body += f"\n<!-- pr-factory event {event} -->\n"
            if previous:
                body += f"\nRecurrence of #{previous}\n"
            if depends:
                body += "\nDepends on " + ", ".join(f"#{n}" for n in depends) + "\n"
            if ask:
                body += f"\n## Open question\n\n{ask}\n"
            pr = self.api("/pulls", "POST", dict(title=title, body=body, base=self.base,
                                                head=branch, draft=True))
            created = True
        repeated = event and MARK in tags(pr) and VERIFY in tags(pr)
        check(self.managed(pr, marked=False) and pr["title"] == title
              and (goal in pr["body"] or repeated) and done in pr["body"] and depends == deps(pr)
              and (not ask or ask in pr["body"]), "key collision; inspect existing PR")
        n = pr["number"]
        others = None
        if MARK not in tags(pr):
            check(pr["state"] == "open" and pr["draft"], "existing PR already closed or ready")
            # Read after the create and with PRs that have no labels yet, so that of two slots that propose the same
            # at once at least one sees the other.
            others = self.opens(marked=False)
            # Minor work starts in the highest lane. Any free minor lane can take it.
            selected = owner or max(self.active) if owner or rank == "P3" else load_slot(others, self.active)
            labels = [MARK, rank, f"slot:{selected}"]
            if ask or "\n## Open question\n" in pr["body"]:
                labels.append(ASK)
            if depends:
                labels.append(DEP)
            if spec.get("fix"):
                labels.append(VERIFY)
            issue = self.api(f"/issues/{n}", "PATCH", dict(assignees=[self.me], labels=sorted(tags(pr) | set(labels))))
            current = dict(pr, **{k: issue[k] for k in ("labels", "assignees", "state")})
            check(set(labels) <= tags(current), "GitHub did not set the labels; retry the proposal")
        elif spec.get("fix") and pr["state"] == "open" and VERIFY not in tags(pr):
            self.labels(n, add=[VERIFY])
        if others is None:
            current = self.get(n)
        check(any(u["login"] == self.me for u in current.get("assignees", [])),
              "verify Assignees on the PR; GitHub did not assign the operator")
        if event and not self.has_event(current, event):
            self.note_once(n, "event " + event, "Detected again · " + goal)
        return dict(created=created, **(dict(others=others) if source else {}), **summary(current))

    def has_event(self, p, event):
        marker = f"<!-- pr-factory event {event} -->"
        return marker in p["body"].splitlines() or any(
            c["body"].splitlines()[0] == marker for c in self.notes(p["number"]))

    def hold(self, n, release, reason):
        p = self.get(n)
        check(p["state"] == "open" and p["draft"], "expected open draft")
        reason = require_text(reason, "reason")
        if release:
            check(BLOCK in tags(p), "no manual hold")
            self.comment(n, "Manual hold cleared · " + reason)
            self.labels(n, remove=[BLOCK])
        else:
            self.labels(n, add=[BLOCK])
            self.comment(n, "Manual hold · " + reason)
            if WORK in tags(p):
                # A held Draft would otherwise come back as unfinished work and keep its slot from the next one.
                self.labels(n, remove=[WORK])
        return summary(self.get(n))

    def answer(self, n, text):
        p = self.get(n)
        check(p["state"] == "open" and p["draft"] and ASK in tags(p), "not awaiting an answer")
        url = self.comment(n, "Answer\n\n" + require_text(text, "answer"))
        self.labels(n, remove=[ASK])
        return dict(answer=url, **summary(self.get(n)))

    def decide(self, n, text):
        p = self.get(n)
        check(p["state"] == "open" and undecided(p), "no autonomous decision is open on this PR")
        url = self.comment(n, "Decision\n\n" + require_text(text, "decision"))
        self.labels(n, remove=[ASK])
        return dict(decision=url, **summary(self.get(n)))

    def latest_ready(self, n):
        events = (x for x in self.pages(f"/issues/{n}/events") if x["event"] == "ready_for_review")
        return max(events, key=lambda event: event["id"], default=None)

    def gate(self, p):
        """Judge the CI evidence for the exact head since the latest Ready event."""
        n, sha = p["number"], head(p)
        ready = self.latest_ready(n)
        def result(ci, *names):
            return dict(ci=ci, checks=sorted(set(names)), ready_id=ready and ready["id"], **summary(p))
        if not ready:
            return result("pending", "Ready event")
        since = monitor.epoch(ready["created_at"])
        failed, waiting, passed, candidates = [], [], [], []
        def judge(name, status, conclusion):
            if status != "completed":
                waiting.append(name)
            elif conclusion not in ("success", "skipped", "neutral"):
                failed.append(name)
        def collection(path, key, **filters):
            for page in range(1, 11):
                batch = self.api(self.page(path, page, **filters))[key]
                yield from batch
                if len(batch) < 100:
                    return
            raise Error("too many checks; inspect this PR")
        # Runs, unlike their jobs, exist before every job has been scheduled.
        # Job names repeat across workflows, so compare runs of one workflow.
        latest = {}
        # `next` read these two in advance, so a PR whose runs are not over needs no further request.
        for run in collection("/actions/runs", "workflow_runs", head_sha=sha):
            key = run["workflow_id"], run["event"]
            if key not in latest or run["id"] > latest[key]["id"]:
                latest[key] = run
        for run in latest.values():
            judge(run["name"], run["status"], run["conclusion"])
            # Only these events run project CI. A skipped or older run proves nothing.
            if (run["head_sha"] == sha and run["conclusion"] == "success"
                    and run["event"] in ("pull_request", "push")
                    and monitor.epoch(run["created_at"]) >= since):
                candidates.append(run)
        if failed or waiting:
            return result("failed", *failed) if failed else result("pending", *waiting)
        self.ahead([self.page(f"/commits/{sha}/{x}") for x in ("check-runs", "status")])
        latest = {}
        for item in collection(f"/commits/{sha}/check-runs", "check_runs"):
            key = item["app"]["slug"], item["name"]
            if key[0] != "github-actions" and (key not in latest or item["id"] > latest[key]["id"]):
                latest[key] = item
        for item in latest.values():
            judge(item["name"], item["status"], item["conclusion"])
        for item in collection(f"/commits/{sha}/status", "statuses"):
            pending = item["state"] == "pending"
            judge(item["context"], "pending" if pending else "completed", item["state"])
            if (item["context"] == STATIC and item["state"] == "success"
                    and monitor.epoch(item["updated_at"]) >= since):
                passed.append(STATIC)
        if failed:
            return result("failed", *failed)
        # GitHub creates the runs of a Ready event with a delay.
        if waiting or time.time() - since < 60 or (DISPATCH in tags(p) and STATIC not in passed):
            return result("pending", *waiting)
        # A successful Actions workflow can contain only skipped jobs.
        # Fetch job details only when needed to establish positive evidence.
        if not passed:
            for run in candidates:
                jobs = collection(f"/actions/runs/{run['id']}/jobs", "jobs", filter="latest")
                if any(job["run_id"] == run["id"] and job["head_sha"] == sha
                       and job["status"] == "completed" and job["conclusion"] == "success"
                       for job in jobs):
                    passed.append(run["name"])
                    break
        return result("green", *passed, *(run["name"] for run in candidates)) if passed else result("no CI evidence")

    def evidence(self, p):
        """The reads with which `gate` starts."""
        return [self.page(f"/issues/{p['number']}/events"), self.page("/actions/runs", head_sha=head(p))]

    def settled(self, n):
        """After each merge GitHub reports no merge state for a few seconds. Asking starts the computation."""
        for delay in (1, 2, 3, None):
            p = self.get(n)
            if delay is None or p.get("mergeable") is not None or p["state"] != "open":
                return p
            time.sleep(delay)

    def mergeable(self, p, settle=True, fresh=False):
        early = None
        if not fresh:
            if p["state"] == "open" and not p["draft"] and not tags(p) & MERGE_HOLDS:
                early = self.gate(p)
                if early["ci"] == "pending" and early["ready_id"] and early["checks"]:
                    # Checks run, so a conflict can wait until they are over. Every push changes the answer for a PR,
                    # which makes reading it for each waiting PR expensive.
                    return early
            p = self.get(p["number"])
        if p["state"] != "open" or p["draft"] or tags(p) & MERGE_HOLDS:
            return None
        if p.get("mergeable") is False:
            # GitHub starts no pull request workflow on a conflict, so the checks would never tell.
            return dict(ci="conflict", checks=[], ready_id=None, **summary(p))
        verdict = early if early and early["sha"] == head(p) else self.gate(p)
        if verdict["ci"] == "green":
            if settle and p.get("mergeable") is None:
                p = self.settled(p["number"])
                check(head(p) == verdict["sha"], "PR head changed; refresh")
            if p.get("mergeable") is False:
                verdict["ci"] = "conflict"
            elif p.get("mergeable") is None:
                verdict["ci"] = "checks passed; GitHub still computes the merge state, try PF merge"
            elif p.get("mergeable_state") in ("blocked", "behind"):
                verdict["ci"] = "held by branch rules"
        return verdict

    def refuse(self, n, s, sha):
        """The host can deny a merge before the helper even runs."""
        p = self.get(n)
        check(s in self.active and delegate(p, self.active) == s and not p["draft"]
              and p["state"] == "open" and head(p) == sha, "expected assigned Ready PR at this head")
        if REFUSED not in tags(p):
            self.labels(n, add=[REFUSED])
        current = self.get(n)
        check(REFUSED in tags(current), "merge refusal not confirmed; retain the local skip")
        self.note_once(n, f"merge refused {sha}",
                       f"The host refused the merge of {sha}. Continue other work. "
                       f"Only the operator may clear `{REFUSED}` after resolving the refusal.")
        return summary(current)

    def changed_since(self, p, since, tested=None):
        """Files of this PR that the default branch has changed since its checks started, and the branch's tip.

        Git joins two such changes without a conflict if they touch different lines, even if both add the same thing.
        Everything here is Git, which does not count against the API limit."""
        base = f"refs/pr-factory/merge/{p['number']}"
        fetch(f"+refs/heads/{self.base}:{base}")
        fetch("refs/heads/" + p["head"]["ref"])
        tip = git("rev-parse", base)
        def fork():
            return git("merge-base", tip, head(p))
        def before():
            return git("rev-list", "-1", "--first-parent", f"--before={since}", tip)
        if git("rev-parse", "--is-shallow-repository") == "true":
            try:
                enough = fork() and (tested or before())
            except Error:
                enough = False
            if not enough:
                git("fetch", "--no-tags", "--no-write-fetch-head", "--deepen=1000", "origin",
                    f"+refs/heads/{self.base}:{base}", "refs/heads/" + p["head"]["ref"])
                tip = git("rev-parse", base)
        if tested:
            check(SHA.fullmatch(tested), "--tested takes the full SHA of the default branch commit that you merged")
            git("merge-base", "--is-ancestor", tested, tip)
        else:
            tested = before()
            if not tested:
                return [], tip
        moved = set(git("diff", "--name-only", "--no-renames", tested, tip).splitlines())
        if not moved:
            return [], tip
        return sorted(moved & set(git("diff", "--name-only", "--no-renames", fork(), head(p)).splitlines())), tip

    def merge(self, n, s, sha, method=None, tested=None):
        p = self.get(n)
        check(head(p) == sha and not p["draft"] and delegate(p, self.active) == s,
              "expected your assigned Ready PR at this head")
        if p.get("merged_at"):
            return dict(merged=True, **summary(p))
        check(p["state"] == "open" and not tags(p) & MERGE_HOLDS, "PR is closed or on hold")
        self.ahead(self.evidence(p))
        verdict = self.mergeable(p, fresh=True)
        check(verdict and verdict["sha"] == sha and verdict["ci"] == "green",
              "not mergeable: " + (verdict or {"ci": "PR changed"})["ci"])
        info = self.api("")
        allowed = [m for m, key in (("squash", "allow_squash_merge"), ("merge", "allow_merge_commit"),
                                    ("rebase", "allow_rebase_merge")) if info.get(key, True)]
        check(allowed, "repository has no enabled merge method")
        method = method or allowed[0]
        check(method in allowed, "repository does not allow this merge method")
        # The merge endpoint pins only the SHA. Recheck holds, assignment and
        # Ready cycle after the CI queries, even when the head has not moved.
        ready = self.latest_ready(n)
        check(ready and ready["id"] == verdict["ready_id"], "Ready event changed; refresh")
        shared, tip = self.changed_since(p, ready["created_at"], tested)
        check(not shared, f"{self.base} changed files of this PR after its checks started: {', '.join(shared[:5])}. "
              f"In the PR's worktree run git merge --no-commit {tip}, then the type check and the tests of these files. "
              f"If they pass, run git merge --abort and repeat PF merge with --tested {tip}. If they fail or repeat a "
              "change, run git merge --abort and PF rework")
        for last in (False, False, True):
            current = self.settled(n)
            if current.get("merged_at"):
                return dict(merged=True, **summary(current))
            check(current["state"] == "open" and not current["draft"] and head(current) == sha
                  and delegate(current, self.active) == s and not tags(current) & MERGE_HOLDS
                  and (DISPATCH in tags(current)) == (DISPATCH in tags(p)), "PR changed or is on hold; refresh")
            check(current.get("mergeable") is not None, "GitHub still computes the merge state; try again after the next task")
            check(current["mergeable"] is True and current.get("mergeable_state") not in ("blocked", "behind"),
                  "not mergeable: conflict or branch rules")
            # GitHub rejects the request if the head has moved since the checks. New slots change nothing here.
            self.confirm_session(grown=True)
            try:
                answer = self.api(f"/pulls/{n}/merge", "PUT", dict(sha=sha, merge_method=method))
                break
            except RateLimited:
                raise
            except Error as exc:
                # GitHub answers 405 when another merge moved the base branch at that moment.
                if last or "405" not in str(exc):
                    raise
                time.sleep(2)
        check(answer.get("merged"), "merge not confirmed; reconcile the PR")
        return dict(merged=True, commit=answer["sha"], **summary(dict(current, state="closed")))

    def dependency_snapshot(self, prs):
        result = {p["number"]: False for p in prs}
        missing = sorted({n for p in prs if p["draft"] and not tags(p) & {WORK, BLOCK, ASK}
                          for n in deps(p)} - result.keys())
        if cloud() and len(set(missing) - self.landed) > 3:
            # Cover most large backlogs with one REST page. Check older PRs
            # individually and cache only confirmed merges for this invocation.
            wanted = set(missing) - self.landed
            page = self.api("/pulls?state=all&sort=updated&direction=desc&per_page=100")
            for p in page:
                n = p["number"]
                if n in wanted and "merged_at" in p:
                    result[n] = bool(p["merged_at"])
                    if result[n]:
                        self.landed.add(n)
            missing = [n for n in missing if n not in result]
        for offset in range(0, len(missing), 50):
            batch = missing[offset:offset+50]
            if len(batch) == 1 or cloud():
                for n in batch:
                    result[n] = self.merged(n)
                continue
            fields = " ".join(f"p{n}:pullRequest(number:{n}){{merged}}" for n in batch)
            owner, name = self.repo.split("/")
            data = request("graphql", "POST", {
                "query": "query($owner:String!,$name:String!){repository(owner:$owner,name:$name){"
                         + fields + "}}",
                "variables": {"owner": owner, "name": name}})
            check(not data.get("errors"), "dependency query incomplete")
            rows = data["data"]["repository"]
            for n in batch:
                result[n] = bool((rows.get(f"p{n}") or {}).get("merged"))
        return result

    def next(self, s, step=0, skip=(), testing=()):
        check(s in self.active, "slot is not active")
        check(step >= 0, "expected nonnegative round")
        self.ahead([self.page("/pulls", state="open", base=self.base)] +
                   [self.page("/issues", state="closed", labels=f"{MARK},{x}") for x in (REVIEW, VERIFY, WATCH)])
        prs = self.opens()
        # One dependency lookup per number per poll, shared by all drafts.
        merged = self.dependency_snapshot(prs)
        for i, p in enumerate(prs):
            if not p["draft"] or not slot(p) or tags(p) & {WORK, BLOCK, ASK} or not deps(p):
                continue
            if all(merged[n] for n in deps(p)):
                if DEP in tags(p) and delegate(p, self.active) == s:
                    current = self.get(p["number"])
                    if deps(current) == deps(p) and DEP in tags(current):
                        self.labels(p["number"], remove=[DEP])
                        prs[i] = self.get(p["number"])
                continue
            prs[i] = dict(p, labels=p["labels"] + [{"name": DEP}])
        prs.extend(self.pending(s))
        mine = [p for p in prs if p["state"] == "open" and not p["draft"] and slot(p)
                and delegate(p, self.active) == s and p["number"] not in skip
                and not tags(p) & (MERGE_HOLDS | {DISPATCH})][:10]
        self.ahead([x for p in mine for x in self.evidence(p)])
        notices, green, waiting = [], None, []
        for i, p in enumerate(prs):
            if not p["draft"] and slot(p) and delegate(p, self.active) == s:
                try:
                    p, warning = self.reconcile(p)
                    prs[i] = p
                    # Standard CI merges by itself where the variable allows it.
                    # Otherwise the owner merges once the checks have passed.
                    if (p["number"] not in skip and p["state"] == "open"
                            and not p["draft"] and not tags(p) & MERGE_HOLDS
                            and (DISPATCH not in tags(p) or warning and warning["ci"] == "check merge")):
                        warning = self.mergeable(p, settle=not green)
                        if warning and warning["ci"] == "green":
                            green, warning = green or warning, None
                        elif warning and warning["ci"] == "pending":
                            waiting.append(dict(number=p["number"], checks=warning["checks"]))
                            warning = None
                    if warning:
                        notices.append(warning)
                except RateLimited:
                    raise
                except (Error, OSError, subprocess.TimeoutExpired) as exc:
                    notices.append(dict(number=p["number"], error=str(exc)[:300]))
        self.early.clear()  # A claim right after this must see the present state.
        job = dict(green, action="merge") if green else plan(prs, s, self.active, skip, testing)
        if self.finishing and job["action"] not in ("merge", "recover"):
            job = dict(action="finish")
        if job["action"] == "discover":
            sha = self.api("/commits/" + quote(self.base, safe=""))["sha"]
            try:
                git("cat-file", "-e", sha + "^{commit}")
            except Error:
                fetch("refs/heads/" + self.base)
            job = discovery.brief(git, s, step, sha)
            job["recheck_after"] = monitor.iso(int(time.time()) + 120)
        found = next((p for p in prs if p["number"] == job.get("number")), None)
        if job["action"] == "recover" and len(job["drafts"]) == 1:
            found = next(p for p in prs if p["number"] == job["drafts"][0]["number"])
            job["context"] = self.context(found["number"], found)
        elif found and job["action"] in ("implement", "review", "verify", "decide"):
            job["context"] = self.context(found["number"], found)
        if notices:
            job["attention"] = notices
        if waiting:
            job["waiting_for_ci"] = waiting
        return job

    def guard(self, n, s, expected, active=None, p=None):
        p = p or self.get(n)
        check(p["state"] == "open" and p["draft"] and slot(p) == s
              and head(p) == expected and SHA.fullmatch(expected),
              f"PR state, head or slot changed; refresh. Its head is {head(p)}, slot {slot(p)}, "
              f"{'draft' if p['draft'] else 'not a draft'}. Pass the head on GitHub, not a local commit")
        if active is not None:
            check((WORK in tags(p)) == active and not tags(p) & {BLOCK, ASK, DEP},
                  "not runnable or already taken")
            check(all(self.merged(d) for d in deps(p)),
                  "dependency not merged")
        return p

    def advance(self, p, message):
        # Two children of the same SHA cannot both fast-forward a branch.
        branch = p["head"]["ref"]
        message = f"{message} [{secrets.token_hex(8)}]"
        if cloud():
            try:
                child = self.push_child(branch, head(p), message)
            except Error:
                check(head(self.get(p["number"])) == head(p), "another worker took this PR first; run PF next")
                raise
            self.settle(p["number"], head(p))
            return child
        parent = self.api("/git/commits/" + head(p))
        child = self.api("/git/commits", "POST", dict(
            message=message,
            tree=parent["tree"]["sha"], parents=[head(p)]))
        self.api("/git/refs/heads/" + branch, "PATCH", dict(sha=child["sha"], force=False))
        return child["sha"]

    def being_claimed(self, p, s):
        """Whether another slot pushed its claim a moment ago and has not set the label yet."""
        try:
            git("cat-file", "-e", head(p) + "^{commit}")
        except Error:
            fetch("refs/heads/" + p["head"]["ref"])
        when, _, subject = git("log", "-1", "--format=%ct %s", head(p)).partition(" ")
        found = re.match(rf"Claim #{p['number']} for slot (\d+) ", subject)
        return bool(found) and int(found[1]) != s and time.time() - int(when) < 60

    def claim(self, n, s, expected, skip=(), testing=(), own=False):
        """`own` takes the Draft that this slot has just proposed with the change at hand, ahead of its turn."""
        check(s in self.active, "slot is not active")
        check(not self.finishing, "the run is finishing; submit what you have, claim nothing new")
        p = self.reuse(self.get(n))
        owner = slot(p)
        self.guard(n, owner, expected, False)
        check(draft_job(p), "not an implementation draft")
        prs = self.opens()
        check(vacant(prs, s, testing), "slot already working; inspect unfinished PR")
        check(not self.being_claimed(p, s), "another slot is just claiming this PR")
        if own:
            check(owner == s, "not proposed for this slot")
            check(not any(priority(x) == 0 and draft_job(x) for x in prs if x["number"] != n), "urgent work comes first")
        elif priority(p) == 3:
            lanes = minor_lanes(self.active)
            check(s in lanes and minor_work(prs) < len(lanes), "minor lanes busy")
        # A request can arrive after next, even on a provisional slot that
        # is no longer live. Recompute the same cross-slot order before CAS.
        chosen = plan(prs, s, self.active, skip, testing)
        if not own and (priority(p) != 0 or owner == s):
            check(chosen.get("action") == "implement" and chosen.get("number") == n,
                  "assignment changed or higher priority work arrived; PF next now selects "
                  f"{chosen.get('action')} {chosen.get('number') or ''}".rstrip())
        self.confirm_session()
        sha = self.advance(p, f"Claim #{n} for slot {s}")
        self.guard(n, owner, sha, False)
        # `exclusive` below looks for a second claim of this slot and undoes this one.
        if owner != s:
            self.labels(n, add=[f"slot:{s}"], remove=[f"slot:{owner}"])
            self.guard(n, s, sha, False)
        self.labels(n, add=[WORK])
        try:
            p = self.exclusive(n, s, None if own else priority(p), testing, sha)
        except RateLimited:
            raise
        except Error:
            self.guard(n, s, sha, True)
            self.labels(n, remove=[WORK])
            raise
        return dict(branch=p["head"]["ref"], **summary(p))

    def exclusive(self, n, s, rank, testing=None, expected=None):
        """With `expected`, also guard the claimed PR itself and return it, all from one list."""
        prs = self.opens()
        found = next((x for x in prs if x["number"] == n), None)
        if expected:
            try:
                found = self.guard(n, s, expected, True, found)
            except Error:
                found = self.guard(n, s, expected, True)  # The list can lag behind the PR.
        others = [x for x in prs if x["number"] != n]
        mine = held(others, s)
        check(len(mine) < PARALLEL and (testing is None or all(x["number"] in testing for x in mine))
              and (rank != 3 or minor_work(others) < len(minor_lanes(self.active))),
              "concurrent assignment; reconcile before editing")
        return found

    def checkout(self, n, s, sha, claimed=None):
        p = None
        if not claimed:
            p = self.guard(n, s, sha, True)
            self.exclusive(n, s, priority(p))
        branch = claimed["branch"] if claimed else p["head"]["ref"]
        root = Path(git("rev-parse", "--show-toplevel")).resolve()
        if ".pr-factory" in root.parts:
            # Called inside another PR's worktree. Removing that one would delete a nested one with its changes.
            root = Path(*root.parts[:root.parts.index(".pr-factory")])
        folder = root / ".pr-factory" / "worktrees" / f"{n}-{sha[:12]}"
        check(folder.resolve() == folder, "unsafe worktree path")
        folder.parent.mkdir(parents=True, exist_ok=True)
        # Marketplace installations do not place support files in the project.
        # Ignore only the disposable checkout directory, preserving existing rules.
        try:
            with (folder.parent / ".gitignore").open("x", encoding="utf-8") as out:
                out.write("*\n")
        except FileExistsError:
            pass
        fetch("refs/heads/" + branch)
        reused = folder.exists()
        if reused:
            def common(cwd):
                return Path(git("rev-parse", "--path-format=absolute", "--git-common-dir", cwd=cwd)).resolve()
            check(common(root) == common(folder)
                  and Path(git("rev-parse", "--show-toplevel", cwd=folder)).resolve() == folder
                  and git("rev-parse", "--abbrev-ref", "HEAD", cwd=folder) == "HEAD",
                  "inspect unexpected checkout; do not replace")
            git("merge-base", "--is-ancestor", sha, "HEAD", cwd=folder)
        else:
            git("worktree", "add", "--detach", str(folder), sha)
        found = dict(path=str(folder), reused=reused, dirty=bool(git("status", "--porcelain", cwd=folder)))
        if claimed:
            return found
        self.guard(n, s, sha, True)
        return dict(found, **summary(p))

    def handoff(self, n, s, sha, to, note, stopped):
        check(stopped, "confirm previous worker has stopped and its changes are preserved")
        p = self.guard(n, s, sha)
        check(priority(p) != 3 or to in minor_lanes(self.active), "use an active minor lane")
        note = require_text(note, "handoff")
        new = self.advance(p, f"Handoff #{n} from slot {s} to {to}")
        self.guard(n, s, new)
        self.comment(n, f"slot {s} → {to} ({new})\n\n{note}")
        if to != s:
            self.labels(n, add=[f"slot:{to}"], remove=[f"slot:{s}"])
        self.labels(n, remove=[WORK])
        return summary(self.get(n))

    def ready(self, n, s, sha, folder, tests, dispatch):
        p = self.guard(n, s, sha, True)
        folder = Path(folder).resolve()
        check(folder.is_dir(), f"no worktree at {folder}; pass the path that PF checkout returned")
        origin(self.repo, folder)
        check(Path(git("rev-parse", "--show-toplevel", cwd=folder)).resolve() == folder,
              "specify worktree root")
        local = git("rev-parse", "HEAD", cwd=folder)
        git("merge-base", "--is-ancestor", sha, local, cwd=folder)
        if sha == local:
            check(p["changed_files"] > 0, "cannot resume an empty PR")
        else:
            check(git("diff", "--name-only", sha, local, cwd=folder),
                  "expected committed file changes after claim")
        check(not git("status", "--porcelain", cwd=folder), "commit intended changes first")
        check(isinstance(tests, list) and tests, "supply affected and added tests as argv lists")
        tracked = git("ls-files", cwd=folder).splitlines()
        for argv in tests:
            check(isinstance(argv, list) and argv and all(isinstance(x, str) for x in argv),
                  "each test is an argv array")
            reason = limits.full_suite(shlex.join(argv), folder, tracked)
            check(not reason, f"{reason}. {limits.ADVICE}")
        with tempfile.TemporaryDirectory(prefix=f"pf-{s}-{n}-") as temp:
            commands = self.test_commands(tests, folder, s, n, temp)
        check(git("rev-parse", "HEAD", cwd=folder) == local
              and not git("status", "--porcelain", cwd=folder), "worktree changed during tests")
        self.exclusive(n, s, priority(p), expected=sha)
        self.confirm_session()
        if local != sha:
            git("push", "origin", f"{local}:refs/heads/{p['head']['ref']}", cwd=folder)
            self.settle(n, sha)
        p = self.guard(n, s, local, True)
        check(p["changed_files"] > 0, "empty PR")
        self.record(p, f"tests {local}", f"Local tests passed ({len(commands)} commands) · {local}\n\n"
                     f"Implementation slot {s} · Review slot {reviewer(p, self.active) or 'awaiting another worker'}")
        self.labels(n, add=[REVIEW, DISPATCH] if dispatch else [REVIEW])
        self.confirm_session()
        self.set_draft(n, False)
        if cloud():
            self.confirm_transition(n, local, False)
        fresh = self.get(n)
        if WORK in tags(fresh):
            self.labels(self.reuse(fresh)["number"], remove=[WORK])
            fresh = dict(fresh, labels=[x for x in fresh["labels"] if x["name"] != WORK])
        if dispatch:
            return self.dispatch(n, local)
        return dict(ci="check repository CI; not dispatched by this command", **summary(fresh))

    @staticmethod
    def test_commands(tests, folder, s, n, temp):
        commands = []
        env = process_env("test")
        env.update(TMPDIR=temp, TEMP=temp, TMP=temp, PR_FACTORY_SLOT=str(s), PR_FACTORY_PR=str(n),
                   OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1",
                   CARGO_BUILD_JOBS="1", GOMAXPROCS="1", RAYON_NUM_THREADS="1")
        for argv in tests:
            # Use only commands approved by the operator. No PR text or eval.
            print(f"Running {argv[0]}", file=sys.stderr)
            result = subprocess.run(argv, cwd=folder, env=env, stdin=subprocess.DEVNULL,
                                    stdout=sys.stderr, timeout=3600)
            check(result.returncode == 0, "local test failed; keep draft")
            commands.append(argv[0])
        return commands

    def context(self, n, p=None):
        comments = [dict(id=c["id"], body=c.get("body") or "")
                    for c in self.pages(f"/issues/{n}/comments") if monitor.operator(self, c)]
        if p:
            return dict(body=p["body"], operator_comments=comments)
        p = self.get(n)
        return dict(pr=summary(p), body=p["body"], operator_comments=comments)

    def notes(self, n):
        return [c for c in self.pages(f"/issues/{n}/comments")
                if monitor.operator(self, c) and (c.get("body") or "").startswith("<!-- pr-factory ")]

    def record(self, p, key, text):
        """Append a record to the PR's description. A comment would count against GitHub's 500 new items an hour."""
        n, marker = p["number"], f"<!-- pr-factory {key} -->"
        body = (p["body"] or "").replace("\r\n", "\n")
        if marker in body.splitlines():
            return p["html_url"]
        while sessions.FOOTER.search(body):  # The host adds its own again.
            body = sessions.FOOTER.sub("", body)
        body = f"{body.rstrip()}\n\n{marker}\n{text}\n"
        if len(body) > 60_000:
            return self.note_once(n, key, text)
        answer = self.api(f"/issues/{n}", "PATCH", dict(body=body))
        check(marker in (answer["body"] or "").splitlines(), "record not confirmed; repeat the command")
        return p["html_url"]

    def note_once(self, n, key, text):
        marker = f"<!-- pr-factory {key} -->"
        for c in self.notes(n):
            if c["body"].splitlines()[0] == marker:
                return c["html_url"]
        return self.comment(n, marker + "\n" + text)

    def reconcile(self, p):
        n, sha = p["number"], head(p)
        if p["draft"]:
            return p, None
        if WORK in tags(p):
            fresh = self.get(n)
            if fresh["draft"] or head(fresh) != sha:
                return fresh, None
            self.labels(n, remove=[WORK])
            p = self.get(n)
        if REVIEW not in tags(p):
            fact = f"{self.repo} reviewed {n} {sha}"
            marker = f"<!-- pr-factory review {sha} -->"
            reviewed = marker in (p["body"] or "").splitlines() or recall(fact) or any(c["body"].splitlines()[0] == marker
                                           for c in self.notes(n)) and remember(fact, True)
            if not reviewed:
                self.labels(n, add=[REVIEW])
                p = self.get(n)
            elif p.get("merged_at") and WATCH in tags(p):
                self.labels(n, remove=[WATCH])
                p = self.get(n)
        if p["state"] == "open" and DISPATCH in tags(p) and REFUSED not in tags(p):
            result = self.dispatch(n, sha)
            if result["ci"] in ("failed", "cancelled", "check merge", "check delivery"):
                return p, result
        return p, None

    def dispatch(self, n, sha):
        p = self.get(n)
        check(not p["draft"] and p["state"] == "open" and head(p) == sha,
              "expected current ready head")
        event = self.latest_ready(n)
        check(event, "no Ready event yet; retry dispatch")
        ready = str(event["id"])
        marker = f"<!-- pr-factory dispatch {sha} {ready} "
        title = f"PF static #{n} @ {sha} ready {ready}"
        notes = [c for c in self.notes(n) if c["body"].startswith(marker)]
        data = dict(branch=self.base, event="workflow_dispatch", per_page=100)
        if event.get("created_at"):
            data["created"] = ">=" + event["created_at"]
        # Search the actual workflow, not the default branch commit used for dispatch.
        for page in range(1, 11):
            query = urlencode(dict(data, page=page))
            runs = self.api(self.workflow_url + "/runs?" + query)["workflow_runs"]
            match = next((r for r in runs if r.get("display_title") == title
                          and r.get("actor", {}).get("login") == self.me), None)
            if match:
                state = match.get("conclusion")
                ci = ("check merge" if state == "success" else "cancelled" if state == "cancelled"
                      else "failed" if state else "running")
                return dict(ci=ci, run=match["html_url"], **summary(p))
            if len(runs) < 100:
                break
        else:
            raise Error("incomplete dispatch history; inspect this PR before retrying")
        receipt = next((c for c in notes if c["body"].startswith(marker + "accepted ")), None)
        if receipt:
            delayed = monitor.epoch(receipt["created_at"]) <= time.time() - 180
            return dict(ci="check delivery" if delayed else "accepted", **summary(p))
        # The post can time out after GitHub accepted it. Leave a PR receipt
        # BEFORE the call and wait for propagation. Smallest visible ID wins.
        def recent(c):
            return (c["body"].startswith(marker + "intent ") and
                    monitor.epoch(c["created_at"]) > time.time() - 180)
        if any(recent(c) for c in notes):
            return dict(ci="reconcile after propagation", **summary(p))
        nonce = secrets.token_hex(8)
        own = self.comment(n, marker + f"intent {nonce} -->\nChecking static CI dispatch · {sha} · Ready {ready}")
        intents = [c for c in self.notes(n) if recent(c)]
        if not intents or min(intents, key=lambda c: c["id"])["html_url"] != own:
            return dict(ci="reconcile after propagation", **summary(p))
        fresh = self.get(n)
        check(not fresh["draft"] and fresh["state"] == "open" and head(fresh) == sha, "ready head changed")
        response = self.api(self.workflow_url + "/dispatches", "POST", dict(
            ref=self.base, inputs={"pr": str(n), "sha": sha, "ready": ready}))
        run_id = (response or {}).get("workflow_run_id", "")
        self.comment(n, marker + f"accepted {run_id} -->\nRequested static CI · {sha} · Ready {ready}")
        return dict(ci="dispatch requested", **summary(p))

    def rework(self, n, s, sha):
        p = self.get(n)
        check(delegate(p, self.active) == s and p["state"] == "open" and not p["draft"] and head(p) == sha,
              "expected assigned ready PR")
        # Keep the PR. Released for a moment, another slot would take it.
        try:
            self.exclusive(n, s, priority(p))
            keep = True
        except RateLimited:
            raise
        except Error:
            keep = False
        if keep:
            self.labels(n, add=[WORK, f"slot:{s}"], remove=[f"slot:{slot(p)}"] if slot(p) != s else [])
        self.set_draft(n, True)
        if cloud():
            self.confirm_transition(n, sha, True)
        self.labels(n, remove=[REVIEW, WATCH, DISPATCH] + ([] if keep else [WORK]))
        return dict(claimed=keep, **summary(self.get(n)))

    def report(self, n, s, sha, kind, note):
        label = REVIEW if kind == "review" else VERIFY
        p = self.get(n)
        check(head(p) == sha and not p["draft"] and label in tags(p)
              and (p["state"] == "open" or p.get("merged_at")), "stale or completed task")
        if kind == "review":
            check(reviewer(p, self.active) == s, "expected a different, designated reviewer")
        else:
            check(delegate(p, self.active) == s and p.get("merged_at"), "expected the active verifier")
        url = self.record(p, f"{kind} {sha}", f"PR-Factory {kind} · slot {s} · {sha}\n\n"
                           + require_text(note, "report"))
        if p.get("merged_at"):
            # Neither the head nor the Draft state of a merged PR changes.
            self.labels(self.reuse(p)["number"], remove=[label])
            return dict(report=url, **summary(dict(p, labels=[x for x in p["labels"] if x["name"] != label])))
        check(head(self.get(n)) == sha, "head changed during report; leave pending")
        self.labels(n, add=[WATCH] if kind == "review" else [], remove=[label])
        fresh = self.get(n)
        if head(fresh) != sha or fresh["draft"]:
            self.labels(n, add=[label])
            raise Error("changed during update, recheck required")
        return dict(report=url, **summary(fresh))

    def scan(self, since, until=None, follow=(), scheduled=False, sweep=False, bot_ids=()):
        return monitor.scan(self, since, until, follow, scheduled, sweep, bot_ids)

    def seen(self, n, key, result):
        self.get(n)
        check(re.fullmatch(r"[0-9a-f]{32}", key), "expected scan event key")
        return {"url": self.note_once(n, "seen " + key, require_text(result, "disposition"))}


def args():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--worker", help="bind calls to an activated PR-Factory session ticket")
    cli.add_argument("--repo", help="pin operations to the detected GitHub repository")
    sub = cli.add_subparsers(required=True, dest="cmd")
    sub.add_parser("join").add_argument("ticket")
    ctl = sub.add_parser("sessions")
    ctl.add_argument("number", type=int)
    action = ctl.add_mutually_exclusive_group()
    action.add_argument("--activate", type=active_slots)
    action.add_argument("--activate-joined", action="store_true")
    action.add_argument("--approval-required", metavar="TICKET",
                        help="record a native Claude creation refusal after confirming no session exists")
    action.add_argument("--retire", type=int, choices=EVERY)
    action.add_argument("--drain", action="store_true", help="let workers submit what they have before a stop")
    action.add_argument("--stop", action="store_true")
    ctl.add_argument("--stopped", action="store_true")
    ctl.add_argument("--worker-mode", action="append", default=[], metavar="TICKET=MODE",
                     help="actual mode read from the live Claude cloud worker record, once per new activation")
    for name in ("target", "setup", "status", "start", "launch", "draft", "answer", "next", "explore", "share", "propose", "claim",
                 "checkout", "handoff", "ready", "merge", "refuse", "decide", "dispatch", "review", "verify",
                 "rework", "duplicate", "scan", "show", "context", "feedback", "seen", "reconcile", "block", "unblock"):
        cmd = sub.add_parser(name)
        if name in ("next", "propose", "claim", "handoff", "review", "verify", "ready", "merge", "refuse", "rework", "duplicate"):
            cmd.add_argument("--active", type=active_slots, default=SLOTS)
        if name == "setup":
            mode = cmd.add_mutually_exclusive_group()
            for action in ("labels", "prepare", "check", "publish", "offline"):
                mode.add_argument("--" + action, action="store_true")
            cmd.add_argument("--existing", action="store_true", help="adapt custom workflows without copying templates")
            cmd.add_argument("--daily-prs", type=int, default=100)
            continue
        if name in ("start", "launch", "scan", "feedback"):
            cmd.add_argument("--review-bot-id", action="append", type=int, default=[],
                             help="numeric GitHub bot ID explicitly approved at launch (repeatable)")
        if name in ("start", "launch"):
            cmd.add_argument("--sessions", choices=sessions.HOSTS, required=name == "launch")
            cmd.add_argument("--restriction", default="", help="operator scope restrictions for all workers")
            cmd.add_argument("--env-id", help="approved Codex Cloud environment ID")
            if name == "launch":
                cmd.add_argument("run", type=int)
                cmd.add_argument("slot", type=int, choices=EVERY)
            else:
                cmd.add_argument("--running", type=active_slots, default=())
                cmd.add_argument("--workers", type=int, choices=EVERY, default=len(SLOTS),
                                 help="sessions in this run (default 5)")
                cmd.add_argument("--host-mode", choices=sessions.MODES,
                                 help="permission mode the host reports for this Claude Code cloud session")
            cmd.add_argument("--checked-sha", required=True, help="default SHA from the reviewed setup audit")
            cmd.add_argument("--existing", action="store_true", help="verified custom CI")
            continue
        if name in ("target", "status", "draft"):
            continue
        if name == "feedback":
            cmd.add_argument("number", type=int)
            cmd.add_argument("kind", choices=monitor.KINDS)
            cmd.add_argument("id", type=int)
            cmd.add_argument("key")
            continue
        if name == "scan":
            cmd.add_argument("since")
            cmd.add_argument("--until")
            cmd.add_argument("--follow", action="append", type=int, default=[])
            cmd.add_argument("--scheduled", action="store_true")
            cmd.add_argument("--sweep", nargs="?", type=int, const=1, help="also check a page of 100 PRs")
            continue
        if name == "seen":
            cmd.add_argument("number", type=int)
            cmd.add_argument("key")
            continue
        if name == "next":
            cmd.add_argument("--claim", action="store_true", help="claim a selected Draft at once")
        if name == "propose":
            cmd.add_argument("--claim", action="store_true",
                             help="claim the new Draft at once because the tested change is at hand")
            cmd.add_argument("--testing", action="append", type=int, default=[],
                             help="own Draft whose tests run in the background now (repeatable)")
        if name in ("next", "claim"):
            cmd.add_argument("--skip", "--refused", action="append", type=int, default=[],
                             help="PR whose merge, review or verification cannot finish now (repeatable)")
            cmd.add_argument("--testing", action="append", type=int, default=[],
                             help="own Draft whose tests run in the background now (repeatable)")
        if name == "share":
            cmd.add_argument("slot", type=int, choices=EVERY)
            cmd.add_argument("--active", type=active_slots, required=True)
            continue
        if name in ("next", "explore", "propose"):
            cmd.add_argument("slot", type=int, choices=EVERY)
            cmd.add_argument("--round", type=int, default=0, help="discovery round for this worker", dest="step")
            if name != "next":
                cmd.add_argument("--sha", required=True, help="pinned default branch commit")
            continue
        cmd.add_argument("number", type=int)
        if name in ("answer", "decide", "show", "context", "reconcile", "block", "unblock"):
            continue
        if name != "dispatch":
            cmd.add_argument("slot", type=int, choices=EVERY)
        if name == "duplicate":
            cmd.add_argument("of", type=int, help="PR that already covers the same cause")
            continue
        cmd.add_argument("sha")
        if name == "handoff":
            cmd.add_argument("to", type=int, choices=EVERY)
            cmd.add_argument("--stopped", action="store_true")
        if name == "merge":
            cmd.add_argument("--tested", metavar="SHA",
                             help="default branch commit with which you tested this PR locally")
            cmd.add_argument("--method", choices=("squash", "merge", "rebase"),
                             help="project's merge method; defaults to the first one the repository allows")
        if name == "ready":
            cmd.add_argument("folder")
            cmd.add_argument("--dispatch", action="store_true")
    return cli.parse_args()


def main(a):
    cmd = a.cmd
    if cmd == "target":
        check(a.repo is None, "target takes no --repo")
        return dict(repo=detect_repo())
    check(a.repo is not None, "pin --repo to the result of target")
    if cmd == "share":
        check(a.slot in a.active, "slot is not active")
        return dict(paths=[p for p in map(str.strip, sys.stdin) if p and sorted(a.active)[
            int(hashlib.sha256(p.encode()).hexdigest(), 16) % len(a.active)] == a.slot])
    if cmd == "explore":
        origin(a.repo)
        return discovery.brief(git, a.slot, a.step, a.sha)
    if cmd == "setup" and getattr(a, "offline", False):
        import setup_ci
        origin(a.repo)
        check(0 < a.daily_prs <= 100000, "expected a positive daily PR target")
        sha = git("rev-parse", "HEAD")
        return dict(repo=a.repo, local_head=sha, github="not checked; cannot authorize start",
                    **setup_ci.inventory(git, sha, a.daily_prs))
    f = Factory(a.repo)
    f.active = getattr(a, "active", SLOTS)
    if cmd == "sessions":
        check(not getattr(a, "worker", None), "launcher only")
        return sessions.control(f, a)
    if cmd == "join":
        check(not getattr(a, "worker", None), "use the original ticket to join")
        return dict(active=sessions.check_in(f, a.ticket, join=True), finishing=f.finishing)
    if getattr(a, "worker", None):
        check(cmd not in ("start", "launch", "setup", "handoff"), "launcher only")
        _, worker_slot, _, _ = sessions.ticket_parts(a.worker)
        check(getattr(a, "slot", worker_slot) == worker_slot, "wrong session slot")
        f.ticket = a.worker
        f.active = tuple(sessions.check_in(f, f.ticket))
        if cmd in ("scan", "feedback"):
            sessions.check_bots(f, f.ticket, a.review_bot_id)
    elif cmd in ("next", "claim", "merge", "propose", "ready"):
        check(not sessions.opened(f), "use the active worker ticket for this run")
    if cmd == "setup":
        import setup_ci
        return setup_ci.setup(f, a, git, run, LABELS, cloud())
    if cmd in ("start", "launch"):
        import setup_ci
        check(not setup_ci.pending(f, launch=True), "finish the open setup PR before launching workers")
        current = f.api("/commits/" + quote(f.base, safe=""))["sha"]
        check(a.checked_sha == current, "default branch changed; recheck setup before starting")
        if not a.existing:
            report = setup_ci.inventory(git, current, 100)
            check(not report["missing_standard"] and not report["invalid"],
                  "incomplete standard CI; run setup or verify custom CI")
        roster = EVERY[:getattr(a, "workers", len(SLOTS))]
        if cmd == "launch":
            roster = EVERY[:sessions.size(f, a.run)]
        needed = set(LABELS) - {f"slot:{s}" for s in EVERY if s not in roster}
        missing = needed - {x["name"] for x in f.pages("/labels")}
        check(not missing, f"run setup; missing {sorted(missing)}")
        guide = SKILL_DIR / "references" / "worker.md"
        helper = SKILL_DIR / "scripts" / "pr.py"
        check(guide.is_file() and helper.is_file(), "missing installed worker resources")
        target = git("rev-parse", "--show-toplevel")
        host = setup_ci.on_host(setup_ci.permissions(git, current, f.repo), cloud())
        # A permission rule matches the command as typed, so name the path it uses.
        shared = Path(target, setup_ci.HELPER)
        command = (setup_ci.HELPER if shared.is_file() and shared.resolve() == helper.resolve()
                   else shlex.quote(str(helper)))
        mode = "existing project CI" if a.existing else "standard CI with --dispatch"
        running = getattr(a, "running", ())
        bot_ids = sorted(set(getattr(a, "review_bot_id", ())))
        check(all(uid > 0 for uid in bot_ids), "review bot IDs must be positive")
        bot_flags = " ".join(f"--review-bot-id {uid}" for uid in bot_ids)
        feedback_policy = (f"Use only {bot_flags} for scan and feedback." if bot_flags else
                           "Use operator-only feedback. Never add review bot IDs.")
        free = [s for s in roster if s not in running]
        backend = getattr(a, "sessions", None)
        location = ("Work at the root of your own target checkout. Resolve references/worker.md and "
                    "scripts/pr.py from the trusted installation in this session. "
                    if backend else f"Work in {target!r}. Read {str(guide)!r}. "
                    f"Run PF as python3 {command} --repo {f.repo} from the target checkout. ")
        def prompt(s):
            return (f"PR-Factory worker {s} for {f.repo}. Use slot {s} only. "
                    f"Acknowledge and begin read-only {discovery.focus(s, 0)[0]} discovery now "
                    f"with PF explore {s} --sha {current} --round 0. "
                    "After roster confirmation, loop through PF next, evidence-backed PF propose, "
                    "implementation, review and PF merge. Never ask the user, request approval or "
                    "wait for a decision. Take the recommended option and record it. Keep investigating "
                    "even with no requests. Never wait for a task or return because the queue is empty. "
                    "Nobody answers approval cards. Avoid calls that raise one, per Unattended calls in "
                    "references/worker.md. "
                    f"{location}Use {mode}. {feedback_policy} Never start subagents or other sessions.")
        progress = [summary(p) for p in f.opens() if WORK in tags(p)]
        if backend:
            check(not running, "inspect the live session Draft instead of opening a second run")
            if cmd == "start" and (cloud() or getattr(a, "host_mode", None) is not None):
                sessions.check_mode(getattr(a, "host_mode", None))
            env = sessions.client_env(process_env("client"), backend)
            sessions.preflight(backend, a.env_id, git, f.base, current, env)
            if cmd == "launch":
                return sessions.submit(f, a, git, prompt(a.slot), current, env)
            run_number = sessions.create(f, current, a)
            return dict(repo=f.repo, actor=f.me, base=f.base, ci=mode, run=run_number, backend=backend,
                        first_only=sessions.first_only(a),
                        discovery_sha=current, permissions=host, vacant=free, in_progress=progress)
        return dict(repo=f.repo, actor=f.me, base=f.base, ci=mode, vacant=free,
                    discovery_sha=current, permissions=host, prompts=[prompt(s) for s in free],
                    in_progress=progress, preview=True, open_sessions=sessions.opened(f))
    if cmd == "status":
        return dict(f.status(), open_sessions=sessions.opened(f))
    if cmd == "draft":
        return f.draft(json.load(sys.stdin))
    if cmd == "scan":
        return f.scan(a.since, a.until, a.follow, a.scheduled, a.sweep, a.review_bot_id)
    if cmd == "feedback":
        return monitor.feedback(f, a.number, a.kind, a.id, a.key, a.review_bot_id)
    if cmd == "context":
        return f.context(a.number)
    if cmd == "seen":
        return f.seen(a.number, a.key, sys.stdin.read())
    if cmd == "reconcile":
        p, warning = f.reconcile(f.get(a.number))
        return dict(pr=summary(p), attention=warning)
    if cmd == "next":
        for last in (False, False, True):
            job = f.next(a.slot, a.step, a.skip, a.testing)
            if a.claim and job["action"] == "recover" and len(job["drafts"]) == 1:
                draft = job["drafts"][0]
                try:
                    job["checkout"] = f.checkout(draft["number"], a.slot, draft["sha"])
                except RateLimited:
                    raise
                except (Error, OSError, subprocess.TimeoutExpired) as exc:
                    job["checkout"] = dict(error=str(exc)[:300], retry="PF checkout")
            if not a.claim or job["action"] != "implement":
                break
            try:
                job.update(f.claim(job["number"], a.slot, job["sha"], a.skip, a.testing), claimed=True)
                try:
                    job["checkout"] = f.checkout(job["number"], a.slot, job["sha"], claimed=job)
                except (Error, OSError, subprocess.TimeoutExpired) as exc:
                    job["checkout"] = dict(error=str(exc)[:300], retry="PF checkout")
                break
            except RateLimited:
                raise
            except Error as exc:
                # Another slot changed the order meanwhile. Choose again.
                job.update(claimed=False, claim_error=str(exc)[:300])
                if "just claiming" in str(exc) and not last:
                    time.sleep(3)  # Then its label shows and the next choice leaves it out.
        return dict(job, active=list(f.active), **capacity())
    if cmd == "propose":
        job = f.propose(a.slot, a.step, a.sha, json.load(sys.stdin), a.claim)
        if not a.claim or not job["created"]:
            return job
        if job["overlaps"]:
            return dict(job, claimed=False, claim_error="compare the overlapping PRs first")
        try:
            job.update(f.claim(job["number"], a.slot, job["sha"], testing=a.testing, own=True), claimed=True)
        except RateLimited:
            raise
        except Error as exc:
            return dict(job, claimed=False, claim_error=str(exc)[:300])
        try:
            job["checkout"] = f.checkout(job["number"], a.slot, job["sha"], claimed=job)
        except (Error, OSError, subprocess.TimeoutExpired) as exc:
            job["checkout"] = dict(error=str(exc)[:300], retry="PF checkout")
        return job
    n = a.number
    if cmd == "show":
        return summary(f.get(n))
    if cmd in ("block", "unblock"):
        return f.hold(n, cmd == "unblock", sys.stdin.read())
    if cmd == "answer":
        return f.answer(n, sys.stdin.read())
    if cmd == "duplicate":
        return f.duplicate(n, a.slot, a.of)
    if cmd == "decide":
        return f.decide(n, sys.stdin.read())
    if cmd == "dispatch":
        return f.dispatch(n, a.sha)
    params = n, a.slot, a.sha
    if cmd == "claim":
        return f.claim(*params, getattr(a, "skip", ()), getattr(a, "testing", ()))
    if cmd in ("checkout", "rework", "refuse"):
        return getattr(f, cmd)(*params)
    if cmd == "merge":
        return f.merge(*params, a.method, a.tested)
    if cmd == "handoff":
        return f.handoff(*params, a.to, sys.stdin.read(), a.stopped)
    if cmd == "ready":
        return f.ready(*params, a.folder, json.load(sys.stdin), a.dispatch)
    return f.report(*params, cmd, sys.stdin.read())


if __name__ == "__main__":
    began = monotonic()
    try:
        print(json.dumps(main(args()), ensure_ascii=False, indent=2))
    except (Error, OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError) as e:
        sys.exit(f"PR-Factory FAILED: {e}")
    finally:
        if spent["counted"]:
            print(f"[{spent['counted']} counted and {spent['free']} free GitHub requests, "
                  f"{monotonic() - began:.1f} s]", file=sys.stderr)
