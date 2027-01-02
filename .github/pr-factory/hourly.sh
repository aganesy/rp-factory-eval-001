set -euo pipefail
export PYTHONPATH="$PWD/.claude/skills/pr-factory/scripts"
# Every unit test. Only the daily run includes the Git integration test.
files=()
for file in tests/test_*.py; do
  [[ "$file" == tests/test_target.py ]] || files+=("$file")
done
python3 -B -m unittest "${files[@]}"
