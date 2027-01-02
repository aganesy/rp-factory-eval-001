set -euo pipefail
export PYTHONPATH="$PWD/.claude/skills/pr-factory/scripts"
python3 -B -m unittest discover -s tests
