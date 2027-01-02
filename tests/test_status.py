import unittest
from unittest.mock import patch

import pr

NOW = pr.monitor.epoch("2026-01-01T02:00:00Z")


def item(number, *labels, draft=True, created="2026-01-01T01:30:00Z", author="operator", merged=True):
    """One PR in the fields that the PR and the issue list share."""
    return dict(number=number, html_url=f"pull/{number}", title="Change", state="open", draft=draft, created_at=created,
                body="<!-- pr-factory deps= -->\nText", user=dict(login=author), base=dict(ref="main"),
                labels=[dict(name=x) for x in (pr.MARK, "slot:2", *labels)],
                head=dict(sha="a" * 40, ref=f"pr-factory/change-{number}", repo=dict(full_name="example/project")),
                pull_request=dict(merged_at="2026-01-01T01:00:00Z" if merged else None))


class GitHub(pr.Factory):
    def __init__(self, opened=(), closed=()):
        self.repo, self.me, self.base = "example/project", "operator", "main"
        self.opened, self.closed = opened, closed

    def pages(self, path, state, labels=None, **filters):
        if path == "/pulls":
            return iter(self.opened)
        assert (path, state) == ("/issues", "closed")
        return iter([p for p in self.closed if set(labels.split(",")) <= pr.tags(p)])


class Status(unittest.TestCase):
    def status(self, *opened, closed=()):
        with patch.object(pr.time, "time", return_value=NOW):
            return GitHub(opened, closed).status()

    def test_oldest_unstarted_urgent_work_is_named_with_its_age_and_holds(self):
        found = self.status(item(4, "P0", pr.WORK), item(6, "P0", created="2026-01-01T01:45:00Z"), item(5, "P0", pr.BLOCK),
                            item(7, "P1", draft=False), item(8, "P2"))["oldest_waiting"]
        self.assertEqual(found, {"P0": dict(number=5, created="2026-01-01T01:30:00Z", age_minutes=30, holds=[pr.BLOCK])})

    def test_refused_merges_are_listed(self):
        found = self.status(item(9, "P2", pr.REFUSED, draft=False), item(4, "P1", pr.REFUSED, draft=False), item(5, "P1"))
        self.assertEqual(found["refused"], [4, 9])
        self.assertEqual([x["number"] for x in found["open"]], [9, 4, 5])

    def test_backlog_counts_open_reviews_and_merged_follow_ups(self):
        found = self.status(item(4, "P1", pr.REVIEW, draft=False), item(5, "P1", pr.REVIEW), item(6, "P1", pr.VERIFY, draft=False),
                            closed=(item(1, pr.REVIEW, pr.VERIFY), item(2, pr.REVIEW, merged=False),
                                    item(3, pr.REVIEW, author="stranger"), item(7, pr.WATCH)))
        self.assertEqual(found["pending"], {pr.REVIEW: [1, 4], pr.VERIFY: [1], pr.WATCH: [7]})
        self.assertEqual(found["counts"], {pr.REVIEW: 2, pr.VERIFY: 1, pr.WATCH: 1})
