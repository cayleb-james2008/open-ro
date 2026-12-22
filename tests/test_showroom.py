"""The showroom: every stand is there, everything on it can be copied into a game, and both still build."""

import contextlib
import io
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from openro import cli, showroom, store, toolbox  # noqa: E402

MOODS = (ROOT / "starter" / "src" / "shared" / "Core" / "Moods.luau").read_text(encoding="utf-8")


def ro(*words):
    said = io.StringIO()
    with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
        code = cli.main([str(word) for word in words])
    return code, said.getvalue()


class Stands(unittest.TestCase):
    def test_every_stand_has_its_piece_and_every_piece_a_stand(self):
        rows = showroom.stands()
        for what in ("number", "name"):
            self.assertEqual(len({row[what] for row in rows}), len(rows), f"two stands have the same {what}")
        for row in rows:
            with self.subTest(stand=row["number"]):
                if row["kind"] in showroom.FOLDERS:
                    about, *calls = showroom.how(showroom.source(row))
                    self.assertTrue(about and calls, "its first comment does not say what it is and how to call it")
                elif row["kind"] == "mood":
                    mood = re.search(r'"\w+",', showroom.setting(row))[0]
                    self.assertTrue(f"\t{mood}\n" in MOODS, f"Moods.luau has no {mood}")
                else:
                    self.assertRegex(showroom.setting(row), r" = \d+ }")
        there = {path for kind in showroom.FOLDERS for path in (showroom.HOME / "stands" / f"{kind}s").iterdir()}
        self.assertEqual(there, {showroom.source(row) for row in rows if row["kind"] in showroom.FOLDERS})

    def test_words_lead_to_the_right_stand(self):
        for words, title in (("a boss fight", "Boss health"), ("palm", "Palm tree"), ("when somebody wins", "Confetti")):
            self.assertEqual(showroom.matches(words)[0]["title"], title)
        self.assertEqual(showroom.matches("zebra"), [])


@unittest.skipUnless(toolbox.find("lune") and toolbox.find("rojo") or os.environ.get("CI"), "run ./ro start first")
class Copies(unittest.TestCase):
    def setUp(self):
        tools = {name: toolbox.find(name) for name in toolbox.pins()}  # before the private folder is another one
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for change in (mock.patch.dict(os.environ, OPENRO_GAMES=f"{folder.name}/games", OPENRO_HOME=f"{folder.name}/private"),
                       mock.patch.object(toolbox, "find", tools.get)):
            change.start()
            self.addCleanup(change.stop)

    def test_the_showroom_builds(self):
        showroom._build(showroom.place_file())
        self.assertGreater(showroom.place_file().stat().st_size, 100_000)

    def test_a_game_with_every_piece_builds_and_passes_the_check(self):
        ro("new", "Lemon Island")
        everything = [row["number"] for row in showroom.stands()]
        for words in (["showroom", "copy", *everything], ["build"], ["check"]):
            code, said = ro(*words)
            self.assertFalse(code, said[-3000:])
        project = store.game_dir("lemon-island") / "project"
        for row in showroom.stands():
            if row["kind"] in showroom.FOLDERS:
                copy = project / showroom.FOLDERS[row["kind"]] / f"{row['name']}.luau"
                self.assertEqual(copy.read_bytes(), showroom.source(row).read_bytes())

    def test_what_somebody_changed_is_never_overwritten(self):
        ro("new", "Lemon Island")
        ro("showroom", "copy", 1, 2)
        mine = store.game_dir("lemon-island") / "project" / "src" / "client" / "Effects" / "coin-burst.luau"
        store.write_text(mine, "-- mine")
        code, said = ro("showroom", "copy", 1, 2)
        self.assertEqual((code, mine.read_text(encoding="utf-8")), (0, "-- mine"))
        self.assertRegex(said, r"LEFT ALONE[^\0]+src/client/Effects/coin-burst\.luau")
        self.assertNotIn("Effects/level-up.luau", said.split("LEFT ALONE")[1])


if __name__ == "__main__":
    unittest.main()
