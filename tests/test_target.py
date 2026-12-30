import subprocess
import tempfile
import unittest

import pr


class Target(unittest.TestCase):
    def test_mismatched_push_destination(self):
        with tempfile.TemporaryDirectory() as folder:
            def git(*args):
                subprocess.run(["git", *args], cwd=folder, check=True)

            git("init", "-q")
            git("remote", "add", "origin", "https://github.com/example/project.git")
            self.assertEqual(pr.detect_repo(folder), "example/project")
            git("remote", "set-url", "--push", "origin", "git@github.com:example/other.git")
            with self.assertRaisesRegex(pr.Error, "fetch and push differ"):
                pr.detect_repo(folder)
