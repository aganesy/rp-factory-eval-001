import unittest

import pr

SHA, EVENT = "a" * 40, "0123456789abcdef" * 2
REQUEST = dict(key="keep-form", title="Keep the form", goal="No retyping", done="The form is restored")
FIX = dict(REQUEST, fix=True, event=EVENT)
SOURCE = dict(area="tests", sha=SHA, evidence="src/form.py clears it", impact="Lost text", decision="")


class GitHub(pr.Factory):
    """Keep PRs and comments in memory. `interrupted` stops one call right after the PR exists."""

    def __init__(self, interrupted=False):
        self.repo, self.base, self.me, self.active = "example/project", "main", "operator", (1, 2)
        self.pulls, self.comments, self.interrupted = {}, {}, interrupted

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
        self.comments.setdefault(n, []).append(dict(id=1, body=text, html_url="note"))
        return "note"

    def labels(self, n, add=(), remove=()):
        self.pulls[n]["labels"] = [dict(name=x) for x in (pr.tags(self.pulls[n]) | set(add)) - set(remove)]

    def api(self, suffix, method="GET", payload=None):
        if method == "GET":
            return self.pulls[int(suffix.rsplit("/", 1)[1])]
        if method == "POST":
            n = len(self.pulls) + 1
            self.pulls[n] = dict(number=n, title=payload["title"], body=payload["body"], draft=True, state="open", labels=[],
                                 html_url=f"pull/{n}", user=dict(login=self.me), assignees=[], merged_at=None,
                                 base=dict(ref="main"), head=dict(ref=payload["head"], sha=SHA, repo=dict(full_name=self.repo)))
            if self.interrupted:
                self.interrupted = False
                raise pr.Error("connection lost")
            return self.pulls[n]
        p = self.pulls[int(suffix.rsplit("/", 1)[1])]
        p.update(labels=[dict(name=x) for x in payload["labels"]], assignees=[dict(login=x) for x in payload["assignees"]])
        return p


class Repeated(unittest.TestCase):
    def setUp(self):
        self.github = GitHub()

    def refused(self, message, spec, source=None):
        before = {n: dict(p) for n, p in self.github.pulls.items()}
        with self.assertRaisesRegex(pr.Error, message):
            self.github.draft(spec, source)
        self.assertEqual(self.github.pulls, before)

    def test_call_after_an_interruption_completes_the_same_draft(self):
        for spec, labels in ((REQUEST, set()), (dict(REQUEST, question="Which form?"), {pr.ASK}), (FIX, {pr.VERIFY})):
            with self.subTest(labels=labels):
                self.github = GitHub(interrupted=True)
                with self.assertRaisesRegex(pr.Error, "connection lost"):
                    self.github.draft(spec)
                self.assertEqual(pr.tags(self.github.pulls[1]), set())
                out = self.github.draft(spec)
                self.assertEqual((out["created"], out["number"], len(self.github.pulls)), (False, 1, 1))
                self.assertLessEqual({pr.MARK, "P2", *labels}, pr.tags(self.github.pulls[1]))
                self.assertEqual(self.github.comments, {})

    def test_interrupted_question_stays_open_without_being_repeated(self):
        self.github = GitHub(interrupted=True)
        with self.assertRaises(pr.Error):
            self.github.draft(dict(REQUEST, question="Which form?"))
        self.github.draft(REQUEST)
        self.assertIn(pr.ASK, pr.tags(self.github.pulls[1]))

    def test_repeated_request_changes_nothing(self):
        first = self.github.draft(REQUEST)
        labels = pr.tags(self.github.pulls[1])
        self.assertEqual(self.github.draft(REQUEST), dict(first, created=False))
        self.assertEqual((pr.tags(self.github.pulls[1]), len(self.github.pulls)), (labels, 1))

    def test_same_key_for_another_request_is_a_collision(self):
        self.github.draft(REQUEST)
        for change in (dict(title="Other"), dict(goal="Other"), dict(done="Other"), dict(depends=[1]), dict(question="Which?")):
            with self.subTest(change=change):
                self.refused("key collision", dict(REQUEST, **change))

    def test_pr_of_someone_else_is_never_taken_over(self):
        self.github.draft(REQUEST)
        self.github.pulls[1]["user"] = dict(login="someone")
        self.refused("key collision", REQUEST)
        self.refused("key collision", REQUEST, SOURCE)
        self.github.pulls[1]["state"] = "closed"
        self.refused("unexpected closed PR", FIX)

    def test_unlabelled_pr_that_is_ready_or_closed_is_not_adopted(self):
        for change in (dict(draft=False), dict(state="closed")):
            with self.subTest(change=change):
                self.github = GitHub()
                self.github.draft(REQUEST)
                self.github.pulls[1].update(change, labels=[])
                self.refused("already closed or ready", REQUEST)

    def test_finding_under_a_known_key_joins_it_whatever_its_words(self):
        self.github.draft(REQUEST, SOURCE)
        for state in ("open", "closed"):
            with self.subTest(state=state):
                self.github.pulls[1]["state"] = state
                out = self.github.draft(dict(REQUEST, title="Other words"), SOURCE)
                self.assertEqual((out["duplicate"], out["number"], len(self.github.pulls)), (True, 1, 1))

    def test_request_turned_into_a_fix_is_verified_after_the_merge(self):
        self.github.draft(REQUEST)
        self.github.draft(dict(REQUEST, fix=True))
        self.assertIn(pr.VERIFY, pr.tags(self.github.pulls[1]))

    def test_description_names_only_what_was_given(self):
        self.github.draft(dict(REQUEST), dict(SOURCE, decision="Keep it in memory"))
        self.github.draft(dict(FIX, key="other-form", depends=[1]))
        finding, fix = (self.github.pulls[n]["body"] for n in (1, 2))
        self.assertIn("\n## Decision\n\nKeep it in memory\n", finding)
        self.assertIn(f"\n<!-- pr-factory event {EVENT} -->\n", fix)
        self.assertIn("\nDepends on #1\n", fix)
        for text in ("pr-factory event", "Recurrence", "Depends on", "Open question"):
            self.assertNotIn(text, finding)
        self.assertNotIn("## Decision", fix)
        self.github.draft(dict(REQUEST, key="third"), SOURCE)
        self.assertNotIn("## Decision", self.github.pulls[3]["body"])


if __name__ == "__main__":
    unittest.main()
