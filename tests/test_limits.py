import json
from pathlib import Path
import tempfile
import unittest

import limits

FILES = [f"tests/test_{i}.py" for i in range(40)] + ["src/app.py"]


class Limits(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        (self.folder / ".git").mkdir()

    def refused(self, command):
        return limits.full_suite(command, self.folder, FILES)

    def test_broad_runs_are_refused(self):
        for command in ("pytest", "python3 -m unittest", "python3 -B -m unittest discover -s tests",
                        "pytest tests", "PYTHONPATH=src pytest -q", "cd src && pytest", "bash -c 'pytest'",
                        "pytest " + " ".join(FILES[:11])):
            with self.subTest(command):
                self.assertIn("would run", self.refused(command) or "")

    def test_all_files_of_a_small_project_are_still_a_full_suite(self):
        few = FILES[:3]
        self.assertIn("all 3 test files", limits.full_suite("pytest", self.folder, few) or "")
        self.assertIsNone(limits.full_suite("pytest tests/test_0.py tests/test_1.py", self.folder, few))

    def test_selected_tests_and_other_commands_pass(self):
        for command in ("pytest tests/test_1.py", "python3 -m unittest tests.test_1", "pytest -k export",
                        "pytest " + " ".join(FILES[:10]), "git commit -m 'run pytest'", "echo pytest"):
            with self.subTest(command):
                self.assertIsNone(self.refused(command))

    def test_scripts_are_resolved(self):
        (self.folder / "full.sh").write_text("set -eu\npython3 -m unittest discover -s tests\n")
        (self.folder / "one.sh").write_text("python3 -m unittest tests/test_1.py\n")
        (self.folder / "package.json").write_text(json.dumps(dict(scripts=dict(test="jest"))))
        self.assertIn("would run", self.refused("bash full.sh") or "")
        self.assertIn("would run", self.refused("npm test") or "")
        self.assertIsNone(self.refused("bash one.sh"))

    def test_project_patterns_are_refused(self):
        config = self.folder / ".github/pr-factory/limits.json"
        config.parent.mkdir(parents=True)
        config.write_text(json.dumps(dict(refuse=["make test"])))
        self.assertIn("the project lists", self.refused("make test") or "")
        self.assertIsNone(self.refused("make lint"))

    def test_foreground_waits_are_recognized(self):
        for command in ("sleep 21", "sleep 0.5m", "sleep 10 && sleep 15", "while true; do sleep 1; done",
                        "for i in 1 2 3; do sleep 10; done"):
            with self.subTest(command):
                self.assertTrue(limits.idle(command))
        for command in ("sleep 20", "echo 'sleep 99'"):
            with self.subTest(command):
                self.assertIsNone(limits.idle(command))

    def test_text_that_only_mentions_a_test_run_passes(self):
        for command in ("git commit -m 'first; pytest'", "cat > notes.md <<'END'\npytest\nEND\n"):
            with self.subTest(command):
                self.assertIsNone(self.refused(command))
        self.assertIn("would run", self.refused("cat > run.sh <<'END'\npytest\nEND\n") or "")

    def test_runner_options_are_understood(self):
        # The value of an option names no test, and some options select few tests by themselves.
        for command in ("pytest -n 1 tests/test_1.py", "pytest --lf", "vitest run --changed"):
            with self.subTest(command):
                self.assertIsNone(self.refused(command))

    def test_printing_large_files_is_recognized(self):
        (self.folder / "large.log").write_text("x" * 50_000)
        (self.folder / "small.log").write_text("x" * 1_000)
        self.assertIn("50 KB", limits.flood("cat large.log", self.folder) or "")
        for command in ("cat small.log", "cat large.log | head", "cat missing.log"):
            with self.subTest(command):
                self.assertIsNone(limits.flood(command, self.folder))
