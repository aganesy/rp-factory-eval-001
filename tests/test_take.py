import io
import json
import unittest
from unittest.mock import patch

import pr

SHA, CLAIMED = "a" * 40, "b" * 40


class Factory:
    """Answer next, claim, checkout and propose from lists. An exception in a list is raised."""
    base, repo, me, finishing, ticket = "main", "example/project", "operator", False, None

    def __init__(self, **answers):
        self.answers, self.calls = {k: list(v) for k, v in answers.items()}, []

    def answer(self, name, *args):
        self.calls.append((name, *args))
        found = self.answers[name].pop(0)
        if isinstance(found, Exception):
            raise found
        return dict(found)

    def next(self, s, step, skip, testing):
        return self.answer("next", s)

    def claim(self, n, s, sha, skip=(), testing=(), own=False):
        return self.answer("claim", n, sha, own)

    def checkout(self, n, s, sha, claimed=None):
        return self.answer("checkout", n, sha, bool(claimed))

    def propose(self, s, step, sha, spec, keep):
        return self.answer("propose", s, keep)


def job(n, action="implement", **fields):
    return dict(action=action, number=n, sha=SHA, **fields)


TAKEN = pr.Error("another slot is just claiming this PR")
MOVED = pr.Error("assignment changed or higher priority work arrived")
LIMIT = pr.RateLimited("GitHub rate limit")
CLAIM, FOLDER = dict(sha=CLAIMED, branch="pr-factory/change"), dict(path="/work/1")


class Take(unittest.TestCase):
    def call(self, command, **answers):
        self.github = github = Factory(**answers)
        argv = ["pr.py", "--repo", "example/project", command, "1", "--claim"]
        with patch.object(pr, "Factory", lambda repo: github), patch.object(pr.sessions, "opened", lambda f: []), \
                patch.object(pr, "capacity", dict), patch.object(pr.time, "sleep") as self.sleep, \
                patch.object(pr.sys, "argv", argv + (["--sha", SHA] if command == "propose" else [])), \
                patch.object(pr.sys, "stdin", io.StringIO(json.dumps({}))):
            return pr.main(pr.args())

    def made(self, *names):
        return [x for x in self.github.calls if x[0] in names]


class Next(Take):
    def test_selected_draft_is_claimed_and_checked_out_at_its_new_head(self):
        out = self.call("next", next=[job(1)], claim=[CLAIM], checkout=[FOLDER])
        self.assertEqual((out["claimed"], out["sha"], out["checkout"]), (True, CLAIMED, FOLDER))
        self.assertEqual(self.github.calls, [("next", 1), ("claim", 1, SHA, False), ("checkout", 1, CLAIMED, True)])

    def test_other_work_is_not_claimed(self):
        for action in ("review", "verify", "merge", "discover"):
            with self.subTest(action):
                self.assertNotIn("claimed", self.call("next", next=[job(1, action)]))

    def test_lost_race_leads_to_the_next_draft(self):
        for error, waits in ((TAKEN, 1), (MOVED, 0)):
            with self.subTest(str(error)):
                out = self.call("next", next=[job(1), job(2)], claim=[error, CLAIM], checkout=[FOLDER])
                self.assertEqual((out["number"], out["claimed"]), (2, True))
                # The label of the faster slot needs a moment to show.
                self.assertEqual(self.sleep.call_count, waits)

    def test_race_lost_three_times_is_reported(self):
        out = self.call("next", next=[job(1)] * 3, claim=[TAKEN] * 3)
        self.assertEqual((out["claimed"], out["claim_error"]), (False, str(TAKEN)))
        self.assertEqual(self.sleep.call_count, 2)

    def test_claimed_draft_survives_a_failed_checkout(self):
        out = self.call("next", next=[job(1)], claim=[CLAIM], checkout=[pr.Error("no space left")])
        self.assertEqual((out["claimed"], out["sha"]), (True, CLAIMED))
        self.assertEqual(out["checkout"], dict(error="no space left", retry="PF checkout"))

    def test_only_unfinished_draft_is_opened_again(self):
        drafts = [dict(number=n, sha=SHA) for n in (1, 2)]
        out = self.call("next", next=[dict(action="recover", drafts=drafts[:1])], checkout=[FOLDER])
        self.assertEqual((out["checkout"], self.made("checkout")), (FOLDER, [("checkout", 1, SHA, False)]))
        self.assertNotIn("checkout", self.call("next", next=[dict(action="recover", drafts=drafts)]))

    def test_rate_limit_ends_the_call(self):
        for answers in (dict(next=[job(1)], claim=[LIMIT]),
                        dict(next=[dict(action="recover", drafts=[dict(number=1, sha=SHA)])], checkout=[LIMIT])):
            with self.subTest(answers), self.assertRaises(pr.RateLimited):
                self.call("next", **answers)
            self.assertEqual(len(self.made("next")), 1)


class Propose(Take):
    NEW = dict(created=True, number=1, sha=SHA, overlaps=[])

    def test_new_draft_is_claimed_for_its_slot(self):
        out = self.call("propose", propose=[self.NEW], claim=[CLAIM], checkout=[FOLDER])
        self.assertEqual((out["claimed"], out["checkout"]), (True, FOLDER))
        self.assertEqual(self.github.calls[1:], [("claim", 1, SHA, True), ("checkout", 1, CLAIMED, True)])

    def test_known_or_overlapping_finding_is_not_claimed(self):
        for found in (dict(self.NEW, created=False), dict(self.NEW, overlaps=[dict(number=9)])):
            with self.subTest(found):
                self.assertFalse(self.call("propose", propose=[found]).get("claimed"))
                self.assertEqual(self.made("claim", "checkout"), [])

    def test_created_draft_is_reported_even_if_the_claim_or_checkout_fails(self):
        out = self.call("propose", propose=[self.NEW], claim=[pr.Error("urgent work comes first")])
        self.assertEqual((out["number"], out["claimed"], out["claim_error"]), (1, False, "urgent work comes first"))
        out = self.call("propose", propose=[self.NEW], claim=[CLAIM], checkout=[pr.Error("no space left")])
        self.assertEqual((out["claimed"], out["checkout"]["error"]), (True, "no space left"))


if __name__ == "__main__":
    unittest.main()
