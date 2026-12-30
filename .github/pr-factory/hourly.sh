set -euo pipefail
export PYTHONPATH="$PWD/.agents/skills/pr-factory/scripts"
python3 -B -m unittest discover -s tests -p 'test_auth.py'
