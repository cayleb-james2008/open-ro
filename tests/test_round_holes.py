"""While a daily round works nobody is there: it takes no yes of the person, ends no pause and posts no file from outside."""

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from case import Case  # noqa: E402

from openro import store  # noqa: E402
from openro.discord import post  # noqa: E402


class Holes(Case):
    def test_what_needs_the_person_is_refused(self):
        slug = store.new_slug("Lemon Island")
        store.write_json(store.game_dir(slug) / "game.json", {"name": "Lemon Island", "slug": slug})
        with mock.patch.dict(os.environ, OPENRO_ROUND="1"):
            for words in (["ads", "start"], ["discord", "resume", "--game", slug], ["post", "--yes"],
                          ["publish", "--replace"]):
                with self.subTest(words=words):
                    self.assertIn("daily round", self.ro(*words))

    def test_only_files_of_the_games_are_posted_in_a_round(self):
        outside = self.home / "diary.txt"
        outside.write_text("private", encoding="utf-8")
        inside = store.games_home() / "news.txt"
        inside.parent.mkdir(parents=True, exist_ok=True)
        inside.write_text("news", encoding="utf-8")
        with mock.patch.dict(os.environ, OPENRO_ROUND="1"):
            with self.assertRaisesRegex(store.Stop, "my-games"):
                post._text(str(outside))
            self.assertEqual(post._text(str(inside)), "news")
        self.assertEqual(post._text(str(outside)), "private")


if __name__ == "__main__":
    unittest.main()
