import json
import types
import unittest

import setup_ci

RELEASE = "./.github/workflows/pr-factory-tests.yml"


def workflow(jobs, on="push"):
    return json.dumps(dict(on=on, jobs=jobs))  # JSON is YAML too.


class Workflows(unittest.TestCase):
    def read(self, jobs, **options):
        return setup_ci.workflow("ci.yml", workflow(jobs, **options))

    def test_jobs_are_described_by_kind_without_their_commands(self):
        found = self.read(dict(a=dict(steps=[dict(run="pytest --token=hidden")]), deploy={"if": "true", "timeout-minutes": "5"},
                               plain=dict(steps=[dict(run="echo")])))
        self.assertEqual([(x["id"], x["clues"], x["conditional"], x["timeout"]) for x in found["jobs"]],
                         [("a", ["test"], False, False), ("deploy", ["delivery"], True, True), ("plain", [], False, False)])
        self.assertNotIn("hidden", str(found))

    def test_runs_for_each_pr_are_marked_for_inspection(self):
        for event, fans_out in (("pull_request", True), ("schedule", False)):
            with self.subTest(event=event):
                self.assertEqual(self.read(dict(a={}), on={event: ""})["check_fanout"], fans_out)

    def test_release_tests_must_name_the_commit(self):
        self.assertEqual(self.read(dict(release=dict(uses=RELEASE, **{"with": dict(sha="x")})))["release_checks"], ["release"])
        for given in ({}, {"with": {}}, {"with": dict(sha="")}, {"with": "sha"}):
            with self.subTest(given=given), self.assertRaisesRegex(ValueError, "set release SHA on ci.yml/release"):
                self.read(dict(release=dict(uses=RELEASE, **given)))

    def test_workflow_without_jobs_is_refused(self):
        with self.assertRaisesRegex(ValueError, "inspect workflow"):
            self.read({})

    def test_inventory_lists_release_callers_and_broken_files(self):
        files = {".github/workflows/release.yml": workflow(dict(r=dict(uses=RELEASE, **{"with": dict(sha="x")}))),
                 ".github/workflows/ci.yml": workflow(dict(a={}), on="pull_request"),
                 ".github/workflows/broken.yml": "jobs: [", "docs/ci.yml": "jobs: ["}

        def git(command, *args, cwd=None):
            return "\n".join(files) if command == "ls-tree" else files[args[0].partition(":")[2]]
        found = setup_ci.inventory(git, "tree", 10)
        self.assertEqual(found["release_callers"], [".github/workflows/release.yml"])
        self.assertEqual(found["inspect"], [".github/workflows/release.yml", ".github/workflows/ci.yml"])
        self.assertEqual(len(found["invalid"]), 1)


class Host(unittest.TestCase):
    def test_cloud_session_is_told_that_the_rule_has_no_effect(self):
        self.assertEqual(setup_ci.on_host(dict(missing=[]), False), dict(missing=[]))
        self.assertIs(setup_ci.on_host(dict(missing=[]), True)["effective"], False)

    def settings(self, **answers):
        def api(path):
            for part, answer in answers.items():
                if path.endswith(part):
                    return answer
            raise RuntimeError("no access")
        return setup_ci.settings(types.SimpleNamespace(base="release/1", info={}, api=api))

    def test_protection_is_read_and_absent_parts_are_empty(self):
        full = dict(required_status_checks=dict(contexts=["ci"]),
                    required_pull_request_reviews=dict(required_approving_review_count=2))
        self.assertEqual(self.settings(protection=full)["protection"], dict(checks=["ci"], approvals=2))
        absent = dict(required_status_checks=None, required_pull_request_reviews=None)
        self.assertEqual(self.settings(protection=absent)["protection"], dict(checks=[], approvals=0))

    def test_denied_answer_is_unknown_and_not_unprotected(self):
        found = self.settings()
        self.assertEqual({found[x] for x in ("protection", "rules", "actions", "auto_merge", "workflows")}, {"unknown"})


if __name__ == "__main__":
    unittest.main()
