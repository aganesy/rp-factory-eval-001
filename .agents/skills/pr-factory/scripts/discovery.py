"""Read-only investigation prompts drawn from a pinned Git tree. No work ledger."""
import re

# A worker changes area on every pass, including with a reduced roster.
# Hints are starting points for inspection, never a finding or a PR by themselves.
AREAS = (
    ("product", r"app|pages?|ui|views?|components?|routes?|screens?|cli|api|web|client|docs?",
     ("Trace a critical user journey through persistence and back. What breaks on interruption or retry?",
      "Verify accessibility, validation feedback and recovery for an existing user task.",
      "Find avoidable work or latency on a frequent path. Measure it against the intended outcome.")),
    ("business-flow", r"services?|domain|jobs?|tasks?|models?|schema|migrations?|events?|handlers?|workers?|billing|auth|operations?|flows?|state|process|transactions?",
     ("Follow a business transition across roles. Check permissions, data integrity and invalid transitions.",
      "Simulate duplicate, reordered and partial operations. Can they lose or repeat work?",
      "Trace a manual handoff, reconciliation or support step. Verify the cost of re-entry or a missing signal.")),
    ("delivery", r"\.github|workflows?|ci|cd|scripts?|deploy|build|dockerfile|makefile|infra|release|actions?",
     ("Trace push, Draft, Ready and merge events. Quantify missing checks, duplicate jobs and cost.",
      "Follow the candidate SHA through tests, artifacts and CD. Check failure paths without deploying.",
      "Inspect development and operational workflows for bottlenecks, stale results and excess permissions.")),
    ("tests", r"tests?|specs?|coverage|fixtures?|mocks?|e2e|integration|__tests__|components?|pytest",
     ("Find a high-impact branch with no effective assertion. Demonstrate the missed failure locally.",
      "Check flaky tests, concurrency, boundaries and fixture realism. Compare behavior with coverage.",
      "Check test selection, runtime and redundant tests. Demonstrate any gap or saving without weakening checks.")),
    ("structure", r"src|lib|packages?|core|modules?|shared|config|tools?|utils?|internal|adapters?|plugins?",
     ("Follow dependencies across module boundaries. Find a concrete maintenance or correctness problem.",
      "Compare duplicated behavior and conflicting contracts. Identify a small behavior-preserving refactor.",
      "Trace resource lifetime, contention and failures in a frequently changed path. Verify impact.")),
)

EXCLUDE = re.compile(r"(^|/)(?:node_modules|vendor|dist|\.git|coverage|\.venv|__pycache__|\.env(?:\.[^/]*)?|"
                     r"id_rsa|id_ed25519|credentials(?:\.[^/]*)?)(/|$)|\.(?:key|pem|pfx|p12|png|jpe?g|ico|woff2?|zip|pdf|mp4)$", re.I)


def focus(slot, step):
    if not 1 <= slot <= 2 * len(AREAS) or step < 0:
        raise ValueError("expected slot 1..10 and nonnegative round")
    return AREAS[(slot - 1 + step) % len(AREAS)]


def brief(git, slot, step, sha):
    """Use a bounded selection of tracked paths. Never evaluate names or read the working tree."""
    area, words, probes = focus(slot, step)
    if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", sha):
        raise ValueError("expected a full commit SHA")
    preferred = re.compile(r"(?:^|[/_.-])(?:" + words + r")(?:[/_.-]|$)", re.I)
    hits, other = [], []
    for entry in git("ls-tree", "-rz", sha).split("\0"):
        mode, sep, path = entry.partition("\t")
        if not sep or not mode.startswith("100") or len(path) > 220 or not path.isprintable():
            continue
        if EXCLUDE.search(path):
            continue
        (hits if preferred.search(path) else other).append(path)

    # Slots 6 to 10 share the areas of 1 to 5. Start them half a listing away with the next probe.
    second = (slot - 1) // len(AREAS)

    # Each area advances its own window every time the full roster rotates.
    # Include non-matching files so unfamiliar directory layouts also get attention.
    def window(items, size, start=0):
        if not items:
            return []
        offset = ((step // len(AREAS)) * size + (step % len(AREAS)) * size + start
                  + second * (len(items) // 2)) % len(items)
        return [items[(offset + i) % len(items)] for i in range(min(size, len(items)))]

    # Favor code over incidental metadata on the first pass. Preserve tree
    # order within a tier, including workflow definitions ahead of scripts.
    def tier(path):
        if area == "delivery" and path.startswith(".github/workflows/"):
            return 0
        if path.endswith((".md", ".svg")) or "." not in path.rsplit("/", 1)[-1] or path == ".gitignore":
            return 2
        return 1

    hits.sort(key=tier)
    other.sort(key=tier)
    count = min(len(hits), max(4, 6 - len(other)))
    paths = window(hits, count) + window(other, 6 - count, 3 * ((slot - 1) % len(AREAS)))
    return dict(action="discover", slot=slot, round=step, next_round=step + 1,
                sha=sha, area=area, probe=probes[(step // len(AREAS) + second) % len(probes)],
                paths=paths, instruction="Inspect the pinned code and related paths. Verify a finding before "
                "PF propose. If none qualifies, continue with the next round immediately.")
