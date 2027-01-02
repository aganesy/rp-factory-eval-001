import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml

WORKFLOW = Path(__file__).resolve().parent.parent / ".github/workflows/pr-factory-static.yml"
SHA, READY = "a" * 40, "7"
# Serve the PR and its events from files, apply --jq like the real client and log every write.
GH = """#!/usr/bin/env bash
set -euo pipefail
filter=.; path=; method=GET; all=("$@")
while (($#)); do
  case "$1" in
    --jq) filter=$2; shift ;;
    -X) method=$2; shift ;;
    -f) shift ;;
    repos/*) path=$1 ;;
  esac
  shift
done
if [[ "$method" != GET ]]; then
  echo "${all[*]}" >> "$FAKE/writes"
  echo '{"merged": true}'
elif [[ "$path" == */events* ]]; then
  jq -r "$filter" "$FAKE/events"
else
  jq -r "$filter" "$FAKE/pull"
fi
"""


def steps():
    jobs = yaml.load(WORKFLOW.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)["jobs"]
    check = next(s["run"] for s in jobs["static"]["steps"] if s["name"].startswith("Restrict"))
    return check, jobs["publish"]["steps"][0]["run"]


class StaticWorkflow(unittest.TestCase):
    CHECK, PUBLISH = steps()

    def run_step(self, script, ready=READY, result="success", merge="", labels=("pr-factory",), **change):
        pull = dict(dict(state="open", draft=False, user=dict(login="operator"), base=dict(ref="main"),
                         head=dict(sha=SHA, ref="pr-factory/change", repo=dict(full_name="example/project")),
                         labels=[dict(name=x) for x in labels]), **change)
        events = [dict(event="ready_for_review", id=5), dict(event="labeled", id=6),
                  dict(event="ready_for_review", id=int(READY)), dict(event="labeled", id=8)]
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "pull").write_text(json.dumps(pull))
            (root / "events").write_text(json.dumps(events))
            (root / "gh").write_text(GH)
            (root / "gh").chmod(0o755)
            env = dict(PATH=f"{folder}:{os.environ['PATH']}", FAKE=folder, PR="3", HEAD_SHA=SHA, READY_ID=ready, BASE="main",
                       GITHUB_REPOSITORY="example/project", GITHUB_ACTOR="operator", GITHUB_RUN_ID="1",
                       GITHUB_SERVER_URL="https://example.invalid", RESULT=result, MERGE=merge)
            done = subprocess.run(["bash", "-e", "-c", script], env=env, capture_output=True, text=True)
            writes = root / "writes"
            return done.returncode, writes.read_text().splitlines() if writes.exists() else []

    def test_current_ready_pr_passes(self):
        self.assertEqual(self.run_step(self.CHECK), (0, []))

    def test_other_prs_get_neither_checks_nor_a_status(self):
        head = dict(sha=SHA, ref="pr-factory/change", repo=dict(full_name="example/project"))
        for change in (dict(state="closed"), dict(draft=True), dict(user=dict(login="someone")), dict(base=dict(ref="next")),
                       dict(labels=()), dict(ready="5"), dict(head=dict(head, sha="b" * 40)), dict(head=dict(head, ref="topic")),
                       dict(head=dict(head, repo=dict(full_name="someone/project")))):
            for name, script in (("check", self.CHECK), ("publish", self.PUBLISH)):
                with self.subTest(step=name, change=change):
                    code, writes = self.run_step(script, **change)
                    self.assertNotEqual(code, 0)
                    self.assertEqual(writes, [])

    def test_status_reports_the_result_for_the_tested_head(self):
        for result, state in (("success", "success"), ("failure", "failure")):
            with self.subTest(result=result):
                code, writes = self.run_step(self.PUBLISH, result=result)
                self.assertEqual((code, len(writes)), (0, 1))
                for part in (f"repos/example/project/statuses/{SHA} ", f"state={state} ", "context=pr-factory/static "):
                    self.assertIn(part, writes[0])

    def test_automatic_merge_is_optional_and_respects_a_refusal(self):
        for options, merges in ((dict(merge="true"), 1), (dict(merge="false"), 0), (dict(merge="true", result="failure"), 0),
                                (dict(merge="true", labels=("pr-factory", "merge:refused")), 0)):
            with self.subTest(options=options):
                code, writes = self.run_step(self.PUBLISH, **options)
                self.assertEqual((code, len(writes)), (0, 1 + merges))
                self.assertEqual(sum(f"pulls/3/merge -f sha={SHA} " in x for x in writes), merges)


if __name__ == "__main__":
    unittest.main()
