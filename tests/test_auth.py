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
