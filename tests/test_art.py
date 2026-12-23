"""`./ro play` fails a game that is all blocks, takes prepared saves, and leaves Roblox's own errors out."""

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from case import Case  # noqa: E402

from openro import store  # noqa: E402
from openro.studio import play, players, where  # noqa: E402

VIEW = {"view": "phone", "device": "Phone", "picture": "phone.jpg", "weight": {"triangles": 10, "calls": 1},
        "screen": {"screen": [844, 390], "problems": []}, "troubles": []}


class Art(Case):
    def setUp(self):
        super().setUp()
        store.save_game("lemon-island", {"name": "Lemon Island"})
        self.art, self.asked = None, []
        self.patch(mock.patch.object(play, "every_view", self.played))

    def played(self, slug, game, views, folder, saves=()):
        self.asked.append((views, list(saves)))
        return [{**VIEW, "art": self.art} if self.art else VIEW]

    def test_a_game_of_blocks_is_not_ready(self):
        self.art = {"plain": 9.0, "made": 1.0, "parts": 300, "names": ["Stand", "House"]}
        said = self.ro("play")
        self.assertIn("90% of what stands in view is plain parts", said)
        self.assertIn("Stand, House", said)
        self.assertIn("NOT READY", said)
        self.assertEqual(self.code, 1)

    def test_made_models_pass(self):
        self.art = {"plain": 3.0, "made": 7.0, "parts": 300, "names": []}
        said = self.ro("play")
        self.assertNotIn("NOT READY", said)
        self.assertEqual(self.code, 0)

    def test_an_almost_empty_place_is_not_judged(self):
        self.art = {"plain": 1.0, "made": 0.0, "parts": 5, "names": []}
        self.ro("play")
        self.assertEqual(self.code, 0)

    def test_a_save_that_is_not_there_is_said_before_studio_opens(self):
        said = self.ro("play", "--save", "late")
        self.assertIn("saves/late.json", said.replace(os.sep, "/"))
        self.assertEqual((self.code, self.asked), (1, []))

    def test_a_prepared_save_is_handed_on(self):
        folder = store.game_dir("lemon-island") / "project" / "saves"
        folder.mkdir(parents=True)
        (folder / "late.json").write_text('{"coins": 900}', encoding="utf-8")
        self.ro("play", "--save", "late")
        self.assertEqual(self.asked[0][1], [("late", '{"coins": 900}')])

    def test_errors_of_roblox_itself_are_not_the_games(self):
        row = {"side": "Player1", "say": "[CoreGui] attempt to index nil with 'Name'"}
        code = players.report({"joined": 2, "left": 0, "rows": [row]}, 2)
        self.assertEqual(code, 0)


class Shot(unittest.TestCase):
    def test_a_prepared_save_is_set_for_the_playtest_and_taken_out_again(self):
        studio = mock.MagicMock()
        studio.data.return_value = {}
        with mock.patch.object(play, "SETTLE", 0), mock.patch.object(play, "weigh", return_value={}), \
                mock.patch.object(play, "troubles", return_value=[]), mock.patch.object(play, "screens") as screens:
            screens.switch.return_value = {"name": "Phone", "before": "default"}
            screens.look_over.return_value = {"problems": []}
            found = play.one_view(studio, "phone", Path("shots"), ("late", "{}"))
        self.assertEqual(found["view"], "phone-late")
        first, last = studio.luau.call_args_list[0][0][0], studio.luau.call_args_list[-1][0][0]
        self.assertIn('"OpenRoSave", "\\123\\125"', first)
        self.assertIn('"OpenRoSave", nil', last)


class NoScreen(unittest.TestCase):
    def test_no_display_is_not_a_sign_in_problem(self):
        with mock.patch.object(where, "installed", return_value=True), mock.patch.object(where.sys, "platform", "linux"), \
                mock.patch.object(where.os, "name", "posix"), mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch.object(where.subprocess, "Popen") as started:
            with self.assertRaisesRegex(store.Stop, "no screen"):
                where.launch()
        started.assert_not_called()


if __name__ == "__main__":
    unittest.main()
