import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import pr

HEAD, CLAIMED = "a" * 40, "b" * 40
AUTO = "<!-- pr-factory discovery -->\n"


class GitHub(pr.Factory):
    """Keep Drafts in memory. Each is a number with its labels."""

    def __init__(self, drafts, active=(1, 2, 3, 4, 5), racing=False, **after):
        self.repo, self.active, self.ticket, self.finishing = "example/project", active, None, False
        self.early, self.landed = {}, set()
        self.drafts = {n: dict(labels={"pr-factory", *labels}, sha=HEAD) for n, labels in drafts.items()}
        self.racing, self.after, self.pushed, self.needs = racing, after, [], ""

    def get(self, n):
        p = self.drafts[n]
        return dict(number=n, html_url=f"pull/{n}", title="Change", state="open", draft=True,
                    body=f"<!-- pr-factory deps={self.needs} -->\n" + AUTO, labels=[dict(name=x) for x in sorted(p["labels"])],
                    head=dict(sha=p["sha"], ref=f"pr-factory/change-{n}"))

    def opens(self, marked=True):
        return [self.get(n) for n in self.drafts]

    def being_claimed(self, p, s):
        return self.racing

    def advance(self, p, message):
        self.pushed.append(p["number"])
        self.drafts[p["number"]]["sha"] = CLAIMED
        return CLAIMED

    def labels(self, n, add=(), remove=()):
        names = self.drafts[n]["labels"]
        names |= set(add)
        names -= set(remove)
        change = self.after.pop("label", None)
        if change:
            change(self)


class Claim(unittest.TestCase):
    def refused(self, message, github, n=1, s=1, **options):
        before = {k: set(p["labels"]) for k, p in github.drafts.items()}
        with self.assertRaisesRegex((pr.Error, ValueError), message):
            github.claim(n, s, HEAD, **options)
        self.assertEqual(github.pushed, [])
        self.assertEqual({k: p["labels"] for k, p in github.drafts.items()}, before)

    def test_assigned_draft_is_claimed(self):
        github = GitHub({1: ("slot:1", "P2")})
        self.assertEqual(github.claim(1, 1, HEAD)["sha"], CLAIMED)
        self.assertEqual(github.drafts[1]["labels"], {"pr-factory", "slot:1", "P2", pr.WORK})

    def test_draft_of_a_busy_slot_moves_to_the_free_one(self):
        github = GitHub({1: ("slot:1", "P2"), 2: ("slot:1", "P2", pr.WORK)}, active=(1, 2))
        github.claim(1, 2, HEAD)
        self.assertEqual(github.drafts[1]["labels"], {"pr-factory", "slot:2", "P2", pr.WORK})

    def test_finishing_run_accepts_no_claim(self):
        github = GitHub({1: ("slot:1", "P2")})
        github.finishing = True
        self.refused("run is finishing", github)
        self.refused("run is finishing", github, own=True)

    def test_run_stopped_after_the_selection_gets_no_push(self):
        github = GitHub({1: ("slot:1", "P2")})
        github.ticket = "ticket"
        with patch.object(pr.sessions, "check_in", side_effect=ValueError("session stopped")):
            self.refused("session stopped", github)

    def test_claim_in_progress_by_another_slot_is_left_alone(self):
        self.refused("just claiming", GitHub({1: ("slot:1", "P2")}, racing=True))

    def test_more_important_work_that_arrived_comes_first(self):
        self.refused("higher priority work arrived", GitHub({1: ("slot:1", "P2"), 2: ("slot:1", "P1")}, active=(1,)))

    def test_own_finding_skips_the_queue_but_not_urgent_work(self):
        drafts = {1: ("slot:1", "P2"), 2: ("slot:1", "P1")}
        self.assertEqual(GitHub(drafts, active=(1,)).claim(1, 1, HEAD, own=True)["number"], 1)
        self.refused("urgent work", GitHub({**drafts, 2: ("slot:1", "P0")}), own=True)
        self.refused("not proposed for this slot", GitHub(drafts), s=2, own=True)

    def test_minor_work_stays_in_its_lanes(self):
        self.refused("minor lanes busy", GitHub({1: ("slot:1", "P3")}))
        working = {n: (f"slot:{n}", "P3", pr.WORK) for n in (2, 3)}
        self.refused("minor lanes busy", GitHub({1: ("slot:5", "P3"), **working}), s=5)
        self.assertEqual(GitHub({1: ("slot:5", "P3")}).claim(1, 5, HEAD)["slot"], 5)

    def test_second_claim_of_the_same_slot_is_undone(self):
        def other(github):
            github.drafts[2]["labels"].add(pr.WORK)
        github = GitHub({1: ("slot:1", "P1"), 2: ("slot:1", "P2")}, label=other)
        with self.assertRaisesRegex(pr.Error, "concurrent assignment"):
            github.claim(1, 1, HEAD)
        self.assertNotIn(pr.WORK, github.drafts[1]["labels"])

    def test_only_runnable_work_can_be_claimed_or_submitted(self):
        for label in (pr.BLOCK, pr.ASK, pr.DEP):
            with self.subTest(label):
                self.refused("not runnable", GitHub({1: ("slot:1", "P2", label)}))
                github = GitHub({1: ("slot:1", "P2", pr.WORK, label)})
                with self.assertRaisesRegex(pr.Error, "not runnable"):
                    github.guard(1, 1, HEAD, True)
        self.refused("already taken", GitHub({1: ("slot:2", "P2", pr.WORK)}))
        with self.assertRaisesRegex(pr.Error, "not runnable"):
            GitHub({1: ("slot:1", "P2")}).guard(1, 1, HEAD, True)

    def test_second_draft_needs_running_tests_for_the_first(self):
        github = GitHub({1: ("slot:1", "P2"), 2: ("slot:1", "P2", pr.WORK)}, active=(1,))
        self.refused("slot already working", github)
        self.refused("slot already working", github, own=True)
        self.assertEqual(github.claim(1, 1, HEAD, testing=[2])["slot"], 1)

    def test_prerequisite_must_be_merged_even_without_its_label(self):
        # PF next adds the label to its own list only, so the PR itself can lack it.
        for merged in ({8}, set(), {8, 9}):
            github = GitHub({1: ("slot:1", "P2")})
            github.needs = "8,9"
            with self.subTest(merged), patch.object(github, "merged", merged.__contains__):
                if merged == {8, 9}:
                    self.assertEqual(github.claim(1, 1, HEAD)["sha"], CLAIMED)
                else:
                    self.refused("dependency not merged", github)

    def test_urgent_draft_goes_to_any_free_slot_but_in_order(self):
        # A provisional slot can be gone, so another one may take its urgent work at once.
        drafts = {1: ("slot:1", "P0"), 2: ("slot:1", "P0"), 3: ("slot:2", "P1")}
        self.assertEqual(GitHub(drafts).claim(2, 5, HEAD)["slot"], 5)
        self.refused("now selects implement 1", GitHub(drafts), n=2)


class JustClaimed(unittest.TestCase):
    """Two slots can choose the same Draft. The pushed commit shows the claim before its label does."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.origin, self.clone = Path(folder.name, "origin"), Path(folder.name, "clone")
        self.git("init", "-q", "-b", "main", str(self.origin), cwd=folder.name)
        self.commit("Start")
        self.git("clone", "-q", str(self.origin), str(self.clone), cwd=folder.name)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.clone)

    def git(self, *args, cwd=None, age=0):
        date = f"{int(time.time()) - age} +0000"
        env = dict(PATH=os.environ["PATH"], HOME=str(self.origin.parent), GIT_CONFIG_NOSYSTEM="1",
                   GIT_AUTHOR_NAME="Test", GIT_AUTHOR_EMAIL="test@example.invalid", GIT_AUTHOR_DATE=date,
                   GIT_COMMITTER_NAME="Test", GIT_COMMITTER_EMAIL="test@example.invalid", GIT_COMMITTER_DATE=date)
        return subprocess.run(["git", *args], cwd=cwd or self.origin, env=env, check=True,
                              capture_output=True, text=True).stdout.strip()

    def commit(self, message, age=0):
        self.git("commit", "-q", "--allow-empty", "-m", message, age=age)
        return self.git("rev-parse", "HEAD")

    def claiming(self, message, age=0):
        """Ask as slot 1 about Draft 7, whose head the clone does not have yet."""
        sha = self.commit(message, age)
        return pr.Factory.being_claimed(None, dict(number=7, head=dict(sha=sha, ref="main")), 1)

    def test_only_a_fresh_claim_of_another_slot_counts(self):
        claim = "Claim #7 for slot 2 [95acb75529893e30]"
        self.assertTrue(self.claiming(claim))
        self.assertTrue(self.claiming(claim, age=30))
        self.assertFalse(self.claiming(claim, age=90))  # An interrupted claim must not block the Draft for good.
        self.assertFalse(self.claiming("Claim #7 for slot 1 [95acb75529893e30]"))
        self.assertFalse(self.claiming("Claim #8 for slot 2 [95acb75529893e30]"))
        self.assertFalse(self.claiming("Fix the export"))
