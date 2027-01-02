import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
import zipfile

import yaml

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "game/tools"
FILES = ["openworld-linux.tar.gz", "openworld-macos.zip", "openworld-windows.zip"]
# Exports a small game, or runs one. The settings come from the test.
ENGINE = '''if [[ "$*" == *--export-release* ]]; then
  [[ "${@: -2:1}" != "$BROKEN" ]] || exit "$EXPORT_CODE"
  printf '#!/bin/bash\\n%s\\n' "$GAME" > "${@: -1}"; chmod +x "${@: -1}"
elif [[ "$*" == *check_pack.gd* ]]; then
  exit "$CHUNKS_CODE"
elif [[ "$*" == *--main-pack* ]]; then
  eval "$CHECKED"
elif [[ "$*" == *write_help.gd* ]]; then
  printf "$HELP" > "${@: -1}"; eval "$AFTER_HELP"
fi
'''
# Keeps the assets of one release in a file, like GitHub.
GH = '''#!/usr/bin/env python3
import json, os, re, sys
args, path = sys.argv[1:], os.environ["STATE"]
state = json.load(open(path))
assets, command = state["assets"], " ".join(args)
if os.environ["FAIL"] and re.search(os.environ["FAIL"], command):
    sys.exit("HTTP 502")
if args[:2] == ["release", "view"]:
    sys.exit(0 if state["release"] else 1)
elif args[:2] == ["release", "create"]:
    assert "--prerelease" in args and args[args.index("--target") + 1] == "b" * 40
    state["release"] = True
elif args[:2] == ["release", "upload"]:
    state["next"] += 1
    assets[args[3]] = [state["next"], open(args[3]).read()]
elif args[:2] == ["release", "edit"]:
    state["notes"] = open(args[args.index("--notes-file") + 1]).read()
elif "/releases/tags/" in args[1]:
    print(7)
elif args[1].endswith("/releases/7/assets"):
    name = re.search('name == "(.*)"', args[3])[1]
    print(*[x[0] for n, x in assets.items() if n == name])
else:
    name = next(n for n, x in assets.items() if str(x[0]) == args[3].rsplit("/", 1)[1])
    found = assets.pop(name)
    if args[2] == "PATCH":
        new = args[args.index("-f") + 1].removeprefix("name=")
        assert new not in assets, "GitHub refuses a second asset with this name"
        assets[new] = found
json.dump(state, open(path, "w"))
'''


def execute(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text if text.startswith("#!") else "#!/bin/bash\n" + text, encoding="utf-8")
    path.chmod(0o755)


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.env = dict(PATH=f"{self.folder}/bin:{os.environ['PATH']}", HOME=str(self.folder))

    def bash(self, *args, **env):
        return subprocess.run(["bash", *map(str, args)], env=dict(self.env, **env), cwd=self.folder, capture_output=True, text=True)


class Export(Case):
    """Run export.sh with a replacement for the engine, so no test needs a download."""

    def setUp(self):
        super().setUp()
        game = self.folder / "game"
        for name in ("export.sh", "import.sh"):
            execute(game / "tools" / name, (TOOLS / name).read_text(encoding="utf-8"))
        execute(game / "tools/check.sh", 'exit "$CHECK_CODE"\n')
        execute(game / "tools/godot.sh", f'echo "{self.folder}/engine"\n')
        execute(game / "tools/templates.sh", f'echo "{self.folder}/templates"\n')
        execute(self.folder / "engine", ENGINE)
        (self.folder / "templates").mkdir()
        (self.folder / "templates/version.txt").write_text("4.8.stable\n")
        for args in (("init", "-q"), ("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-q",
                                      "--allow-empty", "-m", "Start")):
            subprocess.run(["git", *args], cwd=self.folder, check=True)

    def export(self, folder="out", **env):
        defaults = dict(CHECK_CODE="0", BROKEN="", EXPORT_CODE="0", GAME="exec sleep 9", HELP="Jump with Space.\n", AFTER_HELP="", CHECKED="exec sleep 9", CHUNKS_CODE="0", GAME_START_SECONDS="0.2")
        return self.bash("game/tools/export.sh", folder, **{**defaults, **env})

    def test_working_game_is_packed_with_notes(self):
        result = self.export()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(sorted(x.name for x in (self.folder / "out").iterdir()), ["notes.md", *FILES])
        notes = (self.folder / "out/notes.md").read_text(encoding="utf-8")
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=self.folder, text=True).strip()
        for text in (commit, "Jump with Space.", "Run anyway", "Open Anyway", *FILES):
            self.assertIn(text, notes)
        self.assertNotEqual(self.export().returncode, 0, "Old files must not mix with new ones.")

    def test_broken_game_gets_no_notes_and_fails(self):
        for name, env in (("script does not load", dict(CHECK_CODE="1")),
                          ("export fails", dict(BROKEN="Windows", EXPORT_CODE="1")),
                          ("export writes nothing", dict(BROKEN="macOS")),
                          ("game ends", dict(GAME="exit 0")), ("game crashes", dict(GAME="exit 139")),
                          ("game reports an error", dict(GAME="echo 'ERROR: No scene'; exec sleep 9")),
                          ("help is missing", dict(HELP="")), ("chunk is missing", dict(CHUNKS_CODE="1")),
                          # A release build does not show this one.
                          ("script error", dict(CHECKED="echo 'SCRIPT ERROR: Out of bounds'; exec sleep 9")),
                          ("map reports an error",
                           dict(CHECKED="[[ $* != *adventure.tscn* ]] || echo 'ERROR: No chunk'; exec sleep 9"))):
            with self.subTest(name):
                self.assertNotEqual(self.export(name.replace(" ", "-"), **env).returncode, 0)
                self.assertFalse((self.folder / name.replace(" ", "-") / "notes.md").exists())

    def test_script_that_cannot_read_the_help_is_stopped_and_shown(self):
        result = self.export(HELP="", HELP_SECONDS="0.5", AFTER_HELP="echo 'SCRIPT ERROR: No node'; sleep 9; touch ended")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("SCRIPT ERROR: No node", result.stderr)
        self.assertIn("help text", result.stderr)
        self.assertFalse((self.folder / "ended").exists(), "It ran until its own end.")


class Templates(Case):
    def templates(self, damaged=False):
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as file:
            for name in ("version.txt", "windows_release_x86_64.exe", "linux_release.x86_64", "macos.zip", "web_release.zip"):
                file.writestr("templates/" + name, name)
        script = (TOOLS / "templates.sh").read_text(encoding="utf-8")
        script = re.sub("^sha512=.*$", "sha512=" + hashlib.sha512(archive.getvalue()).hexdigest(), script, flags=re.M)
        (self.folder / "release").write_bytes(archive.getvalue() + b"x" * damaged)
        execute(self.folder / "templates.sh", script)
        execute(self.folder / "bin/curl", f'''echo "${{@: -1}}" >> "{self.folder}/asked"
while [[ "$1" != -o ]]; do shift; done
cp "{self.folder}/release" "$2"
''')
        return self.bash("templates.sh")

    def test_only_a_verified_download_is_kept_and_reused(self):
        self.assertIn("does not match its checksum", self.templates(damaged=True).stderr)
        first, second = self.templates(), self.templates()
        self.assertEqual((first.returncode, first.stdout), (0, second.stdout), first.stderr)
        self.assertEqual(sorted(x.name for x in Path(first.stdout.strip()).iterdir()),
                         ["linux_release.x86_64", "macos.zip", "version.txt", "windows_release_x86_64.exe"])
        self.assertEqual(len((self.folder / "asked").read_text().splitlines()), 2)

    def test_templates_match_the_engine(self):
        versions = {re.search("^version=(.*)$", (TOOLS / x).read_text(encoding="utf-8"), re.M)[1] for x in ("godot.sh", "templates.sh")}
        self.assertEqual(len(versions), 1)


class Publish(Case):
    """Run the step of the workflow with a replacement for gh."""

    def setUp(self):
        super().setUp()
        jobs = yaml.load((ROOT / ".github/workflows/game-build.yml").read_text(encoding="utf-8"), Loader=yaml.BaseLoader)["jobs"]
        self.assertEqual(jobs["publish"]["needs"], "build")
        self.script = self.folder / "publish.sh"
        self.script.write_text(jobs["publish"]["steps"][-1]["run"], encoding="utf-8")
        self.state = self.folder / "state.json"
        self.state.write_text(json.dumps(dict(release=False, next=0, assets={}, notes="")))
        execute(self.folder / "bin/gh", GH)

    def publish(self, version, fail=""):
        (self.folder / "game").mkdir(exist_ok=True)
        for name in (*FILES, "notes.md"):
            (self.folder / "game" / name).write_text(version)
        return self.bash(self.script, STATE=str(self.state), FAIL=fail, TAG="game-latest", GH_REPO="example/project",
                         GITHUB_SHA="b" * 40).returncode

    def published(self):
        state = json.loads(self.state.read_text())
        return {name: text for name, (_, text) in state["assets"].items()}, state["notes"]

    def test_each_build_replaces_the_last_under_the_same_names(self):
        for version in ("first", "second"):
            self.assertEqual(self.publish(version), 0)
            self.assertEqual(self.published(), (dict.fromkeys(FILES, version), version))

    def test_failed_upload_leaves_the_last_build(self):
        self.publish("first")
        self.assertNotEqual(self.publish("second", fail="release upload .* new-openworld-macos"), 0)
        files, notes = self.published()
        self.assertEqual(({x: files[x] for x in FILES}, notes), (dict.fromkeys(FILES, "first"), "first"))
        # The next run also removes what the failed one left.
        self.assertEqual(self.publish("third"), 0)
        self.assertEqual(self.published(), (dict.fromkeys(FILES, "third"), "third"))

    def test_failed_rename_puts_the_last_file_back(self):
        self.publish("first")
        # The fourth to sixth upload are those of the second build.
        self.assertNotEqual(self.publish("second", fail="PATCH .*/4 -f name=openworld-"), 0)
        files, notes = self.published()
        self.assertEqual(({x: files[x] for x in FILES}, notes), (dict.fromkeys(FILES, "first"), "first"))
        self.assertEqual(self.publish("third"), 0)
        self.assertEqual(self.published(), (dict.fromkeys(FILES, "third"), "third"))

    def test_run_that_could_not_remove_the_old_file_is_cleaned_up(self):
        self.publish("first")
        self.assertNotEqual(self.publish("second", fail="DELETE"), 0)
        self.assertEqual(self.publish("third"), 0)
        self.assertEqual(self.published(), (dict.fromkeys(FILES, "third"), "third"))


if __name__ == "__main__":
    unittest.main()
