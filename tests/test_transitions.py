import os
import unittest
from unittest.mock import patch

import pr

SHA, OLD = "a" * 40, "b" * 40


class GitHub(pr.Factory):
    """Several managed PRs in memory. Every write is listed in `writes`."""

    def __init__(self, *pulls):
        self.repo, self.me, self.base = "example/project", "operator", "main"
        self.active, self.ticket, self.early, self.landed = (1, 2, 3, 4, 5), None, {}, set()
        self.pulls, self.writes, self.comments = {p["number"]: p for p in pulls}, [], []

    def get(self, n):
        return dict(self.pulls[n])

    def opens(self, marked=True):
        return [p for p in self.pulls.values() if p["state"] == "open"]

    def notes(self, n):
        return [dict(body=text, html_url="note") for number, text in self.comments if number == n]

    def comment(self, n, text):
        self.writes.append("comment")
        self.comments.append((n, text))
        return "note"

    def labels(self, n, add=(), remove=()):
        self.writes.append("labels")
        # Like the helper, which adds before it removes.
        names = (pr.tags(self.pulls[n]) | set(add)) - set(remove)
        self.pulls[n]["labels"] = [dict(name=x) for x in sorted(names)]

    def set_draft(self, n, draft):
        self.writes.append("draft")
        self.pulls[n]["draft"] = draft

    def api(self, path, method="GET", payload=None):
        assert method == "PATCH" and set(payload) == {"state"}, (method, path)
        self.writes.append("state")
        self.pulls[int(path.rsplit("/", 1)[1])].update(payload)


def pull(number, *labels, **fields):
    return dict(dict(number=number, html_url=f"pull/{number}", title="Change", state="open", draft=True,
                     merged_at=None, changed_files=0, body="<!-- pr-factory deps= -->\nText",
                     user=dict(login="operator"), base=dict(ref="main"),
                     head=dict(sha=SHA, ref=f"pr-factory/change-{number}", repo=dict(full_name="example/project")),
                     labels=[dict(name=x) for x in (pr.MARK, "P1", *labels)]), **fields)


class Cases(unittest.TestCase):
    def refused(self, github, message, call):
        with self.assertRaisesRegex(pr.Error, message):
            call()
        self.assertEqual(github.writes, [])

    def labels(self, github, n):
        return pr.tags(github.pulls[n]) - {pr.MARK, "P1"}


@patch.dict(os.environ, {"CLAUDE_CODE_REMOTE": "false"})
class Transitions(Cases):
    def test_merge_refusal_is_kept_and_noted_once(self):
        github = GitHub(pull(7, "slot:2", draft=False))
        github.refuse(7, 2, SHA)
        github.refuse(7, 2, SHA)
        self.assertEqual(self.labels(github, 7), {"slot:2", pr.REFUSED})
        self.assertEqual(len(github.comments), 1)
        self.assertIsNone(github.mergeable(github.get(7), fresh=True))

    def test_change_that_github_did_not_keep_is_not_reported_as_done(self):
        github = GitHub(pull(7, "slot:2", draft=False), pull(8, "slot:4"), pull(9, "slot:3", pr.WORK))
        with patch.object(github, "labels"), self.assertRaisesRegex(pr.Error, "refusal not confirmed"):
            github.refuse(7, 2, SHA)
        self.assertEqual(github.comments, [])
        with patch.object(github, "api"), self.assertRaisesRegex(pr.Error, "close not confirmed"):
            github.duplicate(9, 3, 8)

    def test_only_the_assigned_slot_records_a_refusal(self):
        github = GitHub(pull(7, "slot:2", draft=False))
        self.refused(github, "assigned Ready PR", lambda: github.refuse(7, 3, SHA))
        self.refused(github, "assigned Ready PR", lambda: github.refuse(7, 2, OLD))

    def test_hold_releases_the_claim_until_it_is_cleared(self):
        github = GitHub(pull(7, "slot:2", pr.WORK))
        github.hold(7, False, "Needs access")
        self.assertEqual(self.labels(github, 7), {"slot:2", pr.BLOCK})
        self.assertEqual(pr.plan(github.opens(), 2)["action"], "discover")
        github.hold(7, True, "Access exists")
        self.assertEqual(self.labels(github, 7), {"slot:2"})
        self.assertEqual(pr.plan(github.opens(), 2)["action"], "implement")

    def test_hold_without_a_reason_or_block_changes_nothing(self):
        github = GitHub(pull(7, "slot:2"))
        self.refused(github, "reason", lambda: github.hold(7, False, " "))
        self.refused(github, "no manual hold", lambda: github.hold(7, True, "Cleared"))

    def test_rework_keeps_the_claim_and_drops_old_evidence(self):
        github = GitHub(pull(7, "slot:2", pr.REVIEW, pr.WATCH, pr.DISPATCH, draft=False))
        self.assertTrue(github.rework(7, 2, SHA)["claimed"])
        self.assertTrue(github.pulls[7]["draft"])
        self.assertEqual(self.labels(github, 7), {"slot:2", pr.WORK})

    def test_rework_moves_the_pr_of_a_retired_slot(self):
        for label in ("slot:9", None):
            with self.subTest(label=label):
                # With five active slots, PR 7 falls to slot 2.
                github = GitHub(pull(7, *filter(None, [label]), draft=False))
                self.assertTrue(github.rework(7, 2, SHA)["claimed"])
                self.assertEqual(self.labels(github, 7), {"slot:2", pr.WORK})

    def test_rework_of_a_busy_slot_leaves_the_draft_unclaimed(self):
        # A session that ends within PF ready leaves the label on a Ready PR.
        github = GitHub(pull(7, "slot:2", pr.REVIEW, pr.WORK, draft=False),
                        pull(8, "slot:2", pr.WORK), pull(9, "slot:2", pr.WORK))
        self.assertFalse(github.rework(7, 2, SHA)["claimed"])
        self.assertEqual(self.labels(github, 7), {"slot:2"})

    def test_rework_keeps_the_evidence_until_github_shows_a_draft(self):
        github = GitHub(pull(7, "slot:2", pr.REVIEW, pr.DISPATCH, draft=False))
        with patch.dict(os.environ, {"CLAUDE_CODE_REMOTE": "true"}), \
                patch.object(github, "confirm_transition", side_effect=pr.Error("not confirmed")) as confirm, \
                self.assertRaisesRegex(pr.Error, "not confirmed"):
            github.rework(7, 2, SHA)
        confirm.assert_called_once_with(7, SHA, True)
        self.assertEqual(self.labels(github, 7), {"slot:2", pr.WORK, pr.REVIEW, pr.DISPATCH})

    def test_rework_needs_the_current_head_and_slot(self):
        github = GitHub(pull(7, "slot:2", draft=False))
        self.refused(github, "assigned ready PR", lambda: github.rework(7, 3, SHA))
        self.refused(github, "assigned ready PR", lambda: github.rework(7, 2, OLD))

    def test_only_an_open_draft_is_held_and_only_an_open_ready_pr_reworked(self):
        for fields in (dict(state="closed"), dict(draft=False)):
            github = GitHub(pull(7, "slot:2", pr.BLOCK, **fields))
            for release in (False, True):
                with self.subTest(fields=fields, release=release):
                    self.refused(github, "expected open draft", lambda: github.hold(7, release, "Needs access"))
        for fields in (dict(state="closed", draft=False), dict(draft=True)):
            with self.subTest(fields=fields):
                github = GitHub(pull(7, "slot:2", **fields))
                self.refused(github, "assigned ready PR", lambda: github.rework(7, 2, SHA))

    def test_guard_accepts_only_the_expected_draft(self):
        self.assertEqual(GitHub(pull(7, "slot:2")).guard(7, 2, SHA, False)["number"], 7)
        for fields, slot, sha in ((dict(state="closed"), 2, SHA), (dict(draft=False), 2, SHA), ({}, 3, SHA), ({}, 2, OLD),
                                  (dict(head=dict(sha=SHA[:12], ref="pr-factory/change-7")), 2, SHA[:12])):
            with self.subTest(fields=fields, slot=slot, sha=sha[:12]):
                github = GitHub(pull(7, "slot:2", **fields))
                kind = "not a draft" if fields.get("draft") is False else ", draft"
                self.refused(github, f"changed; refresh.*{kind}", lambda: github.guard(7, slot, sha))


class Duplicates(Cases):
    def test_newer_draft_is_closed_for_the_older_one(self):
        github = GitHub(pull(7, "slot:2"), pull(8, "slot:3"))
        self.assertEqual(github.duplicate(8, 3, 7), dict(number=8, closed=True, kept=7))
        self.assertEqual((github.pulls[7]["state"], github.pulls[8]["state"]), ("open", "closed"))

    def test_pushed_or_claimed_work_is_never_closed(self):
        for fields in (dict(changed_files=1), dict(draft=False)):
            with self.subTest(fields=fields):
                github = GitHub(pull(7, "slot:2"), pull(8, "slot:3", **fields))
                self.refused(github, "without changes", lambda: github.duplicate(8, 3, 7))
        github = GitHub(pull(7, "slot:2"), pull(8, "slot:4", pr.WORK))
        self.refused(github, "no other slot works on", lambda: github.duplicate(8, 3, 7))

    def test_one_of_two_drafts_always_stays(self):
        github = GitHub(pull(7, "slot:2"), pull(8, "slot:3"))
        self.refused(github, "keep the older", lambda: github.duplicate(7, 2, 8))
        self.refused(github, "neither open nor merged", lambda: github.duplicate(7, 2, 7))
        github = GitHub(pull(7, "slot:2", state="closed"), pull(8, "slot:3"))
        self.refused(github, "neither open nor merged", lambda: github.duplicate(8, 3, 7))

    def test_started_work_outranks_the_older_draft(self):
        github = GitHub(pull(7, "slot:2"), pull(8, "slot:3", pr.WORK))
        self.assertEqual(github.duplicate(7, 2, 8)["kept"], 8)

    def test_finished_work_outranks_any_draft(self):
        # The newer PR can be Ready or merged while the older Draft never started.
        for fields in (dict(draft=False), dict(draft=False, state="closed", merged_at="2026-01-01T12:00:00Z")):
            with self.subTest(fields=fields):
                github = GitHub(pull(7, "slot:2"), pull(8, "slot:3", **fields))
                self.assertEqual(github.duplicate(7, 2, 8)["kept"], 8)
                self.assertEqual(github.pulls[7]["state"], "closed")

    def test_slot_may_close_the_draft_that_it_claimed_itself(self):
        github = GitHub(pull(7, "slot:2"), pull(8, "slot:3", pr.WORK))
        self.assertTrue(github.duplicate(8, 3, 7)["closed"])
        # Any slot may close an unclaimed one.
        self.assertTrue(GitHub(pull(7, "slot:2"), pull(8, "slot:3")).duplicate(8, 4, 7)["closed"])

    def test_pr_of_someone_else_is_neither_closed_nor_kept(self):
        github = GitHub(pull(7, "slot:2"), pull(8, "slot:3", user=dict(login="someone")))
        self.refused(github, "without changes", lambda: github.duplicate(8, 3, 7))
        github = GitHub(pull(7, "slot:2", user=dict(login="someone")), pull(8, "slot:3"))
        self.refused(github, "neither open nor merged", lambda: github.duplicate(8, 3, 7))
        github = GitHub(pull(7, "slot:2"), pull(8, "slot:3", state="closed"))
        self.refused(github, "without changes", lambda: github.duplicate(8, 3, 7))
