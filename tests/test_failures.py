import unittest
from unittest.mock import patch

import pr

BASE, RUN, LATER = "a" * 40, "b" * 40, "c" * 40
TEST = "tests/test_export.py"


class FakeGitHub(pr.Factory):
    """Keep PRs and comments in memory. `order` lists the commits of main from old to new."""

    def __init__(self):
        self.repo, self.base, self.me, self.active = "example/project", "main", "operator", (1, 2)
        self.pulls, self.comments, self.order = {}, {}, [BASE, RUN, LATER]

    def seed(self, *args):
        pass

    def by_branch(self, branch):
        return next((p for p in self.pulls.values() if p["head"]["ref"] == branch), None)

    def get(self, n):
        return self.pulls[n]

    def opens(self, marked=True):
        return [p for p in self.pulls.values() if p["state"] == "open"]

    def notes(self, n):
        return self.comments.get(n, [])

    def comment(self, n, text):
        self.comments.setdefault(n, []).append(dict(id=1, body=text, html_url="https://example.invalid/c"))
        return "https://example.invalid/c"

    def labels(self, n, add=(), remove=()):
        names = (pr.tags(self.pulls[n]) | set(add)) - set(remove)
        self.pulls[n]["labels"] = [dict(name=x) for x in names]

    def api(self, suffix, method="GET", payload=None):
        if suffix.startswith("/compare/"):
            merged, failed = map(self.order.index, suffix.removeprefix("/compare/").split("..."))
            return dict(status="identical" if merged == failed else "ahead" if failed > merged else "behind")
        if (suffix, method) == ("/pulls", "POST"):
            n = len(self.pulls) + 1
            self.pulls[n] = dict(
                number=n, title=payload["title"], body=payload["body"], draft=True, state="open", labels=[],
                html_url=f"https://example.invalid/{n}", user=dict(login=self.me), assignees=[], merged_at=None,
                base=dict(ref="main", repo=dict(full_name=self.repo)),
                head=dict(ref=payload["head"], sha=BASE, repo=dict(full_name=self.repo)))
            return self.pulls[n]
        if method == "PATCH":
            p = self.pulls[int(suffix.rsplit("/", 1)[1])]
            if "labels" in payload:
                p.update(labels=[dict(name=x) for x in payload["labels"]],
                         assignees=[dict(login=x) for x in payload["assignees"]])
            p.update({k: v for k, v in payload.items() if k in ("body", "state")})
            return p
        raise AssertionError((method, suffix))


class ScheduledFailure(unittest.TestCase):
    def setUp(self):
        self.github = FakeGitHub()
        git = patch.object(pr, "git", lambda *args, **options: TEST if args[0] == "ls-tree" else "")
        git.start()
        self.addCleanup(git.stop)

    def report(self, sha=RUN, title="Repair the export", test=TEST):
        spec = dict(title=title, goal="Keep one export", done="The test passes", evidence=f"{TEST} failed.",
                    impact="Duplicate exports", failure=dict(test=test, sha=sha))
        return self.github.propose(1, 0, BASE, spec)

    def merge(self, n, sha):
        self.github.pulls[n].update(state="closed", draft=False, merged_at="2026-01-01T00:00:00Z", merge_commit_sha=sha)

    def test_two_slots_get_one_pr_whatever_words_they_use(self):
        first = self.report()
        self.assertTrue(first["created"])
        self.assertIn(pr.VERIFY, first["labels"])
        second = self.report(title="Exports are broken", test="./" + TEST)
        self.assertEqual((second["created"], second["duplicate"], second["number"]), (False, True, first["number"]))

    def test_run_from_before_the_fix_is_no_new_failure(self):
        number = self.report()["number"]
        self.merge(number, LATER)
        again = self.report()
        self.assertEqual((again["created"], again.get("handled")), (False, True))

    def test_failure_after_a_fix_was_closed_unmerged_opens_another_pr(self):
        number = self.report()["number"]
        # GitHub keeps a test merge commit on a PR that was never merged.
        self.github.pulls[number].update(state="closed", merge_commit_sha=LATER)
        again = self.report()
        self.assertEqual((again["created"], again["number"]), (True, 2))

    def test_failure_that_contains_the_fix_opens_a_linked_pr(self):
        number = self.report()["number"]
        self.merge(number, RUN)
        for sha in (RUN, LATER):
            with self.subTest(sha):
                again = self.report(sha)
                self.assertEqual(again["number"], 2)
                self.assertIn(f"Recurrence of #{number}", self.github.pulls[2]["body"])
        self.assertEqual(len(self.github.pulls), 2)

    def test_failure_that_returns_twice_is_linked_to_its_last_fix(self):
        for number in (1, 2):
            self.assertEqual(self.report()["number"], number)
            self.merge(number, RUN)
        # Another PR in between must not take the place of the last fix.
        self.github.pulls[3] = dict(self.github.pulls[1], number=3, head=dict(ref="pr-factory/other", sha=BASE))
        again = self.report(LATER)
        self.assertEqual((again["created"], again["number"]), (True, 4))
        self.assertIn("Recurrence of #2\n", self.github.pulls[4]["body"])
        self.assertEqual(len({p["head"]["ref"] for p in self.github.pulls.values()}), 4)

    def test_recurrence_of_a_long_key_keeps_a_valid_branch(self):
        # Two long keys with the same start must not meet in one branch.
        branches = set()
        for key in ("k" * 80, "k" * 79 + "x"):
            spec = dict(key=key, title="Repair", goal="Goal", done="Done", fix=True)
            number = self.github.draft(spec)["number"]
            self.merge(number, RUN)
            self.github.pulls[number]["number"] = 1  # The same suffix for both.
            again = self.github.draft(spec)
            self.assertTrue(again["created"])
            branch = self.github.pulls[again["number"]]["head"]["ref"]
            self.assertRegex(branch.removeprefix(pr.PREFIX), rf"^{pr.KEY.pattern}$")
            branches.add(branch)
        self.assertEqual(len(branches), 2)

    def test_closed_pr_of_another_author_is_no_earlier_fix(self):
        number = self.report()["number"]
        self.merge(number, RUN)
        self.github.pulls[number]["user"] = dict(login="stranger")
        with self.assertRaisesRegex(pr.Error, "unexpected closed PR"):
            self.report()
        self.assertEqual(len(self.github.pulls), 1)

    def test_closed_duplicate_counts_as_handled_while_the_kept_pr_is_open(self):
        number = self.report()["number"]
        self.github.pulls[number]["state"] = "closed"
        self.github.pulls[9] = dict(self.github.pulls[number], number=9, state="open",
                                    head=dict(self.github.pulls[number]["head"], ref="pr-factory/other"))
        self.github.comment(number, "<!-- pr-factory duplicate 9 -->\nClosed.")
        self.assertTrue(self.report()["handled"])

    def test_failure_after_the_fix_of_a_closed_duplicate_opens_another_pr(self):
        number = self.report()["number"]
        self.github.pulls[number]["state"] = "closed"
        self.github.pulls[9] = dict(self.github.pulls[number], number=9, head=dict(ref="pr-factory/other", sha=BASE))
        self.github.comment(number, "<!-- pr-factory duplicate 9 -->\nClosed.")
        self.merge(9, RUN)
        # The run is older than the fix in the kept PR, so that fix may already have solved it.
        self.assertTrue(self.report(BASE)["handled"])
        again = self.report(LATER)
        self.assertEqual((again["created"], again.get("handled")), (True, None))

    def test_unknown_test_or_short_sha_is_refused(self):
        with self.assertRaisesRegex(pr.Error, "no file of that commit"):
            self.report(test="tests/test_other.py")
        with self.assertRaisesRegex(pr.Error, "full head SHA"):
            self.report(sha=RUN[:12])
        self.assertEqual(self.github.pulls, {})


class MonitoredFinding(unittest.TestCase):
    """A scan names each report with an event key. The same report must not open a second fix."""
    FIRST, SECOND = "1" * 32, "2" * 32

    def setUp(self):
        self.github = FakeGitHub()

    def report(self, event, **fields):
        return self.github.draft(dict(dict(key="repair-export", title="Repair the export", goal="Keep one export",
                                           done="The test passes", fix=True, event=event), **fields))

    def close(self, n):
        self.github.pulls[n].update(state="closed", draft=False, merged_at="2026-01-01T00:00:00Z", merge_commit_sha=RUN)

    def test_repeated_report_joins_the_open_fix(self):
        self.assertTrue(self.report(self.FIRST)["created"])
        self.report(self.FIRST)
        self.assertEqual(self.github.comments, {})
        for goal in ("Keep one export", "Still two exports"):
            again = self.report(self.SECOND, goal=goal)
            self.assertEqual((again["created"], again["number"]), (False, 1))
        # The second report is noted once, so that its event counts as handled later.
        self.assertEqual([c["body"] for c in self.github.comments[1]],
                         [f"<!-- pr-factory event {self.SECOND} -->\nDetected again · Keep one export"])

    def test_report_that_a_closed_fix_handled_opens_nothing(self):
        self.report(self.FIRST)
        self.report(self.SECOND)
        self.close(1)
        for event in (self.FIRST, self.SECOND):
            again = self.report(event)
            self.assertEqual((again["created"], again.get("handled"), again["number"]), (False, True, 1))
        self.assertEqual(len(self.github.pulls), 1)

    def test_new_report_after_the_fix_opens_a_linked_pr(self):
        self.report(self.FIRST)
        self.close(1)
        for created in (True, False):
            again = self.report(self.SECOND)
            self.assertEqual((again["created"], again["number"]), (created, 2))
        body = self.github.pulls[2]["body"]
        self.assertIn("Recurrence of #1\n", body)
        self.assertIn(f"<!-- pr-factory event {self.SECOND} -->", body.splitlines())
        self.assertIn(pr.VERIFY, pr.tags(self.github.pulls[2]))


class Records(unittest.TestCase):
    def setUp(self):
        self.github = FakeGitHub()
        self.pull = self.github.api("/pulls", "POST", dict(title="Change", body="Goal", head="pr-factory/change"))

    def record(self, key, text="Result"):
        return self.github.record(self.github.get(1), key, text)

    def test_records_are_added_once_and_keep_the_description(self):
        for key in ("tests " + BASE, "review " + BASE, "tests " + BASE):
            self.record(key)
        body = self.pull["body"]
        self.assertTrue(body.startswith("Goal\n"))
        self.assertEqual([body.count(f"<!-- pr-factory {key} {BASE} -->") for key in ("tests", "review")], [1, 1])

    def test_marker_counts_only_as_a_line_of_its_own(self):
        marker = f"<!-- pr-factory review {BASE} -->"
        self.pull["body"] = f"The line {marker} marks a review."
        self.record("review " + BASE)
        self.assertEqual(self.pull["body"].splitlines().count(marker), 1)

    def test_unconfirmed_record_is_an_error(self):
        # Another writer can replace the description at the same moment.
        self.github.api = lambda *args: dict(body="Goal")
        with self.assertRaisesRegex(pr.Error, "not confirmed"):
            self.record("review " + BASE)

    def test_host_footer_does_not_pile_up(self):
        footer = "\n\n---\n_Generated by [Claude Code](https://claude.ai/code)_"
        for key in ("tests " + BASE, "review " + BASE):
            self.pull["body"] += footer
            self.record(key)
        self.assertNotIn("Generated by", self.pull["body"])

    def test_long_description_falls_back_to_one_comment(self):
        self.pull["body"] = "x" * 60_000
        self.record("tests " + BASE)
        self.record("tests " + BASE)
        self.assertEqual(self.pull["body"], "x" * 60_000)
        self.assertEqual(len(self.github.comments[1]), 1)
