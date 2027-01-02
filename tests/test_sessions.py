import unittest

import sessions

OLD, NEW, OTHER = "a" * 24, "b" * 24, "c" * 24


def note(number, kind, slot, generation, token):
    return dict(id=number, body=f"<!-- pr-factory session {kind} {slot} {generation} {token} -->\nText")


class Fake:
    """A coordination Draft with five slots, where slot 2 was replaced once."""
    me, base, repo = "operator", "main", "example/project"

    def __init__(self, notes=(), active=None, **fields):
        data = dict(host="native-cloud", head="d" * 40, generation=[1, 2, 1, 1, 1], active=active or {},
                    skill=sessions.fingerprint(), policy={}, bots=[], first_only=False, claude_cloud=True)
        self.pull = dict(number=3, state="open", draft=True, user=dict(login=self.me), base=dict(ref=self.base),
                         head=dict(ref=sessions.BRANCH, sha="d" * 40, repo=dict(full_name=self.repo)),
                         changed_files=0, body=sessions.body(data))
        self.pull.update(fields)
        self.comments, self.posted = list(notes), []

    def coordination(self, n):
        return self.pull

    def notes(self, n):
        return self.comments

    def comment(self, n, text):
        self.posted.append(text)


class Fence(unittest.TestCase):
    def refused(self, fake, ticket, reason, join=False):
        with self.assertRaisesRegex(Exception, reason):
            sessions.check_in(fake, ticket, join)
        self.assertEqual(fake.posted, [])

    def test_active_ticket_works(self):
        self.assertEqual(sessions.check_in(Fake(active={"2": NEW}), f"3:2:2:{NEW}"), [2])

    def test_only_the_active_ticket_works(self):
        self.refused(Fake(), f"3:2:2:{NEW}", "inactive session")
        self.refused(Fake(active={"2": NEW}), f"3:2:2:{OTHER}", "inactive session")

    def test_replaced_worker_is_retired(self):
        fake = Fake([note(1, "launch", 2, 1, OLD)], active={"2": OLD})
        self.refused(fake, f"3:2:1:{OLD}", "retired session")
        self.refused(fake, f"3:2:1:{OLD}", "retired session", join=True)

    def test_closed_or_foreign_draft_stops_workers(self):
        for fields in (dict(state="closed"), dict(draft=False), dict(user=dict(login="someone")), dict(changed_files=1)):
            with self.subTest(fields=fields):
                self.refused(Fake(active={"2": NEW}, **fields), f"3:2:2:{NEW}", "session stopped")


class Join(unittest.TestCase):
    def test_join_is_recorded_once(self):
        fake = Fake([note(1, "launch", 2, 2, NEW)])
        sessions.check_in(fake, f"3:2:2:{NEW}", join=True)
        self.assertEqual(len(fake.posted), 1)
        fake.comments.append(dict(id=2, body=fake.posted[0]))
        sessions.check_in(fake, f"3:2:2:{NEW}", join=True)
        self.assertEqual(len(fake.posted), 1)

    def test_first_launch_wins_a_race(self):
        # Listed out of order. The lower comment ID was written first.
        fake = Fake([note(2, "launch", 2, 2, OTHER), note(1, "launch", 2, 2, NEW), note(3, "join", 2, 2, OTHER)])
        self.assertEqual(sessions.receipts(fake, 3, sessions.read(fake, 3, quick=True)), ({"2": NEW}, set()))
        with self.assertRaisesRegex(Exception, "unrecognized launch"):
            sessions.check_in(fake, f"3:2:2:{OTHER}", join=True)
        self.assertEqual(fake.posted, [])

    def test_receipts_of_an_earlier_worker_do_not_count(self):
        fake = Fake([note(1, "launch", 2, 1, OLD), note(2, "join", 2, 1, OLD)])
        self.assertEqual(sessions.receipts(fake, 3, sessions.read(fake, 3, quick=True)), ({}, set()))
