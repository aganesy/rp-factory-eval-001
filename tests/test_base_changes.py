import itertools
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pr

CHECKS = "2026-01-01T12:00:00Z"
EARLY, LATER, LATE = "2026-01-01T11:00:00Z", "2026-01-01T11:30:00Z", "2026-01-01T13:00:00Z"


class BaseChanges(unittest.TestCase):
    """Use real repositories, because the check relies on dates, first parents and merge bases."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.origin, self.clone = Path(folder.name, "origin"), Path(folder.name, "clone")
        self.git("init", "-q", "-b", "main", str(self.origin), cwd=folder.name)
        # Equal content, date and message would give commits on two branches the same SHA.
        self.serial = itertools.count()
        self.start = self.commit(EARLY, "form.py", "report.py")
        self.git("checkout", "-q", "-b", "topic")
        self.head = self.commit(EARLY, "form.py")
        self.git("checkout", "-q", "main")

    def git(self, *args, cwd=None, date=EARLY):
        env = dict(PATH=os.environ["PATH"], HOME=str(self.origin.parent), GIT_CONFIG_NOSYSTEM="1",
                   GIT_AUTHOR_NAME="Test", GIT_AUTHOR_EMAIL="test@example.invalid", GIT_AUTHOR_DATE=date,
                   GIT_COMMITTER_NAME="Test", GIT_COMMITTER_EMAIL="test@example.invalid", GIT_COMMITTER_DATE=date)
        return subprocess.run(["git", *args], cwd=cwd or self.origin, env=env, check=True,
                              capture_output=True, text=True).stdout.strip()

    def commit(self, date, *names):
        for name in names:
            with Path(self.origin, name).open("a", encoding="utf-8") as file:
                file.write(f"line {next(self.serial)}\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "Change " + " ".join(names), date=date)
        return self.git("rev-parse", "HEAD")

    def copy(self, *options):
        self.git("clone", "-q", *options, self.origin.as_uri(), str(self.clone), cwd=self.origin.parent)

    def shared(self, tested=None):
        if not self.clone.exists():
            self.copy()
        factory = object.__new__(pr.Factory)
        factory.base = "main"
        pull = dict(number=7, head=dict(ref="topic", sha=self.head))
        home = Path.cwd()
        os.chdir(self.clone)
        try:
            with patch.dict(os.environ, GIT_CONFIG_NOSYSTEM="1", HOME=str(self.origin.parent)):
                return factory.changed_since(pull, CHECKS, tested)
        finally:
            os.chdir(home)

    def test_same_file_changed_after_the_checks_started(self):
        tip = self.commit(LATE, "form.py", "report.py")
        self.assertEqual(self.shared(), (["form.py"], tip))

    def test_other_or_earlier_changes_do_not_block(self):
        self.commit(EARLY, "form.py")
        tip = self.commit(LATE, "report.py")
        self.assertEqual(self.shared(), ([], tip))

    def test_old_commits_merged_after_the_checks_started_count(self):
        self.git("checkout", "-q", "-b", "other")
        # Newer than the last commit of main, so only the first parents tell when it arrived there.
        self.commit(LATER, "form.py")
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--no-ff", "-m", "Merge other", "other", date=LATE)
        self.assertEqual(self.shared()[0], ["form.py"])

    def test_renamed_file_counts_under_its_old_name(self):
        self.git("mv", "form.py", "renamed.py")
        self.git("commit", "-q", "-m", "Rename", date=LATE)
        self.assertEqual(self.shared()[0], ["form.py"])

    def test_tested_commit_covers_changes_up_to_it_only(self):
        tested = self.commit(LATE, "form.py")
        self.assertEqual(self.shared(tested), ([], tested))

    def test_change_after_the_tested_commit_blocks_again(self):
        tested = self.commit(LATE, "form.py")
        self.commit(LATE, "form.py")
        self.assertEqual(self.shared(tested)[0], ["form.py"])

    def test_tested_commit_must_be_a_full_sha_on_the_default_branch(self):
        for tested in ("main", self.start[:12], self.head):
            with self.subTest(tested=tested), self.assertRaises(pr.Error):
                self.shared(tested)
            shutil.rmtree(self.clone)

    def test_shallow_clone_finds_the_same_change(self):
        self.commit(LATE, "form.py")
        self.commit(LATE, "report.py")
        self.copy("--depth", "1")
        self.assertEqual(self.shared()[0], ["form.py"])

    def test_outdated_checkout_is_refreshed(self):
        self.copy()
        self.commit(LATER, "form.py")
        self.assertEqual(self.shared()[0], [])
        self.commit(LATE, "form.py")
        self.assertEqual(self.shared()[0], ["form.py"])


if __name__ == "__main__":
    unittest.main()
