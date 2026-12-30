import os
import unittest
from unittest.mock import patch

import pr


class SessionAuth(unittest.TestCase):
    @patch.dict(os.environ, {"CODEX_ENVIRONMENT_ID": "test", "GH_TOKEN": "fake"}, clear=True)
    def test_only_gh_receives_session_token(self):
        self.assertEqual(pr.process_env("gh")["GH_TOKEN"], "fake")
        for tool in ("test", "git", "bash"):
            self.assertNotIn("GH_TOKEN", pr.process_env(tool))
        self.assertFalse(pr.cloud())

    @patch.dict(os.environ, {"GH_TOKEN": "fake"}, clear=True)
    def test_local_login_is_unchanged(self):
        self.assertNotIn("GH_TOKEN", pr.process_env("gh"))

    @patch.dict(os.environ, {"CODEX_ENVIRONMENT_ID": "test", "HTTPS_PROXY": "https://proxy.invalid",
                             "GH_TOKEN": "fake", "OPENAI_API_KEY": "fake"}, clear=True)
    def test_managed_codex_client_route(self):
        for host in ("codex-local", "codex-cloud"):
            env = pr.sessions.client_env(pr.process_env("client"), host)
            self.assertEqual(env["HTTPS_PROXY"], "https://proxy.invalid")
            self.assertNotIn("GH_TOKEN", env)
            self.assertNotIn("OPENAI_API_KEY", env)
        self.assertNotIn("HTTPS_PROXY", pr.sessions.client_env({}, "claude-local"))
        self.assertNotIn("HTTPS_PROXY", pr.process_env("test"))
        del os.environ["CODEX_ENVIRONMENT_ID"]
        self.assertNotIn("HTTPS_PROXY", pr.sessions.client_env({}, "codex-local"))

    @patch.dict(os.environ, {"CODEX_ENVIRONMENT_ID": "test", "HTTPS_PROXY": "https://proxy.invalid",
                             "GH_TOKEN": "parent", "GITHUB_TOKEN": "private"}, clear=True)
    def test_worker_uses_managed_proxy_without_parent_token(self):
        env = pr.sessions.client_env(pr.process_env("client"), "codex-local")
        self.assertNotIn("GH_TOKEN", env)
        self.assertNotIn("GITHUB_TOKEN", env)
        with patch.dict(os.environ, env, clear=True):
            self.assertEqual(pr.process_env("gh")["GH_TOKEN"], "managed-proxy")
            for tool in ("gh", "git"):
                self.assertEqual(pr.process_env(tool)["HTTPS_PROXY"], "https://proxy.invalid")
            self.assertNotIn("GH_TOKEN", pr.process_env("git"))
            self.assertNotIn("HTTPS_PROXY", pr.process_env("test"))

    @patch.dict(os.environ, {"CODEX_ENVIRONMENT_ID": "test"}, clear=True)
    @patch("sessions.shutil.which", return_value="codex")
    @patch("sessions.subprocess.run")
    def test_login_status_alone_does_not_authorize_start(self, run, which):
        from subprocess import CompletedProcess
        for host, command in (("codex-local", "sandbox"), ("codex-cloud", "cloud")):
            for code in (0, 1):
                run.side_effect = [CompletedProcess([], 0, "", "Logged in using ChatGPT"),
                                   CompletedProcess([], code)]
                if code:
                    with self.assertRaisesRegex(ValueError, "sandbox|Cloud tasks"):
                        pr.sessions.preflight(host, "test", None, "main", "sha", {})
                else:
                    pr.sessions.preflight(host, "test", None, "main", "sha", {})
                self.assertEqual(run.call_args.args[0][:2], ["codex", command])
