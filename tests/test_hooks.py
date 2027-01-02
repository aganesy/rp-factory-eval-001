import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import cards
import guard
import limits

FILES = [f"tests/test_{i}.py" for i in range(40)]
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
            tracked = subprocess.CompletedProcess([], 0, "\n".join(FILES), "")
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

    def test_lost_access_lets_a_worker_stop_on_the_second_try(self):
        self.assertIsNone(self.stop(1, stderr="network failure", stop_hook_active=True))

    def test_run_is_checked_from_the_project_root(self):
        answer = subprocess.CompletedProcess([], 0, '{"finishing": false}', "")
        for root in ("/project", None):
            with self.subTest(root=root), patch.dict(os.environ), patch.object(guard.subprocess, "run", return_value=answer) as run:
                os.environ.pop("CLAUDE_PROJECT_DIR", None)
                if root:
                    os.environ["CLAUDE_PROJECT_DIR"] = root
                self.call("Stop")
                used = run.call_args.kwargs["cwd"]
                self.assertEqual(used == root, bool(root))
                self.assertTrue(used)


class Process(unittest.TestCase):
    """Claude Code starts the file itself and reads its output."""

    def hook(self, text):
        return subprocess.run([sys.executable, "-B", guard.__file__], input=text, capture_output=True, text=True, timeout=30)

    def request(self, prompt, command):
        with tempfile.TemporaryDirectory() as folder:
            transcript = Path(folder, "transcript.jsonl")
            transcript.write_text(json.dumps(dict(type="user", message=dict(content=prompt))))
            return self.hook(json.dumps(dict(hook_event_name="PreToolUse", transcript_path=str(transcript), cwd=folder,
                                             tool_input=dict(command=command))))

    def test_refusal_is_printed_as_json_and_consent_as_nothing(self):
        refused = self.request(PROMPT, "sleep 60")
        self.assertEqual(json.loads(refused.stdout)["hookSpecificOutput"]["permissionDecision"], "deny", refused.stderr)
        for prompt, command in ((PROMPT, "git status"), ("hello", "sleep 60")):
            with self.subTest(prompt=prompt[:10], command=command):
                result = self.request(prompt, command)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))

    def test_error_in_the_hook_never_blocks_the_session(self):
        for text in ("", "{}", '{"hook_event_name": "Stop", "transcript_path": "/missing"}'):
            with self.subTest(text=text):
                result = self.hook(text)
                self.assertEqual((result.returncode, result.stdout), (0, ""))
                self.assertIn("PR-Factory guard:", result.stderr)
