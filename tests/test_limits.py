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

    def check(self, refused, allowed, files=FILES):
        for command in refused:
            with self.subTest(refused=command):
                self.assertIn("would run", limits.full_suite(command, self.folder, files) or "")
        for command in allowed:
            with self.subTest(allowed=command):
                self.assertIsNone(limits.full_suite(command, self.folder, files))

    def test_other_ways_to_name_tests_are_understood(self):
        self.check(refused=("py.test", "pytest .", "pytest 'tests/*.py'", "python3 -m unittest tests.unit",
                            "pytest -q -x tests", "pytest --tb short", "$PYTHON -m pytest; pytest"),
                   allowed=("pytest -v tests/test_1.py", "pytest tests/test_1.py::Case::test_a", "pytest ./tests/test_1.py", "pytest --help",
                            "python3 -m unittest tests.test_1.Case", "pytest $CHANGED", "pytest `cat changed`",
                            "pytest /work/.pr-factory/worktrees/7-abc/tests/test_1.py", "python3 -m unittest tests.unit.test_1"),
                   files=[*FILES, *(f"tests/unit/test_{i}.py" for i in range(20))])

    def test_javascript_runners_are_understood(self):
        units, browser = [f"src/part{i}.test.ts" for i in range(30)], [f"e2e/flow{i}.spec.ts" for i in range(12)]
        self.check(refused=("npx vitest run", "npx vitest", "npx playwright test", "npx jest", "npx vitest src"),
                   allowed=("npx vitest related src/part1.ts", "npx vitest list", "npx vitest bench src", "npx playwright install",
                            "npx playwright test --grep login", "npx playwright test e2e/flow1.spec.ts",
                            "npx vitest run src/part1.test.ts", "npx jest --listTests"), files=units + browser)
        self.assertIn("all 42 test files", limits.full_suite("npx jest", self.folder, units + browser) or "")
        # Playwright runs only the browser tests, wherever the project keeps them.
        for name in ("e2e", "playwright"):
            files = units + [f"{name}/flow{i}.spec.ts" for i in range(12)]
            self.assertIn("all 12 test files", limits.full_suite("npx playwright test", self.folder, files) or "")

    def test_package_scripts_keep_their_arguments(self):
        (self.folder / "package.json").write_text(json.dumps(dict(scripts={"test": "jest", "unit": "jest", "lint": "eslint ."})))
        self.check(refused=("npm run unit", "npm t", "CI=1 npm test", "timeout 60 npm test", "pnpm test", "yarn unit",
                            "npm --silent test", "npm test -- --verbose"),
                   allowed=("npm test -- tests/test_1.py", "npm run lint", "npm run missing", "npm install", "echo npm test"))

    def test_go_packages(self):
        self.check(refused=(), allowed=("go test ./auth", "go build ./...", "go test ./... -run TestLogin"))
        self.assertIn("every package", self.refused("go test ./...") or "")

    def test_shell_text_is_read_like_a_shell_does(self):
        (self.folder / "full.sh").write_text("pytest\n")
        self.check(refused=("# first\npytest", "echo a#b; pytest", "FILES=tests; pytest $FILES", "sh ./full.sh",
                            "echo $(pytest)", "echo 'a\\'; pytest", "git status && pytest # all"),
                   allowed=("# pytest", "echo hello # pytest", "cat full.sh", "bash missing.sh", "echo \\'; echo pytest",
                            "A=tests/test_1.py; A=tests/test_2.py; pytest $A"))

    def test_script_that_calls_itself_ends(self):
        (self.folder / "loop.sh").write_text("bash loop.sh\n")
        self.assertIsNone(self.refused("bash loop.sh"))

    def test_project_patterns_end_at_the_checkout(self):
        config = self.folder / ".github/pr-factory/limits.json"
        config.parent.mkdir(parents=True)
        config.write_text(json.dumps(dict(refuse=["make test"])))
        nested = self.folder / "src/deep"
        nested.mkdir(parents=True)
        self.assertIn("the project lists", limits.full_suite("make test", nested, FILES) or "")
        (self.folder / "src/.git").mkdir()
        self.assertIsNone(limits.full_suite("make test", nested, FILES))

    def test_loops_of_unknown_length_count_as_ten_rounds(self):
        for command in ("for i in $(seq 9); do sleep 3; done", "for i in {1..9}; do sleep 3; done",
                        "until test -f done; do sleep 1; done"):
            with self.subTest(command):
                self.assertTrue(limits.idle(command))
        for command in ("for i in 1 2; do sleep 3; done", "for i in 1 2 3; do true; done; sleep 15", "timeout 30 make", "seq 30"):
            with self.subTest(command):
                self.assertIsNone(limits.idle(command))

    def test_redirected_output_does_not_flood(self):
        (self.folder / "large.log").write_text("x" * 50_000)
        self.assertIsNone(limits.flood("cat large.log > copy.log", self.folder))
