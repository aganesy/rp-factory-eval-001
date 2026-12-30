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

    @patch.dict(os.environ, {"CODEX_ENVIRONMENT_ID": "test", "GH_TOKEN": "fake",
                             "HTTPS_PROXY": "https://proxy.invalid"}, clear=True)
    def test_proxy_scope(self):
        for tool in ("gh", "git"):
            self.assertEqual(pr.process_env(tool)["HTTPS_PROXY"], "https://proxy.invalid")
        self.assertNotIn("HTTPS_PROXY", pr.process_env("test"))
