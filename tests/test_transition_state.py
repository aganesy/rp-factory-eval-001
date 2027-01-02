import os
import unittest
from unittest.mock import patch

import pr

SHA, MOVED = "a" * 40, "b" * 40


class GitHub(pr.Factory):
    """`states` are the answers to the reads after a request. The last one repeats."""

    def __init__(self, *states):
        self.repo, self.early = "example/project", {}
        self.states, self.requests = list(states), []

    def get(self, n):
        state = self.states.pop(0) if len(self.states) > 1 else self.states[0]
        return dict(dict(number=n, state="open", draft=True, head=dict(sha=SHA)), **state)

    def api(self, path, method="GET", payload=None):
        self.requests.append((method, path))


class Request(unittest.TestCase):
    def test_cloud_session_uses_the_rest_route(self):
        for draft, route in ((False, "ready_for_review"), (True, "convert_to_draft")):
            with self.subTest(draft=draft), patch.dict(os.environ, {"CLAUDE_CODE_REMOTE": "true"}):
                github = GitHub({})
                github.set_draft(7, draft)
                self.assertEqual(github.requests, [("POST", f"/pulls/7/ccr/{route}")])

    def test_local_session_uses_the_client(self):
        for draft, undo in ((False, []), (True, ["--undo"])):
            with (self.subTest(draft=draft), patch.dict(os.environ, {"CLAUDE_CODE_REMOTE": "false"}),
                  patch.object(pr, "run") as run):
                GitHub({}).set_draft(7, draft)
                run.assert_called_once_with("gh", "pr", "ready", "7", *undo, "--repo", "github.com/example/project")


class Confirmation(unittest.TestCase):
    def setUp(self):
        sleep = patch.object(pr.time, "sleep")
        self.sleep = sleep.start()
        self.addCleanup(sleep.stop)

    def refused(self, message, github, draft=False):
        with self.assertRaisesRegex(pr.Error, message):
            github.confirm_transition(7, SHA, draft)
        self.assertEqual(github.early, {})

    def test_state_that_appears_late_is_awaited(self):
        for draft in (False, True):
            with self.subTest(draft=draft):
                self.sleep.reset_mock()
                github = GitHub(dict(draft=not draft), dict(draft=not draft), dict(draft=draft))
                github.confirm_transition(7, SHA, draft)
                self.assertEqual(self.sleep.call_count, 2)
                # The next read is served from the confirmed answer.
                self.assertEqual(github.early["/pulls/7"][1]["draft"], draft)

    def test_state_that_never_appears_is_an_error(self):
        self.refused("transition not confirmed", GitHub(dict(draft=True)))
        self.refused("transition not confirmed", GitHub(dict(draft=False)), draft=True)

    def test_other_head_or_closed_pr_is_an_error(self):
        for late in (dict(head=dict(sha=MOVED)), dict(state="closed")):
            with self.subTest(late=late):
                self.refused("changed during transition", GitHub(dict(draft=True), dict(draft=False, **late)))
