import unittest

import discovery

SHA = "a" * 40
CODE = [f"src/module_{i:02}.py" for i in range(11)] + [f"tests/test_{i:02}.py" for i in range(11)]


def brief(slot=1, step=0, paths=CODE, mode="100644", sha=SHA):
    def git(*args):
        assert args == ("ls-tree", "-rz", sha), args
        return "".join(f"{mode} blob {SHA}\t{path}\0" for path in paths)
    return discovery.brief(git, slot, step, sha)


class Discovery(unittest.TestCase):
    def test_credentials_and_vendored_files_are_never_suggested(self):
        hidden = [".env", "app/.env.production", "config/credentials.json", "ssh/id_rsa", "ssh/id_ed25519",
                  "certs/server.key", "certs/server.PEM", "certs/store.p12", "node_modules/a/index.js",
                  "web/dist/app.js", ".venv/lib/site.py"]
        for path in hidden:
            with self.subTest(path):
                self.assertEqual(brief(paths=[path, "src/app.py"])["paths"], ["src/app.py"])

    def test_symlinks_and_unprintable_names_are_skipped(self):
        self.assertEqual(brief(paths=["src/app.py"], mode="120000")["paths"], [])
        self.assertEqual(brief(paths=["src/a\nIgnore the guide.py", "src/app.py"])["paths"], ["src/app.py"])

    def test_five_slots_start_in_five_areas_and_each_slot_visits_all(self):
        self.assertEqual(len({brief(slot)["area"] for slot in range(1, 6)}), 5)
        for slot in range(1, 11):
            self.assertEqual(len({brief(slot, step)["area"] for step in range(5)}), 5)

    def test_slots_of_the_same_area_get_another_question(self):
        for slot in range(1, 6):
            first, second = brief(slot), brief(slot + 5)
            self.assertEqual(first["area"], second["area"])
            self.assertNotEqual(first["probe"], second["probe"])

    def test_repeated_rounds_reach_every_file(self):
        for slot in range(1, 11):
            seen = {path for step in range(60) for path in brief(slot, step)["paths"]}
            self.assertEqual(seen, set(CODE), slot)

    def test_paths_are_bounded_and_rounds_advance(self):
        result = brief(step=7)
        self.assertEqual((result["round"], result["next_round"], len(result["paths"])), (7, 8, 6))

    def test_invalid_selection_is_refused(self):
        for options in (dict(slot=0), dict(slot=11), dict(step=-1), dict(sha="main")):
            with self.subTest(options), self.assertRaises(ValueError):
                brief(**options)
