import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import pr

BRANCH = "pr-factory/change"
PASS = [["sh", "-c", "exit 0"]]


class Lost(Exception):
    """The session ended after a write had been carried out."""


class Worker(pr.Factory):
    """Real Git and one PR of slot 2, whose labels and Draft state stay in memory."""

    def __init__(self):
        self.repo, self.base, self.active, self.ticket, self.early = "example/project", "main", (1, 2, 3, 4, 5), None, {}
        self.names, self.draft_state, self.records, self.lose = {pr.MARK, "P2", "slot:2", pr.WORK}, True, [], None
        self.dispatched = []

    def get(self, n):
        sha = pr.git("ls-remote", "origin", "refs/heads/" + BRANCH).split()[0]
        pr.fetch("refs/heads/" + BRANCH)
        files = pr.git("diff", "--name-only", "origin/main..." + sha).splitlines()
        return dict(number=n, html_url=f"pull/{n}", title="Change", body="<!-- pr-factory deps= -->\n", state="open",
                    draft=self.draft_state, head=dict(sha=sha, ref=BRANCH), changed_files=len(files),
                    labels=[dict(name=x) for x in self.names])

    def opens(self, marked=True):
        return [self.get(7)]

    def reached(self, step):
        if self.lose == step:
            self.lose = None
            raise Lost

    def settle(self, n, before):
        self.reached("push")

    def record(self, p, key, text):
        self.records.append(key)
        self.reached("record")

    def labels(self, n, add=(), remove=()):
        self.names = (self.names | set(add)) - set(remove)

    def dispatch(self, n, sha):
        """Standard CI needs the label, a PR that is no Draft and the pushed commit."""
        self.dispatched.append((n, sha, pr.DISPATCH in self.names, self.draft_state, self.get(n)["head"]["sha"]))
        return dict(ci="dispatch requested")

    def set_draft(self, n, draft):
        self.draft_state = draft
        self.reached("ready")


class Worktree(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        for change in (patch.dict(os.environ, {"GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.com",
                                               "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.com",
                                               "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                                               "CLAUDE_CODE_REMOTE": "true", "GH_TOKEN": "fake"}),
                       patch.object(pr, "origin")):  # The remote is a local folder, not GitHub.
            change.start()
            self.addCleanup(change.stop)
        self.addCleanup(os.chdir, os.getcwd())
        self.git(self.root, "init", "-q", "--bare", "-b", "main", "origin.git")
        self.git(self.root, "clone", "-q", "origin.git", "project")
        self.project = self.root / "project"
        os.chdir(self.project)
        self.git(self.project, "checkout", "-q", "-B", "main")
        (self.project / "app.py").write_text("1\n")
        self.commit(self.project)
        self.git(self.project, "push", "-q", "origin", "main")
        self.git(self.project, "commit", "-q", "--allow-empty", "-m", "Claim #7")
        self.claim = self.git(self.project, "rev-parse", "HEAD")
        self.git(self.project, "push", "-q", "origin", "HEAD:refs/heads/" + BRANCH)
        self.git(self.project, "reset", "-q", "--hard", "origin/main")
        self.worker = Worker()
        self.folder = Path(self.worker.checkout(7, 2, self.claim)["path"])

    def git(self, folder, *args):
        return subprocess.run(["git", *args], cwd=folder, check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, folder):
        self.git(folder, "add", ".")
        self.git(folder, "commit", "-q", "-m", "Change")
        return self.git(folder, "rev-parse", "HEAD")

    def change(self):
        (self.folder / "app.py").write_text("2\n")
        return self.commit(self.folder)

    def ready(self, sha=None, tests=PASS, folder=None, dispatch=False):
        return self.worker.ready(7, 2, sha or self.claim, folder or self.folder, tests, dispatch)

    def refused(self, message, **options):
        with self.assertRaisesRegex(pr.Error, message):
            self.ready(**options)
        # Nothing reached GitHub, so the Draft stays with its worker.
        self.assertEqual(self.worker.get(7)["head"]["sha"], self.claim)
        self.assertTrue(self.worker.draft_state)
        self.assertIn(pr.WORK, self.worker.names)
        self.assertEqual(self.worker.records, [])


class Ready(Worktree):
    def test_tested_change_becomes_ready_for_review(self):
        sha = self.change()
        result = self.ready()
        self.assertEqual((result["sha"], result["draft"]), (sha, False))
        self.assertEqual(self.worker.names, {pr.MARK, "P2", "slot:2", pr.REVIEW})
        self.assertEqual(self.worker.records, [f"tests {sha}"])

    def test_checks_start_once_the_tested_commit_is_ready(self):
        sha = self.change()
        self.assertEqual(self.ready(dispatch=True), dict(ci="dispatch requested"))
        self.assertEqual(self.worker.dispatched, [(7, sha, True, False, sha)])
        self.assertEqual(self.worker.names, {pr.MARK, "P2", "slot:2", pr.REVIEW, pr.DISPATCH})

    def test_draft_stays_taken_until_github_shows_it_as_ready(self):
        sha = self.change()
        with patch.object(self.worker, "confirm_transition", side_effect=pr.Error("not confirmed")) as confirm, \
                self.assertRaisesRegex(pr.Error, "not confirmed"):
            self.ready(dispatch=True)
        confirm.assert_called_once_with(7, sha, False)
        self.assertIn(pr.WORK, self.worker.names)
        self.assertEqual(self.worker.dispatched, [])

    def test_project_with_its_own_ci_gets_no_dispatch(self):
        self.change()
        self.assertIn("not dispatched", self.ready()["ci"])
        self.assertEqual(self.worker.dispatched, [])

    def test_failed_test_keeps_the_draft(self):
        self.change()
        self.refused("local test failed", tests=[*PASS, ["sh", "-c", "exit 1"]])

    def test_missing_or_broad_tests_are_refused(self):
        self.change()
        for tests in ([], "pytest", [[]], ["pytest"], [["sh", 1]]):
            with self.subTest(tests=tests):
                self.refused("supply affected|argv array", tests=tests)
        (self.folder / "test_app.py").write_text("")
        self.commit(self.folder)
        self.refused("would run all", tests=[["pytest"]])

    def test_unfinished_work_is_refused(self):
        self.refused("cannot resume an empty PR")
        self.git(self.folder, "commit", "-q", "--allow-empty", "-m", "Nothing")
        self.refused("expected committed file changes")
        self.change()
        (self.folder / "new.py").write_text("")
        self.refused("commit intended changes first")

    def test_change_made_by_the_tests_is_refused(self):
        self.change()
        self.refused("worktree changed during tests", tests=[["sh", "-c", "echo 3 > app.py"]])
        self.git(self.folder, "checkout", "-q", "--", ".")
        # A clean folder does not prove that the tested commit is still the one to push.
        self.refused("worktree changed during tests", tests=[
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-q", "--allow-empty", "-m", "By a test"]])

    def test_only_the_root_of_a_worktree_with_the_claim_is_accepted(self):
        self.change()
        (self.folder / "part").mkdir()
        self.refused("specify worktree root", folder=self.folder / "part")
        self.refused("no worktree at", folder=self.root / "missing")
        self.refused("git merge-base failed", folder=self.project)

    def test_change_is_not_pushed_to_another_repository(self):
        self.change()
        with patch.object(pr, "origin", side_effect=pr.Error("origin changed")) as origin:
            self.refused("origin changed")
        origin.assert_called_once_with("example/project", self.folder)

    def test_tests_get_their_own_resources_and_no_token(self):
        self.change()
        self.ready(tests=[["sh", "-c", f"env > {self.root}/env; test -d $TMPDIR"]])
        env = dict(x.split("=", 1) for x in (self.root / "env").read_text().splitlines() if "=" in x)
        self.assertEqual((env["PR_FACTORY_SLOT"], env["PR_FACTORY_PR"]), ("2", "7"))
        self.assertNotIn("GH_TOKEN", env)
        self.assertFalse(Path(env["TMPDIR"]).exists())

    def test_lost_session_resumes_from_the_pushed_head(self):
        for step in ("push", "record"):
            with self.subTest(step=step):
                (self.folder / "app.py").write_text(step)
                before, sha = self.worker.get(7)["head"]["sha"], self.commit(self.folder)
                self.worker.lose = step
                with self.assertRaises(Lost):
                    self.ready(before)
                self.assertTrue(self.worker.draft_state)
                self.assertEqual(self.worker.get(7)["head"]["sha"], sha)
                with self.assertRaisesRegex(pr.Error, "head or slot changed"):
                    self.ready(before)
        self.assertFalse(self.ready(sha)["draft"])


class Checkout(Worktree):
    def test_resumed_worktree_keeps_unsent_work(self):
        sha = self.change()
        (self.folder / "new.py").write_text("unsent")
        found = self.worker.checkout(7, 2, self.claim)
        self.assertEqual((found["path"], found["reused"], found["dirty"]), (str(self.folder), True, True))
        self.assertEqual(self.git(self.folder, "rev-parse", "HEAD"), sha)
        self.assertEqual((self.folder / "new.py").read_text(), "unsent")

    def test_worktree_is_hidden_from_the_project(self):
        self.assertEqual(self.git(self.project, "status", "--porcelain"), "")

    def test_call_inside_a_worktree_does_not_nest(self):
        os.chdir(self.folder)
        self.assertEqual(self.worker.checkout(7, 2, self.claim)["path"], str(self.folder))

    def test_unexpected_folder_is_not_replaced(self):
        self.git(self.project, "worktree", "remove", str(self.folder))
        self.folder.mkdir()
        (self.folder / "notes").write_text("mine")
        with self.assertRaisesRegex(pr.Error, "do not replace"):
            self.worker.checkout(7, 2, self.claim)
        self.assertEqual((self.folder / "notes").read_text(), "mine")

    def test_folder_of_another_repository_is_not_reused(self):
        self.git(self.project, "worktree", "remove", str(self.folder))
        self.git(self.root, "clone", "-q", "origin.git", str(self.folder))
        self.git(self.folder, "checkout", "-q", "--detach", self.claim)
        with self.assertRaisesRegex(pr.Error, "do not replace"):
            self.worker.checkout(7, 2, self.claim)

    def test_worktree_on_a_branch_is_not_reused(self):
        self.git(self.folder, "checkout", "-q", "-b", "mine")
        with self.assertRaisesRegex(pr.Error, "do not replace"):
            self.worker.checkout(7, 2, self.claim)

    def test_link_out_of_the_project_is_not_followed(self):
        folders, outside = self.folder.parent, self.root / "outside"
        folders.rename(outside)
        folders.symlink_to(outside)
        before = sorted(outside.iterdir())
        for sha in (self.claim, "f" * 40):
            with self.subTest(sha=sha[:12]), self.assertRaisesRegex(pr.Error, "unsafe worktree path"):
                self.worker.checkout(7, 2, sha, dict(branch=BRANCH))
        self.assertEqual(sorted(outside.iterdir()), before)

    def test_worktree_that_lost_the_claim_is_not_reused(self):
        self.git(self.folder, "checkout", "-q", "--detach", "origin/main")
        with self.assertRaisesRegex(pr.Error, "git merge-base failed"):
            self.worker.checkout(7, 2, self.claim)

    def test_other_slot_or_old_head_gets_no_worktree(self):
        for slot, sha in ((3, self.claim), (2, self.git(self.project, "rev-parse", "main"))):
            with self.subTest(slot=slot), self.assertRaisesRegex(pr.Error, "head or slot changed"):
                self.worker.checkout(7, slot, sha)
        self.assertEqual([x.name for x in self.folder.parent.iterdir() if x.is_dir()], [self.folder.name])
