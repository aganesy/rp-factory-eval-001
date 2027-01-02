import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import pr

PULL = "repos/example/project/pulls/7"
NOW = 1_800_000_000


class Request(unittest.TestCase):
    """Replace only the gh process and the clock. Sleeping moves the clock."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder, self.clock, self.answer, self.calls = Path(folder.name), 100.0, "HTTP/2.0 200 OK\n\n{}", []
        for change in (patch.object(pr, "store", self.folder), patch.object(pr, "written", None),
                       patch.dict(pr.budget, clear=True), patch.dict(pr.spent, counted=0, free=0),
                       patch.dict(os.environ, {"CLAUDE_CODE_REMOTE": "true"}),
                       patch.object(pr.time, "monotonic", lambda: self.clock),
                       patch.object(pr.time, "time", lambda: NOW + self.clock),
                       patch.object(pr.time, "sleep", self.sleep), patch.object(pr.subprocess, "run", self.gh)):
            change.start()
            self.addCleanup(change.stop)

    def sleep(self, seconds):
        self.clock += seconds

    def gh(self, args, **options):
        self.calls.append((self.clock, args, options.get("input")))
        failed = not self.answer.startswith(("HTTP/2.0 2", "{"))
        return subprocess.CompletedProcess(args, int(failed), self.answer, "gh: rate limit" if failed else "")

    def test_write_sends_its_data_and_a_read_sends_none(self):
        pr.request(PULL, "PATCH", dict(title="Größe"))
        pr.request(PULL)
        (_, write, data), (_, read, nothing) = self.calls
        self.assertEqual(json.loads(data), dict(title="Größe"))
        self.assertEqual(write[write.index("--method") + 1], "PATCH")
        self.assertIn("--input", write)
        self.assertEqual(read[read.index("--method") + 1], "GET")
        self.assertNotIn("--input", read)
        self.assertFalse(nothing)

    def test_writes_keep_a_second_between_them_and_reads_do_not(self):
        pr.request(PULL, "PATCH", {})
        self.clock += 0.25
        pr.request(PULL)
        pr.request("graphql", "POST", dict(query="query {}"))
        pr.request(PULL, "PATCH", {})
        self.clock += 5
        pr.request(PULL, "PATCH", {})
        self.assertEqual([when for when, *_ in self.calls], [100, 100.25, 100.25, 101, 106])

    def test_only_an_unchanged_answer_is_free(self):
        self.answer = 'HTTP/2.0 200 OK\netag: "one"\n\n{}'
        pr.request(PULL)
        self.assertEqual(pr.spent, dict(counted=1, free=0))
        pr.request(PULL, "PATCH", {})
        self.answer = "HTTP/2.0 304 Not Modified\n\n"
        pr.request(PULL)
        self.assertEqual(pr.spent, dict(counted=2, free=1))

    def test_answer_without_content_is_none(self):
        self.answer = 'HTTP/2.0 204 No Content\netag: "one"\n\n'
        self.assertIsNone(pr.request(PULL))
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_only_the_budget_of_the_core_api_counts(self):
        for resource, remaining, expected in (("search", "3", {}), ("core", "unknown", {}), ("core", "3", dict(remaining=3, resets=9))):
            with self.subTest(resource=resource, remaining=remaining):
                self.answer = (f"HTTP/2.0 200 OK\nX-RateLimit-Resource: {resource}\nX-RateLimit-Remaining: {remaining}\n"
                               "X-RateLimit-Reset: 9\n\n{}")
                pr.request(PULL)
                self.assertEqual(pr.budget, expected)

    def test_local_session_checks_its_account_on_each_call(self):
        # The user can switch the account of gh at any time.
        self.answer = 'HTTP/2.0 200 OK\netag: "one"\n\n{"login": "operator"}'
        with patch.dict(os.environ, {"CLAUDE_CODE_REMOTE": "false"}):
            pr.request("user")
            os.utime(pr.cached("user"), (pr.time.time(), pr.time.time()))
            self.answer = 'HTTP/2.0 200 OK\netag: "two"\n\n{"login": "other"}'
            self.assertEqual(pr.request("user"), dict(login="other"))

    def test_requests_work_without_a_folder_for_answers(self):
        with patch.object(pr, "store", False):
            self.assertEqual(pr.request(PULL), {})
            self.assertEqual(pr.request(PULL, "PATCH", {}), {})
            self.assertEqual(pr.remember("fact", 1), 1)
            self.assertIsNone(pr.recall("fact"))

    def test_wait_for_new_items_starts_over_after_a_quiet_hour(self):
        waits = []
        for pause in (0, 0, 3700):
            self.clock += pause
            self.answer = 'HTTP/2.0 403 Forbidden\n\n{"message": "content creation"}'
            with self.assertRaises(pr.CreationLimited):
                pr.request("repos/example/project/pulls", "POST", {})
            waits.append(round(pr.creation_limit() - pr.time.time()))
            self.clock += waits[-1] + 1
        self.assertEqual(waits, [300, 600, 300])


if __name__ == "__main__":
    unittest.main()
