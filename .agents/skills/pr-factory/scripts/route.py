"""Opt-in project routing. No network calls, hooks or background processes."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

MARK = "<!-- pr-factory:route -->"
END = "<!-- /pr-factory:route -->"


def repository(path):
    root = path.resolve()
    settings = dict(PATH=os.getenv("PATH"), HOME=os.getenv("HOME"),
                    USERPROFILE=os.getenv("USERPROFILE"), SYSTEMROOT=os.getenv("SYSTEMROOT"),
                    TEMP=os.getenv("TEMP"), TMP=os.getenv("TMP"), LANG=os.getenv("LANG"))
    env = {name: value for name, value in settings.items() if value is not None}
    top = subprocess.check_output(["git", "-C", str(root), "rev-parse", "--show-toplevel"],
                                  env=env, text=True).strip()
    if Path(top).resolve() != root:
        raise ValueError("pass the root of an existing Git checkout")
    return root


def safe(root, relative):
    target = root / relative
    if target.resolve() != target or (target.exists() and not target.is_file()):
        raise ValueError(f"refusing symlink or non-file: {relative}")
    return target


def changes_for(root):
    changes = {}
    for doc in ("AGENTS.md", "CLAUDE.md"):
        path = safe(root, doc)
        existing = path.read_bytes() if path.exists() else b""
        newline = b"\r\n" if b"\r\n" in existing else b"\n"
        block = (f"{MARK}\n## PR-Factory\n\n"
                 "For new development requests in this repository, use the installed "
                 "pr-factory skill in request mode. Clarify the scope, then create small "
                 "GitHub draft PRs for authorized changes. Do not start workers during intake. "
                 "Assigned workers follow the installed worker guide instead. Questions "
                 "and read-only tasks never authorize publishing.\n"
                 f"{END}\n").encode().replace(b"\n", newline)
        if MARK.encode() in existing or END.encode() in existing:
            if block in existing and existing.count(MARK.encode()) == existing.count(END.encode()) == 1:
                continue
            raise ValueError(f"inspect modified or duplicate PR-Factory instructions in {doc}")
        changes[path] = existing + (newline * 2 if existing else b"") + block
    return changes


def apply(root, changes, dry_run):
    for path, data in changes.items():
        print(path.relative_to(root))
        if not dry_run:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="list proposed paths (default)")
    mode.add_argument("--apply", action="store_true", help="append the routing block to both project guides")
    a = cli.parse_args()
    try:
        base = repository(Path.cwd())
        apply(base, changes_for(base), not a.apply)
    except (OSError, ValueError, subprocess.CalledProcessError) as e:
        sys.exit(str(e))
