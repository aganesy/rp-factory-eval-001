import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import pr

PULL = "repos/example/project/pulls/7"
REPO = "repos/example/project"


def answer(status=200, body=None, etag=None):
    text = f"HTTP/2.0 {status} Status\n" + (f"etag: {etag}\n" if etag else "") + "\n" + json.dumps(body)
    return subprocess.CompletedProcess([], 0 if status < 300 else 1, text if body is not None else text.replace("null", ""), "")


class AnswerCache(unittest.TestCase):
    """Replace only the gh process. The stored answers are real files."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.answers, self.calls = [], []
        for change in (patch.object(pr, "store", Path(folder.name)), patch.object(pr, "pace"),
                       patch.dict(pr.budget, clear=True), patch.dict(pr.spent, counted=0, free=0),
                       patch.dict(os.environ, {"CLAUDE_CODE_REMOTE": "true"}),
                       patch.object(pr.subprocess, "run", self.gh)):
            change.start()
            self.addCleanup(change.stop)

    def gh(self, args, **options):
        self.calls.append(args)
        return self.answers.pop(0)

    def conditions(self):
        return [next((x.partition(": ")[2] for x in call if x.startswith("If-None-Match")), None) for call in self.calls]

    def test_unchanged_answer_is_served_and_a_changed_one_replaces_it(self):
        self.answers = [answer(body=dict(number=7), etag='"one"'), answer(304), answer(body=dict(number=8), etag='"two"'),
                        answer(304)]
        self.assertEqual([pr.request(PULL)["number"] for _ in range(4)], [7, 7, 8, 8])
        self.assertEqual(self.conditions(), [None, '"one"', '"one"', '"two"'])
        self.assertEqual(pr.spent, dict(counted=2, free=2))

    def test_answer_belongs_to_its_exact_address(self):
        self.answers = [answer(body=[1], etag='"one"'), answer(body=[2], etag='"two"')]
        self.assertEqual([pr.request(PULL + "/files?page=1"), pr.request(PULL + "/files?page=2")], [[1], [2]])
        self.assertEqual(self.conditions(), [None, None])

    def test_write_neither_uses_nor_replaces_an_answer(self):
        self.answers = [answer(body=dict(number=7), etag='"one"'), answer(body=dict(number=9), etag='"write"'), answer(304)]
        pr.request(PULL)
        self.assertEqual(pr.request(PULL, "PATCH", dict(title="New"))["number"], 9)
        self.assertEqual(pr.request(PULL)["number"], 7)
        self.assertEqual(self.conditions(), [None, None, '"one"'])

    def test_damaged_answer_is_read_again(self):
        for text in ("", "[", "3", "[1]"):
            with self.subTest(text=text):
                self.answers, self.calls = [answer(body=dict(number=8), etag='"two"')], []
                pr.cached(PULL).write_text(text)
                self.assertEqual(pr.request(PULL)["number"], 8)
                self.assertEqual(self.conditions(), [None])

    def test_only_account_and_repository_are_reused_unasked_for_ten_minutes(self):
        for path in ("user", REPO):
            with self.subTest(path=path):
                self.answers, self.calls = [answer(body=dict(name="a"), etag='"one"'), answer(304)], []
                self.assertEqual([pr.request(path), pr.request(path)], [dict(name="a")] * 2)
                self.assertEqual(len(self.calls), 1)
                file = pr.cached(path)
                old = file.stat().st_mtime - 601
                os.utime(file, (old, old))
                self.assertEqual(pr.request(path), dict(name="a"))
                self.assertEqual(self.conditions(), [None, '"one"'])

    def test_refused_read_does_not_serve_the_earlier_answer(self):
        self.answers = [answer(body=dict(number=7), etag='"one"'), answer(404)]
        pr.request(PULL)
        with self.assertRaisesRegex(pr.Error, "HTTP 404"):
            pr.request(PULL)
