from urllib.parse import parse_qs, unquote, urlsplit
import unittest
from unittest.mock import patch

import pr

MERGED = "2026-01-01T00:00:00Z"


def pull(number, *labels, **fields):
    return dict(dict(number=number, html_url=f"pull/{number}", title="Change", state="open", draft=True, merged_at=None,
                     body="<!-- pr-factory deps= -->\nText", user=dict(login="operator"), base=dict(ref="main"),
                     head=dict(sha="a" * 40, ref="pr-factory/change", repo=dict(full_name="Example/Project")),
                     labels=[dict(name=x) for x in ("pr-factory", "slot:1", "P2", *labels)]), **fields)


class Case(unittest.TestCase):
    def setUp(self):
        self.pulls, self.calls, self.facts, self.clock = {}, [], {}, 100.0
        for name, new in (("request", self.request), ("recall", self.facts.get), ("remember", self.facts.__setitem__),
                          ("monotonic", lambda: self.clock), ("cached", lambda path: None)):
            change = patch.object(pr, name, new)
            change.start()
            self.addCleanup(change.stop)
        self.factory = object.__new__(pr.Factory)
        self.factory.repo, self.factory.me, self.factory.base = "example/project", "operator", "main"
        self.factory.active, self.factory.early = (1, 2, 3), {}

    def request(self, path, method="GET", payload=None):
        """List and read the PRs like GitHub, with pages and filters."""
        self.calls.append((method, path))
        url = urlsplit(path.removeprefix("repos/example/project"))
        if method != "GET":
            return [dict(name=x) for x in payload["labels"]] if payload else None
        if url.path not in ("/pulls", "/issues"):
            return self.pulls[int(url.path.rsplit("/", 1)[1])]
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        wanted = set(query.get("labels", "").split(",")) - {""}
        found = [p if url.path == "/pulls" else dict(p, pull_request=dict(merged_at=p["merged_at"]))
                 for p in self.pulls.values() if p["state"] == query["state"] and wanted <= pr.tags(p)]
        start = (int(query["page"]) - 1) * 100
        return found[start:start + 100]

    def add(self, *prs):
        self.pulls.update((p["number"], p) for p in prs)


class Ownership(Case):
    def test_only_the_operators_own_prs_are_used(self):
        head = pull(1)["head"]
        self.add(pull(1), pull(2, user=dict(login="someone")), pull(3, base=dict(ref="next")),
                 pull(4, body="Text"), pull(5, head=dict(head, ref="topic")), pull(6, head=dict(head, ref="pr-factory/../x")),
                 pull(7, head=dict(head, repo=dict(full_name="someone/project"))), pull(8, head=dict(head, repo=None)),
                 pull(9, labels=[dict(name="slot:1"), dict(name="P2")]))
        self.assertEqual([p["number"] for p in self.factory.opens()], [1])
        self.assertEqual(self.factory.get(1)["number"], 1)
        for n in range(2, 10):
            with self.subTest(n=n), self.assertRaisesRegex(pr.Error, "not an owned"):
                self.factory.get(n)

    def test_unclear_assignment_is_refused(self):
        self.add(pull(1, "slot:2"), pull(2, "P1"), pull(3, labels=[dict(name="pr-factory"), dict(name="P2")]))
        for n in self.pulls:
            with self.subTest(n=n), self.assertRaisesRegex(pr.Error, "ambiguous"):
                self.factory.get(n)


class Reads(Case):
    def test_every_page_is_read(self):
        self.add(*(pull(n) for n in range(1, 251)))
        self.assertEqual(len(self.factory.opens()), 250)
        self.assertEqual(len(self.calls), 3)

    def test_answer_read_ahead_serves_one_recent_read(self):
        self.add(pull(1))
        for wait, reads in ((19, 0), (21, 1)):
            with self.subTest(wait=wait):
                self.factory.reuse(self.pulls[1])
                self.calls.clear()
                self.clock += wait
                self.factory.get(1)
                self.assertEqual(len(self.calls), reads)
                self.factory.get(1)
                self.assertEqual(len(self.calls), reads + 1)

    def test_write_drops_answers_read_before_it(self):
        self.add(pull(1))
        self.factory.reuse(self.pulls[1])
        self.factory.labels(2, add=["working"])
        self.calls.clear()
        self.factory.get(1)
        self.assertEqual(len(self.calls), 1)

    def test_only_present_labels_are_removed(self):
        self.add(pull(1, "review:pending"))
        self.factory.labels(1, remove=["review:pending", "working"])
        self.assertEqual([unquote(path.rsplit("/", 1)[1]) for method, path in self.calls if method == "DELETE"],
                         ["review:pending"])


class Merged(Case):
    def test_merged_work_goes_to_its_reviewer_and_verifier_once(self):
        done = dict(state="closed", draft=False, merged_at=MERGED)
        self.add(pull(1, "review:pending", "verify:pending", **done), pull(2, "review:pending", **dict(done, merged_at=None)),
                 pull(3, "review:pending", **dict(done, user=dict(login="someone"))))
        found = {s: [p["number"] for p in self.factory.pending(s)] for s in (1, 2, 3)}
        self.assertEqual(found, {1: [1], 2: [1], 3: []})

    def test_stored_pr_shows_its_present_labels(self):
        self.add(pull(1, "review:pending", state="closed", draft=False, merged_at=MERGED))
        list(self.factory.pending(2))
        self.add(pull(1, "review:pending", "review:watch", state="closed", draft=False, merged_at=MERGED))
        self.calls.clear()
        self.assertIn("review:watch", pr.tags(next(self.factory.pending(2))))
        self.assertNotIn(("GET", "repos/example/project/pulls/1"), self.calls)


class Dependency(Case):
    def test_unmerged_work_is_asked_for_again_and_merged_work_never(self):
        self.factory.landed = set()
        self.add(pull(1))
        self.assertEqual([self.factory.merged(1), self.factory.merged(1)], [False, False])
        self.add(pull(1, state="closed", merged_at=MERGED))
        self.assertTrue(self.factory.merged(1))
        self.calls.clear()
        self.factory.landed = set()  # A later call starts without the memory of this one.
        self.assertTrue(self.factory.merged(1))
        self.assertEqual(self.calls, [])


class Coordination(Case):
    def test_stop_or_new_roster_is_seen_at_once_and_the_rest_within_ten_minutes(self):
        self.add(pull(3, changed_files=0))
        with patch.object(pr.time, "time", lambda: self.clock):
            self.factory.coordination(3)
            changed = dict(state="closed", draft=False, body="Other", user=dict(login="someone"))
            self.add(pull(3, changed_files=1, **changed))
            self.clock += 599
            seen = self.factory.coordination(3)
            self.assertEqual(({k: seen[k] for k in changed}, seen["changed_files"]), (changed, 0))
            self.clock += 1
            self.assertEqual(self.factory.coordination(3)["changed_files"], 1)


class Repository(unittest.TestCase):
    def factory(self, **changes):
        info = dict(full_name="Example/Project", permissions=dict(push=True), archived=False, default_branch="trunk")
        answers = {"user": dict(login="operator"), "repos/example/project": dict(info, **changes)}
        with patch.object(pr, "origin"), patch.object(pr, "request", lambda path, *args: answers[path]):
            return pr.Factory("example/project")

    def test_account_and_default_branch_come_from_github(self):
        factory = self.factory()
        self.assertEqual((factory.me, factory.base), ("operator", "trunk"))

    def test_repository_without_write_access_is_refused(self):
        for changes in (dict(permissions=dict(push=False)), dict(permissions=None), dict(archived=True),
                        dict(full_name="example/renamed")):
            with self.subTest(changes), self.assertRaisesRegex(pr.Error, "writable repository"):
                self.factory(**changes)


if __name__ == "__main__":
    unittest.main()
