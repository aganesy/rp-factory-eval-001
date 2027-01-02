import copy
import json
from pathlib import Path
import tempfile
import unittest

import setup_ci

REPO = "example/project"
RULE = f"Bash(python3 {setup_ci.HELPER} --repo {REPO} *)"
SHA = "a" * 40


class FakeGit:
    """Serve committed and staged files without a repository."""

    def __init__(self, folder=".", **trees):
        self.folder, self.trees = str(folder), trees

    def __call__(self, command, *args, cwd=None):
        if command == "rev-parse":
            return self.folder if args == ("--show-toplevel",) else SHA
        if command == "write-tree":
            return "staged"
        if command == "diff":
            return "\0".join(self.trees["staged"]) + "\0" if "--name-only" in args else ""
        if command == "show":
            tree, _, path = args[0].partition(":")
            return self.trees[tree][path][1]
        if command == "ls-tree" and args[:2] == ("-r", "--name-only"):
            return "\n".join(self.trees[args[2]])
        if command == "ls-tree":
            entry = self.trees[args[0]].get(args[-1])
            return f"{entry[0]} blob {SHA}\t{args[-1]}" if entry else ""
        raise AssertionError((command, *args))


def file(text="", mode="100644"):
    return mode, text


class HostSettings(unittest.TestCase):
    def proposal(self, settings=None, helper=True):
        tree = {setup_ci.HELPER: file()} if helper else {}
        if settings is not None:
            tree[setup_ci.HOST] = file(settings if isinstance(settings, str) else json.dumps(settings))
        return setup_ci.permissions(FakeGit(base=tree), "base", REPO)

    def test_existing_settings_are_kept(self):
        own = dict(matcher="Bash", hooks=[dict(type="command", command="./own.sh")])
        before = dict(model="custom", permissions=dict(allow=["Bash(make lint)"], deny=["Read(.env)"]),
                      hooks=dict(PreToolUse=[own]))
        after = self.proposal(copy.deepcopy(before))["proposed"]
        self.assertEqual(after["model"], "custom")
        self.assertEqual(after["permissions"], dict(allow=["Bash(make lint)", RULE], deny=["Read(.env)"]))
        self.assertEqual(after["hooks"]["PreToolUse"], [own, setup_ci.HOOKS["PreToolUse"]])

    def test_complete_settings_need_no_change(self):
        complete = self.proposal()["proposed"]
        report = self.proposal(complete)
        self.assertEqual(report["missing"], [])
        self.assertNotIn("proposed", report)

    def test_only_the_obsolete_hook_is_removed(self):
        own = dict(matcher="Edit", hooks=[])
        settings = dict(hooks=dict(PermissionRequest=[setup_ci.OBSOLETE_CARD_HOOK, own]))
        report = self.proposal(settings, helper=False)
        self.assertEqual(report["proposed"]["hooks"]["PermissionRequest"], [own])

    def test_unreadable_settings_are_never_replaced(self):
        for broken in ("{", "[]", dict(hooks=[]), dict(permissions=dict(allow="all"))):
            with self.subTest(broken):
                self.assertNotIn("proposed", self.proposal(broken))


class StagedFiles(unittest.TestCase):
    def check(self, files, base=None):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name).resolve()
            git = FakeGit(folder, staged=files, **{SHA: base or {}})
            return setup_ci.staged(git, None, SHA, folder, 1, True, REPO)

    def test_unrelated_paths_are_refused(self):
        for path in ("src/app.py", ".claude/settings.local.json", ".github/CODEOWNERS",
                     ".github/workflows/nested/ci.yml", ".github/pr-factory/run.py"):
            with self.subTest(path), self.assertRaisesRegex(ValueError, "unexpected setup path"):
                self.check({path: file()})

    def test_symlinks_are_refused(self):
        with self.assertRaisesRegex(ValueError, "only regular files"):
            self.check({".github/pr-factory/full.sh": file("/etc/passwd", "120000")})

    def test_host_settings_must_match_the_audited_proposal(self):
        base = {setup_ci.HELPER: file()}
        wanted = setup_ci.permissions(FakeGit(base=base), "base", REPO)["proposed"]
        accepted = self.check({setup_ci.HOST: file(json.dumps(wanted))}, base)
        self.assertEqual(accepted["files"], [setup_ci.HOST])
        wanted["permissions"]["allow"].append("Bash(*)")
        with self.assertRaisesRegex(ValueError, "must match the settings proposed"):
            self.check({setup_ci.HOST: file(json.dumps(wanted))}, base)
