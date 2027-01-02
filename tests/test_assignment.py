import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pr

SHA = "a" * 40


def pull(number, owner, rank, *labels, draft=True):
    return dict(number=number, html_url=f"pull/{number}", title="Change", state="open", draft=draft,
                body="<!-- pr-factory deps= -->\n", head=dict(sha=SHA, ref="pr-factory/change"),
                labels=[dict(name=x) for x in (pr.MARK, f"slot:{owner}", rank, *labels)])


def job(prs, slot, active=pr.SLOTS, **options):
    found = pr.plan(prs, slot, active, **options)
    return found["action"], found.get("number")


class Plan(unittest.TestCase):
    def test_a_free_slot_keeps_its_own_draft(self):
        for owner, rank in ((3, "P1"), (4, "P3")):
            prs = [pull(1, owner, rank)]
            with self.subTest(rank=rank):
                self.assertEqual([s for s in pr.SLOTS if job(prs, s)[0] == "implement"], [owner])

    def test_an_urgent_draft_precedes_the_reviews_of_every_free_slot(self):
        prs = [pull(1, 1, "P0"), pull(2, 2, "P1", pr.REVIEW, draft=False)]
        self.assertEqual(job(prs, 3, (1, 2, 3)), ("implement", 1))
        self.assertEqual(job(prs[1:], 3, (1, 2, 3)), ("review", 2))

    def test_a_slot_with_two_drafts_takes_no_urgent_one(self):
        prs = [pull(1, 1, "P2", pr.WORK), pull(2, 1, "P2", pr.WORK), pull(3, 2, "P0")]
        self.assertEqual(job(prs, 1, testing=(1, 2)), ("discover", None))
        self.assertEqual(job(prs[1:], 1, testing=(2,)), ("implement", 3))


class Load(unittest.TestCase):
    def test_a_new_draft_goes_to_an_idle_slot_first(self):
        self.assertEqual(pr.load_slot([pull(1, 1, "P3", pr.WORK), pull(2, 2, "P0")], (1, 2)), 2)

    def test_important_drafts_weigh_more_than_their_number(self):
        self.assertEqual(pr.load_slot([pull(1, 1, "P0"), pull(2, 2, "P3"), pull(3, 2, "P3")], (1, 2)), 2)


class Claim(unittest.TestCase):
    """The last check after the claim is pushed, when another claim may have come first."""

    def exclusive(self, *prs, rank=2, fresh=None, **options):
        factory = object.__new__(pr.Factory)
        factory.active = pr.SLOTS
        factory.opens = lambda: list(prs)
        factory.get = lambda n: fresh
        return factory.exclusive(9, 1, rank, **options)

    def test_a_slot_holds_two_drafts_at_most(self):
        first, second = pull(1, 1, "P2", pr.WORK), pull(2, 1, "P2", pr.WORK)
        self.exclusive(first, testing=(1,))
        for prs, testing in (((first,), ()), ((first, second), (1, 2)), ((first, second), None)):
            with self.subTest(drafts=len(prs), testing=testing), self.assertRaisesRegex(pr.Error, "concurrent"):
                self.exclusive(*prs, testing=testing)

    def test_minor_work_stops_when_its_lanes_are_full(self):
        lanes = [pull(1, 4, "P3", pr.WORK), pull(2, 5, "P3", pr.WORK)]
        self.exclusive(*lanes, rank=2)
        self.exclusive(*lanes[:1], rank=3)
        with self.assertRaisesRegex(pr.Error, "concurrent"):
            self.exclusive(*lanes, rank=3)

    def test_an_outdated_list_does_not_undo_a_claim(self):
        listed, claimed = pull(9, 1, "P2"), pull(9, 1, "P2", pr.WORK)
        self.assertIs(self.exclusive(listed, fresh=claimed, expected=SHA), claimed)
        with self.assertRaisesRegex(pr.Error, "already taken"):
            self.exclusive(listed, fresh=listed, expected=SHA)


class Renamed(unittest.TestCase):
    def test_a_finding_expires_when_its_file_was_renamed(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(folder.name)
        env = dict(PATH=os.environ["PATH"], HOME=folder.name, GIT_CONFIG_NOSYSTEM="1")
        for role in ("AUTHOR", "COMMITTER"):
            env.update({f"GIT_{role}_NAME": "Test", f"GIT_{role}_EMAIL": "test@example.invalid"})

        def git(*args):
            return subprocess.run(["git", *args], env=env, check=True, capture_output=True, text=True).stdout.strip()

        def commit(message):
            git("add", "-A")
            git("commit", "-q", "-m", message)
            return git("rev-parse", "HEAD")

        git("init", "-q")
        Path("src").mkdir()
        Path("src/form.py").write_text("line\n" * 20, encoding="utf-8")
        old = commit("Add")
        Path("src/form.py").rename("src/entry.py")
        new = commit("Rename")
        factory = object.__new__(pr.Factory)
        factory.base = "main"
        with patch.object(pr, "git", git), patch.object(pr, "fetch"):
            self.assertFalse(factory.untouched(old, new, {"src/form.py"}))
            self.assertTrue(factory.untouched(old, new, {"src/menu.py"}))


if __name__ == "__main__":
    unittest.main()
