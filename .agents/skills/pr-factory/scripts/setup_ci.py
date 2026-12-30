"""Repository bootstrap for the installed Skill. Only publish the reviewed Git tree."""
import json
from collections import Counter
from subprocess import TimeoutExpired
from pathlib import Path
import re
import sys
from urllib.parse import quote

ASSETS = Path(__file__).resolve().parents[1] / "assets"
WORKFLOWS = ".github/workflows/"
SCRIPTS = ".github/pr-factory/"
FILES = tuple(f"pr-factory-{s}.yml" for s in ("static", "hourly", "tests"))
SUITES = ("static", "hourly", "full")
EVENTS = {"pull_request", "pull_request_target", "push", "workflow_run", "merge_group",
          "create", "check_suite", "check_run", "pull_request_review", "issue_comment"}
SETUP = "pr-factory/setup-"
HOST = ".claude/settings.json"
HELPER = ".claude/skills/pr-factory/scripts/pr.py"
SCRIPT = ".claude/skills/pr-factory/scripts/"


def hook(script, seconds, **matcher):
    return dict(matcher, hooks=[dict(type="command", timeout=seconds,
                                     command=f'python3 "$CLAUDE_PROJECT_DIR/{SCRIPT}{script}"')])


# Replace only the exact shared registration that used to approve launcher calls.
OBSOLETE_CARD_HOOK = hook("cards.py", 20, matcher="*")
HOOKS = dict(PermissionRequest=hook("guard.py", 20, matcher="*"), PreToolUse=hook("guard.py", 20, matcher="Bash"),
             Stop=hook("guard.py", 60))


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def workflow(path, text):
    try:
        import yaml
    except ImportError:
        raise ValueError("setup needs PyYAML 6 in the setup interpreter; see references/setup.md")
    # Keep 'on' as a string and leave expressions unevaluated. Reject duplicate keys.
    class Loader(yaml.BaseLoader):
        def construct_mapping(self, node, deep=False):
            result = super().construct_mapping(node, deep=deep)
            require(len(result) == len(node.value), f"duplicate YAML keys in {path}")
            return result
    try:
        data = yaml.load(text, Loader=Loader)
    except (yaml.YAMLError, RecursionError):
        raise ValueError(f"cannot parse workflow {path}") from None
    require(isinstance(data, dict) and isinstance(data.get("jobs"), dict) and
            data["jobs"] and data.get("on"), f"inspect workflow {path}")
    trigger = data["on"]
    require(isinstance(trigger, (str, list, dict)), f"inspect triggers in {path}")
    events = [trigger] if isinstance(trigger, str) else list(trigger)
    require(all(isinstance(x, str) for x in events), f"inspect triggers in {path}")
    jobs = []
    for name, job in data["jobs"].items():
        require(isinstance(job, dict), f"inspect job {name} in {path}")
        # Never echo run blocks, variable values or secrets into the audit.
        clues = []
        for pattern, kind in [(r"\b(test|pytest|jest|vitest|rspec|playwright|cypress|e2e|integration|coverage)\b", "test"),
                              (r"\b(build|docker|matrix)\b", "build/matrix"),
                              (r"\b(deploy|release|publish|preview|vercel|netlify)\b", "delivery"),
                              (r"\b(lint|typecheck|format|schema)\b", "static")]:
            if re.search(pattern, str(name) + " " + str(job), re.I):
                clues.append(kind)
        jobs.append(dict(id=name, clues=clues, conditional="if" in job,
                         reusable="uses" in job, timeout="timeout-minutes" in job))
    callers = []
    for name, job in data["jobs"].items():
        if job.get("uses") == "./.github/workflows/pr-factory-tests.yml":
            inputs = job.get("with") or {}
            require(isinstance(inputs, dict) and inputs.get("sha"), f"set release SHA on {path}/{name}")
            callers.append(name)
    return dict(path=path, events=sorted(events), jobs=jobs, release_checks=callers,
                check_fanout=bool(EVENTS.intersection(events)), concurrency="concurrency" in data)


def inventory(git, tree, count, cwd=None):
    paths = git("ls-tree", "-r", "--name-only", tree, cwd=cwd).splitlines()
    jobs, calls, invalid = [], [], []
    for path in paths:
        if not re.fullmatch(r"\.github/workflows/[^/]+\.ya?ml", path):
            continue
        text = git("show", tree + ":" + path, cwd=cwd)
        try:
            jobs.append(workflow(path, text))
            if jobs[-1]["release_checks"]:
                calls.append(path)
        except ValueError as exc:
            invalid.append(str(exc))
    hints = {"package.json", "pnpm-lock.yaml", "Makefile", "Gemfile", "pyproject.toml",
             "Cargo.toml", "go.mod", "pom.xml", "pubspec.yaml", "vercel.json", "netlify.toml",
             "Jenkinsfile", "azure-pipelines.yml", ".gitlab-ci.yml", "AGENTS.md", "CLAUDE.md"}
    required = [WORKFLOWS + n for n in FILES] + [SCRIPTS + s + ".sh" for s in SUITES]
    return dict(workflows=jobs, invalid=invalid, inspect=[j["path"] for j in jobs if j["check_fanout"]],
                release_callers=calls, missing_standard=[p for p in required if p not in paths],
                project_hints=[p for p in paths if p.split("/")[-1] in hints][:80],
                standard_linux_minute_floor_30_days=dict(prs_per_day=count, ready_once=60 * count,
                                                        scheduled=30 * 24, total=60 * count + 720))


def permissions(git, tree, repo, cwd=None):
    """Compare the committed Claude Code settings with the one rule and the hooks a run needs.

    Only a helper installed in the project has a path that shared settings can name.
    The rule pins that script and this repository. The hooks keep approval cards, full test suites and idle workers out of the run.
    Nothing here writes the file.
    """
    def read(path):
        return git("show", tree + ":" + path, cwd=cwd) if git("ls-tree", tree, "--", path, cwd=cwd) else None
    rule = f"Bash(python3 {HELPER} --repo {repo} *)"
    installed = read(HELPER) is not None
    report = dict(file=HOST, missing=[])
    if not installed:
        report["note"] = "no project-installed helper; no shared rule applies"
    try:
        data = json.loads(read(HOST) or "{}")
        requests = data.get("hooks", {}).get("PermissionRequest", [])
        require(isinstance(requests, list), "PermissionRequest")
        if OBSOLETE_CARD_HOOK in requests:
            requests[:] = [item for item in requests if item != OBSOLETE_CARD_HOOK]
            report.update(obsolete=["cards.py launcher approval hook"], proposed=data)
        if not installed:
            return report
        rules = data.setdefault("permissions", {})
        allow = rules.setdefault("allow", [])
        require(isinstance(allow, list), "allow")
        events = data.setdefault("hooks", {})
        for event in HOOKS:
            require(isinstance(events.setdefault(event, []), list), "hooks")
    except (ValueError, AttributeError, TypeError):
        return dict(file=HOST, missing=[rule, *(event + " hook" for event in HOOKS)] if installed else [],
                    note="cannot parse the settings; inspect them")
    missing = report["missing"]
    if rule not in allow:
        allow.append(rule)
        missing.append(rule)
    for event, wanted in HOOKS.items():
        if wanted not in events[event]:
            events[event].append(wanted)
            missing.append(event + " hook")
    if missing:
        report["proposed"] = data
    return report


def on_host(report, hosted):
    """A committed rule can be present and still have no effect on this host."""
    if not hosted:
        return report
    return dict(report, effective=False, limit=(
        "Claude Code does not apply a repository's allow rules in its cloud sessions. "
        "It runs the committed hooks only in a session with this one repository attached. "
        "Launch from Auto or Accept edits. Request acceptEdits for workers and verify their actual "
        "mode before activation. A launcher in Accept edits may require one user switch to Auto."))


def settings(f):
    def probe(path, select):
        try:
            return select(f.api(path))
        except (RuntimeError, KeyError, TypeError, AttributeError, OSError, TimeoutExpired, ValueError):
            return "unknown"
    branch = quote(f.base, safe="")
    return dict(
        recent_runs=probe("/actions/runs?per_page=50", lambda x: dict(Counter(
            r["event"] + " " + r["path"] for r in x["workflow_runs"]))),
        private=f.info.get("private"), squash=f.info.get("allow_squash_merge"),
        actions=probe("/actions/permissions", lambda x: x["enabled"]),
        workflow_permissions=probe("/actions/permissions/workflow", lambda x: x["default_workflow_permissions"]),
        rules=probe("/rules/branches/" + branch, lambda rules: [r["type"] for r in rules]),
        protection=probe("/branches/" + branch + "/protection", lambda p: dict(
            checks=(p.get("required_status_checks") or {}).get("contexts", []),
            approvals=(p.get("required_pull_request_reviews") or {}).get("required_approving_review_count", 0))),
        auto_merge=probe("/actions/variables/PR_FACTORY_AUTO_MERGE", lambda x: x["value"] == "true"),
        workflows=probe("/actions/workflows?per_page=100", lambda x: [
            dict(path=w["path"], state=w["state"]) for w in x["workflows"]]))


def folder_for(git, base):
    root = Path(git("rev-parse", "--show-toplevel")).resolve()
    folder = root / ".pr-factory" / "worktrees" / ("setup-" + base[:12])
    require(folder.resolve() == folder, "unsafe setup worktree")
    return folder


def prepare(git, base, folder, commands, existing):
    require(not folder.exists(), f"setup worktree already exists; inspect {folder}")
    require(isinstance(commands, dict) and set(commands) <= set(SUITES), "expected suite commands")
    require(all(isinstance(cmd, str) and cmd.strip() for cmd in commands.values()),
            "expected nonempty command strings")
    if not existing:
        for suite in SUITES:
            name = SCRIPTS + suite + ".sh"
            if not git("ls-tree", base, "--", name):
                cmd = commands.get(suite)
                require(isinstance(cmd, str) and cmd.strip(), "missing project command: " + suite)
    folder.parent.mkdir(parents=True, exist_ok=True)
    try:
        with (folder.parent / ".gitignore").open("x", encoding="utf-8") as ignore:
            ignore.write("*\n")
    except FileExistsError:
        pass
    git("worktree", "add", "--detach", str(folder), base)
    created = []
    if not existing:
        def put(rel, data):
            dest = folder / rel
            require(dest.resolve() == dest, "unsafe setup file path")
            if dest.exists():
                return
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as out:
                out.write(data)
            created.append(rel)
        for filename in FILES:
            put(WORKFLOWS + filename, (ASSETS / filename).read_bytes())
        for suite in SUITES:
            if suite in commands:
                put(SCRIPTS + suite + ".sh", (commands[suite].strip() + "\n").encode())
    return dict(folder=str(folder), created=created, base=base)


def staged(git, run, base, folder, count, existing, repo):
    require(folder.is_dir() and Path(git("rev-parse", "--show-toplevel", cwd=folder)).resolve() == folder
            and git("rev-parse", "HEAD", cwd=folder) == base, "setup checkout or base changed")
    git("diff", "--quiet", cwd=folder)
    git("diff", "--cached", "--check", cwd=folder)
    tree = git("write-tree", cwd=folder)
    files = git("diff", "--cached", "--name-only", "--no-renames", "-z", cwd=folder).strip("\0").split("\0")
    require(files != [""], "no setup changes to publish")
    for name in files:
        if name == HOST:
            # Accept exactly the audited migration, never another host setting.
            wanted = permissions(git, base, repo, folder).get("proposed")
            present = git("ls-tree", tree, "--", name, cwd=folder)
            require(wanted and present and json.loads(git("show", tree + ":" + name, cwd=folder)) == wanted,
                    f"{name} must match the settings proposed by PF setup")
            require(present.startswith("100644 "), "only regular files allowed")
            continue
        require(re.fullmatch(r"\.github/(workflows/[^/]+\.ya?ml|pr-factory/([\w./-]+\.(sh|md)|limits\.json))", name),
                f"unexpected setup path: {name}")
        mode = git("ls-tree", tree, "--", name, cwd=folder)
        require(not mode or mode.startswith(("100644 ", "100755 ")), "only regular files allowed")
    report = inventory(git, tree, count, folder)
    require(not report["invalid"], str(report["invalid"]))
    require(report["workflows"] or existing, "no CI workflows")
    if not existing:
        require(not report["missing_standard"], "missing standard suite files")
        expected = {FILES[0]: ["workflow_dispatch"], FILES[1]: ["schedule", "workflow_dispatch"],
                    FILES[2]: ["schedule", "workflow_call", "workflow_dispatch"]}
        for w in report["workflows"]:
            key = w["path"][len(WORKFLOWS):]
            if key in expected:
                require(w["events"] == expected[key], f"unexpected event in {key}")
        for suite in SUITES:
            name = SCRIPTS + suite + ".sh"
            require(git("ls-tree", tree, "--", name, cwd=folder).startswith(("100644 ", "100755 ")),
                    f"unsafe script {name}")
            cmd = git("show", tree + ":" + name, cwd=folder)
            require(any(x.strip() and not x.lstrip().startswith("#") and x.strip() not in
                        ("true", ":", "exit 0") for x in cmd.splitlines()), f"empty {suite} command")
            run("bash", "-n", data=cmd, cwd=folder)
    return dict(tree=tree, files=files, **report)


def publish(f, git, base, folder, report, decision):
    require(isinstance(decision, dict) and decision.get("tree") == report["tree"],
            "review the current staged tree with --check")
    require(sorted(decision.get("inspected", [])) == sorted(report["inspect"]),
            "account for each workflow with possible fan-out")
    keys = ("changes", "checks", "cost", "release", "remaining")
    for k in keys:
        require(isinstance(decision.get(k), str) and 0 < len(decision[k].strip()) <= 4000,
                "missing PR evidence: " + k)
    ref = SETUP + report["tree"][:16]
    tree = report["tree"]
    p = f.by_branch(ref)
    marker = "<!-- pr-factory deps= -->\n"
    title = "Configure CI/CD for PR-Factory"
    body = marker + f"<!-- setup {base} {tree} -->\n"
    for name, k in zip(("Configuration changes", "Validation", "Runs and cost", "Pre-release tests", "Remaining steps"), keys):
        body += f"\n## {name}\n\n{decision[k].strip()}\n"
    if not p:
        require(not pending(f), "another setup PR is already open")
        require(f.api("/commits/" + quote(f.base, safe=""))["sha"] == base, "default branch moved")
        remote = git("ls-remote", "origin", "refs/heads/" + ref)
        if remote:
            sha = remote.split()[0]
            tip = f.api("/git/commits/" + sha)
            require(tip["tree"]["sha"] == tree and [x["sha"] for x in tip["parents"]] == [base],
                    "setup branch already exists with different changes")
        else:
            sha = git("commit-tree", tree, "-p", base, "-m", title, cwd=folder)
            git("push", "origin", f"{sha}:refs/heads/{ref}")
        p = f.api("/pulls", "POST", dict(head=ref, base=f.base, draft=True, title=title, body=body))
    require(f.managed(p, marked=False) and p["draft"] and p["state"] == "open"
            and p["body"].replace("\r\n", "\n").startswith(marker + f"<!-- setup {base} {tree} -->"),
            "inspect the existing setup PR")
    n = p["number"]
    if not any(x["login"] == f.me for x in p.get("assignees", [])):
        f.api(f"/issues/{n}/assignees", "POST", {"assignees": [f.me]})
    labels = {"pr-factory", "P1", "slot:1", "review:pending"}
    missing = labels - {x["name"] for x in p["labels"]}
    if missing:
        f.labels(n, add=sorted(missing))
    current = f.get(n)
    require(any(x["login"] == f.me for x in current.get("assignees", [])), "verify setup assignee")
    return dict(pr=n, url=current["html_url"], draft=current["draft"], tree=tree)


def pending(f, launch=False):
    found = [p for p in f.pages("/pulls", state="open", base=f.base)
             if p["head"]["ref"].startswith(SETUP) and
             (p["head"]["repo"] or {}).get("full_name", "").lower() == f.repo.lower()]
    # A setup PR that only adds the host rule does not change CI, so a launch need not wait for it.
    if launch:
        found = [p for p in found
                 if [x["filename"] for x in f.pages(f"/pulls/{p['number']}/files")] != [HOST]]
    return [p["html_url"] for p in found]


def setup(f, a, git, run, labels, hosted=False):
    if a.labels:
        return f.setup()
    require(0 < a.daily_prs <= 100000, "expected a positive daily PR target")
    base = f.api("/commits/" + quote(f.base, safe=""))["sha"]
    require(re.fullmatch("[a-f0-9]{40}", base), "invalid default SHA")
    folder = folder_for(git, base)
    if a.check or a.publish:
        report = staged(git, run, base, folder, a.daily_prs, a.existing, f.repo)
        if a.check:
            return report
        require(not set(labels).difference(x["name"] for x in f.pages("/labels")),
                "prepare labels before publishing")
        decision = json.load(sys.stdin)
        return publish(f, git, base, folder, report, decision)
    if a.prepare:
        require(not pending(f), "inspect open setup PR before preparing another")
        commands = {} if a.existing else json.load(sys.stdin)
        return prepare(git, base, folder, commands, a.existing)
    names = {x["name"] for x in f.pages("/labels")}
    return dict(repo=f.repo, actor=f.me, base=f.base, sha=base, open_setup=pending(f),
                authentication=f.authentication,
                missing_labels=sorted(set(labels) - names), settings=settings(f),
                permissions=on_host(permissions(git, base, f.repo), hosted),
                **inventory(git, base, a.daily_prs))
