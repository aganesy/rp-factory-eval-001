import unittest
from unittest.mock import patch

import pr

OLD, NEW = "a" * 40, "b" * 40


class Names(unittest.TestCase):
    def test_paths_are_found_in_prose(self):
        for text, names in (("In tests/test_form.py and ./src/a.ts.", {"tests/test_form.py", "src/a.ts"}),
                            ("`.github/workflows/x.yml` runs it", {".github/workflows/x.yml"}),
                            ("app/[id]/page.tsx:12 and Form.test.tsx", {"app/[id]/page.tsx", "Form.test.tsx"}),
                            ("No file is named here", set())):
            with self.subTest(text=text):
                self.assertEqual(pr.mentioned(text), names)

    def test_shortened_paths_match_only_whole_names(self):
        self.assertTrue(pr.same_file("scripts/pr.py", ".claude/skills/scripts/pr.py"))
        self.assertTrue(pr.same_file("src/a/form.py", "a/form.py"))
        self.assertFalse(pr.same_file("src/myform.py", "form.py"))


class Overlaps(unittest.TestCase):
    def pull(self, number, text, records=""):
        return dict(number=number, title="Change", body=f"<!-- pr-factory deps= -->\n{text}\n{records}")

    def found(self, text, *prs):
        return [x["number"] for x in pr.Factory.overlaps(prs, 9, text)]

    def test_open_prs_about_half_of_the_files_are_named(self):
        same, other = self.pull(3, "Broken in src/form.py"), self.pull(4, "Broken in src/report.py")
        self.assertEqual(self.found("src/form.py repeats a request", same, other), [3])
        self.assertEqual(self.found("src/form.py and src/menu.py", same, other), [3])
        self.assertEqual(self.found("src/form.py, src/menu.py and src/list.py", same, other), [])

    def test_the_finding_itself_and_reviews_do_not_count(self):
        records = f"<!-- pr-factory review {OLD} -->\nAlso read src/form.py"
        self.assertEqual(self.found("src/form.py", self.pull(9, "src/form.py"), self.pull(3, "src/menu.py", records)), [])


class Untouched(unittest.TestCase):
    """A finding on an older commit holds while the files that it names are unchanged."""

    def untouched(self, files, changed=(), ancestor=True, old=OLD):
        def git(*args):
            if args[0] == "merge-base" and not ancestor:
                raise pr.Error("not an ancestor")
            return "\n".join(changed) if args[0] == "diff" else ""

        factory = object.__new__(pr.Factory)
        factory.base = "main"
        with patch.object(pr, "git", git), patch.object(pr, "fetch"):
            return factory.untouched(old, NEW, set(files))

    def test_only_a_change_to_a_named_file_expires_the_finding(self):
        self.assertTrue(self.untouched(["src/form.py"], ["src/menu.py", "README.md"]))
        self.assertFalse(self.untouched(["src/form.py"], ["src/menu.py", "src/form.py"]))
        self.assertFalse(self.untouched(["scripts/pr.py"], [".claude/skills/scripts/pr.py"]))

    def test_finding_without_a_file_or_from_another_history_expires(self):
        self.assertFalse(self.untouched([], ["src/menu.py"]))
        self.assertFalse(self.untouched(["src/form.py"], ancestor=False))
        self.assertTrue(self.untouched([], old=NEW))


class Propose(unittest.TestCase):
    FINDING = dict(title="Fix src/form.py", goal="g", done="d", evidence="src/form.py repeats it", impact="i")

    def propose(self, slot=1, sha=OLD, **changes):
        factory = object.__new__(pr.Factory)
        factory.active, drafted = (1, 2), []

        def draft(spec, source, owner):
            drafted.append((source, owner))
            return dict(created=True, number=9, others=[dict(number=3, title="Form", body="Broken src/form.py")])

        factory.draft = draft
        try:
            return factory.propose(slot, 0, sha, {**self.FINDING, **changes}, keep=True), drafted
        except pr.Error:
            self.assertEqual(drafted, [])
            raise

    def test_finding_carries_its_source_and_overlaps(self):
        out, drafted = self.propose()
        source, owner = drafted[0]
        self.assertEqual((source["sha"], source["evidence"], owner), (OLD, self.FINDING["evidence"], 1))
        self.assertEqual([x["number"] for x in out["overlaps"]], [3])

    def test_unproven_or_undecided_findings_are_refused(self):
        for changes in (dict(evidence=""), dict(impact=" "), dict(question="Which one?"), dict(event="a" * 32),
                        dict(decision=""), dict(sha=OLD[:12]), dict(slot=3)):
            with self.subTest(changes=changes), self.assertRaises(pr.Error):
                self.propose(**changes)


if __name__ == "__main__":
    unittest.main()
