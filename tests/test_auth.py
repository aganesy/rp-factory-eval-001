import os
import subprocess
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

    @patch.dict(os.environ, {"CLAUDE_CODE_REMOTE": "true", "GITHUB_TOKEN": "fallback"}, clear=True)
    def test_github_token_is_the_fallback(self):
        self.assertEqual(pr.process_env("gh")["GH_TOKEN"], "fallback")
        self.assertNotIn("GITHUB_TOKEN", pr.process_env("gh"))
        self.assertNotIn("GH_TOKEN", pr.process_env("git"))

    def test_each_tool_gets_only_its_own_access(self):
        own = dict(git={"SSH_AUTH_SOCK", "GIT_SSL_CAINFO"}, gh={"GH_CONFIG_DIR", "DBUS_SESSION_BUS_ADDRESS"},
                   test={"VIRTUAL_ENV"}, bash=set())
        proxy = {"HTTPS_PROXY", "NO_PROXY", "https_proxy", "no_proxy"}
        foreign = {"GITHUB_TOKEN", "ANTHROPIC_API_KEY", "AWS_SECRET_ACCESS_KEY", "DATABASE_URL", "GIT_SSH_COMMAND"}
        names = set().union(*own.values(), proxy, foreign)
        for remote in ("true", "false"):
            with patch.dict(os.environ, {**dict.fromkeys(names, "x"), "PATH": "/bin", "CLAUDE_CODE_REMOTE": remote}, clear=True):
                for tool, expected in own.items():
                    with self.subTest(tool=tool, remote=remote):
                        env = pr.process_env(tool)
                        # A cloud proxy address can contain a credential, so tests of the project never see it.
                        cloud = proxy if remote == "true" and tool in ("git", "gh") else set()
                        self.assertEqual(names & set(env), expected | cloud)
                        self.assertEqual(env["PATH"], "/bin")
                        self.assertEqual((env["GIT_TERMINAL_PROMPT"], env["GH_PROMPT_DISABLED"]), ("0", "1"))


class ErrorRedaction(unittest.TestCase):
    SECRET = "https://user:fake-secret@example.com/project.git"

    def failure(self, *args, stdout="", stderr=None):
        result = subprocess.CompletedProcess(args, 1, stdout, stderr or f"fatal: unable to access '{self.SECRET}'")
        with patch.object(pr.subprocess, "run", return_value=result):
            with self.assertRaises(pr.Error) as caught:
                pr.run(*args)
        return caught.exception

    @patch.dict(os.environ, {"CLAUDE_CODE_REMOTE": "true"}, clear=True)
    def test_cloud_transport_errors_hide_credentials(self):
        for args in (("git", "fetch", "origin"), ("git", "push", "origin"), ("gh", "api", "user")):
            with self.subTest(args=args):
                message = str(self.failure(*args))
                self.assertNotIn("fake-secret", message)
                self.assertIn(f"{args[0]} {args[1]} failed in Claude cloud", message)

    @patch.dict(os.environ, {"CLAUDE_CODE_REMOTE": "true"}, clear=True)
    def test_cloud_error_keeps_the_http_status(self):
        message = str(self.failure("gh", "api", "user", stdout="HTTP/2.0 403 Forbidden\n\n{}"))
        self.assertIn("HTTP 403", message)

    def test_offline_git_error_does_not_blame_the_connection(self):
        with patch.dict(os.environ, {"CLAUDE_CODE_REMOTE": "true"}, clear=True):
            self.assertIn("needs no connection", str(self.failure("git", "rev-parse", "HEAD")))
            for command in ("fetch", "push", "ls-remote"):
                self.assertIn("GitHub connection", str(self.failure("git", command, "origin")))
        with patch.dict(os.environ, {}, clear=True):
            self.assertIn("fatal: bad revision", str(self.failure("git", "rev-parse", "x", stderr="fatal: bad revision 'x'")))

    def test_worktree_path_is_hidden_only_in_cloud(self):
        stderr = "fatal: bad object worktrees/private-name/HEAD"
        for remote, shown in (("true", False), ("false", True)):
            with self.subTest(remote=remote), patch.dict(os.environ, {"CLAUDE_CODE_REMOTE": remote}, clear=True):
                error = self.failure("git", "fetch", "origin", stderr=stderr)
                self.assertIsInstance(error, pr.IncompleteWorktree)
                self.assertEqual("private-name" in str(error), shown)
