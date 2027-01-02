import json
import os
from pathlib import Path
import subprocess
import tempfile
import types
import unittest
from unittest.mock import patch

import guard
import sessions


class FakeGitHub:
    """One coordination Draft with its comments. `race` adds the launch of a faster launcher."""
    base, repo, me = "main", "example/project", "operator"

    def __init__(self, options, race=None, **fields):
        data = dict(host=options.sessions, head="a" * 40, generation=[1, 1, 1], active={}, policy=sessions.policy(options),
                    bots=[], skill=sessions.fingerprint(), first_only=False, claude_cloud=True)
        self.pull = dict(state="open", draft=True, user=dict(login=self.me), base=dict(ref=self.base), changed_files=0,
                         head=dict(ref=sessions.BRANCH, sha="a" * 40, repo=dict(full_name=self.repo)),
                         body=sessions.body(dict(data, **fields)))
        self.comments, self.race = [], race

    def api(self, suffix):
        return self.pull

    def notes(self, n):
        return self.comments

    def comment(self, n, text):
        if self.race:
            self.note("launch", *self.race)
        self.comments.append(dict(id=len(self.comments) + 1, body=text))

    def note(self, kind, slot, token):
        self.comments.append(dict(id=len(self.comments) + 1,
                                  body=f"<!-- pr-factory session {kind} {slot} 1 {token} -->\nText"))


def options(slot=1, **changes):
    return types.SimpleNamespace(**{**dict(run=3, slot=slot, sessions="native-cloud", existing=False, env_id=None,
                                           restriction="", review_bot_id=[]), **changes})


class Launch(unittest.TestCase):
    def submit(self, github, a):
        return sessions.submit(github, a, None, "Work.", "b" * 40, {})

    def refused(self, github, message, a):
        before = len(github.comments)
        with self.assertRaisesRegex(ValueError, message):
            self.submit(github, a)
        self.assertEqual(len(github.comments), before)

    def test_prompt_carries_the_reserved_ticket_and_the_restrictions(self):
        a = options(2, restriction="Leave docs alone.")
        github = FakeGitHub(a)
        result = self.submit(github, a)
        self.assertEqual(result["permission_mode"], "acceptEdits")
        launched, joined = sessions.receipts(github, 3, sessions.read(github, 3))
        self.assertEqual((result["ticket"], joined), (f"3:2:1:{launched['2']}", set()))
        for text in (f"Run PF join {result['ticket']} once.", sessions.fingerprint(), "Leave docs alone."):
            self.assertIn(text, result["prompt"])

    def test_hooks_take_a_session_with_this_prompt_for_its_worker(self):
        a = options(2)
        result = self.submit(FakeGitHub(a), a)
        with tempfile.TemporaryDirectory() as folder:
            transcript = Path(folder, "transcript.jsonl")
            transcript.write_text(json.dumps(dict(type="user", message=dict(content=result["prompt"]))), encoding="utf-8")
            call = dict(transcript_path=str(transcript), cwd=folder)
            asked = guard.decide(dict(call, hook_event_name="PermissionRequest"))
            self.assertEqual(asked["hookSpecificOutput"]["decision"]["behavior"], "deny")
            joined = subprocess.CompletedProcess([], 0, "{}", "")
            with patch.object(guard.subprocess, "run", return_value=joined) as run:
                self.assertEqual(guard.decide(dict(call, hook_event_name="Stop"))["decision"], "block")
        self.assertEqual(run.call_args.args[0][-4:], ["--repo", "example/project", "join", result["ticket"]])

    def test_slot_is_reserved_only_once(self):
        github = FakeGitHub(options())
        self.submit(github, options())
        self.refused(github, "already submitted", options())
        self.submit(github, options(2))

    def test_slower_of_two_launchers_gets_no_ticket(self):
        github = FakeGitHub(options(), race=(1, "f" * 24))
        with self.assertRaisesRegex(ValueError, "lost concurrent session launch"):
            self.submit(github, options())

    def test_changed_options_are_refused(self):
        github = FakeGitHub(options())
        for change in (dict(restriction="Other"), dict(review_bot_id=[5]), dict(existing=True), dict(sessions="claude-cloud")):
            with self.subTest(change=change):
                self.refused(github, "launch options changed", options(**change))

    def test_finishing_run_and_unknown_slot_are_refused(self):
        self.refused(FakeGitHub(options(), finishing=True), "finishing", options())
        self.refused(FakeGitHub(options()), "outside this run", options(4))

    def test_first_worker_must_join_before_the_others_start(self):
        github = FakeGitHub(options(), first_only=True)
        self.refused(github, "confirm the first worker", options(2))
        token = self.submit(github, options())["ticket"].rsplit(":", 1)[1]
        self.refused(github, "confirm the first worker", options(2))
        github.note("join", 1, token)
        self.assertEqual(self.submit(github, options(2))["slot"], 2)


class Policy(unittest.TestCase):
    def test_workers_keep_the_bots_of_the_launch(self):
        github = FakeGitHub(options(), bots=[5, 9])
        ticket = "3:1:1:" + "a" * 24
        sessions.check_bots(github, ticket, [9, 5, 5])
        for bots in ([], [5], [5, 9, 11]):
            with self.subTest(bots=bots), self.assertRaisesRegex(ValueError, "bot policy changed"):
                sessions.check_bots(github, ticket, bots)

    def test_only_a_known_writable_mode_can_launch(self):
        for mode in ("acceptEdits", "default", "auto"):
            sessions.check_mode(mode)
        for mode in (None, "plan", "bypassPermissions"):
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                sessions.check_mode(mode)

    def test_clients_receive_no_tokens(self):
        secrets = ("GH_TOKEN", "GITHUB_TOKEN", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "OPENAI_API_KEY")
        with patch.dict(os.environ, {**dict.fromkeys(secrets, "fake"), "CLAUDE_CONFIG_DIR": "/config"}, clear=True):
            self.assertEqual(sessions.client_env(dict(PATH="/bin")), dict(PATH="/bin", CLAUDE_CONFIG_DIR="/config"))


if __name__ == "__main__":
    unittest.main()
