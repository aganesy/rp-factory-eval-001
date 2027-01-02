set -euo pipefail
python3 -m compileall -q .claude/skills/pr-factory/scripts tests
for script in .github/pr-factory/*.sh; do bash -n "$script"; done
