import os
import unittest
from unittest.mock import patch

import pr

WAIT = "dependency:pending"


def draft(number, needs="", *labels):
    return dict(number=number, html_url=f"https://example.invalid/{number}", title="Change", state="open", draft=True,
                body=f"<!-- pr-factory deps={needs} -->\n", head=dict(sha="a" * 40, ref="pr-factory/change"),
                labels=[dict(name=x) for x in ("pr-factory", "slot:1", "P2", *labels)])


class FakeGitHub(pr.Factory):
    """Open Drafts and the merge state of every other PR, without a network."""

    def __init__(self, *drafts, closed=None):
        self.repo, self.base, self.active, self.finishing = "example/project", "main", (1,), False
        self.drafts, self.closed = {p["number"]: p for p in drafts}, closed or {}
        self.early, self.landed, self.read = {}, set(), []

    def ahead(self, suffixes):
        pass

    def opens(self, marked=True):
        return list(self.drafts.values())

    def pending(self, s):
        return []

    def get(self, n):
        return self.drafts[n]

    def merged(self, n):
        self.read.append(n)
        return self.closed[n]

    def labels(self, n, add=(), remove=()):
        p = self.drafts[n]
        names = ({x["name"] for x in p["labels"]} | set(add)) - set(remove)
        self.drafts[n] = dict(p, labels=[dict(name=x) for x in sorted(names)])

    def context(self, n, p=None):
        return {}

    def api(self, suffix, method="GET", payload=None):
        assert method == "GET"
        if suffix.startswith("/pulls?state=all"):
            return [dict(number=n, merged_at="2026-01-01T00:00:00Z" if done else None) for n, done in self.closed.items()
                    if n != 20]
        return dict(sha="b" * 40)


class Polls(unittest.TestCase):
    def setUp(self):
        for patcher in (patch.dict(os.environ, {"CLAUDE_CODE_REMOTE": "true"}), patch.object(pr, "git"),
                        patch.object(pr.discovery, "brief", side_effect=lambda *a: dict(action="discover"))):
            patcher.start()
            self.addCleanup(patcher.stop)


class Dependencies(Polls):
    def chosen(self, github):
        job = github.next(1)
        return job.get("number") if job["action"] == "implement" else job["action"]

    def test_draft_waits_for_an_open_or_unmerged_prerequisite(self):
        # The label can be missing, for example after an interrupted intake.
        for labels in ((), (WAIT,)):
            with self.subTest(labels=labels):
                self.assertEqual(self.chosen(FakeGitHub(draft(5, "3", *labels), closed={3: False})), "discover")
                self.assertEqual(self.chosen(FakeGitHub(draft(4, "5"), draft(5, "", *labels))),
                                 "discover" if labels else 5)

    def test_every_prerequisite_must_be_merged(self):
        self.assertEqual(self.chosen(FakeGitHub(draft(5, "2,3", WAIT), closed={2: True, 3: False})), "discover")

    def test_merged_prerequisite_releases_the_draft(self):
        github = FakeGitHub(draft(5, "3", WAIT), closed={3: True})
        self.assertEqual(self.chosen(github), 5)
        self.assertNotIn(WAIT, pr.tags(github.get(5)))

    def test_release_keeps_a_manual_hold(self):
        github = FakeGitHub(draft(5, "3", WAIT, "blocked"), closed={3: True})
        self.assertEqual(self.chosen(github), "discover")
        self.assertIn(WAIT, pr.tags(github.get(5)))

    def test_prerequisite_added_since_the_list_was_read_still_counts(self):
        listed = draft(5, "3", WAIT)
        github = FakeGitHub(draft(5, "3,4", WAIT), closed={3: True, 4: False})
        github.opens = lambda marked=True: [listed]
        self.assertEqual(self.chosen(github), "discover")
        self.assertIn(WAIT, pr.tags(github.get(5)))

    def test_incomplete_answer_is_no_merge_state(self):
        github = FakeGitHub(draft(5, "2,3"))
        found = dict(data=dict(repository=dict(p2=dict(merged=True), p3=None)))
        with patch.dict(os.environ, {"CLAUDE_CODE_REMOTE": "false"}), patch.object(pr, "request") as request:
            request.return_value = found
            self.assertEqual(github.dependency_snapshot(github.opens()), {5: False, 2: True, 3: False})
            request.return_value = dict(found, errors=[dict(message="Timeout")])
            with self.assertRaisesRegex(pr.Error, "incomplete"):
                github.dependency_snapshot(github.opens())

    def test_large_backlog_reads_one_page_and_only_older_prs_alone(self):
        closed = {20: True, 21: True, 22: False, 23: True, 24: True}
        github = FakeGitHub(*(draft(30 + n, str(n)) for n in closed), closed=closed)
        self.assertEqual({n: done for n, done in github.dependency_snapshot(github.opens()).items() if n < 30}, closed)
        self.assertEqual(github.read, [20])


class Poll(Polls):
    def test_pr_that_cannot_be_read_does_not_stop_other_work(self):
        github = FakeGitHub(draft(5), dict(draft(7), draft=False))
        with patch.object(github, "reconcile", side_effect=pr.Error("GitHub answered 502"), create=True):
            job = github.next(1)
        self.assertEqual((job["action"], job["number"]), ("implement", 5))
        self.assertEqual(job["attention"], [dict(number=7, error="GitHub answered 502")])

    def test_answers_read_ahead_end_with_the_poll(self):
        github = FakeGitHub(draft(5))
        github.early = {"/pulls/5": (0, {})}
        github.next(1)
        self.assertEqual(github.early, {})


if __name__ == "__main__":
    unittest.main()
