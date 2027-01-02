import unittest

import pr

SHA, KEY = "a" * 40, "0123456789abcdef" * 2
FOUND = "<!-- pr-factory deps= -->\n<!-- pr-factory discovery -->\nText"  # the description of a worker's own finding


def pull(number, *labels, **fields):
    return dict(dict(number=number, html_url=f"pull/{number}", title="Change", state="open", draft=True,
                     body="<!-- pr-factory deps= -->\nText", user=dict(login="operator"), merged_at=None,
                     base=dict(ref="main"),
                     head=dict(sha=SHA, ref=f"pr-factory/change-{number}", repo=dict(full_name="example/project")),
                     labels=[dict(name=x) for x in (pr.MARK, *labels)]), **fields)


class GitHub(pr.Factory):
    """PRs and their comments in memory. `log` lists what was written, in order."""

    def __init__(self, *pulls):
        self.repo, self.me, self.base = "example/project", "operator", "main"
        self.active, self.ticket = (1, 2, 3, 4, 5), None
        self.pulls, self.comments, self.log = {p["number"]: p for p in pulls}, [], []

    def get(self, n):
        return dict(self.pulls[n])

    def opens(self, marked=True):
        return list(self.pulls.values())

    def notes(self, n):
        return [dict(body=text, html_url=f"note-{i}") for i, (number, text) in enumerate(self.comments) if number == n]

    def comment(self, n, text):
        self.log.append("comment")
        self.comments.append((n, text))
        return f"note-{len(self.comments) - 1}"

    def labels(self, n, add=(), remove=()):
        self.log.append("labels")
        names = pr.tags(self.pulls[n]) - set(remove) | set(add)
        self.pulls[n]["labels"] = [dict(name=x) for x in sorted(names)]


class Answers(unittest.TestCase):
    def refused(self, github, message, call):
        with self.assertRaisesRegex(pr.Error, message):
            call()
        self.assertEqual(github.log, [])

    def test_an_answer_is_written_down_before_the_draft_is_released(self):
        for name, heading in (("answer", "Answer"), ("decide", "Decision")):
            with self.subTest(name):
                github = GitHub(pull(7, "P1", "slot:2", pr.ASK, body=FOUND))
                self.assertFalse(pr.draft_job(github.get(7)))
                result = getattr(github, name)(7, "  Keep the old format.\n")
                self.assertEqual(github.comments, [(7, f"{heading}\n\nKeep the old format.")])
                self.assertEqual(github.log, ["comment", "labels"])
                self.assertEqual(result["labels"], sorted([pr.MARK, "P1", "slot:2"]))
                self.assertTrue(pr.draft_job(github.get(7)))

    def test_an_empty_answer_keeps_the_question_open(self):
        for name in ("answer", "decide"):
            with self.subTest(name):
                github = GitHub(pull(7, "P1", "slot:2", pr.ASK, body=FOUND))
                self.refused(github, "expected nonempty", lambda: getattr(github, name)(7, " \n"))

    def test_only_an_open_question_takes_an_answer(self):
        asked = ("P1", "slot:2", pr.ASK)
        for case, p in (("no question", pull(7, "P1", "slot:2", body=FOUND)),
                        ("closed", pull(7, *asked, body=FOUND, state="closed")),
                        ("ready", pull(7, *asked, body=FOUND, draft=False))):
            with self.subTest(case):
                github = GitHub(p)
                self.refused(github, "not awaiting an answer", lambda: github.answer(7, "Yes"))
                self.refused(github, "no autonomous decision", lambda: github.decide(7, "Yes"))


class Decisions(unittest.TestCase):
    def test_workers_leave_the_question_of_a_request_to_the_user(self):
        github = GitHub(pull(7, "P1", "slot:2", pr.ASK))
        self.assertEqual(pr.plan(github.opens(), 2)["action"], "discover")
        with self.assertRaisesRegex(pr.Error, "no autonomous decision"):
            github.decide(7, "Yes")
        self.assertEqual(github.log, [])
        github.answer(7, "Yes")
        self.assertEqual(pr.plan(github.opens(), 2)["action"], "implement")

    def test_the_assigned_worker_decides_about_a_finding_first(self):
        waiting = pull(7, "P2", "slot:2", pr.ASK, body=FOUND)
        self.assertEqual(pr.plan([pull(8, "P1", "slot:2"), waiting], 2)["action"], "decide")
        self.assertNotEqual(pr.plan([waiting], 3)["action"], "decide")
        for label in (pr.BLOCK, pr.WORK):
            with self.subTest(label):
                github = GitHub(pull(7, "P2", "slot:2", pr.ASK, label, body=FOUND))
                self.assertNotEqual(pr.plan(github.opens(), 2)["action"], "decide")
                with self.assertRaisesRegex(pr.Error, "no autonomous decision"):
                    github.decide(7, "Yes")


class Events(unittest.TestCase):
    def test_an_event_is_marked_once(self):
        github = GitHub(pull(7, "P1", "slot:2"))
        first = github.seen(7, KEY, "Fixed in #8")
        self.assertEqual(github.seen(7, KEY, "Again"), first)
        self.assertEqual(github.comments, [(7, f"<!-- pr-factory seen {KEY} -->\nFixed in #8")])

    def test_an_event_needs_its_whole_key_and_a_result(self):
        github = GitHub(pull(7, "P1", "slot:2"))
        for key, text in ((KEY[:-1], "Fixed"), (KEY + "0", "Fixed"), (KEY.upper(), "Fixed"), (KEY, " ")):
            with self.subTest(key=key, text=text), self.assertRaises(pr.Error):
                github.seen(7, key, text)
        self.assertEqual(github.log, [])


if __name__ == "__main__":
    unittest.main()
