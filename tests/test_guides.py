import argparse
from pathlib import Path
import re
import unittest
from unittest.mock import patch

import pr

CLAUDE = Path(__file__).resolve().parents[1] / ".claude"
SKILL = CLAUDE / "skills/pr-factory"
GUIDES = [SKILL / "SKILL.md", *sorted((SKILL / "references").glob("*.md"))]
# Options of scripts/route.py and of the Claude CLI.
OTHERS = {"--dry-run", "--apply", "--permission-mode", "--cloud"}


def parsers():
    """The helper's real parsers by operation, and the one in front of them."""
    with patch.object(argparse.ArgumentParser, "parse_args", lambda self: self):
        top = pr.args()
    return top, next(x.choices for x in top._actions if isinstance(x.choices, dict))


def anchors(text):
    """Heading links as GitHub makes them."""
    return {re.sub(r"[^\w\- ]", "", x.lower()).strip().replace(" ", "-") for x in re.findall(r"^#+ (.+)$", text, re.M)}


class Guides(unittest.TestCase):
    """Sessions follow these texts literally, so a command that the helper does not know stops the work."""

    def test_named_operations_and_options_exist(self):
        top, operations = parsers()
        found = 0
        for guide in GUIDES:
            for command in re.findall(r"`PF ([^`]+)`", guide.read_text(encoding="utf-8")):
                with self.subTest(guide=guide.name, command=command):
                    name = re.sub(r"^(--\S+ \S+ )+", "", command).split()[0]
                    self.assertIn(name, set(operations))
                    known = set(top._option_string_actions) | set(operations[name]._option_string_actions)
                    self.assertLessEqual(set(re.findall(r"(?<!\S)--[a-z][a-z-]*", command)), known)
                    found += 1
        self.assertGreater(found, 50)  # Otherwise the guides changed their notation and this test checks nothing.

    def test_options_named_on_their_own_exist(self):
        top, operations = parsers()
        known = OTHERS.union(*(x._option_string_actions for x in (top, *operations.values())))
        found = 0
        for guide in GUIDES:
            for quote in re.findall(r"`(--[a-z][^`]*)`", guide.read_text(encoding="utf-8")):
                with self.subTest(guide=guide.name, quote=quote):
                    self.assertLessEqual(set(re.findall(r"(?<!\S)--[a-z][a-z-]*", quote)), known)
                    found += 1
        self.assertGreater(found, 20)

    def test_links_lead_to_a_file_and_heading(self):
        for guide in GUIDES:
            text = guide.read_text(encoding="utf-8")
            for path, heading in re.findall(r"\]\((?!\w+:)([^)#\s]*)#?([^)\s]*)\)", text):
                with self.subTest(guide=guide.name, path=path, heading=heading):
                    target = guide.parent / path if path else guide
                    self.assertTrue(target.is_file())
                    if heading:
                        self.assertIn(heading, anchors(target.read_text(encoding="utf-8")))

    def test_slash_commands_name_an_operation_of_the_skill(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8").partition("\n## Choose the operation\n")[2].partition("\n## ")[0]
        offered = set(re.findall(r"`(\w+)(?: <[^`]*)?`", text))
        commands = sorted((CLAUDE / "commands/pr-factory").glob("*.md"))
        self.assertTrue(commands)
        for command in commands:
            with self.subTest(command.stem):
                self.assertIn(command.stem, offered)
                self.assertIn(f"follow its `{command.stem}` operation", command.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
