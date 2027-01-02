import contextlib
import io
import unittest
from unittest.mock import patch

import pr
import setup_ci

TIP, STANDARD = "b" * 40, [setup_ci.WORKFLOWS + x for x in setup_ci.FILES] + [f"{setup_ci.SCRIPTS}{x}.sh" for x in setup_ci.SUITES]
WORKFLOW = "on: [push]\njobs:\n  test:\n    runs-on: ubuntu-latest\n"


class GitHub:
    """A repository that is ready for a run, unless a test changes it."""
    base, repo, me, files, workflow, setup, size = "main", "example/project", "operator", STANDARD, WORKFLOW, [], 5
    labels = list(pr.LABELS)

    def __init__(self, **changes):
        vars(self).update(changes)

    def api(self, suffix):
        assert suffix == "/commits/main", suffix
        return dict(sha=TIP)

    def pages(self, suffix, **filters):
        if suffix == "/labels":
            return [dict(name=x) for x in self.labels]
        return [dict(filename=".github/workflows/ci.yml")] if suffix.endswith("/files") else self.setup

    def opens(self):
        return []

    def git(self, *args, cwd=None):
        if args[:2] == ("ls-tree", "-r"):
            return "\n".join(self.files)
        return self.workflow if args[0] == "show" and args[1].endswith(".yml") else ""


class Start(unittest.TestCase):
    def call(self, github, *argv, cloud=False):
        """Returns the result and the operations that would reach the host or GitHub."""
        self.calls = calls = []

        def record(name, result):
            return lambda *args: calls.append((name, *args)) or result
        with contextlib.ExitStack() as patches:
            for target, name, value in (
                    (pr, "Factory", lambda repo: github), (pr, "git", github.git), (pr, "cloud", lambda: cloud),
                    (pr.sys, "argv", ["pr.py", "--repo", "example/project", *argv]),
                    (pr.sessions, "opened", lambda f: []), (pr.sessions, "size", lambda f, n: f.size),
                    (pr.sessions, "preflight", record("preflight", None)),
                    (pr.sessions, "create", record("create", 3)), (pr.sessions, "submit", record("submit", "sent"))):
                patches.enter_context(patch.object(target, name, value))
            with contextlib.redirect_stderr(io.StringIO()):
                return pr.main(pr.args())

    def start(self, github, *options, sha=TIP, **settings):
        return self.call(github, "start", "--sessions", "native-cloud", "--checked-sha", sha, *options, **settings)

    def launch(self, github, *options):
        return self.call(github, "launch", "3", "2", "--sessions", "native-cloud", "--checked-sha", TIP, *options)

    def refused(self, message, github, *options, **settings):
        with self.assertRaisesRegex((pr.Error, ValueError), message):
            self.start(github, *options, **settings)
        self.assertEqual(self.calls, [])

    def test_audited_repository_gets_one_run(self):
        result = self.start(GitHub(), "--workers", "3")
        self.assertEqual((result["run"], result["vacant"], result["ci"]), (3, [1, 2, 3], "standard CI with --dispatch"))
        self.assertEqual([x[0] for x in self.calls], ["preflight", "create"])

    def test_repository_that_changed_since_the_audit_is_refused(self):
        self.refused("default branch changed", GitHub(), sha="c" * 40)

    def test_slots_that_still_run_are_not_started_again(self):
        self.refused("instead of opening a second run", GitHub(), "--running", "1,2")

    def test_open_setup_pr_is_finished_first(self):
        pull = dict(number=4, html_url="pull/4", head=dict(ref=setup_ci.SETUP + "a", repo=dict(full_name="example/project")))
        self.refused("finish the open setup PR", GitHub(setup=[pull]))

    def test_incomplete_or_unreadable_ci_is_refused(self):
        for github in (GitHub(files=STANDARD[1:]), GitHub(files=STANDARD[:-1]), GitHub(workflow="on: [push")):
            with self.subTest(files=len(github.files)):
                self.refused("incomplete standard CI", github)
                # The launcher verified this project's own workflows instead.
                self.assertEqual(self.start(github, "--existing")["ci"], "existing project CI")

    def test_every_label_of_the_run_must_exist(self):
        for name in (pr.WORK, pr.REFUSED, "slot:3"):
            with self.subTest(name):
                self.refused("run setup; missing", GitHub(labels=[x for x in pr.LABELS if x != name]), "--workers", "3")
        without = GitHub(labels=[x for x in pr.LABELS if x != "slot:4"], size=3)
        self.assertEqual(self.start(without, "--workers", "3")["run"], 3)
        self.assertEqual(self.launch(without), "sent")

    def test_cloud_launcher_names_its_mode(self):
        self.refused("permission mode", GitHub(), cloud=True)
        self.refused("select Auto or Accept edits", GitHub(), "--host-mode", "plan")
        self.assertEqual(self.start(GitHub(), "--host-mode", "auto", cloud=True)["run"], 3)

    def test_prompt_names_the_slot_the_commit_and_the_feedback_policy(self):
        for bots, policy in (((), "Use operator-only feedback."),
                             (("--review-bot-id", "9", "--review-bot-id", "5"),
                              "Use only --review-bot-id 5 --review-bot-id 9 for scan and feedback.")):
            with self.subTest(bots=bots):
                launched = self.launch(GitHub(), *bots)
                self.assertEqual((launched, [x[0] for x in self.calls]), ("sent", ["preflight", "submit"]))
                prompt = self.calls[1][4]
                for text in ("worker 2 for example/project. Use slot 2 only.", f"PF explore 2 --sha {TIP}", policy):
                    self.assertIn(text, prompt)
        self.refused("must be positive", GitHub(), "--review-bot-id", "0")

    def test_preview_starts_nothing(self):
        result = self.call(GitHub(), "start", "--checked-sha", TIP)
        self.assertEqual((result["preview"], len(result["prompts"]), self.calls), (True, 5, []))


if __name__ == "__main__":
    unittest.main()
