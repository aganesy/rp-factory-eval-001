import unittest

import pr

REQUEST = dict(key="keep-form", title="Keep the form", goal="No retyping", done="The form is restored")


class FakeGitHub(pr.Factory):
    def __init__(self, *others):
        self.repo, self.base, self.me, self.active = "example/project", "main", "operator", pr.SLOTS
        self.others, self.pull, self.writes = list(others), None, 0

    def seed(self, *args):
        self.writes += 1

    def by_branch(self, branch):
        return None

    def opens(self, marked=True):
        return self.others

    def get(self, n):
        return self.pull

    def api(self, suffix, method="GET", payload=None):
        if method == "POST":
            self.pull = dict(number=9, title=payload["title"], body=payload["body"], state="open", draft=payload["draft"],
                             labels=[], assignees=[], html_url="https://example.invalid/9", user=dict(login=self.me),
                             base=dict(ref="main", repo=dict(full_name=self.repo)),
                             head=dict(ref=payload["head"], sha="a" * 40, repo=dict(full_name=self.repo)))
        elif method == "PATCH":
            self.pull.update(labels=[dict(name=x) for x in payload["labels"]],
                             assignees=[dict(login=x) for x in payload["assignees"]])
        return self.pull


def busy(number, slot, *labels):
    return dict(number=number, draft=True, labels=[dict(name=x) for x in ("pr-factory", f"slot:{slot}", *labels)])


class Intake(unittest.TestCase):
    def labels(self, *others, **fields):
        github = FakeGitHub(*others)
        out = github.draft({**REQUEST, **fields})
        self.assertTrue(out["created"])
        self.assertTrue(github.pull["draft"])
        return set(out["labels"]) - {"pr-factory"}

    def test_request_becomes_a_routine_draft(self):
        self.assertEqual(self.labels(), {"P2", "slot:1"})

    def test_question_prerequisite_and_fix_are_marked(self):
        self.assertEqual(self.labels(question="Which form?"), {"P2", "slot:1", pr.ASK})
        self.assertEqual(self.labels(depends=[3, 4]), {"P2", "slot:1", pr.DEP})
        self.assertEqual(self.labels(fix=True, priority="P0"), {"P0", "slot:1", pr.VERIFY})

    def test_request_goes_to_the_least_loaded_slot(self):
        others = [busy(1, 1, "P2"), busy(2, 2, "P3", "working"), busy(3, 3, "P0"), busy(4, 4, "P3"), busy(5, 5, "P1")]
        # Slot 4 has the lightest queue. Slot 2 is already at work.
        self.assertIn("slot:4", self.labels(*others))

    def test_minor_request_starts_in_the_highest_lane(self):
        self.assertEqual(self.labels(priority="P3"), {"P3", "slot:5"})

    def test_unusable_requests_create_nothing(self):
        for fields in (dict(key="Keep Form"), dict(key="../main"), dict(key="setup-ci"), dict(key="sessions"),
                       dict(title="Two\nlines"), dict(title="x" * 181), dict(goal=" "), dict(done=""),
                       dict(priority="urgent"), dict(depends=[3, 3]), dict(depends=["3"]), dict(depends=[0]),
                       dict(fix="yes"), dict(event="a" * 32), dict(event="short", fix=True)):
            github = FakeGitHub()
            with self.subTest(fields), self.assertRaises(pr.Error):
                github.draft({**REQUEST, **fields})
            self.assertEqual((github.writes, github.pull), (0, None))


if __name__ == "__main__":
    unittest.main()
