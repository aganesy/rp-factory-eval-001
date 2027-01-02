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
import sessions
import setup_ci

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

    def test_every_end_of_a_session_is_recognized_by_its_real_message(self):
        token = TICKET.split(":")[-1]
        data = dict(host="native-cloud", head="d" * 40, generation=[1], active={}, policy="", bots=[],
                    skill=sessions.fingerprint(), first_only=False, claude_cloud=True)

        class Run:
            """An open run with one slot. Its worker was launched with the ticket."""
            me, base, repo = "operator", "main", "example/project"

            def __init__(self, launched=token, state="open", **changes):
                self.launched = launched
                self.pull = dict(number=3, state=state, draft=True, user=dict(login=self.me), base=dict(ref=self.base),
                                 head=dict(ref=sessions.BRANCH, sha="d" * 40, repo=dict(full_name=self.repo)),
                                 changed_files=0, body=sessions.body(dict(data, **changes)))

            def coordination(self, n):
                return self.pull

            def notes(self, n):
                return [dict(id=i, body=f"<!-- pr-factory session {kind} 1 1 {self.launched} -->")
                        for i, kind in enumerate(("launch", "join"))]

        sessions.check_in(Run(), TICKET, join=True)
        for name, run in (("closed run", Run(state="closed")), ("replaced worker", Run(generation=[2])),
                          ("lost launch", Run(launched="b" * 24)), ("other installation", Run(skill="0" * 64))):
            with self.subTest(name):
                with self.assertRaises(ValueError) as refused:
                    sessions.check_in(run, TICKET, join=True)
                self.assertIsNone(self.stop(1, stderr=f"PR-Factory FAILED: {refused.exception}"))

    def test_mentioning_the_exit_line_does_not_end_a_worker(self):
        for text in (f"I will end with '{guard.EXIT} REASON' later.", f"{guard.EXIT} REASON\n" + "Still at work.\n" * 3):
            with self.subTest(text=text):
                self.assertEqual(self.stop(last_assistant_message=text)["reason"], guard.CONTINUE)

    def test_quoted_worker_prompt_changes_nothing_in_another_session(self):
        prompt = "Explain this. " + PROMPT
        self.assertIsNone(self.stop(prompt=prompt))
        self.assertIsNone(self.call("PreToolUse", prompt, tool_input=dict(command="sleep 60")))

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


class Registered(unittest.TestCase):
    """The hooks as PF setup writes them into the settings of a project."""

    def run_hook(self, event, tool, **fields):
        entry = setup_ci.HOOKS[event]
        self.assertIn(entry.get("matcher", "*"), ("*", tool))
        with tempfile.TemporaryDirectory() as folder:  # A worker can be in another folder than the project.
            transcript = Path(folder, "transcript.jsonl")
            transcript.write_text(json.dumps(dict(type="user", message=dict(content=PROMPT))))
            call = dict(fields, hook_event_name=event, transcript_path=str(transcript), cwd=folder)
            env = dict(os.environ, CLAUDE_PROJECT_DIR=str(Path(__file__).resolve().parents[1]))
            result = subprocess.run(["sh", "-c", entry["hooks"][0]["command"]], input=json.dumps(call), cwd=folder, env=env,
                                    capture_output=True, text=True, timeout=30)
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        return json.loads(result.stdout)["hookSpecificOutput"] if result.stdout else None

    def test_registered_commands_run_from_any_folder(self):
        command = dict(command="sleep 60")
        self.assertEqual(self.run_hook("PreToolUse", "Bash", tool_input=command)["permissionDecision"], "deny")
        self.assertEqual(self.run_hook("PermissionRequest", "Write")["decision"]["behavior"], "deny")
        self.assertIsNone(self.run_hook("Stop", None, last_assistant_message=f"{guard.EXIT} access lost"))

    def test_host_waits_longer_than_the_hook(self):
        # A hook that the host cuts off gives no answer, so an idle worker would stop.
        entry = dict(type="user", message=dict(content=PROMPT))
        calls = (("Stop", {}, '{"finishing": false}'), ("PreToolUse", dict(tool_input=dict(command="ls")), ""))
        for event, fields, stdout in calls:
            with self.subTest(event), tempfile.TemporaryDirectory() as folder:
                transcript = Path(folder, "transcript.jsonl")
                transcript.write_text(json.dumps(entry))
                answer = subprocess.CompletedProcess([], 0, stdout, "")
                with patch.object(guard.subprocess, "run", return_value=answer) as run:
                    guard.decide(dict(fields, hook_event_name=event, transcript_path=str(transcript), cwd=folder))
                self.assertLess(run.call_args.kwargs["timeout"], setup_ci.HOOKS[event]["hooks"][0]["timeout"])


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
