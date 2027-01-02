set -euo pipefail
export PYTHONPATH="$PWD/.claude/skills/pr-factory/scripts"
# Discovery needs no list, so parallel PRs can add tests without a conflict here.
python3 -B -m unittest discover -s tests
