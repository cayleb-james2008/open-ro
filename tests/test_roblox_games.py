"""More than one game, more than one run at once, and other programs that write in the same files."""

import contextlib
import io
import shlex
import shutil
import threading
import unittest
from unittest import mock

from test_roblox_case import WHOLE, Versions

from openro import cli, roblox, store
from openro.roblox import api, placefile, state


class SecondGame(Versions):
    def setUp(self):
        super().setUp()
        self.boat = self.world.add_game(name="Boat Race")
        store.save_game("boat-race", {"name": "Boat Race", "universeId": self.boat, "madeHere": self.boat,
                                      "placeId": self.world.games[self.boat]["place"]})
        self.build("half finished boat", "boat-race")  # and so this is the game that was worked on last

    def test_every_command_in_the_list_names_its_game(self):
        self.do("publish --game lemon-island")
        self.build("second")
        self.do("page show --game lemon-island")
        store.save_game("boat-race", store.games()["boat-race"])
        hows = [one["how"] for one in roblox.todo("lemon-island", self.saved)]
        self.assertGreater(len(hows), 3)
        for how in hows:
            self.assertTrue(how.endswith(" --game lemon-island"), how)
        self.do(hows[0][5:])
        self.assertEqual(self.contents(), ["first", "second"])

    def test_what_it_says_after_a_lost_answer_names_the_game_too(self):
        self.change(universeId=None, placeId=None)
        self.world.trouble("create", "lost")
        said = self.do("publish --game lemon-island", 1)
        store.save_game("boat-race", store.games()["boat-race"])
        self.assertIn("./ro publish --not-made --game lemon-island", said)
        self.do(f"publish --found {max(self.world.games)} --game lemon-island")
        self.assertEqual((self.saved["universeId"], store.games()["boat-race"]["universeId"]),
                         (max(self.world.games), self.boat))

    def test_it_says_which_game_it_is_and_stays_with_it(self):
        self.assertIn("This is about boat-race. There are more games here", self.do("sell list"))
        store.write_json(store.game_dir("boat-race") / "game.json",
                         {**store.games()["boat-race"], "touched": "2026-12-01T10:00:00+01:00"})
        self.assertIn("This is about lemon-island", self.do("sell list --game lemon-island"))
        self.do("sell add pass --name VIP --price 5")
        self.assertEqual([item["game"] for item in self.world.sold["pass"].values()], [self.number])

    def test_the_game_can_be_named_before_and_after_the_verb(self):
        for line in ("page --game boat-race show", "page show --game boat-race"):
            self.do("page show --game lemon-island")
            self.assertIn("name:         Boat Race", self.do(line))

    def test_a_game_without_letters_is_found_by_its_folder(self):
        self.do("page set --game lemon-island --name レモン島")
        self.assertEqual(self.saved["name"], "レモン島")
        self.do("publish --game lemon-island")
        self.do("page show --game boat-race")
        self.assertEqual(self.contents(), ["first"])


class AtOnce(Versions):
    ON_ROBLOX = False

    def together(self, first: str, second: str) -> list[tuple[int, str]]:
        """Both runs, the second while the first is looking at its file."""
        inside, results, said = threading.Event(), {}, io.StringIO()

        def look(path):
            if not inside.is_set():
                inside.set()
                self.wait_a_moment.wait(0.4)  # long enough for the other one to come and find the door closed
            return WHOLE

        def go(line):
            results[line] = cli.main(shlex.split(line))
        self.wait_a_moment = threading.Event()
        runs = [threading.Thread(target=go, args=(line,)) for line in (first, second)]
        with mock.patch.object(placefile, "kinds", look), contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            runs[0].start()
            inside.wait(10)
            runs[1].start()
            [run.join(30) for run in runs]
        return [results[first], results[second], said.getvalue()]

    def test_two_first_publishes_make_one_game(self):
        first, second, said = self.together("publish --note a", "publish --note b")
        self.assertEqual((first, second, len(self.world.games)), (0, 0, 1), said)
        self.assertEqual([row["note"] for row in self.log()], ["a", "b"])

    def test_something_sold_while_it_is_published_is_not_forgotten(self):
        self.do("publish")
        self.build("second")
        first, second, said = self.together("publish", "sell add product --name '500 Coins' --price 49")
        self.assertEqual((first, second), (0, 0), said)
        (coins,) = self.world.sold["product"]
        self.assertEqual(self.saved["selling"]["products"], {"coins500": coins})

    def test_two_that_sell_the_same_make_one(self):
        self.do("publish")
        line, results = "sell add pass --name VIP --price 50", []
        with contextlib.redirect_stdout(io.StringIO()):
            runs = [threading.Thread(target=lambda: results.append(cli.main(shlex.split(line)))) for _ in range(6)]
            [run.start() for run in runs]
            [run.join(30) for run in runs]
        self.assertEqual((results, len(self.world.sold["pass"])), ([0] * 6, 1))

    def test_a_run_that_takes_too_long_is_said_plainly(self):
        with state.alone("lemon-island"), mock.patch.object(state, "WAIT", 0.1):
            self.assertIn("Another run is busy with lemon-island", self.do("publish", 1))
        self.assertEqual(self.world.asked, [])
        self.do("publish")


class OtherWriters(Versions):
    ON_ROBLOX = False

    def test_what_another_program_writes_meanwhile_is_kept(self):
        def sleep(_seconds):
            self.change(lastPlay={"errors": 3})
        with mock.patch.object(api, "sleep", sleep):
            self.do("publish")
        self.assertEqual(self.saved["lastPlay"], {"errors": 3})
        self.assertIn("universeId", self.saved)

    def test_numbers_that_got_lost_are_put_back_and_no_second_game_is_made(self):
        old = self.saved
        self.do("publish")
        store.save_game("lemon-island", old)  # as ./ro play does when it started before the publish and ended after it
        self.build("second")
        self.assertIn("was put back", self.do("publish"))
        self.assertEqual((len(self.world.games), self.contents()), (1, ["first", "second"]))
        self.assertNotIn("LOOK", self.do("publish"))

    def test_odd_things_in_the_files_are_no_reason_to_crash(self):
        self.do("publish")
        self.change(selling=None, page=None)
        self.assertIn("Nothing is for sale yet", self.do("sell list"))
        self.do("sell add pass --name VIP --price 5")
        self.do("page show")
        for damaged in ("null", "[]", "", '{"used": 5, "end": []}'):
            (store.private_home() / "roblox-key.json").write_text(damaged)
            with self.subTest(damaged=damaged):
                self.do("page show")
                self.assertTrue(roblox.todo("lemon-island", self.saved))
        shutil.rmtree(store.game_dir("lemon-island") / "project")
        self.assertIn("has no project folder yet", self.do("publish", 1))


if __name__ == "__main__":
    unittest.main()