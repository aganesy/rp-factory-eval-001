import os
import unittest
from unittest.mock import patch
from urllib.parse import unquote

import pr

BASE = "0" * 40
BRANCH = "pr-factory/export-once"
REQUEST = dict(key="export-once", title="Export once", goal="No duplicates", done="One job", priority="P1")


class Lost(Exception):
    """The connection ended after GitHub had carried out a write."""


class GitHub(pr.Factory):
    """Keep branches, commits and PRs in memory. `lose` ends the session after that many writes."""

    def __init__(self):
        self.repo, self.me, self.base = "example/project", "operator", "main"
        self.active, self.ticket, self.finishing, self.early, self.landed = (1, 2, 3, 4, 5), None, False, {}, set()
        self.commits = {BASE: dict(sha=BASE, commit=dict(message="Start", tree=dict(sha="t" * 40)), parents=[])}
        self.branches, self.pulls, self.comments = {"main": BASE}, {}, []
        self.writes, self.lose, self.after = 0, None, None

    def ahead(self, suffixes):
        pass

    def being_claimed(self, p, s):
        return False  # Needs Git. The race itself is tested with real repositories.

    def pages(self, path, **filters):
        assert path == "/pulls", path
        head = filters.get("head", "").partition(":")[2]
        return iter([self.view(n) for n in self.pulls if not head or self.pulls[n]["ref"] == head])

    def view(self, n):
        p = self.pulls[n]
        return dict(number=n, html_url=f"pull/{n}", title=p["title"], body=p["body"], state="open", draft=True,
                    merged_at=None, user=dict(login=self.me), base=dict(ref="main"),
                    labels=[dict(name=x) for x in sorted(p["labels"])], assignees=[dict(login=x) for x in p["assignees"]],
                    head=dict(sha=self.branches[p["ref"]], ref=p["ref"], repo=dict(full_name=self.repo)))

    def add(self, *labels, branch=BRANCH, message="Draft export-once [pr-factory]"):
        """A complete Draft, made without the helper."""
        self.branches[branch] = self.commit(message, BASE)
        n = len(self.pulls) + 1
        self.pulls[n] = dict(title="Export once", body="<!-- pr-factory deps= -->\nText", ref=branch,
                             labels={pr.MARK, "P1", *labels}, assignees=[self.me])
        return n

    def commit(self, message, parent):
        sha = f"{len(self.commits):040x}"
        self.commits[sha] = dict(sha=sha, commit=dict(message=message, tree=dict(sha="t" * 40)), parents=[dict(sha=parent)])
        return sha

    def api(self, suffix, method="GET", payload=None):
        path = unquote(suffix.partition("?")[0])
        if method == "GET":
            return self.read(path)
        answer = self.write(method, path, payload)
        self.writes += 1
        if self.after:
            self.after(method, path)
        if self.writes == self.lose:
            raise Lost
        return answer

    def read(self, path):
        kind, _, name = path[1:].partition("/")
        if path.startswith("/git/matching-refs/heads/"):
            name = path.removeprefix("/git/matching-refs/heads/")
            return [dict(ref="refs/heads/" + x) for x in self.branches if x.startswith(name)]
        if path.startswith("/git/commits/"):
            return self.commits[path.rsplit("/", 1)[1]]["commit"]
        if kind == "commits":
            return self.commits[self.branches.get(name, name)]
        if kind == "pulls":
            return self.view(int(name))
        raise AssertionError(f"unexpected read {path}")

    def write(self, method, path, payload):
        if (method, path) == ("POST", "/git/commits"):
            return dict(sha=self.commit(payload["message"], payload["parents"][0]))
        if (method, path) == ("POST", "/git/refs"):
            name = payload["ref"].removeprefix("refs/heads/")
            assert name not in self.branches, "GitHub refuses an existing branch"
            self.branches[name] = payload["sha"]
            return {}
        if method == "PATCH" and path.startswith("/git/refs/heads/"):
            assert payload["force"] is False
            self.branches[path.removeprefix("/git/refs/heads/")] = payload["sha"]
            return {}
        if (method, path) == ("POST", "/pulls"):
            n = len(self.pulls) + 1
            self.pulls[n] = dict(title=payload["title"], body=payload["body"], ref=payload["head"], labels=set(), assignees=[])
            return self.view(n)
        n = int(path.split("/")[2])
        if path == f"/issues/{n}" and method == "PATCH":
            self.pulls[n].update(labels=set(payload["labels"]), assignees=payload["assignees"])
            return self.view(n)
        if path == f"/issues/{n}/comments":
            self.comments.append(payload["body"])
            return dict(html_url="comment")
        if path == f"/issues/{n}/labels":
            self.pulls[n]["labels"] |= set(payload["labels"])
            return self.view(n)["labels"]
        if method == "DELETE":
            self.pulls[n]["labels"].discard(path.split("/", 4)[4])
            return None
        raise AssertionError(f"unexpected {method} {path}")


class Interrupted(unittest.TestCase):
    def setUp(self):
        # Without the cloud route every write goes through the REST API above.
        env = patch.dict(os.environ, {"CLAUDE_CODE_REMOTE": "false"})
        env.start()
        self.addCleanup(env.stop)

    def working(self, github, n=1):
        return pr.WORK in github.pulls[n]["labels"]


class Requests(Interrupted):
    def test_retry_completes_one_pr_after_any_lost_write(self):
        whole = GitHub()
        whole.draft(REQUEST)
        self.assertEqual(whole.writes, 4)  # Commit, branch, PR and labels.
        for lose in range(1, whole.writes + 1):
            with self.subTest(lose=lose):
                github = GitHub()
                github.lose = lose
                with self.assertRaises(Lost):
                    github.draft(REQUEST)
                result = github.draft(REQUEST)
                self.assertEqual((result["number"], result["labels"]), (1, sorted([pr.MARK, "P1", "slot:1"])))
                self.assertEqual(result["created"], lose < 3)
                self.assertEqual((len(github.pulls), set(github.branches)), (1, {"main", BRANCH}))
                self.assertEqual(github.pulls[1]["assignees"], ["operator"])
                done = github.writes
                self.assertFalse(github.draft(REQUEST)["created"])
                self.assertEqual(github.writes, done)

    def test_foreign_branch_is_not_taken_over(self):
        github = GitHub()
        github.branches[BRANCH] = github.commit("Work by someone else", BASE)
        with self.assertRaisesRegex(pr.Error, "unexpected pre-existing branch"):
            github.draft(REQUEST)
        self.assertEqual(github.writes, 0)

    def test_other_request_with_the_same_key_is_refused(self):
        github = GitHub()
        github.draft(REQUEST)
        done = github.writes
        for field in ("title", "goal", "done"):
            with self.subTest(field=field), self.assertRaisesRegex(pr.Error, "key collision"):
                github.draft(dict(REQUEST, **{field: "Something else"}))
        self.assertEqual(github.writes, done)


class Claims(Interrupted):
    def test_stale_head_is_refused(self):
        github = GitHub()
        github.add("slot:2")
        with self.assertRaisesRegex(pr.Error, "head or slot changed"):
            github.claim(1, 2, BASE)
        self.assertEqual(github.writes, 0)

    def test_lost_claim_is_available_or_recovered(self):
        for lose, action in ((2, "implement"), (3, "recover")):  # After the push and after the label.
            with self.subTest(lose=lose):
                github = GitHub()
                github.add("slot:2")
                github.lose = lose
                with self.assertRaises(Lost):
                    github.claim(1, 2, github.branches[BRANCH])
                self.assertEqual(pr.plan(github.opens(), 2)["action"], action)
                if action == "implement":
                    github.claim(1, 2, github.branches[BRANCH])
                self.assertTrue(self.working(github))

    def test_second_claim_of_one_slot_is_released(self):
        github = GitHub()
        github.add("slot:2")
        def other(method, path):
            # A second session of this slot claims another Draft at the same moment.
            if path == "/issues/1/labels":
                github.after = None
                github.add("slot:2", pr.WORK, branch="pr-factory/other")
        github.after = other
        with self.assertRaisesRegex(pr.Error, "concurrent assignment"):
            github.claim(1, 2, github.branches[BRANCH])
        self.assertFalse(self.working(github))
        self.assertTrue(self.working(github, 2))


class Confirmation(Interrupted):
    def test_request_without_its_labels_or_its_assignee_is_not_reported_as_created(self):
        for field, message in (("labels", "did not set the labels"), ("assignees", "did not assign the operator")):
            github = GitHub()
            write = github.write

            def partial(method, path, payload):
                return write(method, path, dict(payload, **{field: []}) if method == "PATCH" and path == "/issues/1" else payload)
            github.write = partial
            with self.subTest(field), self.assertRaisesRegex(pr.Error, message):
                github.draft(REQUEST)

    def test_finding_about_a_file_that_changed_meanwhile_opens_nothing(self):
        github = GitHub()
        with patch.object(github, "untouched", return_value=False) as untouched, \
                self.assertRaisesRegex(pr.Error, "default branch moved and changed a file"):
            github.seed(BRANCH, "export-once", expected="c" * 40, files=frozenset(["export.py"]))
        untouched.assert_called_once_with("c" * 40, BASE, frozenset(["export.py"]))
        self.assertEqual(github.writes, 0)


class Handoffs(Interrupted):
    def setUp(self):
        super().setUp()
        self.github = GitHub()
        self.github.add("slot:2", pr.WORK)
        self.head = self.github.branches[BRANCH]

    def handoff(self, sha, stopped=True, to=4):
        return self.github.handoff(1, 2, sha, to, "Tests are missing", stopped)

    def test_running_worker_keeps_its_draft(self):
        with self.assertRaisesRegex(pr.Error, "previous worker has stopped"):
            self.handoff(self.head, stopped=False)
        self.assertEqual(self.github.writes, 0)

    def test_minor_work_moves_only_to_a_lane_that_may_do_it(self):
        self.github.pulls[1]["labels"] = {pr.MARK, "P3", "slot:2", pr.WORK}
        with self.assertRaisesRegex(pr.Error, "active minor lane"):
            self.handoff(self.head, to=3)
        self.assertEqual(self.github.writes, 0)
        self.assertEqual(self.handoff(self.head, to=4)["slot"], 4)

    def test_new_worker_gets_a_new_head_and_the_note(self):
        result = self.handoff(self.head)
        self.assertEqual((result["slot"], result["labels"]), (4, sorted([pr.MARK, "P1", "slot:4"])))
        self.assertNotEqual(result["sha"], self.head)
        self.assertIn("Tests are missing", self.github.comments[0])
        # A late write of the previous worker is based on the old head.
        with self.assertRaisesRegex(pr.Error, "head or slot changed"):
            self.github.guard(1, 2, self.head, True)

    def test_new_worker_of_the_same_slot_finds_the_draft_unclaimed(self):
        result = self.handoff(self.head, to=2)
        self.assertEqual((result["slot"], result["labels"]), (2, sorted([pr.MARK, "P1", "slot:2"])))
        self.assertNotEqual(result["sha"], self.head)

    def test_lost_handoff_continues_from_the_new_head(self):
        self.github.lose = 2
        with self.assertRaises(Lost):
            self.handoff(self.head)
        with self.assertRaisesRegex(pr.Error, "head or slot changed"):
            self.handoff(self.head)
        self.assertEqual(self.handoff(self.github.branches[BRANCH])["slot"], 4)
