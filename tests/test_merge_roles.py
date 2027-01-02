import unittest

import pr

SHA = "a" * 40


def pull(number=7, *labels, draft=False, **fields):
    return dict(dict(number=number, html_url="https://github.com/example/project/pull/7", title="Change",
                     state="open", draft=draft, body="<!-- pr-factory deps= -->\n", mergeable=True,
                     mergeable_state="clean", labels=[dict(name=x) for x in ("pr-factory", *labels)],
                     head=dict(sha=SHA, ref="pr-factory/change")), **fields)


class Fake(pr.Factory):
    """A factory with one PR whose checks have passed."""

    def __init__(self, current):
        self.current = current

    def get(self, n):
        return self.current

    def gate(self, p):
        return dict(ci="green", checks=[], ready_id=1, **pr.summary(p))


class Holds(unittest.TestCase):
    def mergeable(self, p):
        return Fake(p).mergeable(p, fresh=True)

    def test_every_hold_prevents_a_merge(self):
        self.assertEqual(self.mergeable(pull())["ci"], "green")
        for label in ("blocked", "needs-input", "dependency:pending", "working", "merge:refused"):
            with self.subTest(label=label):
                self.assertIsNone(self.mergeable(pull(7, label)))

    def test_draft_and_closed_are_not_mergeable(self):
        self.assertIsNone(self.mergeable(pull(draft=True)))
        self.assertIsNone(self.mergeable(pull(state="closed")))

    def test_conflict_and_branch_rules_are_reported(self):
        self.assertEqual(self.mergeable(pull(mergeable=False))["ci"], "conflict")
        self.assertEqual(self.mergeable(pull(mergeable_state="blocked"))["ci"], "held by branch rules")


class Roles(unittest.TestCase):
    def test_implementer_never_reviews_its_own_change(self):
        for owner in range(1, 6):
            p = pull(7, f"slot:{owner}", "P2", "review:pending")
            reviewers = [s for s in range(1, 6) if pr.plan([p], s)["action"] == "review"]
            self.assertEqual(len(reviewers), 1)
            self.assertNotIn(owner, reviewers)
        self.assertIsNone(pr.reviewer(p, active=(5,)))

    def test_working_draft_returns_only_to_its_owner(self):
        p = pull(7, "slot:2", "P0", "working", draft=True)
        actions = {s: pr.plan([p], s)["action"] for s in range(1, 6)}
        self.assertEqual(actions, {1: "discover", 2: "recover", 3: "discover", 4: "discover", 5: "discover"})

    def test_held_draft_is_not_implemented(self):
        for label in ("blocked", "needs-input", "dependency:pending"):
            p = pull(7, "slot:2", "P1", label, draft=True)
            # Without the discovery marker a question belongs to the operator.
            self.assertEqual({pr.plan([p], s)["action"] for s in range(1, 6)}, {"discover"})
