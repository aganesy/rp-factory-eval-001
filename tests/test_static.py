import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ".claude/skills/pr-factory/scripts"
WORKFLOW = "on:\n  workflow_dispatch:\njobs:\n  test:\n    runs-on: ubuntu-latest\n"


class StaticWorkflows(unittest.TestCase):
    def check(self, workflow):
        with tempfile.TemporaryDirectory() as folder:
            for name in (SCRIPTS, "tests", ".github/workflows", ".github/pr-factory"):
                Path(folder, name).mkdir(parents=True)
            shutil.copy(ROOT / SCRIPTS / "setup_ci.py", Path(folder, SCRIPTS))
            shutil.copy(ROOT / ".github/pr-factory/static.sh", Path(folder, ".github/pr-factory"))
            Path(folder, ".github/workflows/good.yml").write_text(WORKFLOW, encoding="utf-8")
            Path(folder, ".github/workflows/other.yml").write_text(workflow, encoding="utf-8")
            return subprocess.run(["bash", ".github/pr-factory/static.sh"], cwd=folder,
                                  capture_output=True, text=True)

    def test_valid_workflow_passes(self):
        result = self.check(WORKFLOW)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_broken_workflow_fails(self):
        triggers, jobs = WORKFLOW.split("jobs:")
        for workflow in (WORKFLOW + "env: [unclosed\n", "", triggers, "jobs:" + jobs, WORKFLOW + triggers):
            with self.subTest(workflow=workflow):
                result = self.check(workflow)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("other.yml", result.stderr)
