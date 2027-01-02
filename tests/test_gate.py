import unittest
from unittest.mock import patch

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
        path = suffix.split("?")[0]
        if path == "/actions/runs":
            return dict(workflow_runs=list(self.runs))
        if path.startswith("/actions/runs/") and path.endswith("/jobs"):
            return dict(jobs=list(self.jobs))
        if path == f"/commits/{SHA}/check-runs":
            return dict(check_runs=list(self.checks))
        if path == f"/commits/{SHA}/status":
            return dict(statuses=list(self.statuses))
        raise AssertionError(f"unexpected read {suffix}")


def pull(*labels):
    return dict(number=1, html_url="https://example.invalid/1", title="Change", state="open", draft=False,
                head=dict(sha=SHA), labels=[dict(name=x) for x in labels])


def status(state="success", at=AFTER, context=pr.STATIC):
    return dict(context=context, state=state, updated_at=at)


def workflow(conclusion="success", at=AFTER, number=10, sha=SHA, event="pull_request", state="completed"):
    return dict(id=number, workflow_id=1, name="project CI", event=event, head_sha=sha,
                status=state, conclusion=conclusion, created_at=at)


def job(conclusion="success", sha=SHA):
    return dict(run_id=10, head_sha=sha, status="completed", conclusion=conclusion)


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
        external = dict(id=1, app=dict(slug="external"), name="scan", status="completed", conclusion="failure")
        self.assertEqual(self.verdict(checks=[external], statuses=[status()]), "failed")

    def test_latest_run_of_a_workflow_counts(self):
        reads = dict(jobs=[job()])
        old, new = workflow("failure", number=9), workflow()
        self.assertEqual(self.verdict(runs=[old, new], **reads), "green")
        self.assertEqual(self.verdict(runs=[workflow(number=9), workflow("failure")], **reads), "failed")

    def test_project_workflow_needs_a_successful_job_on_this_head_since_ready(self):
        self.assertEqual(self.verdict(runs=[workflow()], jobs=[job()]), "green")
        for reads in (dict(runs=[workflow()], jobs=[]),
                      dict(runs=[workflow()], jobs=[job("skipped")]),
                      dict(runs=[workflow()], jobs=[job(sha="b" * 40)]),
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
