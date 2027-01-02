Before marking a PR Ready, run every new or changed test file and those that
cover the changed behavior. Name the files, for example:

    PYTHONPATH=.claude/skills/pr-factory/scripts python3 -B -m unittest tests/test_auth.py

Do not run the complete suite first. The PR-Factory helper refuses it, and
the scheduled workflows cover it:

- hourly.sh runs every unit test each hour. It picks up new files in tests/
  by itself. Exclude a new Git integration test there.
- full.sh also runs the integration tests, daily and before a release.
