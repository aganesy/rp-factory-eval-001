import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import route


class Route(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.doc = self.root / "CLAUDE.md"

    def apply(self, dry_run=False):
        with contextlib.redirect_stdout(io.StringIO()) as shown:
            route.apply(self.root, route.changes_for(self.root), dry_run)
        return shown.getvalue()

    def test_existing_instructions_stay_and_a_second_run_changes_nothing(self):
        for original in (b"", b"# Rules\n\nKeep this.\n", b"# Rules\r\n\r\nKeep this.\r\n"):
            with self.subTest(original=original):
                self.doc.write_bytes(original)
                self.apply()
                written = self.doc.read_bytes()
                self.assertTrue(written.startswith(original))
                self.assertEqual(written.count(route.MARK.encode()), 1)
                if b"\r\n" in original:
                    self.assertEqual(written.count(b"\n"), written.count(b"\r\n"))
                self.assertEqual(self.apply(), "")
                self.assertEqual(self.doc.read_bytes(), written)

    def test_dry_run_lists_the_file_without_writing(self):
        self.assertEqual(self.apply(dry_run=True), "CLAUDE.md\n")
        self.assertFalse(self.doc.exists())

    def test_modified_or_duplicate_block_is_left_alone(self):
        self.apply()
        block = self.doc.read_bytes()
        for changed in (block.replace(b"Clarify", b"Skip"), block + block, route.MARK.encode(), route.END.encode()):
            with self.subTest(changed=changed[-40:]):
                self.doc.write_bytes(changed)
                with self.assertRaisesRegex(ValueError, "modified or duplicate"):
                    self.apply()
                self.assertEqual(self.doc.read_bytes(), changed)

    def test_symlink_is_refused(self):
        other = self.root / "other.md"
        other.write_bytes(b"Untouched\n")
        self.doc.symlink_to(other)
        with self.assertRaisesRegex(ValueError, "symlink"):
            self.apply()
        self.assertEqual(other.read_bytes(), b"Untouched\n")

    def test_folder_in_place_of_the_file_is_refused(self):
        self.doc.mkdir()
        with self.assertRaisesRegex(ValueError, "non-file"):
            self.apply()

    def test_block_starts_a_new_file_and_follows_a_blank_line_otherwise(self):
        for original, start in ((b"", b""), (b"No line end", b"No line end\n\n")):
            with self.subTest(original=original):
                self.doc.write_bytes(original)
                self.apply()
                self.assertTrue(self.doc.read_bytes().startswith(start + route.MARK.encode()))

    def command(self, *options):
        return subprocess.run([sys.executable, "-B", route.__file__, *options], cwd=self.root, capture_output=True, text=True)

    def test_command_writes_only_when_asked_to(self):
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        for options, written in (((), False), (("--dry-run",), False), (("--dry-run", "--apply"), False), (("--apply",), True)):
            with self.subTest(options=options):
                result = self.command(*options)
                self.assertEqual(self.doc.exists(), written)
                self.assertEqual(result.returncode, 2 if len(options) == 2 else 0, result.stderr)

    def test_command_explains_a_refusal_without_a_traceback(self):
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        self.doc.mkdir()
        result = self.command("--apply")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stderr, "refusing symlink or non-file: CLAUDE.md\n")

    def test_only_the_checkout_root_is_accepted(self):
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        nested = self.root / "nested"
        nested.mkdir()
        self.assertEqual(route.repository(self.root), self.root)
        with self.assertRaisesRegex(ValueError, "root of an existing"):
            route.repository(nested)
