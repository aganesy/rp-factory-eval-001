import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import pr

BRANCH = "pr-factory/change"


class Worker(pr.Factory):
    def __init__(self):
        self.base = "main"

    def get(self, n):
        return dict(number=n, head=dict(sha=pr.git("ls-remote", "origin", "refs/heads/" + BRANCH).split()[0]))

    def settle(self, n, before):
        pass


class Races(unittest.TestCase):
    """Use a local bare repository as GitHub and one clone for each worker."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        env = patch.dict(os.environ, {"GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.com",
                                      "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.com",
                                      "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                                      "CLAUDE_CODE_REMOTE": "true"})
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(os.chdir, os.getcwd())
        self.git(self.root, "init", "-q", "--bare", "-b", "main", "origin.git")
        self.git(self.root, "clone", "-q", "origin.git", "seed")
        self.seed = self.root / "seed"
        self.git(self.seed, "checkout", "-q", "-B", "main")
        self.start = self.commit("main", "1")
        self.git(self.seed, "checkout", "-q", "-b", BRANCH)
        self.head = self.commit(BRANCH, "2")

    def git(self, folder, *args):
        return subprocess.run(["git", *args], cwd=folder, check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, branch, text):
        (self.seed / "app.py").write_text(text)
        self.git(self.seed, "add", ".")
        self.git(self.seed, "commit", "-q", "-m", "Change")
        self.git(self.seed, "push", "-q", "origin", branch)
        return self.git(self.seed, "rev-parse", "HEAD")

    def enter(self, name):
        self.git(self.root, "clone", "-q", "origin.git", name)
        os.chdir(self.root / name)
        return Worker()

    def pull(self):
        return dict(number=7, head=dict(sha=self.head, ref=BRANCH))

    def test_second_claim_of_the_same_head_is_refused(self):
        first = self.enter("first").advance(self.pull(), "Claim #7 for slot 1")
        second = self.enter("second")
        with self.assertRaisesRegex(pr.Error, "another worker took this PR first"):
            second.advance(self.pull(), "Claim #7 for slot 2")
        self.assertEqual(second.get(7)["head"]["sha"], first)
        # The claim itself changes no file.
        self.assertEqual(self.git(self.root / "second", "diff", "--name-only", self.head, "origin/" + BRANCH), "")

    def test_branch_is_created_once(self):
        worker = self.enter("worker")
        worker.push_child("pr-factory/new", self.start, "Draft new", create=True)
        with self.assertRaises(pr.Error):
            worker.push_child("pr-factory/new", self.start, "Draft again", create=True)

    def test_existing_branch_at_the_same_base_is_not_reused(self):
        # A plain push would be a fast-forward here. Only the empty lease refuses it.
        self.git(self.seed, "push", "-q", "origin", f"{self.start}:refs/heads/pr-factory/new")
        with self.assertRaises(pr.Error):
            self.enter("worker").push_child("pr-factory/new", self.start, "Draft new", create=True)
