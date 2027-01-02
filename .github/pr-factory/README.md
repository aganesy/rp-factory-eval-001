Before marking a PR Ready, run every new or changed test file and those that
cover the changed behavior. Name the files, for example:

    PYTHONPATH=.claude/skills/pr-factory/scripts python3 -B -m unittest tests/test_auth.py

Do not run the complete suite first. The PR-Factory helper refuses it, and
the workflows cover it:

- static.sh also runs the complete suite, once when a PR becomes Ready.
- hourly.sh runs every test each hour and picks up new files in tests/ by
  itself.
- full.sh runs daily and before a release. If a test becomes too slow for
  each hour, leave it out of hourly.sh only.
