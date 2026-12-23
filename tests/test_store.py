"""Files, names and games on a real computer: odd letters, damaged files, two programs at once, places that cannot be written."""

import os
import shutil
import signal
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from case import RIGHTS, Case  # noqa: E402

from openro import files, store  # noqa: E402


class Names(Case):
    def test_a_name_can_never_leave_the_games_folder(self):
        for name in ("../../etc", "..", "/", "a/../b", ""):
            self.assertEqual(store.game_dir(store.slugify(name)).resolve().parent, store.games_home().resolve(), name)
        with self.assertRaises(store.Stop):
            store.game_dir("../x")
        self.assertIn("at least one letter or number", self.ro("new", ".."))

    def test_a_name_in_any_letters_makes_a_game(self):
        for name, folder in (("レモン島", "game-1"), ("Лимонный остров", "game-2"), ("جزيرة الليمون", "game-3"),
                             ("레몬 섬", "game-4"), ("Город 2", "game-5"), ("🍋🍋", "game-6"), ("Café Straße", "cafe-strasse")):
            with self.subTest(name):
                self.assertIn(f"{folder} is ready", self.ro("new", name, "--idea", "x"))
                self.assertEqual((store.games()[folder]["name"], store.pick(name)[0]), (name, folder))
        self.assertIn("already a game called レモン島", self.ro("new", "レモン島"))
        self.assertIn("game-2 (Лимонный остров)", self.ro("today", "Boat Race"))

    def test_names_that_are_different_never_become_one(self):
        for one, two in (("カード", "ガード"), ("काला", "कीला"), ("Город 2", "Лес 2"), ("L" * 50 + "1", "L" * 50 + "2")):
            self.assertNotEqual(store.slugify(one), store.slugify(two))
        self.assertEqual(store.slugify("Город  2"), store.slugify("город 2"))

    def test_words_windows_keeps_for_itself(self):
        self.assertEqual((store.new_slug("CON"), store.new_slug("Com1"), store.new_slug("Console")), ("con-game", "com1-game", "console"))


class Games(Case):
    def setUp(self):
        super().setUp()
        store.save_game("good-game", {"name": "Good Game", "slug": "good-game", "theirs": True})
        store.save_game("lemon-island", {"name": "Lemon Island", "slug": "lemon-island", "theirs": True})
        self.file = store.games_home() / "lemon-island" / "game.json"

    def test_one_damaged_game_does_not_stop_the_others(self):
        for text in ('{"name": "Lemon', "", "[]", "null", '"x"'):
            with self.subTest(text):
                self.patch(mock.patch.object(store, "_told", set()))
                self.file.write_text(text, encoding="utf-8")
                said = self.ro("today", "good-game")
                self.assertEqual((self.code, said.count(str(self.file))), (0, 1), said)
                self.assertIn("FOR YOU", said)
                self.assertIn("damaged", self.ro("today", "lemon-island"))
        (store.games_home() / "good-game" / "game.json").unlink()
        self.assertIn("No game can be used before that is repaired", self.ro("today"))

    def test_a_file_that_notepad_or_powershell_saved(self):
        text = self.file.read_text(encoding="utf-8").replace("Lemon Island", "Größe")
        for data in (text.encode("utf-8-sig"), text.encode("utf-16"), text.encode("cp1252"), text.replace("\n", "\r\n").encode()):
            self.file.write_bytes(data)
            self.assertEqual(store.games()["lemon-island"]["name"], "Größe")
        (store.games_home() / "me.json").write_bytes(b'\xef\xbb\xbf{"callMe": "Sam"}')
        self.assertIn("Call them: Sam", self.ro("me"))
        (store.games_home() / "me.json").write_text("[]")
        self.assertIn("me.json is damaged", self.ro("me"))

    def test_a_folder_that_was_renamed_or_copied_by_hand(self):
        folder = self.file.parent
        folder.rename(folder.with_name("Lemon Island 2"))
        said = self.ro("today", "good-game")
        self.assertIn("Lemon Island 2 to lemon-island", said)
        self.assertEqual(list(store.games()), ["good-game"])
        folder.with_name("Lemon Island 2").rename(folder)
        store.write_text(folder.with_name("lemon-island - Copy") / "game.json", self.file.read_text(encoding="utf-8"))
        self.assertNotIn("LEFT OUT", self.ro("today", "lemon island"))
        self.assertEqual(sorted(store.games()), ["good-game", "lemon-island"])

    def test_the_last_one_worked_on_is_meant_wherever_the_computer_was(self):
        for slug, touched in (("good-game", "2026-05-01T23:30:00-05:00"), ("lemon-island", "2026-05-02T01:00:00+09:00")):
            store.write_json(store.game_dir(slug) / "game.json", {"name": slug, "touched": touched})
        self.assertEqual(store.pick(None)[0], "good-game")

    def test_picking_a_game(self):
        self.assertEqual((store.pick("lemon island")[0], store.pick("Lemon-Island!")[0]), ("lemon-island", "lemon-island"))
        self.assertIn("There is: good-game, lemon-island", self.ro("today", "another"))
        for slug in ("good-game", "lemon-island"):
            store.write_json(store.game_dir(slug) / "game.json", {"name": slug})  # nobody knows which came last
        self.assertIn("Say which game", self.ro("today"))
        shutil.rmtree(store.games_home())
        self.assertIn("There is no game yet", self.ro("today"))

    def test_only_the_facts_that_changed_are_written(self):
        store.save_game("lemon-island", {**store.games()["lemon-island"], "universeId": 777})  # another part, meanwhile
        store.change_game("lemon-island", lastPlay={"errors": 0})
        game = store.games()["lemon-island"]
        self.assertEqual((game["universeId"], game["lastPlay"]), (777, {"errors": 0}))


class Files(Case):
    def test_nothing_is_lost_after_a_line_that_was_cut_off(self):
        path = self.home / "log.jsonl"
        store.append_line(path, {"a": 1})
        path.write_text(path.read_text(encoding="utf-8") + '{"a": 2, "b', encoding="utf-8")
        store.append_line(path, {"a": 3})
        store.append_line(path, {"a": "one\u2028two\u0085three\rfour"})
        self.assertEqual([row["a"] for row in store.read_lines(path)], [1, 3, "one\u2028two\u0085three\rfour"])

    def test_a_file_that_another_program_holds_for_a_moment(self):
        real, held = os.replace, [3]

        def replace(fresh, path):
            held[0] -= 1
            if held[0] >= 0:
                raise PermissionError(13, "Access is denied")
            real(fresh, path)
        with mock.patch.object(files.os, "replace", replace):
            store.write_text(self.home / "x.txt", "new")
        self.assertEqual((self.home / "x.txt").read_text(), "new")
        with mock.patch.object(files.os, "replace", side_effect=PermissionError), mock.patch.object(files, "PATIENCE", 0.1), \
                self.assertRaises(PermissionError):
            store.write_text(self.home / "x.txt", "newer")
        self.assertEqual([path.name for path in self.home.iterdir() if path.is_file()], ["x.txt"])


class OneAtATime(Case):
    def test_a_run_that_was_cut_off_blocks_nobody(self):
        run = self.other("with store.only_one('x'):\n    print('in', flush=True)\n    import time; time.sleep(60)")
        self.assertEqual(run.stdout.readline(), "in\n")
        with self.assertRaisesRegex(store.Stop, "Another run is busy with x"), store.only_one("x", wait=0.2):
            pass
        run.kill() if os.name == "nt" else run.send_signal(signal.SIGKILL)
        run.communicate()
        start = time.monotonic()
        with store.only_one("x", wait=5):
            self.assertLess(time.monotonic() - start, 4)

    def test_a_lock_left_from_before_never_lets_two_in(self):
        """The same ten dollars were given out twice when several runs found an old lock at once."""
        store.save_person({"adult": True})
        store.write_json(store.private_home() / "limits.json", {"usd": 10, "until": "2999-01-01"})
        old = store.private_home() / "spending.lock"
        old.touch()
        os.utime(old, (1, 1))
        go = self.home / "go"
        code = (f"import pathlib, time\nwhile not pathlib.Path({str(go)!r}).exists(): time.sleep(0.001)\n"
                "try: limits.reserve('usd', 10, 'ads'); print('got it')\nexcept store.Stop: pass")
        runs = [self.other(code) for _ in range(8)]
        time.sleep(0.5)
        go.touch()
        self.assertEqual("".join(run.communicate()[0] for run in runs), "got it\n")

    @unittest.skipUnless(RIGHTS, "needs a folder that cannot be written")
    def test_where_nothing_may_be_written_it_says_so_at_once(self):
        """An app's sandbox lets a command read ~/.openro but not write there. It was busy for ever before."""
        store.save_game("lemon-island", {"name": "Lemon Island", "theirs": True})
        home = store.private_home()
        home.chmod(0o500)
        self.addCleanup(home.chmod, 0o700)
        run = self.other("try:\n    with store.only_one('spending', wait=1): print('in')\nexcept store.Stop as told: print(told)\n"
                         "store.change_game('lemon-island', lastPlay={'errors': 0})\nprint(store.games()['lemon-island']['lastPlay'])")
        self.addCleanup(run.kill)
        said = run.communicate(timeout=30)[0]
        self.assertIn("run this one outside of it", said)
        self.assertIn("{'errors': 0}", said, "the game itself can be written there")


if __name__ == "__main__":
    unittest.main()