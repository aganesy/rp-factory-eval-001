import json
import types
import unittest

import sessions

TOKENS = {1: "1" * 24, 2: "2" * 24}


def ticket(slot, generation=1, token=None):
    return f"3:{slot}:{generation}:{token or TOKENS[slot]}"


class FakeGitHub:
    """Keep one coordination Draft and its comments in memory, including the launcher's updates."""
    base, repo, me = "main", "example/project", "operator"
    dropping = False  # Answer writes without keeping them.

    def __init__(self):
        data = dict(host="native-cloud", head="a" * 40, generation=[1, 1], active={}, policy="p", bots=[],
                    skill=sessions.fingerprint(), first_only=False, claude_cloud=True)
        self.pull = dict(state="open", draft=True, user=dict(login=self.me), base=dict(ref=self.base), changed_files=0,
                         head=dict(ref=sessions.BRANCH, sha="a" * 40, repo=dict(full_name=self.repo)),
                         body=sessions.body(data))
        self.comments, self.drafts = [], []

    def api(self, suffix, method="GET", payload=None):
        assert suffix == "/pulls/3", suffix
        if method == "PATCH" and not self.dropping:
            self.pull.update(payload)
        return dict(self.pull)

    def coordination(self, n):
        return self.api(f"/pulls/{n}")

    def opens(self):
        return self.drafts

    def comment(self, n, text):
        self.comments.append(dict(id=len(self.comments) + 1, body=text))

    def notes(self, n):
        return self.comments

    def launch(self, slot, generation, token):
        self.comment(3, f"<!-- pr-factory session launch {slot} {generation} {token} -->\nLaunching.")


class Control(unittest.TestCase):
    def setUp(self):
        self.github = FakeGitHub()
        for slot, token in TOKENS.items():
            self.github.launch(slot, 1, token)

    def control(self, **options):
        defaults = dict(number=3, stop=False, activate=None, retire=None, stopped=False, worker_mode=[])
        return sessions.control(self.github, types.SimpleNamespace(**{**defaults, **options}))

    def join(self, *slots):
        for slot in slots:
            sessions.check_in(self.github, ticket(slot), join=True)

    def start(self):
        self.join(1, 2)
        modes = [ticket(1) + "=acceptEdits", ticket(2) + "=default"]
        self.assertEqual(self.control(activate=[1, 2], worker_mode=modes)["active"], [1, 2])

    def refused(self, message, worker):
        with self.assertRaisesRegex(ValueError, message):
            sessions.check_in(self.github, worker)

    def change(self, **fields):
        data = json.loads(self.github.pull["body"].split("```json\n")[1].split("\n```")[0])
        self.github.pull["body"] = sessions.body(dict(data, **fields))

    def test_slot_without_a_join_cannot_be_activated(self):
        self.join(1)
        # An unjoined slot has no mode to verify either, so check a run that needs none.
        self.change(claude_cloud=False)
        with self.assertRaisesRegex(ValueError, "only confirmed sessions"):
            self.control(activate=[1, 2])
        self.assertEqual(self.control()["active"], [])

    def test_worker_in_an_unsuitable_mode_stays_inactive(self):
        self.join(1)
        for entries in ([], [ticket(1) + "=auto"], [ticket(1) + "=plan"]):
            with self.subTest(entries=entries), self.assertRaisesRegex(ValueError, "verify slots"):
                self.control(activate=[1], worker_mode=entries)
        self.assertEqual(self.control()["active"], [])

    def test_activation_cannot_drop_a_live_worker(self):
        self.start()
        with self.assertRaisesRegex(ValueError, "retire stopped slots"):
            self.control(activate=[2])
        self.assertEqual(self.control()["active"], [1, 2])

    def test_retirement_needs_a_confirmed_exit(self):
        self.start()
        with self.assertRaisesRegex(ValueError, "confirm this session stopped"):
            self.control(retire=1)
        self.assertEqual(self.control()["active"], [1, 2])

    def test_retirement_fences_the_old_worker_and_frees_its_slot(self):
        self.start()
        result = self.control(retire=1, stopped=True)
        self.assertEqual((result["active"], result["vacant"]), ([2], [1]))
        self.refused("retired session", ticket(1))
        self.assertEqual(sessions.check_in(self.github, ticket(2)), [2])
        self.github.launch(1, 2, "e" * 24)
        self.refused("inactive session", ticket(1, 2, "e" * 24))

    def test_stop_fences_workers_even_if_the_draft_is_reopened(self):
        self.start()
        self.assertTrue(self.control(stop=True)["stopped"])
        self.refused("session stopped", ticket(1))
        self.github.pull["state"] = "open"
        self.refused("retired session", ticket(1))

    def test_upgraded_launcher_can_only_stop_the_run_of_the_previous_version(self):
        self.start()
        data = json.loads(self.github.pull["body"].split("```json\n")[1].split("\n```")[0])
        # An earlier version also lacked some of today's fields.
        for missing in ((), ("first_only",), ("claude_cloud", "first_only")):
            old = {k: v for k, v in dict(data, skill="0" * 64).items() if k not in missing}
            self.github.pull.update(state="open", body=sessions.body(old))
            with self.subTest(missing=missing):
                for options in (dict(), dict(drain=True), dict(retire=1, stopped=True)):
                    with self.assertRaisesRegex(ValueError, "different skill installation"):
                        self.control(**options)
                self.assertEqual(self.github.pull["body"], sessions.body(old))
                self.assertTrue(self.control(stop=True)["stopped"])
                self.assertEqual(self.github.pull["state"], "closed")
                self.assertIn('"active": {}', self.github.pull["body"])

    def test_drain_keeps_workers_active_and_tells_them_to_finish(self):
        self.start()
        self.assertTrue(self.control(drain=True)["finishing"])
        self.assertEqual(sessions.check_in(self.github, ticket(1)), [1, 2])
        self.assertTrue(self.github.finishing)

    def test_edited_metadata_or_another_skill_stops_workers(self):
        self.start()
        body = self.github.pull["body"]
        data = json.loads(body.split("```json\n")[1].split("\n```")[0])
        for changed in (body.replace('"active": ', '"active":  '), sessions.body(dict(data, skill="0" * 64))):
            with self.subTest(changed=changed[-60:]):
                self.github.pull["body"] = changed
                self.refused("unexpected run configuration", ticket(1))

    def test_first_activation_ends_the_probe(self):
        data = sessions.read(self.github, 3)
        self.github.pull["body"] = sessions.body(dict(data, first_only=True))
        self.join(1)
        self.control(activate=[1], worker_mode=[ticket(1) + "=acceptEdits"])
        # Otherwise only slot 1 could be filled once the first worker is retired.
        self.assertFalse(sessions.read(self.github, 3)["first_only"])

    def test_automatic_activation_waits_for_unsent_work(self):
        self.join(1, 2)
        modes = [ticket(1) + "=acceptEdits", ticket(2) + "=default"]
        # An earlier worker of slot 1 may still hold changes. A Draft that nobody works on holds none.
        self.github.drafts = [dict(labels=[dict(name=x) for x in names])
                              for names in (("working", "slot:1"), ("slot:2",))]
        result = self.control(activate_joined=True, worker_mode=modes)
        self.assertEqual((result["active"], result["confirm_exit"], result["inactive"]), ([2], [1], [1]))
        self.assertEqual(self.control(activate=[1, 2], worker_mode=modes)["active"], [1, 2])

    def test_automatic_activation_leaves_unverified_modes_out(self):
        self.join(1, 2)
        result = self.control(activate_joined=True, worker_mode=[ticket(1) + "=acceptEdits", ticket(2) + "=auto"])
        self.assertEqual((result["active"], result["mode_pending"]), ([1], [2]))

    def test_mode_report_counts_only_for_its_exact_worker(self):
        self.start()
        self.control(retire=1, stopped=True)
        token = "e" * 24
        self.github.launch(1, 2, token)
        sessions.check_in(self.github, ticket(1, 2, token), join=True)
        for worker in (ticket(1, 1, token), ticket(1, 2, TOKENS[2]), ticket(1), "4" + ticket(1, 2, token)[1:]):
            with self.subTest(worker=worker), self.assertRaisesRegex(ValueError, "one current joined ticket"):
                self.control(activate=[1, 2], worker_mode=[worker + "=acceptEdits"])
        self.assertEqual(self.control()["active"], [2])
        self.assertEqual(self.control(activate=[1, 2], worker_mode=[ticket(1, 2, token) + "=acceptEdits"])["active"], [1, 2])

    def test_auto_mode_is_requested_once_per_run(self):
        self.assertTrue(self.control(approval_required=ticket(1))["ask_for_auto"])
        for slot in (1, 2):
            self.assertFalse(self.control(approval_required=ticket(slot))["ask_for_auto"])
        self.join(1)
        with self.assertRaisesRegex(ValueError, "expected a pending"):
            self.control(approval_required=ticket(1))

    def test_auto_mode_is_requested_only_for_a_pending_launch_of_this_run(self):
        before = self.github.pull["body"]
        for name, worker, fields in (("other run", "4" + ticket(1)[1:], {}), ("other token", ticket(1, token=TOKENS[2]), {}),
                                     ("replaced", ticket(1), dict(generation=[2, 1])),
                                     ("earlier generation", ticket(1, 2), {}),
                                     ("already active", ticket(1), dict(active={"1": TOKENS[1]})),
                                     ("finishing", ticket(1), dict(finishing=True)),
                                     ("local host", ticket(1), dict(host="claude-local")),
                                     ("other cloud", ticket(1), dict(claude_cloud=False))):
            self.github.pull["body"] = before
            self.change(**fields)
            changed = self.github.pull["body"]
            with self.subTest(name), self.assertRaisesRegex(ValueError, "expected a pending"):
                self.control(approval_required=worker)
            self.assertEqual(self.github.pull["body"], changed)

    def test_mode_report_names_each_joined_worker_once_with_its_mode(self):
        self.join(1)
        for entries in ([ticket(1)], [ticket(2) + "=default"], [ticket(1) + "=default"] * 2):
            with self.subTest(entries=entries), self.assertRaisesRegex(ValueError, "one current joined ticket"):
                self.control(activate=[1], worker_mode=entries)
        self.assertEqual(self.control()["active"], [])

    def test_slot_without_a_worker_cannot_be_retired(self):
        self.start()
        self.control(retire=1, stopped=True)
        before = self.github.pull["body"]
        with self.assertRaisesRegex(ValueError, "confirm this session stopped"):
            self.control(retire=1, stopped=True)
        self.assertEqual(self.github.pull["body"], before)

    def test_unchanged_roster_can_be_confirmed_again(self):
        self.start()
        self.assertEqual(self.control(activate=[1, 2])["active"], [1, 2])

    def test_change_that_github_did_not_keep_is_not_reported_as_done(self):
        self.join(1)
        mode = [ticket(1) + "=acceptEdits"]
        for message, options in (("stop not confirmed", dict(stop=True)), ("drain not confirmed", dict(drain=True)),
                                 ("roster update not confirmed", dict(activate=[1], worker_mode=mode)),
                                 ("roster update not confirmed", dict(retire=1, stopped=True)),
                                 ("switch request not confirmed", dict(approval_required=ticket(2)))):
            with self.subTest(options):
                self.github.dropping = True
                with self.assertRaisesRegex(ValueError, message):
                    self.control(**options)
                self.github.dropping = False
        # The same call succeeds once GitHub keeps the change.
        self.assertEqual(self.control(activate=[1], worker_mode=mode)["active"], [1])


if __name__ == "__main__":
    unittest.main()
