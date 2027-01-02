import unittest

import pr

AUTO = "<!-- pr-factory discovery -->\n"


def pull(number, *labels, draft=True, auto=True, **fields):
    return dict(dict(number=number, html_url=f"https://example.invalid/{number}", title="Change", state="open",
                     draft=draft, body="<!-- pr-factory deps= -->\n" + (AUTO if auto else ""),
                     labels=[dict(name=x) for x in ("pr-factory", *labels)],
                     head=dict(sha="a" * 40, ref="pr-factory/change")), **fields)


def actions(prs, active=pr.SLOTS, **options):
    found = {s: pr.plan(prs, s, active, **options) for s in active}
    return {s: (x["action"], x.get("number")) for s, x in found.items() if x["action"] != "discover"}


class Queue(unittest.TestCase):
    def test_each_draft_goes_to_one_slot_by_priority(self):
        # All belong to slot 1, which can do only the most important one.
        prs = [pull(1, "slot:1", "P2"), pull(2, "slot:1", "P1"), pull(3, "slot:1", "P2")]
        self.assertEqual(actions(prs), {1: ("implement", 2), 2: ("implement", 1), 3: ("implement", 3)})
        self.assertEqual(actions(prs, active=(4,)), {4: ("implement", 2)})

    def test_requests_precede_own_findings_of_equal_priority(self):
        prs = [pull(1, "slot:1", "P1"), pull(2, "slot:1", "P1", auto=False)]
        self.assertEqual(actions(prs, active=(1,)), {1: ("implement", 2)})
        prs = [pull(1, "slot:1", "P2", auto=False), pull(2, "slot:1", "P1")]
        self.assertEqual(actions(prs, active=(1,)), {1: ("implement", 2)})

    def test_every_free_slot_can_take_an_urgent_draft(self):
        prs = [pull(1, "slot:1", "P0"), pull(2, "slot:2", "P2", "working")]
        self.assertEqual(actions(prs, active=(1, 2, 3)),
                         {1: ("implement", 1), 2: ("recover", None), 3: ("implement", 1)})

    def test_minor_work_stays_in_the_highest_half_of_the_roster(self):
        prs = [pull(n, f"slot:{n}", "P3") for n in range(1, 6)]
        self.assertEqual(set(actions(prs)), {4, 5})
        # A P3 Draft in progress uses one of the two lanes, even in an absent slot.
        self.assertEqual(len(actions([*prs, pull(6, "slot:7", "P3", "working")])), 1)
        # A Draft on hold does not.
        self.assertEqual(len(actions([*prs, pull(6, "slot:7", "P3", "working", pr.BLOCK)])), 2)

    def test_ready_prs_do_not_count_as_load(self):
        prs = [pull(1, "slot:1", "P0", draft=False), pull(2, "slot:2", "P3")]
        self.assertEqual(pr.load_slot(prs, (1, 2)), 1)

    def test_second_draft_needs_running_tests_for_the_first(self):
        prs = [pull(1, "slot:1", "P2", "working"), pull(2, "slot:1", "P1")]
        self.assertEqual(actions(prs, active=(1,)), {1: ("recover", None)})
        self.assertEqual(actions(prs, active=(1,), testing=(1,)), {1: ("implement", 2)})
        full = [*prs, pull(3, "slot:1", "P2", "working")]
        self.assertEqual(actions(full, active=(1,), testing=(1, 3)), {})

    def test_setup_draft_is_left_to_the_user(self):
        setup = pull(1, "slot:1", "P1", head=dict(sha="a" * 40, ref="pr-factory/setup-0123456789abcdef"))
        self.assertEqual(actions([setup]), {})


class Followup(unittest.TestCase):
    def test_verification_precedes_a_more_important_review(self):
        review = pull(1, "slot:1", "P1", "review:pending", draft=False)
        fix = pull(2, "slot:2", "P2", "verify:pending", draft=False, merged_at="2026-01-01T00:00:00Z")
        self.assertEqual(actions([review, fix], active=(1, 2)), {2: ("verify", 2)})

    def test_absent_implementer_is_replaced_for_verification(self):
        merged = pull(6, "slot:2", "P2", "verify:pending", draft=False, merged_at="2026-01-01T00:00:00Z")
        self.assertEqual(actions([merged]), {2: ("verify", 6)})
        self.assertEqual(actions([merged], active=(1, 3, 5)), {5: ("verify", 6)})
        self.assertEqual(actions([dict(merged, merged_at=None)]), {})

    def test_skipped_task_gives_way_to_the_next(self):
        prs = [pull(n, "slot:1", "P2", "review:pending", draft=False) for n in (1, 2)]
        self.assertEqual(actions(prs), {2: ("review", 1)})
        self.assertEqual(actions(prs, skip=(1,)), {2: ("review", 2)})

    def test_backlog_leaves_capacity_for_implementation_and_reviews(self):
        jobs = [pull(n, f"slot:{n}", "P2") for n in range(1, 6)]
        reviews = [pull(10 + n, f"slot:{n}", "P2", "review:pending", draft=False) for n in range(1, 6)]
        kinds = [kind for kind, _ in actions(jobs + reviews).values()]
        self.assertEqual((kinds.count("implement"), kinds.count("review")), (3, 2))

    def test_minor_work_yields_to_reviews(self):
        prs = [pull(5, "slot:5", "P3"), pull(6, "slot:4", "P2", "review:pending", draft=False)]
        self.assertEqual(actions(prs), {5: ("review", 6)})
        self.assertEqual(actions(prs[:1]), {5: ("implement", 5)})


if __name__ == "__main__":
    unittest.main()
