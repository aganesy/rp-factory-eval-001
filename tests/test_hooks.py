import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import cards
import guard
import limits

TICKET = "3:1:1:" + "a" * 24
PROMPT = (f"{cards.WORKER} Bind to GitHub operator operator in example/project. Use the skill. "
          f"Run PF join {TICKET} once.")


class Hooks(unittest.TestCase):
    def call(self, event, prompt=PROMPT, **fields):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        transcript = Path(folder.name, "transcript.jsonl")
        entries = [dict(type="summary"), dict(type="user", message=dict(content=prompt)),
                   dict(type="user", message=dict(content="later message"))]
        transcript.write_text("\n".join(map(json.dumps, entries)))
        return guard.decide(dict(hook_event_name=event, transcript_path=str(transcript), cwd=folder.name, **fields))

    def stop(self, code=0, stdout='{"finishing": false}', stderr="", **fields):
        result = subprocess.CompletedProcess([], code, stdout, stderr)
        with patch.object(guard.subprocess, "run", return_value=result) as run:
            decision = self.call("Stop", **fields)
        if run.called:
            self.assertEqual(run.call_args.args[0][-4:], ["--repo", "example/project", "join", TICKET])
        return decision

    def test_approval_requests_are_denied_only_in_workers(self):
        for prompt in (PROMPT, [dict(type="text", text=PROMPT)]):
            decision = self.call("PermissionRequest", prompt)["hookSpecificOutput"]["decision"]
            self.assertEqual(decision["behavior"], "deny")
        self.assertIsNone(self.call("PermissionRequest", "Explain this. " + PROMPT))

    def test_other_sessions_keep_their_commands_and_turns(self):
        self.assertIsNone(self.call("PreToolUse", "hello", tool_input=dict(command="sleep 60")))
        self.assertIsNone(self.stop(prompt="hello"))

    def test_foreground_wait_is_refused_but_a_background_job_is_not(self):
        decision = self.call("PreToolUse", tool_input=dict(command="sleep 60"))["hookSpecificOutput"]
        self.assertEqual(decision["permissionDecision"], "deny")
        self.assertIsNone(self.call("PreToolUse", tool_input=dict(command="sleep 60", run_in_background=True)))

    def test_full_suite_is_refused_through_the_hook(self):
        def command(text, **options):
            tracked = subprocess.CompletedProcess([], 0, "\n".join(Limits.FILES), "")
            with patch.object(guard.subprocess, "run", return_value=tracked):
                return self.call("PreToolUse", tool_input=dict(command=text, **options))
        for options in ({}, dict(run_in_background=True)):
            with self.subTest(options):
                decision = command("pytest", **options)["hookSpecificOutput"]
                self.assertEqual(decision["permissionDecision"], "deny")
                self.assertIn(limits.ADVICE, decision["permissionDecisionReason"])
        self.assertIsNone(command("pytest tests/test_1.py"))

    def test_very_large_output_is_refused_through_the_hook(self):
        with tempfile.NamedTemporaryFile() as large:
            large.write(b"x" * 40_001)
            large.flush()
            decision = self.call("PreToolUse", tool_input=dict(command=f"cat {large.name}"))["hookSpecificOutput"]
            self.assertEqual(decision["permissionDecision"], "deny")
            self.assertIn("cat would print", decision["permissionDecisionReason"])
            self.assertIsNone(self.call("PreToolUse", tool_input=dict(command=f"cat {large.name} | wc -c")))

    def test_open_run_sends_an_idle_worker_back(self):
        self.assertEqual(self.stop()["reason"], guard.CONTINUE)
        self.assertEqual(self.stop(stop_hook_active=True)["reason"], guard.CONTINUE)
        self.assertEqual(self.stop(1, stderr="network failure")["reason"], guard.CONTINUE)

    def test_worker_can_stop_when_told_to(self):
        for text in guard.OVER:
            self.assertIsNone(self.stop(1, stderr=text))
        self.assertIsNone(self.stop(last_assistant_message=f"Saved.\n{guard.EXIT} stopped by the user"))

    def test_finishing_run_asks_once_for_unsent_work(self):
        finishing = '{"finishing": true}'
        self.assertEqual(self.stop(stdout=finishing)["reason"], guard.FINISH)
        self.assertIsNone(self.stop(stdout=finishing, stop_hook_active=True))


class Limits(unittest.TestCase):
    FILES = [f"tests/test_{i}.py" for i in range(40)]

    def test_broad_runs_are_refused(self):
        for command in ("pytest", "pytest tests/", "python3 -m unittest", "python3 -B -m unittest discover -s tests",
                        "cd app && pytest -q", "bash -c 'pytest'"):
            with self.subTest(command=command):
                self.assertIsNotNone(limits.full_suite(command, ".", self.FILES))
        # A run without a selection is a full suite however small the project is.
        self.assertIsNotNone(limits.full_suite("pytest", ".", self.FILES[:3]))

    def test_named_tests_and_mentions_are_allowed(self):
        for command in ("pytest tests/test_1.py", "python3 -m unittest tests.test_1", "git commit -m 'run pytest'"):
            with self.subTest(command=command):
                self.assertIsNone(limits.full_suite(command, ".", self.FILES))

    def test_waiting_in_the_foreground_is_measured(self):
        for command in ("sleep 1m", "sleep 10; sleep 11", "while true; do sleep 1; done",
                        "for i in 1 2 3; do sleep 10; done"):
            with self.subTest(command=command):
                self.assertIsNotNone(limits.idle(command))
        for command in ("sleep 20", "echo 'sleep 90'"):
            with self.subTest(command=command):
                self.assertIsNone(limits.idle(command))
