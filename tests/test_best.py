"""`./ro today` keeps a new game on the score table until every line passes."""

from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from openro import store, today  # noqa: E402

AREAS = ("Main action", "First minute", "Coming back", "Together", "Look", "Sound", "Feel", "Phones", "Shop", "Icon and pictures")


class Best(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        before = os.environ.get("OPENRO_GAMES")
        os.environ["OPENRO_GAMES"] = folder.name
        self.addCleanup(lambda: os.environ.__setitem__("OPENRO_GAMES", before) if before else os.environ.pop("OPENRO_GAMES"))
        store.write_text(store.game_dir("g") / "project" / "default.project.json", "{}")

    def asked(self, notes: str, **more) -> bool:
        store.write_text(store.game_dir("g") / "notes.md", notes)
        game = {"stage": "building", "lastPlay": {"at": store.now(), "errors": 0}, **more}
        time.sleep(0.01)
        return any("polish.md" in one["do"] for one in today.making("g", game))

    def table(self, **changed) -> str:
        return "".join(f"| {area} | x | {changed.get(area, 'pass')} |\n" for area in AREAS)

    def test_a_game_that_only_runs_is_not_finished(self):
        self.assertTrue(self.asked("# G\n"))
        self.assertTrue(self.asked(self.table(Sound="not yet")))

    def test_every_line_passing_ends_it_and_the_newest_table_counts(self):
        self.assertFalse(self.asked(self.table()))
        self.assertFalse(self.asked(self.table(Look="not yet") + "\n" + self.table()))

    def test_a_game_that_is_online_or_was_brought_along_is_left_alone(self):
        self.assertFalse(self.asked("# G\n", stage="live"))
        self.assertFalse(self.asked("# G\n", theirs=True))


if __name__ == "__main__":
    unittest.main()
