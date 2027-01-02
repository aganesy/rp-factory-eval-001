import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import types
import unittest
from unittest.mock import patch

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

    def test_files_are_not_written_through_a_link(self):
        with tempfile.TemporaryDirectory() as other:
            shutil.rmtree(self.root / ".github/pr-factory")
            (self.root / ".github/pr-factory").symlink_to(other)
            with self.assertRaisesRegex(ValueError, "unsafe setup file path"):
                self.prepare(COMMANDS)
            self.assertEqual(os.listdir(other), [])

    def test_earlier_setup_work_is_not_replaced(self):
        self.prepare(COMMANDS)
        base = self.git("rev-parse", "HEAD")
        with self.assertRaisesRegex(ValueError, "already exists"):
            setup_ci.prepare(self.git, base, self.folder, COMMANDS, False)


class FakeGitHub:
    base, repo, me = "main", "example/project", "operator"

    def __init__(self, tip=BASE, pulls=(), files=(), remote=None):
        self.tip, self.pulls, self.created = tip, {p["number"]: p for p in pulls}, 0
        self.files, self.remote = files, remote  # `remote` is the tree and the parent of an existing setup branch.

    def by_branch(self, branch):
        return next((p for p in self.pulls.values() if p["head"]["ref"] == branch), None)

    def pages(self, suffix, **filters):
        if suffix.endswith("/files"):
            return [dict(filename=x) for x in self.files]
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
        if suffix == "/git/commits/" + "f" * 40:
            return dict(tree=dict(sha=self.remote[0]), parents=[dict(sha=self.remote[1])])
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
            if args[0] == "ls-remote" and github.remote:
                return "f" * 40 + "\t" + args[-1]
            return "c" * 40 if args[0] == "commit-tree" else ""

        return setup_ci.publish(github, git, BASE, Path("."), self.REPORT, {**self.DECISION, **changes})

    def test_reviewed_tree_becomes_one_draft(self):
        github = FakeGitHub()
        result = self.publish(github)
        self.assertTrue(result["draft"])
        self.assertEqual({x["name"] for x in github.pulls[5]["labels"]}, {"pr-factory", "P1", "slot:1", "review:pending"})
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

    def test_branch_of_an_interrupted_call_is_used_only_if_it_is_the_same_change(self):
        github = FakeGitHub(remote=(TREE, BASE))
        self.publish(github)
        self.assertEqual((self.pushed, github.created), ([], 1))
        for remote in (("d" * 40, BASE), (TREE, "d" * 40)):
            github = FakeGitHub(remote=remote)
            with self.subTest(remote), self.assertRaisesRegex(ValueError, "different changes"):
                self.publish(github)
            self.assertEqual((self.pushed, github.created), ([], 0))

    def test_existing_pr_must_be_the_reviewed_draft(self):
        ref = f"pr-factory/setup-{TREE[:16]}"
        body = f"<!-- pr-factory deps= -->\n<!-- setup {BASE} {TREE} -->\n"
        foreign = pull(4, ref, body)
        foreign["user"] = dict(login="stranger")
        for existing in (foreign, pull(4, ref, body, draft=False), pull(4, ref, body.replace(BASE, "d" * 40))):
            with self.subTest(existing), self.assertRaisesRegex(ValueError, "inspect the existing setup PR"):
                self.publish(FakeGitHub(pulls=[existing]))


class Pending(unittest.TestCase):
    def test_launch_waits_only_for_a_change_of_the_ci(self):
        setup = pull(4, "pr-factory/setup-a")
        for files, waits in (([setup_ci.HOST], False), ([setup_ci.HOST, ".github/workflows/ci.yml"], True)):
            with self.subTest(files):
                github = FakeGitHub(pulls=[setup], files=files)
                self.assertEqual(bool(setup_ci.pending(github, launch=True)), waits)
                self.assertTrue(setup_ci.pending(github))

    def test_branch_of_a_fork_is_no_setup(self):
        fork = pull(4, "pr-factory/setup-a")
        fork["head"]["repo"] = dict(full_name="stranger/project")
        self.assertEqual(setup_ci.pending(FakeGitHub(pulls=[fork, pull(6, "pr-factory/change")])), [])


class Operation(unittest.TestCase):
    """PF setup changes GitHub or the project only with the option that says so."""

    def setup(self, *options, labels=("pr-factory",), text="{}", **fields):
        github = FakeGitHub(**fields)
        found = github.pages
        github.pages = lambda suffix, **filters: ([dict(name=x) for x in labels] if suffix == "/labels"
                                                  else found(suffix, **filters))
        github.setup = lambda: self.calls.append("labels") or "labels"
        github.authentication = "connected"
        self.calls, chosen = [], ("labels", "check", "publish", "prepare", "existing")
        a = types.SimpleNamespace(daily_prs=100, **{x: x in options for x in chosen})

        def step(name, result):
            return lambda *args: self.calls.append((name, args[-1])) or result
        with contextlib.ExitStack() as patches:
            for name, value in (("folder_for", lambda *args: Path(".")), ("staged", step("staged", dict(tree=TREE))),
                                ("publish", step("publish", "published")), ("prepare", step("prepare", "prepared")),
                                ("settings", lambda f: {}), ("permissions", lambda *args: {}),
                                ("on_host", lambda report, hosted: report), ("inventory", lambda *args: {})):
                patches.enter_context(patch.object(setup_ci, name, value))
            patches.enter_context(patch.object(setup_ci.sys, "stdin", io.StringIO(text)))
            return setup_ci.setup(github, a, None, None, {"pr-factory": "color"})

    def test_audit_and_check_change_nothing(self):
        self.assertEqual((self.setup(labels=())["missing_labels"], self.calls), (["pr-factory"], []))
        self.assertEqual(self.setup("check"), dict(tree=TREE))
        self.assertEqual(self.calls, [("staged", "example/project")])

    def test_labels_are_created_without_an_audit(self):
        self.assertEqual((self.setup("labels"), self.calls), ("labels", ["labels"]))

    def test_publishing_needs_the_labels(self):
        decision = dict(tree=TREE)
        self.assertEqual(self.setup("publish", text=json.dumps(decision)), "published")
        self.assertEqual(self.calls, [("staged", "example/project"), ("publish", decision)])
        with self.assertRaisesRegex(ValueError, "prepare labels"):
            self.setup("publish", labels=())
        self.assertNotIn("publish", [x[0] for x in self.calls])

    def test_preparing_waits_for_an_open_setup_pr(self):
        self.assertEqual((self.setup("prepare"), self.calls), ("prepared", [("prepare", False)]))
        # Custom CI needs no commands, so nothing is read.
        self.assertEqual((self.setup("prepare", "existing", text=""), self.calls), ("prepared", [("prepare", True)]))
        with self.assertRaisesRegex(ValueError, "inspect open setup PR"):
            self.setup("prepare", pulls=[pull(4, "pr-factory/setup-a")])
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
