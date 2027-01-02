import hashlib
import io
import os
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

import limits

ROOT = Path(__file__).resolve().parent.parent
NAME = "Godot_v4.8-stable_linux.x86_64"


def execute(path, text):
    path.write_text("#!/bin/bash\n" + text, encoding="utf-8")
    path.chmod(0o755)


class Download(unittest.TestCase):
    """Run godot.sh with a replacement for curl, so no test needs the network."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as file:
            file.writestr(NAME, "#!/bin/bash\necho engine\n")
        (self.folder / "release.zip").write_bytes(archive.getvalue())
        script = (ROOT / "game/tools/godot.sh").read_text(encoding="utf-8")
        pinned = next(x for x in script.splitlines() if x.startswith("sha512="))
        self.script = self.folder / "godot.sh"
        self.script.write_text(script.replace(pinned, "sha512=" + hashlib.sha512(archive.getvalue()).hexdigest()), encoding="utf-8")
        (self.folder / "bin").mkdir()
        # The path for the download follows -o. The address comes last.
        execute(self.folder / "bin/curl", f'''echo "${{@: -1}}" >> "{self.folder}/asked"
while [[ "$1" != -o ]]; do shift; done
cp "{self.folder}/release.zip" "$2"
''')

    def godot(self):
        env = dict(PATH=f"{self.folder}/bin:{os.environ['PATH']}", HOME=str(self.folder), GODOT_CACHE=str(self.folder / "cache"))
        return subprocess.run(["bash", str(self.script)], env=env, capture_output=True, text=True)

    def test_verified_build_is_downloaded_once(self):
        first, second = self.godot(), self.godot()
        self.assertEqual((first.returncode, second.returncode), (0, 0), first.stderr + second.stderr)
        self.assertEqual(first.stdout, second.stdout)
        self.assertEqual(subprocess.check_output([first.stdout.strip()], text=True), "engine\n")
        asked = (self.folder / "asked").read_text(encoding="utf-8").splitlines()
        self.assertEqual(asked, [f"https://github.com/godotengine/godot/releases/download/4.8-stable/{NAME}.zip"])
        self.assertEqual([x.name for x in (self.folder / "cache/4.8-stable").iterdir()], [NAME])

    def test_changed_download_is_never_installed(self):
        with (self.folder / "release.zip").open("ab") as file:
            file.write(b"changed")
        result = self.godot()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("does not match its checksum", result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertEqual(list((self.folder / "cache/4.8-stable").iterdir()), [])


class Scheduled(unittest.TestCase):
    def test_both_suites_run_and_either_can_fail_the_run(self):
        for script in ("hourly.sh", "full.sh"):
            for python, game in ((0, 0), (1, 0), (0, 1)):
                with self.subTest(script=script, python=python, game=game), tempfile.TemporaryDirectory() as name:
                    folder = Path(name)
                    (folder / "game/tools").mkdir(parents=True)
                    (folder / "bin").mkdir()
                    execute(folder / "bin/python3", f"echo python; exit {python}\n")
                    execute(folder / "game/tools/test.sh", f"echo game; exit {game}\n")
                    result = subprocess.run(["bash", "-euo", "pipefail", str(ROOT / ".github/pr-factory" / script)], cwd=folder,
                                            env=dict(PATH=f"{folder}/bin:{os.environ['PATH']}"), capture_output=True, text=True)
                    self.assertEqual(result.stdout, "python\ngame\n")
                    self.assertEqual(result.returncode, python or game)


class Limit(unittest.TestCase):
    """Workers run the tests of their change. The whole suite is for the scheduled runs."""

    def reason(self, command):
        return limits.full_suite(command, str(ROOT), [])

    def test_a_run_of_all_game_tests_is_refused(self):
        for command in ("bash game/tools/test.sh", "./game/tools/test.sh", "cd game && bash tools/test.sh", "bash /work/game/tools/test.sh",
                        "timeout 300 bash game/tools/test.sh 2>&1 | tail -5", "GAME_TEST_SECONDS=5 bash game/tools/test.sh"):
            with self.subTest(command=command):
                self.assertIn("broad test run", self.reason(command) or "")

    def test_named_files_and_other_commands_are_allowed(self):
        for command in ("bash game/tools/test.sh game/tests/test_project.gd", "bash game/tools/check.sh", "cat game/tools/test.sh",
                        "git diff game/tools/test.sh"):
            with self.subTest(command=command):
                self.assertIsNone(self.reason(command))


if __name__ == "__main__":
    unittest.main()
