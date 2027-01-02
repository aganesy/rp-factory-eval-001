from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import pr

NOW = 1_800_000_000
PULLS, MERGE = "repos/example/project/pulls", "repos/example/project/pulls/7/merge"


class RateLimit(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.now, self.calls, self.answer = NOW, 0, (0, "HTTP/2.0 200 OK\n\n{}", "")
        for target, name, value in ((pr, "store", Path(folder.name)), (pr, "written", None),
                                    (pr.time, "time", lambda: self.now), (pr.time, "sleep", lambda seconds: None),
                                    (pr.subprocess, "run", self.gh)):
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def gh(self, args, **options):
        self.assertEqual(args[:2], ("gh", "api"))
        self.calls += 1
        code, stdout, stderr = self.answer
        return subprocess.CompletedProcess(args, code, stdout, stderr)

    def limited(self, status, *headers, body="{}", message="gh: failed"):
        self.answer = 1, "\n".join((f"HTTP/2.0 {status}", *headers)) + "\n\n" + body, message

    def refused(self, path, method="GET", kind=pr.RateLimited):
        with self.assertRaises(kind):
            pr.request(path, method, {} if method != "GET" else None)

    def test_resume_time_follows_the_headers(self):
        for headers, wait in ((("Retry-After: 120",), 121),
                              (("X-RateLimit-Remaining: 0", f"X-RateLimit-Reset: {NOW + 900}"), 901),
                              (("X-RateLimit-Remaining: 0", f"X-RateLimit-Reset: {NOW + 900}", "Retry-After: 30"), 901),
                              ((), 60)):
            with self.subTest(headers=headers):
                self.limited("429 Too Many Requests", *headers)
                with self.assertRaises(pr.RateLimited) as caught:
                    pr.run("gh", "api", "user")
                self.assertEqual(caught.exception.until, NOW + wait)

    def test_short_limit_does_not_wait_for_the_hourly_reset(self):
        left = "X-RateLimit-Remaining: 4000", f"X-RateLimit-Reset: {NOW + 3000}"
        for headers, message, wait in ((left, "gh: You have exceeded a secondary rate limit", 60),
                                       ((*left, "Retry-After: 120"), "gh: failed", 121)):
            with self.subTest(wait=wait):
                self.limited("403 Forbidden", *headers, message=message)
                with self.assertRaises(pr.RateLimited) as caught:
                    pr.run("gh", "api", "user")
                self.assertEqual(caught.exception.until, NOW + wait)

    def test_ordinary_refusal_is_no_rate_limit(self):
        self.limited("403 Forbidden", "X-RateLimit-Remaining: 4000", f"X-RateLimit-Reset: {NOW + 900}")
        with self.assertRaises(pr.Error) as caught:
            pr.request(PULLS)
        self.assertNotIsInstance(caught.exception, pr.RateLimited)
        self.answer = 0, "HTTP/2.0 200 OK\n\n[]", ""
        self.assertEqual(pr.request(PULLS), [])

    def test_exhausted_api_is_not_asked_again_before_the_reset(self):
        self.limited("403 Forbidden", "X-RateLimit-Remaining: 0", f"X-RateLimit-Reset: {NOW + 900}")
        self.refused(PULLS)
        self.answer = 0, "HTTP/2.0 200 OK\n\n[]", ""
        self.now = NOW + 899
        self.refused(MERGE, "PUT")
        self.assertEqual(self.calls, 1)
        self.now = NOW + 902
        self.assertEqual(pr.request(PULLS), [])

    def test_creation_limit_stops_new_items_but_not_merges(self):
        self.limited("403 Forbidden", body='{"message":"You have exceeded a secondary rate limit for content creation"}',
                     message="gh: rate limit")
        self.refused(PULLS, "POST", pr.CreationLimited)
        self.answer = 0, 'HTTP/2.0 200 OK\n\n{"merged": true}', ""
        self.refused("repos/example/project/issues/7/comments", "POST", pr.CreationLimited)
        self.assertEqual(self.calls, 1)
        self.assertIn("creation", pr.capacity())
        self.assertEqual(pr.request(MERGE, "PUT", {}), {"merged": True})
        # Claims and holds add labels with POST. They are no new items.
        self.answer = 0, "HTTP/2.0 200 OK\n\n[]", ""
        self.assertEqual(pr.request("repos/example/project/issues/7/labels", "POST", {}), [])

    def test_few_remaining_requests_are_announced_with_their_reset(self):
        for remaining, expected in ((1499, dict(remaining=1499, resets=pr.monitor.iso(NOW + 900))), (1500, None)):
            with self.subTest(remaining), patch.dict(pr.budget, clear=True):
                self.answer = 0, (f"HTTP/2.0 200 OK\nX-RateLimit-Resource: core\nX-RateLimit-Remaining: {remaining}\n"
                                  f"X-RateLimit-Reset: {NOW + 900}\n\n{{}}"), ""
                pr.request(PULLS)
                found = pr.capacity().get("api")
                self.assertEqual(found and {k: found[k] for k in ("remaining", "resets")}, expected)

    def test_repeated_creation_limits_wait_longer(self):
        self.limited("403 Forbidden", body='{"message":"content creation"}', message="gh: rate limit")
        waits = []
        for _ in range(5):
            self.refused(PULLS, "POST", pr.CreationLimited)
            until = pr.creation_limit()
            waits.append(until - self.now)
            self.now = until + 1
        self.assertEqual(waits, [300, 600, 1200, 1800, 1800])


if __name__ == "__main__":
    unittest.main()
