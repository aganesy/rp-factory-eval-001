import json
import os
import subprocess
import unittest
from unittest.mock import patch

import sessions

SHA = "a" * 40
CHECKOUT = {("branch", "--show-current"): "main", ("rev-parse", "HEAD"): SHA, ("status", "--porcelain"): ""}
CLAUDE = (0, json.dumps(dict(authMethod="claude.ai")), "")
CODEX = (0, "", "Logged in using ChatGPT\n")


class Preflight(unittest.TestCase):
    def check(self, host, status, env=(), checkout=(), env_id="project", installed=True):
        """Check one launch. Only the client, its environment and Git are replaced."""
        files = {**CHECKOUT, **dict(checkout)}
        with (patch.dict(os.environ, dict(env), clear=True),
              patch.object(sessions.shutil, "which", return_value="client" if installed else None),
              patch.object(sessions.subprocess, "run", return_value=subprocess.CompletedProcess([], *status)) as run):
            sessions.preflight(host, env_id, lambda *args: files[args], "main", SHA, {"PATH": "/bin"})
        return run

    def refused(self, message, host, status, **options):
        with self.assertRaisesRegex(ValueError, message):
            self.check(host, status, **options)

    def test_subscription_login_is_accepted(self):
        for host, status, command in (("claude-local", CLAUDE, ["claude", "auth", "status"]),
                                      ("claude-cloud", CLAUDE, ["claude", "auth", "status"]),
                                      ("codex-local", CODEX, ["codex", "login", "status"]),
                                      ("codex-cloud", CODEX, ["codex", "login", "status"])):
            with self.subTest(host=host):
                run = self.check(host, status)
                self.assertEqual(run.call_args.args[0], command)
                self.assertEqual(run.call_args.kwargs["env"], {"PATH": "/bin"})

    def test_host_sessions_need_no_client(self):
        self.check("native-cloud", CLAUDE, installed=False).assert_not_called()
        self.refused("claude CLI unavailable", "claude-local", CLAUDE, installed=False)

    def test_metered_or_foreign_access_is_refused(self):
        for host, status, names in (
                ("claude-local", CLAUDE, ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL",
                                          "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY")),
                ("codex-local", CODEX, ("OPENAI_API_KEY", "CODEX_API_KEY", "CODEX_ACCESS_TOKEN", "OPENAI_BASE_URL"))):
            for name in names:
                with self.subTest(name=name):
                    self.refused("subscription login", host, status, env={name: "1"})

    def test_failed_or_other_login_is_refused(self):
        for status in ((1, CLAUDE[1], ""), (0, json.dumps(dict(authMethod="api_key")), ""), (0, "{}", "")):
            with self.subTest(status=status):
                self.refused("verify Claude subscription login", "claude-local", status)
        for status in ((1, "", CODEX[2]), (0, "", "Logged in using an API key\n"), (0, "Not logged in\n", "")):
            with self.subTest(status=status):
                self.refused("verify Codex ChatGPT login", "codex-local", status)

    def test_cloud_launch_needs_the_audited_published_checkout(self):
        for checkout in ({("branch", "--show-current"): "topic"}, {("branch", "--show-current"): ""},
                         {("rev-parse", "HEAD"): "b" * 40}, {("status", "--porcelain"): " M app.py"}):
            with self.subTest(checkout=checkout):
                self.refused("clean, published checkout", "claude-cloud", CLAUDE, checkout=checkout)
                # A local session gets its own worktree of the audited commit.
                self.check("claude-local", CLAUDE, checkout=checkout)
        self.refused("without forced bundling", "claude-cloud", CLAUDE, env={"CCR_FORCE_BUNDLE": "1"})

    def test_environment_name_cannot_be_an_option(self):
        for env_id in (None, "", "--sandbox", "-c", "a b", "a\n", "é", "a" * 129):
            with self.subTest(env_id=env_id):
                self.refused("verified Codex Cloud environment", "codex-cloud", CODEX, env_id=env_id)
        self.check("codex-cloud", CODEX, env_id="Team_1.prod-eu")
