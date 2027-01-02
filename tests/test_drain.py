import unittest
from unittest.mock import patch

import pr


def pull(number, *labels, draft=True):
    return dict(number=number, html_url=f"https://example.invalid/{number}", title="Change", state="open", draft=draft,
                body="<!-- pr-factory deps= -->\n", head=dict(sha="a" * 40, ref="pr-factory/change"),
                labels=[dict(name=x) for x in ("pr-factory", "P2", *labels)])


class FakeGitHub(pr.Factory):
    def __init__(self, *prs, finishing):
        self.repo, self.base, self.active, self.finishing = "example/project", "main", (1, 2), finishing
        self.prs, self.early, self.landed = prs, {}, set()

    def ahead(self, suffixes):
        pass

    def opens(self, marked=True):
        return list(self.prs)

    def pending(self, s):
        return []

    def reconcile(self, p):
        return p, None

    def mergeable(self, p, settle=True, fresh=False):
        return dict(ci="green", **pr.summary(p))

    def context(self, n, p=None):
        return {}

    def api(self, suffix, method="GET", payload=None):
        assert method == "GET"
        return dict(sha="b" * 40)


class Drain(unittest.TestCase):
    def action(self, *prs, finishing=True):
        with patch.object(pr, "git"), patch.object(pr.discovery, "brief", return_value=dict(action="discover")):
            return FakeGitHub(*prs, finishing=finishing).next(1)["action"]

    def test_finishing_run_hands_out_no_new_work(self):
        cases = dict(implement=[pull(1, "slot:1")], review=[pull(2, "slot:2", "review:pending", draft=False)], discover=[])
        for action, prs in cases.items():
            with self.subTest(action):
                self.assertEqual(self.action(*prs, finishing=False), action)
                self.assertEqual(self.action(*prs), "finish")

    def test_finishing_run_still_merges_and_recovers(self):
        self.assertEqual(self.action(pull(1, "slot:1", draft=False)), "merge")
        self.assertEqual(self.action(pull(1, "slot:1", "working")), "recover")


if __name__ == "__main__":
    unittest.main()
