import fcntl
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import pr

BAD = "fatal: bad object worktrees/7-abc/HEAD\n"


class Lock(unittest.TestCase):
    """Each open folder has its own kernel lock, so one process can show what another would meet."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.seen = {}

    def free(self, kind):
        fd = os.open(self.root / ".git", os.O_RDONLY)
        try:
            fcntl.flock(fd, kind | fcntl.LOCK_NB)
            return True
        except BlockingIOError:
            return False
        finally:
            os.close(fd)

    def during(self, *command, fail=False):
        """Run a Git command and note which locks another worker could take meanwhile."""
        real = pr.run

        def run(*args, **options):
            if args[1] == "rev-parse":
                return real(*args, **options)
            self.seen = dict(shared=self.free(fcntl.LOCK_SH), exclusive=self.free(fcntl.LOCK_EX))
            if fail:
                raise pr.Error("failed")
            return ""

        with patch.object(pr, "run", run):
            pr.git(*command, cwd=self.root)
        return self.seen

    def test_fetches_run_together_but_not_with_a_worktree_change(self):
        self.assertEqual(self.during("fetch", "origin"), dict(shared=True, exclusive=False))
        for change in ("add", "remove"):
            with self.subTest(change=change):
                self.assertEqual(self.during("worktree", change, "folder"), dict(shared=False, exclusive=False))

    def test_other_commands_take_no_lock(self):
        self.assertEqual(self.during("status"), dict(shared=True, exclusive=True))

    def test_lock_ends_with_a_failed_command(self):
        with self.assertRaises(pr.Error):
            self.during("worktree", "add", "folder", fail=True)
        self.assertEqual(self.seen, dict(shared=False, exclusive=False))
        self.assertTrue(self.free(fcntl.LOCK_EX))


class Retry(unittest.TestCase):
    def fetch(self, *errors):
        """Answer one fetch with each error, then succeed. Return the number of fetches."""
        answers, calls = list(errors), []

        def process(args, **options):
            if args[1] != "fetch":
                return subprocess.CompletedProcess(args, 0, self.folder, "")
            calls.append(args)
            error = answers.pop(0) if answers else ""
            return subprocess.CompletedProcess(args, 128 if error else 0, "", error)

        with tempfile.TemporaryDirectory() as self.folder, patch.object(pr.subprocess, "run", process), \
                patch.object(pr.time, "sleep"):
            try:
                pr.fetch("refs/heads/main")
            except pr.Error as error:
                return len(calls), type(error)
        return len(calls), None

    def test_half_registered_worktree_is_retried(self):
        self.assertEqual(self.fetch(BAD, BAD), (3, None))

    def test_retries_end(self):
        self.assertEqual(self.fetch(*[BAD] * 10), (6, pr.IncompleteWorktree))

    def test_other_failures_are_not_retried(self):
        for error in ("fatal: Authentication failed\n", "fatal: couldn't find remote ref worktrees/7-abc/HEAD\n",
                      "remote: fatal: bad object worktrees/7-abc/HEAD\n"):
            with self.subTest(error=error):
                self.assertEqual(self.fetch(error), (1, pr.Error))


if __name__ == "__main__":
    unittest.main()
