"""`./ro new`: a game begins whole, a run that was cut off can be finished, and nothing that is there already is lost."""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from case import Case  # noqa: E402

from openro import existing, new, store  # noqa: E402

PAGE = {"universe": 77, "place": 88, "name": "Lemon Island", "words": "", "by": "somebody", "visits": 5, "playing": 0, "up": 0,
        "down": 0, "pictures": 0, "videos": 0, "made": "2026-01-01", "changed": "2026-01-02", "room": 12}


class New(Case):
    def setUp(self):
        super().setUp()
        self.folder = store.games_home() / "lemon-island"

    def make(self, *more):
        return self.ro("new", "Lemon Island", "--idea", "lemons that explode", *more)

    def test_a_new_game_has_everything_and_the_idea_in_their_words(self):
        self.assertIn("lemon-island is ready", self.make())
        self.assertIn("lemons that explode", (self.folder / "notes.md").read_text(encoding="utf-8"))
        self.assertEqual(store.pick(None)[1]["idea"], "lemons that explode")
        left = [path for path in (self.folder / "project").rglob("*") if path.suffix in new.TEXT and "__GAME_" in path.read_text(encoding="utf-8")]
        self.assertEqual(left, [])

    def test_notes_and_files_from_before_stay(self):
        """game.json was gone, and the notes of weeks were written over with an empty page."""
        store.write_text(self.folder / "notes.md", "weeks of notes")
        store.write_text(self.folder / "project" / "src" / "mine.luau", "print('mine')")
        self.assertIn("They were kept", self.make())
        self.assertEqual((self.folder / "notes.md").read_text(), "weeks of notes")
        self.assertEqual((self.folder / "project" / "src" / "mine.luau").read_text(), "print('mine')")
        self.assertEqual(store.pick(None)[0], "lemon-island")

    def test_a_run_that_was_cut_off_can_be_finished(self):
        with mock.patch.object(new.shutil, "copytree", side_effect=KeyboardInterrupt):
            self.assertNotIn("is ready", self.make())
        self.assertIn("already a game called Lemon Island", self.make())
        self.assertIn("is ready", self.ro("new", "--game", "lemon-island"))
        self.assertTrue((self.folder / "project" / "README.md").is_file())

    def test_a_project_is_never_written_over(self):
        self.make()
        mine = self.folder / "project" / "README.md"
        mine.write_text("mine")
        self.assertIn("nothing was changed", self.ro("new", "--game", "lemon-island"))
        self.assertEqual((self.code, mine.read_text()), (1, "mine"))

    def test_a_damaged_game_is_repaired_and_not_made_again(self):
        self.make()
        (self.folder / "game.json").write_text('{"name": "Lemon')
        self.patch(mock.patch.object(existing, "facts", return_value=PAGE))
        for words in (("new", "Lemon Island"), ("new", "--link", "https://www.roblox.com/games/88/x")):
            with self.subTest(words), mock.patch.object(existing, "universe_of", return_value=77):
                self.assertIn("Repair", self.ro(*words))
                self.assertEqual([path.name for path in store.games_home().iterdir()], ["lemon-island"])

    def test_a_game_that_is_on_roblox_already(self):
        self.patch(mock.patch.object(existing, "facts", return_value=PAGE))
        self.patch(mock.patch.object(existing, "universe_of", return_value=77))
        self.assertIn("saved as lemon-island", self.ro("new", "--link", "x"))
        store.write_text(self.folder / "notes.md", "what they want")
        self.assertIn("saved as lemon-island", self.ro("new", "--link", "x"))
        slug, game = store.pick(None)
        self.assertEqual((slug, game["theirs"], game["universeId"], game["placeId"]), ("lemon-island", True, 77, 88))
        self.assertEqual((self.folder / "notes.md").read_text(), "what they want")
        self.assertIn("needs no project folder", self.ro("new", "--game", "lemon-island"))


if __name__ == "__main__":
    unittest.main()