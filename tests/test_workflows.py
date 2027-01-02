from pathlib import Path
import re
import unittest

import yaml

import monitor
import pr

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = sorted((ROOT / ".github/workflows").glob("*.y*ml"))


def load(path):
    return yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)  # Keeps the key `on` a string.


def jobs():
    return [(path.name, name, job) for path in WORKFLOWS for name, job in load(path)["jobs"].items()]


class Workflows(unittest.TestCase):
    """Rules that a careless edit can break without any check turning red."""

    def test_actions_are_pinned_to_a_full_commit(self):
        used = [(path.name, x) for path in WORKFLOWS for x in re.findall(r"^\s*-?\s*uses:\s*(\S+)", path.read_text(encoding="utf-8"), re.M)]
        self.assertTrue(used)
        for path, action in used:
            with self.subTest(path, action=action):
                self.assertRegex(action, r"^(\./|[\w./-]+@[0-9a-f]{40}$)")

    def test_code_under_test_gets_no_write_access(self):
        for path, name, job in jobs():
            with self.subTest(path, job=name):
                granted = job.get("permissions", load(ROOT / ".github/workflows" / path).get("permissions"))
                # Without a declaration the job has the default of the repository, which can include writing.
                self.assertIsInstance(granted, dict)
                checkouts = [x for x in job["steps"] if x.get("uses", "").startswith("actions/checkout@")]
                if checkouts:
                    self.assertLessEqual(set(granted.values()), {"read", "none"})
                for step in checkouts:
                    self.assertEqual(step["with"]["persist-credentials"], "false")
                    self.assertTrue(step["with"]["ref"])

    def test_values_reach_scripts_only_as_variables(self):
        for path, name, job in jobs():
            for step in job["steps"]:
                with self.subTest(path, job=name, step=step.get("name")):
                    self.assertNotIn("${{", step.get("run", ""))

    def test_every_job_ends(self):
        for path, name, job in jobs():
            with self.subTest(path, job=name):
                self.assertLessEqual(int(job["timeout-minutes"]), 90)


class GitHub(pr.Factory):
    """One Ready PR. A dispatch starts a run that GitHub names after `run-name` in the workflow file."""

    def __init__(self, workflow):
        self.me, self.base, self.workflow, self.runs = "operator", "main", workflow, []
        self.receipts = []
        self.workflow_url = "/actions/workflows/" + pr.WORKFLOW

    def get(self, n):
        return dict(number=n, html_url=f"pull/{n}", title="Change", state="open", draft=False, labels=[],
                    head=dict(sha="a" * 40))

    def latest_ready(self, n):
        return dict(id=7)

    def notes(self, n):
        return list(self.receipts)

    def comment(self, n, text):
        self.receipts.append(dict(id=1, body=text, created_at=monitor.iso(pr.time.time()), html_url="note"))
        return "note"

    def api(self, path, method="GET", payload=None):
        if method == "GET":
            return dict(workflow_runs=self.runs)
        declared = self.workflow["on"]["workflow_dispatch"]["inputs"]
        if set(payload["inputs"]) != set(declared):  # GitHub refuses unknown and missing inputs.
            raise AssertionError(f"{sorted(payload['inputs'])} sent, {sorted(declared)} declared")
        title = re.sub(r"\$\{\{ inputs\.(\w+) \}\}", lambda m: payload["inputs"][m[1]], self.workflow["run-name"])
        self.runs.append(dict(display_title=title, actor=dict(login=self.me), conclusion="success", html_url="run/1"))


class Contracts(unittest.TestCase):
    """What the helper expects of these files. A difference stops merges or reports missing runs without end."""

    def test_helper_recognizes_the_ready_check_that_it_started(self):
        github = GitHub(load(ROOT / ".github/workflows" / pr.WORKFLOW))
        self.assertEqual(github.dispatch(3, "a" * 40)["ci"], "dispatch requested")
        self.assertEqual(github.dispatch(3, "a" * 40)["ci"], "check merge")

    def test_scan_expects_the_scheduled_runs_of_these_files(self):
        planned = set()
        # The scan covers the tests of PR-Factory. Other schedules, such as the game build, report themselves.
        for path in (x for x in WORKFLOWS if x.name.startswith("pr-factory-")):
            for entry in load(path)["on"].get("schedule", []):
                minute, hours, *days = entry["cron"].split()
                self.assertEqual(days, ["*"] * 3)
                for part in hours.split(","):
                    first, _, last = part.partition("-")
                    planned |= {(path.name, f"{hour:02}:{int(minute):02}") for hour in range(int(first), int(last or first) + 1)}

        class Empty:
            base = "main"

            def api(self, path):
                return dict(total_count=0, workflow_runs=[])

        day = monitor.epoch("2026-01-01T00:30:00Z")
        missing = monitor.executions(Empty(), day, day + 24 * 3600 - 1, (), True)["check_missing"]
        self.assertEqual({(x["path"], x["scheduled"][11:16]) for x in missing}, planned)
        self.assertEqual(len(missing), 24)


if __name__ == "__main__":
    unittest.main()
