import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ".claude/skills/pr-factory/scripts"
WORKFLOW = "on:\n  workflow_dispatch:\njobs:\n  test:\n    runs-on: ubuntu-latest\n"


class StaticWorkflows(unittest.TestCase):
    def check(self, workflow=WORKFLOW, test=None):
        with tempfile.TemporaryDirectory() as folder:
            for name in (SCRIPTS, "tests", ".github/workflows", ".github/pr-factory"):
                Path(folder, name).mkdir(parents=True)
            shutil.copy(ROOT / SCRIPTS / "setup_ci.py", Path(folder, SCRIPTS))
            for name in ("static.sh", "full.sh"):
                shutil.copy(ROOT / ".github/pr-factory" / name, Path(folder, ".github/pr-factory"))
            if test:
                Path(folder, "tests/test_sample.py").write_text(test, encoding="utf-8")
            Path(folder, ".github/workflows/good.yml").write_text(WORKFLOW, encoding="utf-8")
            Path(folder, ".github/workflows/other.yml").write_text(workflow, encoding="utf-8")
            return subprocess.run(["bash", ".github/pr-factory/static.sh"], cwd=folder,
                                  capture_output=True, text=True)

    def test_valid_workflow_passes(self):
        result = self.check(WORKFLOW)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_tests_of_the_project_must_pass(self):
        sample = "import unittest\nclass Sample(unittest.TestCase):\n    def test_sum(self):\n        self.assertEqual(1 + 1, {})\n"
        for test, passes in ((sample.format(2), True), (sample.format(3), False), ("import missing_module\n", False)):
            with self.subTest(test=test):
                result = self.check(test=test)
                self.assertEqual(result.returncode == 0, passes, result.stderr)

    def test_broken_workflow_fails(self):
        triggers, jobs = WORKFLOW.split("jobs:")
        for workflow in (WORKFLOW + "env: [unclosed\n", "", triggers, "jobs:" + jobs, WORKFLOW + triggers):
            with self.subTest(workflow=workflow):
                result = self.check(workflow)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("other.yml", result.stderr)
