Before marking a PR Ready, run every new or changed test file and those that
cover the changed behavior. Name the files, for example:

    PYTHONPATH=.claude/skills/pr-factory/scripts python3 -B -m unittest tests/test_auth.py

To find the files that cover a function of the helper, list those that call
it, most calls first. Here for claim:

    grep -c '\bclaim(' tests/test_*.py | grep -v ':0$' | sort -t: -k2 -rn | head

An inner function can have no hit. Then search for the function that calls it,
such as full_suite for segments. If the command line changes, add
tests/test_commands.py and tests/test_take.py. Name at most ten files. The
helper refuses more.

For the game, name the files in the same way. More is in game/README.md:

    bash game/tools/test.sh game/tests/test_project.gd

Do not run the complete suite first. The PR-Factory helper refuses it, and
the scheduled workflows cover it:

- hourly.sh runs every test each hour and picks up new files in tests/ and
  game/tests/ by itself.
- full.sh runs daily and before a release. If a test becomes too slow for
  each hour, leave it out of hourly.sh only.
