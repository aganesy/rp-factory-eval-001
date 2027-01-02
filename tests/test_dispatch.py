import unittest
from unittest.mock import patch
from urllib.parse import unquote

import pr

SHA, MOVED = "a" * 40, "b" * 40
NOW = pr.monitor.epoch("2026-01-01T13:00:00Z")
MARKER = f"<!-- pr-factory dispatch {SHA} 7 "
TITLE = f"PF static #1 @ {SHA} ready 7"


class FakeGitHub(pr.Factory):
    """Keep one PR of slot 1 in memory. `after` maps a kind of write to a change that follows it."""

    def __init__(self, *labels, comments=(), runs=(), **after):
        self.repo, self.me, self.base = "example/project", "operator", "main"
        self.active, self.early, self.landed = pr.SLOTS, {}, set()
        self.workflow_url = "/actions/workflows/" + pr.WORKFLOW
        self.labelled = {pr.MARK, "P2", "slot:1", *labels}
        self.sha, self.body = SHA, "<!-- pr-factory deps= -->\nText"
        self.comments, self.runs, self.after = [], list(runs), after
        self.dispatched, self.fields = [], dict(state="open", draft=False, merged_at=None)
        for body, age in comments:
            self.add(body, age)

    def add(self, body, age=0, number=None):
        number = number or len(self.comments) + 100
        self.comments.append(dict(id=number, body=body, user=dict(login=self.me), html_url=f"comment/{number}",
                                  created_at=pr.monitor.iso(NOW - age)))
        return self.comments[-1]

    def then(self, kind):
        change = self.after.pop(kind, None)
        if change:
            change(self)

    def latest_ready(self, n):
        return dict(id=7, created_at=pr.monitor.iso(NOW - 600))

    def pages(self, path, **filters):
        assert path == "/issues/1/comments", path
        return iter(list(self.comments))

    def api(self, suffix, method="GET", payload=None):
        path = suffix.split("?")[0]
        if (method, path) == ("GET", "/pulls/1"):
            return dict(number=1, html_url="pull/1", title="Change", body=self.body, **self.fields,
                        user=dict(login=self.me), base=dict(ref=self.base), labels=[dict(name=x) for x in self.labelled],
                        head=dict(sha=self.sha, ref="pr-factory/change", repo=dict(full_name=self.repo)))
        if (method, path) == ("GET", self.workflow_url + "/runs"):
            return dict(workflow_runs=self.runs)
        if (method, path) == ("POST", "/issues/1/comments"):
            comment = self.add(payload["body"])
            self.then("comment")
            return comment
        if (method, path) == ("POST", self.workflow_url + "/dispatches"):
            self.dispatched.append(payload)
            return dict(workflow_run_id=5)
        if (method, path) == ("PATCH", "/issues/1"):
            self.body = payload["body"]
            self.then("record")
            return dict(body=self.body)
        if (method, path) == ("POST", "/issues/1/labels"):
            self.labelled |= set(payload["labels"])
            return [dict(name=x) for x in self.labelled]
        if method == "DELETE" and path.startswith("/issues/1/labels/"):
            self.labelled.discard(unquote(path.rsplit("/", 1)[1]))
            self.then("unlabel")
            return None
        raise AssertionError(f"unexpected {method} {suffix}")


def move(github):
    github.sha = MOVED


def run(actor="operator", conclusion=None):
    return dict(display_title=TITLE, actor=dict(login=actor), conclusion=conclusion, html_url="run/1")


class Dispatch(unittest.TestCase):
    def dispatch(self, github):
        with patch.object(pr.time, "time", return_value=NOW):
            return github.dispatch(1, SHA)["ci"]

    def test_repeated_call_requests_one_run(self):
        github = FakeGitHub(pr.DISPATCH)
        self.assertEqual(self.dispatch(github), "dispatch requested")
        self.assertEqual(self.dispatch(github), "accepted")
        self.assertEqual(github.dispatched, [dict(ref="main", inputs=dict(pr="1", sha=SHA, ready="7"))])

    def test_receipts_of_an_earlier_call_prevent_a_second_run(self):
        for kind, age, verdict in (("intent x -->", 30, "reconcile after propagation"),
                                   ("accepted 5 -->", 30, "accepted"),
                                   ("accepted 5 -->", 300, "check delivery")):
            with self.subTest(kind=kind, age=age):
                github = FakeGitHub(pr.DISPATCH, comments=[(MARKER + kind, age)])
                self.assertEqual(self.dispatch(github), verdict)
                self.assertEqual(github.dispatched, [])
                self.assertEqual(len(github.comments), 1)  # Comments count against a limit that all slots share.

    def test_lost_intent_expires(self):
        github = FakeGitHub(pr.DISPATCH, comments=[(MARKER + "intent x -->", 300)])
        self.assertEqual(self.dispatch(github), "dispatch requested")

    def test_earlier_peer_wins_a_race(self):
        github = FakeGitHub(pr.DISPATCH, comment=lambda g: g.add(MARKER + "intent peer -->", number=1))
        self.assertEqual(self.dispatch(github), "reconcile after propagation")
        self.assertEqual(github.dispatched, [])

    def test_later_peer_does_not_stop_the_first(self):
        github = FakeGitHub(pr.DISPATCH, comment=lambda g: g.add(MARKER + "intent peer -->", number=900))
        self.assertEqual(self.dispatch(github), "dispatch requested")

    def test_only_a_run_of_the_operator_counts(self):
        for conclusion, verdict in ((None, "running"), ("success", "check merge"), ("failure", "failed"),
                                    ("cancelled", "cancelled")):
            with self.subTest(conclusion=conclusion):
                github = FakeGitHub(pr.DISPATCH, runs=[run(conclusion=conclusion)])
                self.assertEqual(self.dispatch(github), verdict)
                self.assertEqual(github.dispatched, [])
        self.assertEqual(self.dispatch(FakeGitHub(pr.DISPATCH, runs=[run("stranger", "success")])), "dispatch requested")

    def test_unfinished_search_for_a_run_requests_none(self):
        # Every page is full, so the run of this head can be on a later one.
        github = FakeGitHub(pr.DISPATCH, runs=[dict(run(), display_title="Other")] * 100)
        with self.assertRaisesRegex(pr.Error, "incomplete dispatch history"):
            self.dispatch(github)
        self.assertEqual((github.dispatched, github.comments), ([], []))

    def test_only_a_ready_open_pr_at_this_head_is_dispatched(self):
        for name, fields, sha in (("Draft", dict(draft=True), SHA), ("closed", dict(state="closed"), SHA), ("moved", {}, MOVED)):
            with self.subTest(name):
                github = FakeGitHub(pr.DISPATCH)
                github.fields.update(fields)
                github.sha = sha
                with self.assertRaisesRegex(pr.Error, "expected current ready head"):
                    self.dispatch(github)
                self.assertEqual((github.dispatched, github.comments), ([], []))

    def test_missing_ready_event_is_awaited(self):
        github = FakeGitHub(pr.DISPATCH)
        github.latest_ready = lambda n: None
        with self.assertRaisesRegex(pr.Error, "retry dispatch"):
            self.dispatch(github)
        self.assertEqual((github.dispatched, github.comments), ([], []))

    def test_pr_taken_back_during_the_call_is_not_dispatched(self):
        for fields in (dict(draft=True), dict(state="closed")):
            with self.subTest(fields):
                github = FakeGitHub(pr.DISPATCH, comment=lambda g, fields=fields: g.fields.update(fields))
                with self.assertRaisesRegex(pr.Error, "ready head changed"):
                    self.dispatch(github)
                self.assertEqual(github.dispatched, [])

    def test_moved_head_is_not_dispatched(self):
        github = FakeGitHub(pr.DISPATCH, comment=move)
        with self.assertRaisesRegex(pr.Error, "ready head changed"):
            self.dispatch(github)
        self.assertEqual(github.dispatched, [])


class Report(unittest.TestCase):
    def test_designated_reviewer_completes_the_review(self):
        github = FakeGitHub(pr.REVIEW)
        github.report(1, 2, SHA, "review", "Clean")
        self.assertNotIn(pr.REVIEW, github.labelled)
        self.assertIn(pr.WATCH, github.labelled)
        self.assertIn(f"<!-- pr-factory review {SHA} -->", github.body)

    def test_implementer_cannot_review(self):
        github = FakeGitHub(pr.REVIEW)
        with self.assertRaisesRegex(pr.Error, "different, designated reviewer"):
            github.report(1, 1, SHA, "review", "Clean")
        self.assertIn(pr.REVIEW, github.labelled)
        self.assertNotIn("pr-factory review", github.body)

    def test_late_push_keeps_the_review_pending(self):
        for moment in ("record", "unlabel"):
            with self.subTest(moment=moment):
                github = FakeGitHub(pr.REVIEW, **{moment: move})
                with self.assertRaisesRegex(pr.Error, "changed during"):
                    github.report(1, 2, SHA, "review", "Clean")
                self.assertIn(pr.REVIEW, github.labelled)
                if moment == "record":
                    self.assertNotIn(pr.WATCH, github.labelled)

    def test_rework_during_the_review_keeps_it_pending(self):
        github = FakeGitHub(pr.REVIEW, unlabel=lambda github: github.fields.update(draft=True))
        with self.assertRaisesRegex(pr.Error, "changed during"):
            github.report(1, 2, SHA, "review", "Clean")
        self.assertIn(pr.REVIEW, github.labelled)

    def refused(self, github, slot, sha, kind):
        labels = set(github.labelled)
        with self.assertRaises(pr.Error):
            github.report(1, slot, sha, kind, "Clean")
        self.assertEqual(github.labelled, labels)
        self.assertNotIn(f"<!-- pr-factory {kind}", github.body)

    def test_outdated_or_finished_review_is_refused(self):
        self.refused(FakeGitHub(), 2, SHA, "review")
        self.refused(FakeGitHub(pr.REVIEW), 2, MOVED, "review")
        for fields in (dict(draft=True), dict(state="closed")):
            with self.subTest(fields):
                github = FakeGitHub(pr.REVIEW)
                github.fields.update(fields)
                self.refused(github, 2, SHA, "review")

    def test_merged_fix_is_verified_by_its_slot(self):
        merged = dict(state="closed", merged_at="2026-01-01T12:00:00Z")
        github = FakeGitHub(pr.REVIEW, pr.VERIFY)
        github.fields.update(merged)
        self.refused(github, 2, SHA, "verify")
        result = github.report(1, 1, SHA, "verify", "The failure is gone")
        self.assertIn(f"<!-- pr-factory verify {SHA} -->", github.body)
        # The review of a merged PR stays due.
        self.assertEqual(github.labelled & {pr.REVIEW, pr.VERIFY, pr.WATCH}, {pr.REVIEW})
        self.assertNotIn(pr.VERIFY, result["labels"])

    def test_fix_is_not_verified_before_it_is_merged(self):
        self.refused(FakeGitHub(pr.VERIFY), 1, SHA, "verify")
