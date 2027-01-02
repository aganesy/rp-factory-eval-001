import unittest
from unittest.mock import patch

import pr

NEW, OLD = "a" * 40, "b" * 40


def note(sha):
    return f"<!-- pr-factory review {sha} -->\nClean"


class GitHub(pr.Factory):
    """One PR of slot 2 in memory. `ci` is the answer of a dispatch."""

    def __init__(self, *labels, body="Text", comments=(), ci="pending", **fields):
        self.repo, self.ci = "example/project", ci
        self.pull = dict(dict(number=7, html_url="pull/7", title="Change", state="open", draft=False, merged_at=None,
                              body=body, head=dict(sha=NEW, ref="pr-factory/change"),
                              labels=[dict(name=x) for x in (pr.MARK, "slot:2", "P2", *labels)]), **fields)
        self.comments, self.dispatched, self.writes = list(comments), [], 0

    def get(self, n):
        return dict(self.pull)

    def notes(self, n):
        return [dict(body=x) for x in self.comments]

    def labels(self, n, add=(), remove=()):
        self.writes += 1
        names = pr.tags(self.pull) - set(remove) | set(add)
        self.pull["labels"] = [dict(name=x) for x in sorted(names)]

    def dispatch(self, n, sha):
        self.dispatched.append(sha)
        return dict(ci=self.ci)


class Reconcile(unittest.TestCase):
    def setUp(self):
        facts = {}
        for name, new in (("recall", facts.get), ("remember", lambda key, value: facts.setdefault(key, value))):
            change = patch.object(pr, name, new)
            change.start()
            self.addCleanup(change.stop)

    def repaired(self, github, seen=None):
        """Labels after the repair, without those that never change, and its warning."""
        found, warning = github.reconcile(seen or github.get(7))
        self.assertEqual(pr.tags(found), pr.tags(github.pull))
        return pr.tags(found) - {pr.MARK, "slot:2", "P2"}, warning

    def test_head_without_a_review_record_is_reviewed_again(self):
        for body, comments in (("Text", []), (note(OLD), []), ("Text", [note(OLD)])):
            for merged in (None, "2026-01-01T00:00:00Z"):
                with self.subTest(body=body, comments=comments, merged=merged):
                    state = "closed" if merged else "open"
                    github = GitHub(pr.WATCH, body=body, comments=comments, merged_at=merged, state=state)
                    self.assertEqual(self.repaired(github), ({pr.WATCH, pr.REVIEW}, None))

    def test_reviewed_head_is_not_reviewed_again(self):
        for body, comments in ((note(NEW), []), ("Text", [note(NEW)])):
            with self.subTest(body=body):
                github = GitHub(pr.WATCH, body=body, comments=comments)
                self.assertEqual(self.repaired(github), ({pr.WATCH}, None))
                self.assertEqual(github.writes, 0)

    def test_remembered_review_counts_for_its_head_only(self):
        github = GitHub(comments=[note(NEW)])
        self.assertEqual(self.repaired(github), (set(), None))
        github.pull["head"] = dict(sha=OLD, ref="pr-factory/change")
        self.assertEqual(self.repaired(github), ({pr.REVIEW}, None))

    def test_watch_ends_once_the_reviewed_head_is_merged(self):
        github = GitHub(pr.WATCH, body=note(NEW), state="closed", merged_at="2026-01-01T00:00:00Z")
        self.assertEqual(self.repaired(github), (set(), None))

    def test_ready_pr_is_no_longer_work_in_progress(self):
        self.assertEqual(self.repaired(GitHub(pr.WORK, pr.REVIEW)), ({pr.REVIEW}, None))

    def test_draft_is_left_alone(self):
        for labels in ((pr.WORK, pr.DISPATCH), (pr.DISPATCH,)):
            with self.subTest(labels=labels):
                github = GitHub(*labels, draft=True)
                self.assertEqual(self.repaired(github), (set(labels), None))
                self.assertEqual((github.writes, github.dispatched), (0, []))

    def test_claim_that_is_newer_than_the_list_is_kept(self):
        for fields in (dict(draft=True), dict(head=dict(sha=OLD, ref="pr-factory/change"))):
            with self.subTest(fields=fields):
                github = GitHub(pr.WORK, pr.DISPATCH)
                seen = github.get(7)
                github.pull.update(fields)
                self.assertEqual(self.repaired(github, seen), ({pr.WORK, pr.DISPATCH}, None))
                self.assertEqual((github.writes, github.dispatched), (0, []))

    def test_ci_is_requested_only_for_an_open_pr_that_may_merge(self):
        for labels, fields, calls in (((pr.DISPATCH,), {}, [NEW]), ((), {}, []), ((pr.DISPATCH, pr.REFUSED), {}, []),
                                      ((pr.DISPATCH,), dict(state="closed", merged_at="2026-01-01T00:00:00Z"), [])):
            with self.subTest(labels=labels, fields=fields):
                github = GitHub(pr.REVIEW, *labels, **fields)
                self.assertIsNone(self.repaired(github)[1])
                self.assertEqual(github.dispatched, calls)

    def test_only_ci_that_needs_action_is_reported(self):
        for ci in ("failed", "cancelled", "check merge", "check delivery"):
            with self.subTest(ci=ci):
                self.assertEqual(self.repaired(GitHub(pr.REVIEW, pr.DISPATCH, ci=ci))[1], dict(ci=ci))
        for ci in ("pending", "dispatch requested"):
            with self.subTest(ci=ci):
                self.assertIsNone(self.repaired(GitHub(pr.REVIEW, pr.DISPATCH, ci=ci))[1])
