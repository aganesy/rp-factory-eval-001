set -euo pipefail
export PYTHONPATH="$PWD/.claude/skills/pr-factory/scripts"
# Every unit test. Only the daily run includes the Git integration tests.
files=()
for file in tests/test_*.py; do
  case "$file" in
    tests/test_target.py | tests/test_base_changes.py | tests/test_races.py | tests/test_worktree.py) ;;
    *) files+=("$file") ;;
  esac
done
python3 -B -m unittest "${files[@]}"
