import io
import unittest
from unittest.mock import patch

import pr

TICKET = "3:1:1:" + "a" * 24
SHA = "b" * 40


class Commands(unittest.TestCase):
    """Parse real command lines and check what reaches GitHub operations."""

    def call(self, *argv, opened=(), stdin="reason"):
        self.calls = calls = []
        self.factories = factories = []

        class Factory:
            base, repo, me, finishing, ticket = "main", "example/project", "operator", False, None

            def __init__(self, repo):
                factories.append(self)

            def __getattr__(self, name):
                return lambda *args, **options: calls.append((name, *args)) or dict(action="discover", done=name)

        def check_in(f, ticket, join=False):
            calls.append(("check in", ticket, join))
            return [1, 2]

        with patch.object(pr, "Factory", Factory), patch.object(pr.sessions, "check_in", check_in), \
                patch.object(pr.sessions, "opened", lambda f: list(opened)), \
                patch.object(pr.sessions, "control", lambda f, a: calls.append(("control",)) or {}), \
                patch.object(pr.sys, "argv", ["pr.py", "--repo", "example/project", *argv]), \
                patch.object(pr.sys, "stdin", io.StringIO(stdin)):
            return pr.main(pr.args())

    def refused(self, message, *argv, **options):
        with self.assertRaisesRegex(pr.Error, message):
            self.call(*argv, **options)
        self.assertEqual(self.calls, [])

    def test_worker_cannot_run_launcher_operations(self):
        for argv in (["sessions", "3", "--stop"], ["setup", "--labels"], ["start", "--checked-sha", SHA],
                     ["launch", "3", "2", "--sessions", "native-cloud", "--checked-sha", SHA],
                     ["handoff", "7", "1", SHA, "2", "--stopped"]):
            with self.subTest(argv[0]):
                self.refused("launcher only", "--worker", TICKET, *argv)
        self.refused("original ticket", "--worker", TICKET, "join", TICKET)

    def test_worker_acts_only_for_its_own_slot(self):
        for argv in (["next", "2"], ["claim", "7", "2", SHA], ["merge", "7", "2", SHA], ["review", "7", "2", SHA]):
            with self.subTest(argv[0]):
                self.refused("wrong session slot", "--worker", TICKET, *argv)

    def test_every_worker_call_checks_the_ticket_first(self):
        for argv in (["next", "1"], ["merge", "7", "1", SHA], ["block", "7"], ["status"]):
            with self.subTest(argv[0]):
                self.call("--worker", TICKET, *argv)
                self.assertEqual(self.calls[0], ("check in", TICKET, False))

    def test_dropping_the_ticket_is_no_way_around_an_open_run(self):
        for argv in (["next", "1"], ["claim", "7", "1", SHA], ["merge", "7", "1", SHA],
                     ["propose", "1", "--sha", SHA], ["ready", "7", "1", SHA, "."]):
            with self.subTest(argv[0]):
                self.refused("use the active worker ticket", *argv, opened=[3], stdin="{}")
        self.call("merge", "7", "1", SHA)
        self.assertEqual(self.calls, [("merge", 7, 1, SHA, None, None)])

    def test_reports_keep_the_bot_policy_of_the_run(self):
        # feedback returns the text of a report, so it needs the check as much as scan.
        for argv in (["scan", "2026-01-01T00:00:00Z"], ["feedback", "7", "comment", "8", "c" * 32]):
            with self.subTest(argv[0]), \
                    patch.object(pr.sessions, "check_bots", side_effect=ValueError("review bot policy changed")) as check:
                with self.assertRaisesRegex(ValueError, "bot policy"):
                    self.call("--worker", TICKET, *argv, "--review-bot-id", "5")
                self.assertEqual(check.call_args.args[1:], (TICKET, [5]))
                self.assertEqual(self.calls, [("check in", TICKET, False)])

    def test_live_roster_replaces_a_stale_list(self):
        self.call("--worker", TICKET, "next", "1", "--active", "1,2,3,4,5")
        self.assertEqual(self.factories[0].active, (1, 2))

    def test_options_reach_the_operation_in_their_place(self):
        other, time = "c" * 40, "2026-01-01T00:00:00Z"
        for argv, expected in (
                (["merge", "7", "1", SHA, "--tested", other, "--method", "rebase"], ("merge", 7, 1, SHA, "rebase", other)),
                (["ready", "7", "1", SHA, "work", "--dispatch"], ("ready", 7, 1, SHA, "work", [["true"]], True)),
                (["ready", "7", "1", SHA, "work"], ("ready", 7, 1, SHA, "work", [["true"]], False)),
                (["handoff", "7", "1", SHA, "2", "--stopped"], ("handoff", 7, 1, SHA, 2, '[["true"]]', True)),
                (["handoff", "7", "1", SHA, "2"], ("handoff", 7, 1, SHA, 2, '[["true"]]', False)),
                (["duplicate", "7", "1", "8"], ("duplicate", 7, 1, 8)),
                (["verify", "7", "1", SHA], ("report", 7, 1, SHA, "verify", '[["true"]]')),
                (["block", "7"], ("hold", 7, False, '[["true"]]')),
                (["unblock", "7"], ("hold", 7, True, '[["true"]]')),
                (["scan", time, "--until", "2026-01-02T00:00:00Z", "--scheduled"],
                 ("scan", time, "2026-01-02T00:00:00Z", [], True, None, []))):
            with self.subTest(argv=argv):
                self.call(*argv, stdin='[["true"]]')
                self.assertEqual(self.calls, [expected])

    def test_repository_must_be_pinned(self):
        with patch.object(pr.sys, "argv", ["pr.py", "status"]), self.assertRaisesRegex(pr.Error, "pin --repo"):
            pr.main(pr.args())

    def test_shared_files_go_to_exactly_one_slot(self):
        paths = [f"src/{i}.py" for i in range(50)]
        found = [self.call("share", str(s), "--active", "1,3,5", stdin="\n".join(paths))["paths"] for s in (1, 3, 5)]
        self.assertEqual(sorted(sum(found, [])), sorted(paths))
        self.assertTrue(all(found))


if __name__ == "__main__":
    unittest.main()
