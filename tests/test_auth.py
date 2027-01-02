import os
import unittest
from unittest.mock import patch

import pr


class SessionAuth(unittest.TestCase):
    @patch.dict(os.environ, {"CLAUDE_CODE_REMOTE": "true", "GH_TOKEN": "fake"}, clear=True)
    def test_only_gh_receives_session_token(self):
        self.assertEqual(pr.process_env("gh")["GH_TOKEN"], "fake")
        for tool in ("test", "git", "bash"):
            self.assertNotIn("GH_TOKEN", pr.process_env(tool))
        self.assertTrue(pr.cloud())

    @patch.dict(os.environ, {"GH_TOKEN": "fake"}, clear=True)
    def test_local_login_is_unchanged(self):
        self.assertNotIn("GH_TOKEN", pr.process_env("gh"))
