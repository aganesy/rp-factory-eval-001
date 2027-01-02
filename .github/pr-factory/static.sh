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
# The suite takes about a second here. Without it a change could break a test that its author did not run.
if compgen -G 'tests/test_*.py' > /dev/null; then bash .github/pr-factory/full.sh; fi
