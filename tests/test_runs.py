import re
import unittest
from urllib.parse import parse_qs, urlsplit

import monitor

LO = monitor.epoch("2026-01-02T12:00:00Z")
HI = monitor.epoch("2026-01-02T13:00:00Z")


def run(number, conclusion="failure", created="2026-01-02T12:17:00Z", updated="2026-01-02T12:30:00Z",
        path="pr-factory-hourly.yml", **fields):
    return dict(dict(id=number, name="tests", head_branch="main", head_sha="a" * 40, event="schedule",
                     path=".github/workflows/" + path, html_url=f"https://example.invalid/{number}",
                     conclusion=conclusion, created_at=created, updated_at=updated), **fields)


class FakeGitHub:
    """Answer run queries like GitHub: filter by creation time, newest first, at most 1,000 results."""
    base = "main"

    def __init__(self, *runs):
        self.runs = sorted(runs, key=lambda r: r["created_at"], reverse=True)

    def api(self, suffix):
        single = re.fullmatch(r"/actions/runs/(\d+)", suffix)
        if single:
            return next(r for r in self.runs if r["id"] == int(single[1]))
        query = {k: v[0] for k, v in parse_qs(urlsplit(suffix).query).items()}
        lo, hi = query["created"].split("..")
        found = [r for r in self.runs if lo <= r["created_at"] <= hi]
        start = (int(query["page"]) - 1) * 100
        return dict(total_count=len(found), workflow_runs=found[:1000][start:start + 100])


def scan(*runs, follow=(), scheduled=False, lo=LO, hi=HI):
    return monitor.executions(FakeGitHub(*runs), lo, hi, follow, scheduled)


def ids(records):
    return sorted(r["id"] for r in records)


class Executions(unittest.TestCase):
    def test_every_unsuccessful_conclusion_is_a_failure(self):
        bad = ("failure", "cancelled", "timed_out", "startup_failure", "action_required")
        good = ("success", "skipped", "neutral")
        runs = [run(i, c) for i, c in enumerate(bad + good, 1)]
        self.assertEqual(ids(scan(*runs)["failed_runs"]), [1, 2, 3, 4, 5])

    def test_run_that_started_long_before_the_window_is_found(self):
        self.assertEqual(ids(scan(run(1, created="2026-01-01T00:17:00Z"))["failed_runs"]), [1])

    def test_failure_outside_the_window_is_reported_only_when_followed(self):
        early = run(1, created="2026-01-02T10:17:00Z", updated="2026-01-02T10:30:00Z")
        self.assertEqual(scan(early)["failed_runs"], [])
        self.assertEqual(ids(scan(early, follow=[1])["failed_runs"]), [1])

    def test_unfinished_run_is_followed(self):
        result = scan(run(1, None))
        self.assertEqual((ids(result["follow"]), result["failed_runs"]), ([1], []))

    def test_static_runs_and_other_branches_are_ignored(self):
        result = scan(run(1, path=monitor.STATIC), run(2, head_branch="topic"))
        self.assertEqual(result["failed_runs"], [])

    def test_attempts_of_a_run_have_distinct_keys(self):
        keys = {scan(run(1, run_attempt=n))["failed_runs"][0]["key"] for n in (1, 2)}
        self.assertEqual(len(keys), 2)

    def test_more_runs_than_one_query_returns(self):
        runs = [run(i, created=monitor.iso(LO + i % 3000)) for i in range(1, 1202)]
        self.assertEqual(ids(scan(*runs)["failed_runs"]), list(range(1, 1202)))


class Schedule(unittest.TestCase):
    def missing(self, *runs, **window):
        return [(x["path"], x["scheduled"]) for x in scan(*runs, scheduled=True, **window)["check_missing"]]

    def test_hourly_run_is_expected_half_an_hour_after_its_schedule(self):
        due = [("pr-factory-hourly.yml", "2026-01-02T12:17:00Z")]
        self.assertEqual(self.missing(), due)
        self.assertEqual(self.missing(run(1, "success", event="workflow_dispatch")), due)
        self.assertEqual(self.missing(run(1, "success", created="2026-01-02T12:25:00Z")), [])
        self.assertEqual(self.missing(hi=LO + 46 * 60), [])

    def test_daily_suite_replaces_the_hourly_run(self):
        window = dict(lo=monitor.epoch("2026-01-02T17:30:00Z"), hi=monitor.epoch("2026-01-02T18:00:00Z"))
        self.assertEqual(self.missing(**window), [("pr-factory-tests.yml", "2026-01-02T17:17:00Z")])


if __name__ == "__main__":
    unittest.main()
