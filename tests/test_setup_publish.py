import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import setup_ci

BASE, TREE = "a" * 40, "b" * 40
COMMANDS = dict(static="make lint", hourly="make unit", full="make test")


class Prepare(unittest.TestCase):
    """Use a real repository, because existing project files must survive."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.git("init", "-q")
        self.write(".github/pr-factory/static.sh", "make project-lint\n")
        self.write(".github/workflows/pr-factory-hourly.yml", "name: own\n")

    def git(self, *args, cwd=None):
        env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_AUTHOR_NAME="Test", GIT_COMMITTER_NAME="Test",
                   GIT_AUTHOR_EMAIL="test@example.invalid", GIT_COMMITTER_EMAIL="test@example.invalid")
        return subprocess.run(["git", *args], cwd=cwd or self.root, env=env, check=True,
                              capture_output=True, text=True).stdout.strip()

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def prepare(self, commands, existing=False):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "Start")
        base = self.git("rev-parse", "HEAD")
        self.folder = setup_ci.folder_for(self.git, base)
        return setup_ci.prepare(self.git, base, self.folder, commands, existing)

    def test_existing_files_are_kept_and_missing_ones_added(self):
        created = self.prepare(COMMANDS)["created"]
        self.assertEqual((self.folder / ".github/pr-factory/static.sh").read_text(), "make project-lint\n")
        self.assertEqual((self.folder / ".github/workflows/pr-factory-hourly.yml").read_text(), "name: own\n")
        self.assertEqual((self.folder / ".github/pr-factory/full.sh").read_text(), "make test\n")
        self.assertEqual(sorted(created), [".github/pr-factory/full.sh", ".github/pr-factory/hourly.sh",
                                           ".github/workflows/pr-factory-static.yml",
                                           ".github/workflows/pr-factory-tests.yml"])
        # The user's own checkout stays clean.
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_custom_ci_gets_no_templates(self):
        self.assertEqual(self.prepare({}, existing=True)["created"], [])
        self.assertEqual(self.git("status", "--porcelain", cwd=self.folder), "")

    def test_missing_or_invalid_commands_create_nothing(self):
        for commands in ({}, dict(COMMANDS, full=" "), dict(COMMANDS, deploy="make deploy"), ["make"]):
            with self.subTest(commands), self.assertRaises(ValueError):
                self.prepare(commands)
            self.assertFalse(self.folder.exists())

    def test_earlier_setup_work_is_not_replaced(self):
        self.prepare(COMMANDS)
        base = self.git("rev-parse", "HEAD")
        with self.assertRaisesRegex(ValueError, "already exists"):
            setup_ci.prepare(self.git, base, self.folder, COMMANDS, False)


class FakeGitHub:
    base, repo, me = "main", "example/project", "operator"

    def __init__(self, tip=BASE, pulls=()):
        self.tip, self.pulls, self.created = tip, {p["number"]: p for p in pulls}, 0

    def by_branch(self, branch):
        return next((p for p in self.pulls.values() if p["head"]["ref"] == branch), None)

    def pages(self, suffix, **filters):
        return list(self.pulls.values())

    def managed(self, p, marked=True):
        return p["user"]["login"] == self.me

    def get(self, n):
        return self.pulls[n]

    def labels(self, n, add=()):
        self.pulls[n]["labels"] += [dict(name=x) for x in add]

    def api(self, suffix, method="GET", payload=None):
        if suffix == "/commits/main":
            return dict(sha=self.tip)
        if (suffix, method) == ("/pulls", "POST"):
            self.created += 1
            self.pulls[5] = pull(5, payload["head"], payload["body"], payload["draft"])
            return self.pulls[5]
        if suffix.endswith("/assignees"):
            self.pulls[5]["assignees"] = [dict(login=x) for x in payload["assignees"]]
            return {}
        raise AssertionError((method, suffix))


def pull(number, ref, body="", draft=True):
    return dict(number=number, state="open", draft=draft, body=body, html_url=f"https://example.invalid/{number}",
                labels=[], assignees=[], user=dict(login="operator"),
                head=dict(ref=ref, repo=dict(full_name="example/project")))


class Publish(unittest.TestCase):
    REPORT = dict(tree=TREE, inspect=[".github/workflows/ci.yml"])
    DECISION = dict(tree=TREE, inspected=[".github/workflows/ci.yml"], changes="c", checks="k", cost="m",
                    release="r", remaining="n")

    def publish(self, github, **changes):
        self.pushed = []

        def git(*args, cwd=None):
            if args[0] == "push":
                self.pushed.append(args[-1])
            return "c" * 40 if args[0] == "commit-tree" else ""

        return setup_ci.publish(github, git, BASE, Path("."), self.REPORT, {**self.DECISION, **changes})

    def test_reviewed_tree_becomes_one_draft(self):
        github = FakeGitHub()
        result = self.publish(github)
        self.assertTrue(result["draft"])
        self.assertEqual(self.pushed, [f"{'c' * 40}:refs/heads/pr-factory/setup-{TREE[:16]}"])
        # Repeating the command after an interruption reuses the PR.
        self.assertEqual(self.publish(github)["pr"], result["pr"])
        self.assertEqual((self.pushed, github.created), ([], 1))

    def test_unreviewed_or_unexplained_changes_are_not_published(self):
        for changes in (dict(tree="d" * 40), dict(inspected=[]), dict(cost=""), dict(release=None)):
            github = FakeGitHub()
            with self.subTest(changes), self.assertRaises(ValueError):
                self.publish(github, **changes)
            self.assertEqual((self.pushed, github.created), ([], 0))

    def test_moved_base_or_another_setup_pr_stops_the_push(self):
        for message, github in (("default branch moved", FakeGitHub(tip="e" * 40)),
                                ("already open", FakeGitHub(pulls=[pull(4, "pr-factory/setup-other")]))):
            with self.subTest(message), self.assertRaisesRegex(ValueError, message):
                self.publish(github)
            self.assertEqual((self.pushed, github.created), ([], 0))


if __name__ == "__main__":
    unittest.main()
