set -euo pipefail
python3 -m compileall -q .claude/skills/pr-factory/scripts tests
for script in .github/pr-factory/*.sh; do bash -n "$script"; done
# GitHub cannot start a workflow it cannot parse, and this check runs from one.
python3 - .github/workflows/*.yml <<'PY'
import sys

import yaml

for path in sys.argv[1:]:
    with open(path, encoding="utf-8") as file:
        # BaseLoader keeps the key "on" a string.
        data = yaml.load(file, Loader=yaml.BaseLoader)
    if not (isinstance(data, dict) and data.get("on") and isinstance(data.get("jobs"), dict) and data["jobs"]):
        sys.exit(f"{path}: expected triggers and jobs")
PY
