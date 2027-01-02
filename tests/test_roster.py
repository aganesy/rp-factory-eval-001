import contextlib
import io
import unittest
from unittest.mock import patch

import pr


class Roster(unittest.TestCase):
    """Slots share the work by this list, so two workers must never act on different ones."""

    def confirm(self, now, ticket="ticket", **options):
        factory = object.__new__(pr.Factory)
        factory.active, factory.ticket = (1, 2, 3), ticket
        with patch.object(pr.sessions, "check_in", return_value=now) as check_in:
            factory.confirm_session(**options)
        return check_in.call_count

    def test_claim_and_handover_need_the_unchanged_list(self):
        self.assertEqual(self.confirm([1, 2, 3]), 1)
        for now in ([1, 2], [1, 2, 4], [1, 2, 3, 4]):
            with self.subTest(now=now), self.assertRaisesRegex(pr.Error, "roster changed"):
                self.confirm(now)

    def test_merge_accepts_new_slots_but_no_lost_one(self):
        for now in ([1, 2, 3], [1, 2, 3, 4]):
            self.assertEqual(self.confirm(now, grown=True), 1)
        for now in ([1, 2], [1, 2, 4, 5]):
            with self.subTest(now=now), self.assertRaisesRegex(pr.Error, "roster changed"):
                self.confirm(now, grown=True)

    def test_call_without_a_run_asks_no_session(self):
        self.assertEqual(self.confirm([1], ticket=None), 0)

    def active(self, text):
        with patch.object(pr.sys, "argv", ["pr.py", "next", "4", "--active", text]), \
                contextlib.redirect_stderr(io.StringIO()):
            return pr.args().active

    def test_list_is_sorted_and_may_name_every_slot(self):
        self.assertEqual(self.active("4,1,3"), (1, 3, 4))
        self.assertEqual(self.active(",".join(map(str, pr.EVERY))), pr.EVERY)

    def test_wrong_list_is_refused(self):
        for text in ("", "1,1", "0,1", "1,11", "1,x"):
            with self.subTest(text=text), self.assertRaises(SystemExit):
                self.active(text)


if __name__ == "__main__":
    unittest.main()
