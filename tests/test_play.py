"""`./ro play` and `./ro studio` on a real computer: other commands run meanwhile, files are held, terminals use old letters."""

import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from case import Case  # noqa: E402

from openro import files, store  # noqa: E402
from openro import studio as commands  # noqa: E402
from openro.studio import play, players, session  # noqa: E402

VIEW = {"view": "phone", "device": "Phone", "picture": "phone.jpg", "weight": {"triangles": 10, "calls": 1},
        "screen": {"screen": [844, 390], "problems": []}, "troubles": [{"kind": "error", "say": "Lemon is nil", "side": "server", "times": 2}]}


class Play(Case):
    def setUp(self):
        super().setUp()
        store.save_game("lemon-island", {"name": "Lemon Island", "idea": "lemons"})
        self.patch(mock.patch.object(play, "every_view", self.played))
        self.meanwhile = lambda: None

    def played(self, *_):
        self.meanwhile()
        return [VIEW]

    def test_what_other_commands_wrote_meanwhile_stays(self):
        """The number of the game on Roblox was written over by a playtest that had begun before it was published."""
        self.meanwhile = lambda: store.change_game("lemon-island", universeId=777, discord={"guild": "1"})
        self.assertIn("NOT READY: 1 script errors", self.ro("play"))
        game = store.games()["lemon-island"]
        self.assertEqual((game["universeId"], game["discord"], game["lastPlay"]["errors"]), (777, {"guild": "1"}, 1))

    def test_the_report_comes_even_when_the_game_file_is_held(self):
        real = os.replace

        def replace(fresh, path):
            if Path(path).name == "game.json":
                raise PermissionError(13, "Access is denied")
            real(fresh, path)
        with mock.patch.object(files.os, "replace", replace), mock.patch.object(files, "PATIENCE", 0.1):
            said = self.ro("play")
        self.assertIn("error on the server, 2 times: Lemon is nil", said)
        self.assertIn("could not be written down", said)
        self.assertEqual(self.code, 1, "the script error")

    def test_a_check_that_is_not_there_is_said_before_studio_opens(self):
        with mock.patch.object(players, "run") as run:
            self.assertIn("nofile.luau", self.ro("play", "--players", 2, "--check", "nofile.luau"))
            self.assertEqual(self.code, 1)
            run.assert_not_called()


class Several(Case):
    """`./ro play --players 2`, against a stand-in for Studio."""

    def setUp(self):
        super().setUp()
        store.save_game("lemon-island", {"name": "Lemon Island"})
        self.studio = mock.MagicMock()
        self.studio.__enter__.return_value = self.studio
        self.patch(mock.patch.object(play, "open_fresh", return_value=self.studio))
        self.patch(mock.patch.object(players.time, "sleep"))

    def studio_says(self, found, ok=True):
        answer = json.dumps({"ok": ok, "answer": json.dumps(found) if ok else found})
        self.studio.luau.side_effect = ["started", "running", answer, "clean"]
        return self.ro("play", "--players", 2)

    def test_two_players_and_no_errors(self):
        said = self.studio_says({"joined": 2, "left": 0, "rows": []})
        self.assertIn("2 of 2 players came in", said)
        self.assertIn("No script errors with several players.", said)
        self.assertEqual(self.code, 0)
        self.assertEqual(self.studio.luau.call_args_list[-1][0][0], players.CLEAN, "the two scripts are taken out again")

    def test_an_error_on_one_side_is_not_ready(self):
        row = {"side": "Player2", "say": "Lemon is nil"}
        said = self.studio_says({"joined": 2, "left": 0, "rows": [row, row]})
        self.assertIn("error on Player2, 2 times: Lemon is nil", said)
        self.assertIn("NOT READY", said)
        self.assertEqual(self.code, 1)

    def test_when_studio_cannot_start_them(self):
        self.assertIn("Studio could not start 2 players: nope", self.studio_says("nope", ok=False))
        self.assertEqual(self.code, 1)
        self.assertEqual(self.studio.luau.call_args_list[-1][0][0], players.CLEAN)


class Given(Case):
    """What the agent hands on to Studio, from a file or from standard input."""

    def setUp(self):
        super().setUp()
        store.save_game("lemon-island", {"name": "Lemon Island"})
        self.studio = mock.MagicMock()
        self.studio.__enter__.return_value = self.studio
        self.studio.luau.return_value = "fine"
        self.studio.tool.return_value = {"content": []}
        self.patch(mock.patch.object(session, "need", return_value=self.studio))
        self.patch(mock.patch.object(play, "which", return_value={}))

    def typed(self, data, *words):
        # A Python on Windows takes standard input for its old letters.
        with mock.patch.object(sys, "stdin", io.TextIOWrapper(io.BytesIO(data), encoding="cp1252")):
            return self.ro("studio", *words)

    def test_code_with_any_letters_arrives_as_it_was_written(self):
        code = 'print("🍋 Größe")'
        for data in (code.encode(), code.encode("utf-8-sig"), code.encode("utf-16")):
            self.assertIn("fine", self.typed(data, "luau"))
            self.assertEqual(self.studio.luau.call_args[0][0], code)
        (self.home / "code.luau").write_bytes(code.encode("utf-16"))
        self.typed(b"", "luau", self.home / "code.luau")
        self.assertEqual(self.studio.luau.call_args[0][0], code)

    def test_a_key_is_never_handed_on(self):
        store.save_key("roblox", "SECRET-VALUE")
        said = self.typed(b"", "luau", store.private_home() / "keys" / "roblox")
        self.assertIn("private", said)
        self.assertNotIn("SECRET", said)
        self.studio.luau.assert_not_called()

    def test_the_inputs_of_a_tool(self):
        self.typed(b'\xef\xbb\xbf{"path": "Workspace"}', "tool", "inspect")
        self.assertEqual(self.studio.tool.call_args[1], {"path": "Workspace"})
        self.typed(b"", "tool", "inspect")
        self.assertEqual(self.studio.tool.call_args[1], {})
        for data in (b"{path: 1}", b"[1]", b'"x"'):
            self.assertIn("take their inputs as JSON", self.typed(data, "tool", "inspect"))
            self.assertEqual(self.code, 1)


if __name__ == "__main__":
    unittest.main()