import unittest
from unittest.mock import patch

import pr

SHA, MOVED, TIP = "a" * 40, "b" * 40, "c" * 40
MERGE = ("PUT", "/pulls/7/merge")


class GitHub(pr.Factory):
    """One PR of slot 2, green unless `ci` says otherwise.

    `later` changes it between the CI queries and the merge request.
    """

    def __init__(self, later=None, ready=(1, 1), shared=(), refusals=(), ci="green", **fields):
        self.base, self.active, self.ticket = "main", (1, 2, 3, 4, 5), None
        self.current = dict(dict(number=7, html_url="pull/7", title="Change", state="open", draft=False, body="",
                                 mergeable=True, mergeable_state="clean", head=dict(sha=SHA, ref="pr-factory/change"),
                                 labels=self.named("slot:2", "P2")), **fields)
        self.later, self.ready, self.shared = later or {}, list(ready), list(shared)
        self.refusals, self.info, self.writes, self.merged_answer = list(refusals), {}, [], True
        self.ci = ci

    @staticmethod
    def named(*labels):
        return [dict(name=x) for x in labels]

    def get(self, n):
        return self.current

    def ahead(self, suffixes):
        pass

    def evidence(self, p):
        return []

    def gate(self, p):
        return dict(ci=self.ci, checks=[pr.STATIC], ready_id=self.ready.pop(0), **pr.summary(p))

    def latest_ready(self, n):
        return dict(id=self.ready.pop(0), created_at="2026-01-01T00:00:00Z")

    def changed_since(self, p, since, tested=None):
        self.current = dict(self.current, **self.later)
        self.compared = since, tested
        return [] if tested == TIP else self.shared, TIP

    def api(self, suffix, method="GET", payload=None):
        if method == "GET":
            return self.info
        self.writes.append((method, suffix, payload))
        if self.refusals:
            raise self.refusals.pop(0)
        return dict(merged=self.merged_answer, sha=TIP)


class Merge(unittest.TestCase):
    def setUp(self):
        sleep = patch.object(pr.time, "sleep")
        sleep.start()
        self.addCleanup(sleep.stop)

    def refused(self, github, message, slot=2, **options):
        with self.assertRaisesRegex(pr.Error, message):
            github.merge(7, slot, SHA, **options)
        self.assertEqual(github.writes, [])

    def test_green_pr_is_merged_at_the_checked_head(self):
        github = GitHub()
        self.assertTrue(github.merge(7, 2, SHA)["merged"])
        self.assertEqual(github.writes, [(*MERGE, dict(sha=SHA, merge_method="squash"))])

    def test_only_the_assigned_slot_merges_the_expected_head(self):
        self.refused(GitHub(), "expected your assigned", slot=3)
        self.refused(GitHub(head=dict(sha=MOVED, ref="pr-factory/change")), "expected your assigned")
        self.refused(GitHub(draft=True), "expected your assigned")

    def test_only_green_checks_allow_a_merge(self):
        for ci in ("failed", "pending", "no CI evidence"):
            with self.subTest(ci=ci):
                self.refused(GitHub(ci=ci), f"not mergeable: {ci}")

    def test_pr_on_hold_closed_or_in_conflict_is_refused_at_once(self):
        for fields, message in ((dict(labels=GitHub.named("slot:2", "P2", "blocked")), "closed or on hold"),
                                (dict(labels=GitHub.named("slot:2", "P2", "merge:refused")), "closed or on hold"),
                                (dict(state="closed"), "closed or on hold"),
                                (dict(mergeable=False), "not mergeable: conflict")):
            with self.subTest(fields=fields):
                self.refused(GitHub(**fields), message)

    def test_change_during_the_ci_queries_stops_the_merge(self):
        for later in (dict(labels=GitHub.named("slot:2", "P2", "merge:refused")),
                      dict(labels=GitHub.named("slot:2", "P2", "blocked")),
                      dict(labels=GitHub.named("slot:2", "P2", pr.DISPATCH)),
                      dict(labels=GitHub.named("slot:3", "P2")), dict(draft=True), dict(state="closed"),
                      dict(head=dict(sha=MOVED, ref="pr-factory/change"))):
            with self.subTest(later=later):
                self.refused(GitHub(later), "PR changed or is on hold")

    def test_conflict_that_appears_late_stops_the_merge(self):
        for later in (dict(mergeable=False), dict(mergeable_state="blocked"), dict(mergeable_state="behind")):
            with self.subTest(later=later):
                self.refused(GitHub(later), "conflict or branch rules")

    def test_new_ready_event_needs_new_checks(self):
        self.refused(GitHub(ready=(1, 2)), "Ready event changed")

    def test_files_changed_on_the_base_need_a_test_first(self):
        self.refused(GitHub(shared=["app.py"]), f"changed files of this PR.*app.py.*--tested {TIP}")

    def test_changes_are_compared_since_the_checks_or_the_tested_commit(self):
        for tested in (None, TIP):
            with self.subTest(tested=tested):
                github = GitHub(shared=["app.py"] if tested else [])
                self.assertTrue(github.merge(7, 2, SHA, tested=tested)["merged"])
                self.assertEqual(github.compared, ("2026-01-01T00:00:00Z", tested))

    def test_disabled_method_is_not_used(self):
        github = GitHub()
        github.info = dict(allow_squash_merge=False, allow_merge_commit=False, allow_rebase_merge=True)
        self.refused(github, "does not allow this merge method", method="squash")
        github.ready = [1, 1]
        github.merge(7, 2, SHA)
        self.assertEqual(github.writes[0][2]["merge_method"], "rebase")

    def test_only_a_moving_base_is_retried(self):
        github = GitHub(refusals=[pr.Error("HTTP 405")])
        self.assertTrue(github.merge(7, 2, SHA)["merged"])
        self.assertEqual(len(github.writes), 2)
        for refusals, calls in (([pr.Error("HTTP 403")], 1), ([pr.RateLimited("HTTP 405")], 1),
                                ([pr.Error("HTTP 405")] * 3, 3)):
            with self.subTest(refusals=refusals):
                github = GitHub(refusals=refusals)
                with self.assertRaises(pr.Error):
                    github.merge(7, 2, SHA)
                self.assertEqual(len(github.writes), calls)

    def test_stopped_run_or_lost_slot_cannot_merge(self):
        stopped = ValueError("session stopped or unexpected coordination PR")
        for answer, message in ((stopped, "session stopped"), ([[1, 2]], "roster changed")):
            with self.subTest(message=message):
                github = GitHub()
                github.ticket = "ticket"
                with patch.object(pr.sessions, "check_in", side_effect=answer):
                    with self.assertRaisesRegex((ValueError, pr.Error), message):
                        github.merge(7, 2, SHA)
                self.assertEqual(github.writes, [])

    def test_run_stopped_between_two_attempts_ends_the_retry(self):
        github = GitHub(refusals=[pr.Error("HTTP 405")])
        github.ticket = "ticket"
        with patch.object(pr.sessions, "check_in", side_effect=[[1, 2, 3, 4, 5], ValueError("session stopped")]):
            with self.assertRaisesRegex(ValueError, "session stopped"):
                github.merge(7, 2, SHA)
        self.assertEqual(len(github.writes), 1)

    def test_new_slots_do_not_stop_a_merge(self):
        github = GitHub()
        github.ticket = "ticket"
        with patch.object(pr.sessions, "check_in", return_value=[1, 2, 3, 4, 5, 6]) as check_in:
            self.assertTrue(github.merge(7, 2, SHA)["merged"])
        check_in.assert_called_once_with(github, "ticket")

    def test_unconfirmed_answer_is_not_a_merge(self):
        github = GitHub()
        github.merged_answer = False
        with self.assertRaisesRegex(pr.Error, "merge not confirmed"):
            github.merge(7, 2, SHA)
