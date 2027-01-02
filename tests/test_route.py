import contextlib
import io
import subprocess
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
        for changed in (block.replace(b"Clarify", b"Skip"), block + block, route.END.encode()):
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

    def test_only_the_checkout_root_is_accepted(self):
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        nested = self.root / "nested"
        nested.mkdir()
        self.assertEqual(route.repository(self.root), self.root)
        with self.assertRaisesRegex(ValueError, "root of an existing"):
            route.repository(nested)
