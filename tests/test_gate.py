import unittest
from unittest.mock import patch
from urllib.parse import parse_qs

import pr

SHA = "a" * 40
READY = "2026-01-01T12:00:00Z"
BEFORE = "2026-01-01T11:59:59Z"
AFTER = "2026-01-01T12:05:00Z"
NOW = pr.monitor.epoch("2026-01-01T13:00:00Z")


class FakeGitHub(pr.Factory):
    """Serve the reads of the merge gate without a network, a token or a session."""

    def __init__(self, runs=(), jobs=(), checks=(), statuses=(), ready=READY):
        self.repo = "example/project"
        self.runs, self.jobs, self.checks, self.statuses = runs, jobs, checks, statuses
        self.ready_at = ready

    def ahead(self, suffixes):
        pass

    def latest_ready(self, n):
        return dict(id=7, event="ready_for_review", created_at=self.ready_at) if self.ready_at else None

    def api(self, suffix, method="GET", payload=None):
        assert method == "GET", "the gate must not write"
        path, _, query = suffix.partition("?")
        query = parse_qs(query)
        size = int(query["per_page"][0])
        start = (int(query["page"][0]) - 1) * size

        def page(items):
            return list(items)[start:start + size]
        if path == "/actions/runs":
            return dict(workflow_runs=page(self.runs))
        if path.startswith("/actions/runs/") and path.endswith("/jobs"):
            return dict(jobs=page(self.jobs))
        if path == f"/commits/{SHA}/check-runs":
            return dict(check_runs=page(self.checks))
        if path == f"/commits/{SHA}/status":
            return dict(statuses=page(self.statuses))
        raise AssertionError(f"unexpected read {suffix}")


def pull(*labels):
    return dict(number=1, html_url="https://example.invalid/1", title="Change", state="open", draft=False,
                head=dict(sha=SHA), labels=[dict(name=x) for x in labels])


def status(state="success", at=AFTER, context=pr.STATIC):
    return dict(context=context, state=state, updated_at=at)


def workflow(conclusion="success", at=AFTER, number=10, sha=SHA, event="pull_request", state="completed"):
    return dict(id=number, workflow_id=1, name="project CI", event=event, head_sha=sha,
                status=state, conclusion=conclusion, created_at=at)


def job(conclusion="success", sha=SHA, run=10):
    return dict(run_id=run, head_sha=sha, status="completed", conclusion=conclusion)


def external(conclusion="success", number=1, name="scan", app="external"):
    return dict(id=number, app=dict(slug=app), name=name, status="completed", conclusion=conclusion)


class Gate(unittest.TestCase):
    def verdict(self, *labels, now=NOW, **reads):
        with patch.object(pr.time, "time", return_value=now):
            return FakeGitHub(**reads).gate(pull(*labels))["ci"]

    def test_static_status_since_ready_passes(self):
        self.assertEqual(self.verdict(pr.DISPATCH, statuses=[status()]), "green")

    def test_static_status_from_before_ready_does_not_pass(self):
        self.assertEqual(self.verdict(pr.DISPATCH, statuses=[status(at=BEFORE)]), "pending")
        self.assertEqual(self.verdict(statuses=[status(at=BEFORE)]), "no CI evidence")

    def test_unrelated_status_is_no_evidence(self):
        self.assertEqual(self.verdict(statuses=[status(context="preview")]), "no CI evidence")

    def test_failed_or_running_checks_override_a_passed_status(self):
        self.assertEqual(self.verdict(statuses=[status(), status("failure", context="lint")]), "failed")
        self.assertEqual(self.verdict(statuses=[status(), status("pending", context="lint")]), "pending")
        self.assertEqual(self.verdict(runs=[workflow("failure")], statuses=[status()]), "failed")
        self.assertEqual(self.verdict(runs=[workflow(None, state="in_progress")], statuses=[status()]), "pending")
        self.assertEqual(self.verdict(checks=[external("failure")], statuses=[status()]), "failed")

    def test_only_known_harmless_results_pass(self):
        for conclusion in ("success", "skipped", "neutral"):
            with self.subTest(conclusion):
                self.assertEqual(self.verdict(checks=[external(conclusion)], statuses=[status()]), "green")
        for conclusion in ("failure", "cancelled", "timed_out", "action_required", "startup_failure", "stale", None):
            with self.subTest(conclusion):
                self.assertEqual(self.verdict(checks=[external(conclusion)], statuses=[status()]), "failed")
                self.assertEqual(self.verdict(runs=[workflow(conclusion)], statuses=[status()]), "failed")

    def test_events_of_one_workflow_are_judged_separately(self):
        runs = [workflow("failure", number=10), workflow(number=11, event="push")]
        self.assertEqual(self.verdict(runs=runs, jobs=[job()]), "failed")

    def test_actions_jobs_are_judged_through_their_latest_run(self):
        # The failed job of an earlier attempt stays listed after a successful repetition.
        checks = [external("failure", app="github-actions")]
        self.assertEqual(self.verdict(runs=[workflow()], jobs=[job()], checks=checks), "green")

    def test_incomplete_lists_give_no_verdict(self):
        for reads in (dict(runs=[dict(workflow(), workflow_id=i) for i in range(1000)]),
                      dict(checks=[external(number=i + 1, name=f"scan {i}") for i in range(1000)])):
            with self.subTest(list(reads)), self.assertRaisesRegex(pr.Error, "too many checks"):
                self.verdict(statuses=[status()], **reads)

    def test_checks_count_from_the_last_ready_event(self):
        github = FakeGitHub()
        events = [dict(id=5, event="ready_for_review"), dict(id=8, event="ready_for_review"), dict(id=9, event="labeled"),
                  dict(id=6, event="convert_to_draft")]
        for listing, last in ((events, 8), (events[::-1], 8), (events[2:], None)):
            with self.subTest(listing), patch.object(github, "pages", return_value=listing) as pages:
                found = pr.Factory.latest_ready(github, 1)
                self.assertEqual(found and found["id"], last)
                pages.assert_called_once_with("/issues/1/events")

    def test_latest_run_of_a_workflow_counts(self):
        reads = dict(jobs=[job()])
        old, new = workflow("failure", number=9), workflow()
        self.assertEqual(self.verdict(runs=[old, new], **reads), "green")
        self.assertEqual(self.verdict(runs=[workflow(number=9), workflow("failure")], **reads), "failed")

    def test_newest_result_counts_in_any_listing_order(self):
        # GitHub lists the newest run first. The gate must compare IDs, not positions.
        for conclusion, verdict in (("failure", "failed"), ("success", "green")):
            other = "success" if conclusion == "failure" else "failure"
            runs = [workflow(conclusion, number=10), workflow(other, number=9)]
            checks = [external(conclusion, number=10), external(other, number=9)]
            for turn in (1, -1):
                with self.subTest(newest=conclusion, turn=turn):
                    self.assertEqual(self.verdict(runs=runs[::turn], jobs=[job()]), verdict)
                    self.assertEqual(self.verdict(checks=checks[::turn], statuses=[status()]), verdict)

    def test_results_after_a_full_page_count(self):
        passed = [status()]
        runs = [dict(workflow(number=i + 100), workflow_id=i) for i in range(100)]
        self.assertEqual(self.verdict(runs=runs + [dict(workflow("failure"), workflow_id=100)], statuses=passed), "failed")
        checks = [external(number=i + 1, name=f"scan {i}") for i in range(100)]
        self.assertEqual(self.verdict(checks=checks + [external("failure", number=101)], statuses=passed), "failed")
        statuses = [status(context=f"scan {i}") for i in range(100)]
        self.assertEqual(self.verdict(statuses=statuses + [status("failure", context="last")]), "failed")
        self.assertEqual(self.verdict(pr.DISPATCH, statuses=statuses + passed), "green")

    def test_project_workflow_needs_a_successful_job_on_this_head_since_ready(self):
        self.assertEqual(self.verdict(runs=[workflow()], jobs=[job()]), "green")
        for reads in (dict(runs=[workflow()], jobs=[]),
                      dict(runs=[workflow()], jobs=[job("skipped")]),
                      dict(runs=[workflow()], jobs=[job(sha="b" * 40)]),
                      dict(runs=[workflow()], jobs=[job(run=9)]),
                      dict(runs=[workflow("skipped")], jobs=[job()]),
                      dict(runs=[workflow(at=BEFORE)], jobs=[job()]),
                      dict(runs=[workflow(event="schedule")], jobs=[job()])):
            with self.subTest(reads):
                self.assertEqual(self.verdict(**reads), "no CI evidence")

    def test_missing_or_recent_ready_event_waits(self):
        self.assertEqual(self.verdict(ready=None, statuses=[status()]), "pending")
        self.assertEqual(self.verdict(now=pr.monitor.epoch(READY) + 30, statuses=[status()]), "pending")


if __name__ == "__main__":
    unittest.main()
