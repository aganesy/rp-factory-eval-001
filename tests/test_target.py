import subprocess
import tempfile
import unittest
from pathlib import Path

import pr


class Target(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        self.git("init", "-q")
        self.git("remote", "add", "origin", "https://github.com/example/project.git")

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.folder, check=True)

    def test_mismatched_push_destination(self):
        self.assertEqual(pr.detect_repo(self.folder), "example/project")
        self.git("remote", "set-url", "--push", "origin", "git@github.com:example/other.git")
        with self.assertRaisesRegex(pr.Error, "fetch and push differ"):
            pr.detect_repo(self.folder)

    def test_accepted_url_forms(self):
        for url in ("https://github.com/example/project", "https://github.com/example/project/",
                    "https://GitHub.com/example/project.git", "git@github.com:example/project.git",
                    "ssh://git@github.com/example/project.git"):
            with self.subTest(url=url):
                self.git("remote", "set-url", "origin", url)
                self.assertEqual(pr.detect_repo(self.folder), "example/project")

    def test_rejected_origins(self):
        for url in ("https://gitlab.com/example/project.git", "https://github.com.example.org/example/project.git",
                    "http://github.com/example/project.git", "git@example.org:example/project.git",
                    "https://github.com/example", "https://github.com/example/project/extra",
                    "https://github.com/example/.."):
            with self.subTest(url=url):
                self.git("remote", "set-url", "origin", url)
                with self.assertRaisesRegex(pr.Error, "expected a GitHub.com origin"):
                    pr.detect_repo(self.folder)

    def test_several_urls_are_ambiguous(self):
        # The extra URL comes second, so reading only the first one would hide it.
        for flags in ((), ("--push",)):
            with self.subTest(flags=flags):
                self.git("remote", "set-url", "--add", *flags, "origin", "https://github.com/example/project.git")
                self.git("remote", "set-url", "--add", *flags, "origin", "https://github.com/example/other.git")
                with self.assertRaisesRegex(pr.Error, "one origin for fetch and push"):
                    pr.detect_repo(self.folder)
                self.git("remote", "remove", "origin")
                self.git("remote", "add", "origin", "https://github.com/example/project.git")

    def test_subdirectory_is_not_the_checkout_root(self):
        nested = Path(self.folder, "nested")
        nested.mkdir()
        with self.assertRaisesRegex(pr.Error, "checkout root"):
            pr.detect_repo(nested)
