"""A game somebody already has: it is copied in, and no command changes their code without being asked."""

from __future__ import annotations

import contextlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from openro import check, cli, store  # noqa: E402
from openro.check import tools  # noqa: E402

CODE = "return {  twice = function( n ) return n*2 end }\n"


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)
        env = mock.patch.dict(os.environ, OPENRO_GAMES=str(self.temp / "games"), OPENRO_HOME=str(self.temp / "private"))
        env.start()
        self.addCleanup(env.stop)

    def ro(self, *words) -> tuple:
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            code = cli.main(list(words))
        return code, said.getvalue()

    def theirs(self, **more) -> Path:
        folder = self.temp / "my card game"
        files = {"default.project.json": '{"name": "c", "tree": {}}', "src/Sums.luau": CODE, ".hidden-notes": "x", **more}
        for name, text in files.items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_text(text, encoding="utf-8")
        return folder

    def tidied(self, slug: str) -> bool:
        with mock.patch.object(tools, "tidy", return_value=(0, [])) as tidy, \
                mock.patch.object(tools, "read", return_value=([], set(), True)), \
                mock.patch.object(tools, "names", return_value=[]), mock.patch.object(tools, "builds", return_value=[]), \
                mock.patch.object(tools, "tests", return_value=[]):
            check.look(slug, store.games()[slug])
        return tidy.called


class Bring(Base):
    def test_a_folder_is_copied_and_the_original_is_left_alone(self):
        folder = self.theirs()
        before = {path: path.read_bytes() for path in folder.rglob("*") if path.is_file()}
        code, said = self.ro("new", "--folder", str(folder))
        self.assertEqual(0, code, said)
        copy = store.game_dir("my-card-game") / "project"
        self.assertEqual(CODE, (copy / "src/Sums.luau").read_text(encoding="utf-8"))
        self.assertFalse((copy / ".hidden-notes").exists())
        self.assertFalse((copy / "src/server").exists(), "no starter files are mixed in")
        self.assertEqual(before, {path: path.read_bytes() for path in folder.rglob("*") if path.is_file()})
        self.assertIn("TELL THE PERSON", said)

    def test_check_never_tidies_a_game_that_was_brought(self):
        self.ro("new", "--folder", str(self.theirs(**{"stylua.toml": ""})))
        self.assertFalse(self.tidied("my-card-game"))

    def test_check_never_tidies_code_without_its_own_style(self):
        self.ro("new", "Hat Hill")
        self.assertTrue(self.tidied("hat-hill"), "a game started here is tidied")
        (store.game_dir("hat-hill") / "project/stylua.toml").unlink()
        self.assertFalse(self.tidied("hat-hill"))

    def test_files_that_were_there_already_count_as_brought(self):
        project = store.game_dir("hat-hill") / "project"
        project.mkdir(parents=True)
        (project / "stylua.toml").write_text("", encoding="utf-8")
        (project / "default.project.json").write_text("{}", encoding="utf-8")
        self.ro("new", "Hat Hill")
        self.assertFalse(self.tidied("hat-hill"))

    def test_selling_writes_nothing_into_their_code(self):
        from openro.roblox import sell
        self.ro("new", "--folder", str(self.theirs()))
        sell.remember("my-card-game", store.games()["my-card-game"], "pass", "vip", 7)
        self.assertFalse((store.game_dir("my-card-game") / "project/src/shared/ProductIds.luau").exists())

    def test_a_folder_that_is_no_game_says_what_to_do(self):
        (self.temp / "empty").mkdir()
        code, said = self.ro("new", "--folder", str(self.temp / "empty"))
        self.assertNotEqual(0, code)
        self.assertIn("--link", said)
        self.assertEqual({}, store.games())

    def test_a_folder_that_holds_the_games_is_refused(self):
        (self.temp / "default.project.json").write_text("{}", encoding="utf-8")
        self.assertNotEqual(0, self.ro("new", "--folder", str(self.temp))[0])

    def test_with_no_game_it_names_both_ways_to_bring_one(self):
        code, said = self.ro("check")
        self.assertIn("./ro new --link", said)
        self.assertIn("./ro new --folder", said)


if __name__ == "__main__":
    unittest.main()
