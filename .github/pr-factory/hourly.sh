set -euo pipefail
export PYTHONPATH="$PWD/.claude/skills/pr-factory/scripts"
# Discovery needs no list, so parallel PRs can add tests without a conflict here.
# Run both suites even if one fails, so that each run reports all failures.
status=0
python3 -B -m unittest discover -s tests || status=1
bash game/tools/test.sh || status=1
exit $status
