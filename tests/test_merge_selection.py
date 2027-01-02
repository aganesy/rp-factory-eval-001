import unittest
from unittest.mock import patch

import pr

SHA, MOVED = "a" * 40, "b" * 40


def pull(number, *labels, **fields):
    return dict(dict(number=number, html_url=f"pull/{number}", title="Change", state="open", draft=False, merged_at=None,
                     body="<!-- pr-factory deps= -->\nText", head=dict(sha=SHA, ref=f"pr-factory/change-{number}"),
                     labels=[dict(name=x) for x in (pr.MARK, "P2", *labels)]), **fields)


class GitHub(pr.Factory):
    """`checks` maps a PR to the verdict on its checks, `runs` to the state of its dispatched run."""

    def __init__(self, *pulls, checks=None, runs=None, merged=()):
        self.repo, self.base, self.active, self.finishing = "example/project", "main", (1, 2), False
        self.pulls, self.checks, self.runs, self.merged = pulls, checks or {}, runs or {}, merged
        self.early, self.landed, self.asked = {}, set(), []

    def ahead(self, suffixes):
        pass

    def opens(self, marked=True):
        return list(self.pulls)

    def pending(self, s):
        return list(self.merged)

    def reconcile(self, p):
        ci = self.runs.get(p["number"])
        if isinstance(ci, Exception):
            raise ci
        return p, dict(ci=ci, **pr.summary(p)) if ci else None

    def mergeable(self, p, settle=True, fresh=False):
        self.asked.append((p["number"], settle))
        return dict(ci=self.checks.get(p["number"], "green"), checks=["pr-factory/static"], **pr.summary(p))

    def context(self, n, p=None):
        return {}

    def api(self, suffix, method="GET", payload=None):
        return dict(sha=SHA)


class Selection(unittest.TestCase):
    """Which Ready PR `next` tells a worker to merge."""

    def next(self, github, **options):
        with patch.object(pr, "git"), patch.object(pr.discovery, "brief", return_value=dict(action="discover")):
            return github.next(1, **options)

    def test_only_a_green_pr_is_offered_and_the_others_are_explained(self):
        job = self.next(GitHub(pull(1, "slot:1"), pull(2, "slot:1"), pull(3, "slot:1"), pull(4, "slot:1"),
                               checks={1: "failed", 2: "pending", 4: "conflict"}))
        self.assertEqual((job["action"], job["number"]), ("merge", 3))
        self.assertEqual([(x["number"], x["ci"]) for x in job["attention"]], [(1, "failed"), (4, "conflict")])
        self.assertEqual(job["waiting_for_ci"], [dict(number=2, checks=["pr-factory/static"])])

    def test_quiet_queue_reports_nothing(self):
        job = self.next(GitHub())
        self.assertEqual(job["action"], "discover")
        self.assertNotIn("attention", job)
        self.assertNotIn("waiting_for_ci", job)

    def test_first_green_pr_is_offered_and_only_it_waits_for_the_merge_state(self):
        github = GitHub(pull(1, "slot:1"), pull(2, "slot:1"))
        self.assertEqual(self.next(github)["number"], 1)
        self.assertEqual(github.asked, [(1, True), (2, False)])

    def test_pr_that_may_not_merge_is_not_even_checked(self):
        for name, p, options in (("held", pull(1, "slot:1", pr.BLOCK), {}), ("refused", pull(1, "slot:1", pr.REFUSED), {}),
                                 ("skipped", pull(1, "slot:1"), dict(skip=(1,))), ("other slot", pull(1, "slot:2"), {}),
                                 ("Draft", pull(1, "slot:1", draft=True, labels=[]), {})):
            with self.subTest(name):
                github = GitHub(p)
                self.assertNotEqual(self.next(github, **options)["action"], "merge")
                self.assertEqual(github.asked, [])
        merged = GitHub(merged=[pull(1, "slot:1", state="closed", merged_at="2026-01-01T12:00:00Z")])
        self.assertNotEqual(self.next(merged)["action"], "merge")

    def test_dispatched_run_must_be_over_before_the_checks_are_read(self):
        for run, action in ((None, "discover"), ("failed", "discover"), ("check delivery", "discover"), ("check merge", "merge")):
            with self.subTest(run=run):
                github = GitHub(pull(1, "slot:1", pr.DISPATCH), runs={1: run})
                job = self.next(github)
                self.assertEqual(job["action"], action)
                self.assertEqual([x["ci"] for x in job.get("attention", [])], [run] if run and action == "discover" else [])

    def test_unreadable_pr_does_not_hide_the_others(self):
        job = self.next(GitHub(pull(1, "slot:1"), pull(2, "slot:1"), runs={1: pr.Error("HTTP 502")}))
        self.assertEqual((job["action"], job["number"]), ("merge", 2))
        self.assertEqual(job["attention"], [dict(number=1, error="HTTP 502")])

    def test_rate_limit_ends_the_call(self):
        with self.assertRaises(pr.RateLimited):
            self.next(GitHub(pull(1, "slot:1"), runs={1: pr.RateLimited("limit")}))


class State(pr.Factory):
    """One PR whose reads return `states` in turn. The last one repeats."""

    def __init__(self, *states, ci="green", checks=("ci",)):
        self.states, self.ci, self.checks, self.reads, self.gates = list(states), ci, list(checks), 0, 0

    def get(self, n):
        self.reads += 1
        state = self.states.pop(0) if len(self.states) > 1 else self.states[0]
        return pull(1, "slot:1", **state)

    def gate(self, p):
        self.gates += 1
        return dict(ci=self.ci, checks=self.checks, ready_id=7, **pr.summary(p))


class MergeState(unittest.TestCase):
    """What GitHub's merge state adds to green checks."""

    def setUp(self):
        sleep = patch.object(pr.time, "sleep")
        self.sleep = sleep.start()
        self.addCleanup(sleep.stop)

    def verdict(self, github, p=None, **options):
        found = github.mergeable(p or pull(1, "slot:1"), **options)
        return found and found["ci"]

    def test_green_checks_need_a_pr_without_conflict_or_rule(self):
        for state, ci in ((dict(mergeable=True), "green"), (dict(mergeable=False), "conflict"),
                          (dict(mergeable=True, mergeable_state="blocked"), "held by branch rules"),
                          (dict(mergeable=True, mergeable_state="behind"), "held by branch rules"),
                          (dict(mergeable=True, mergeable_state="unstable"), "green")):
            with self.subTest(state=state):
                self.assertEqual(self.verdict(State(state)), ci)

    def test_unknown_merge_state_is_awaited_only_on_request(self):
        github = State({}, {}, dict(mergeable=True))
        self.assertEqual(self.verdict(github), "green")
        self.assertEqual(self.sleep.call_count, 1)
        self.sleep.reset_mock()
        self.assertIn("still computes", self.verdict(State({}), settle=False))
        self.sleep.assert_not_called()
        self.assertIn("still computes", self.verdict(State({})))
        self.assertEqual(self.sleep.call_count, 3)

    def test_conflict_found_while_waiting_is_reported(self):
        self.assertEqual(self.verdict(State({}, dict(mergeable=False))), "conflict")

    def test_unfinished_checks_are_reported_before_rules_and_merge_state(self):
        for ci in ("failed", "pending"):
            for state in ({}, dict(mergeable=True, mergeable_state="blocked")):
                with self.subTest(ci=ci, state=state):
                    self.assertEqual(self.verdict(State(state, ci=ci, checks=())), ci)
        self.sleep.assert_not_called()

    def test_pushed_head_is_awaited(self):
        github = State({}, {}, dict(head=dict(sha=MOVED, ref="pr-factory/change-1")))
        github.early = {}
        self.assertEqual(pr.head(github.settle(1, SHA)), MOVED)
        self.assertEqual(github.reads, 3)
        # The caller's guard then judges the old head.
        self.assertIsNone(State({}).settle(1, SHA))

    def test_wait_ends_when_the_pr_closes(self):
        self.verdict(State({}, dict(state="closed")))
        self.sleep.assert_not_called()

    def test_running_checks_cost_no_read_of_the_pr(self):
        github = State(dict(mergeable=False), ci="pending")
        self.assertEqual(self.verdict(github), "pending")
        self.assertEqual(github.reads, 0)
        # Without any check a conflict can be the reason that none started.
        self.assertEqual(self.verdict(State(dict(mergeable=False), ci="pending", checks=())), "conflict")

    def test_moved_head_is_judged_again(self):
        github = State(dict(mergeable=True, head=dict(sha=MOVED, ref="pr-factory/change-1")))
        self.assertEqual(github.mergeable(pull(1, "slot:1"))["sha"], MOVED)
        self.assertEqual(github.gates, 2)
        with self.assertRaisesRegex(pr.Error, "head changed"):
            State({}, dict(mergeable=True, head=dict(sha=MOVED, ref="pr-factory/change-1"))).mergeable(pull(1, "slot:1"))

    def test_pr_that_cannot_merge_gets_no_verdict(self):
        for fields in (dict(state="closed"), dict(draft=True), dict(labels=[dict(name=pr.REFUSED)])):
            for fresh in (False, True):
                with self.subTest(fields=fields, fresh=fresh):
                    github = State(dict(fields, mergeable=True))
                    self.assertIsNone(self.verdict(github, pull(1, "slot:1", **fields), fresh=fresh))
                    self.assertEqual(github.gates, 0)


if __name__ == "__main__":
    unittest.main()
