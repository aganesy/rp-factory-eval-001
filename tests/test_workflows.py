from pathlib import Path
import re
import unittest

import yaml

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


if __name__ == "__main__":
    unittest.main()
