set -euo pipefail
python3 -m compileall -q .claude/skills/pr-factory/scripts tests
for script in .github/pr-factory/*.sh; do bash -n "$script"; done
# GitHub cannot start a workflow it cannot parse, and this check runs from one.
PYTHONPATH=.claude/skills/pr-factory/scripts python3 -B - .github/workflows/*.yml <<'PY'
from pathlib import Path
import sys

import setup_ci

try:
    for path in sys.argv[1:]:
        setup_ci.workflow(path, Path(path).read_text(encoding="utf-8"))
except ValueError as error:
    sys.exit(str(error))
PY
# These tests only read files. Without them here, a workflow with too much access would merge and fail an hour later.
PYTHONPATH=.claude/skills/pr-factory/scripts python3 -B -m unittest tests/test_workflows.py tests/test_guides.py
# Loads the scripts and scenes of the game. Its tests run each hour.
bash game/tools/check.sh
