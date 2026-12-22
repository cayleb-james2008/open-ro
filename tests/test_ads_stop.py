"""Pausing and stopping Roblox ads, and what is said when something about them is wrong or missing."""

from __future__ import annotations

import shutil
import unittest
from unittest import mock

from test_ads_case import SLUG, Case  # first: it makes openro importable

from openro import limits, store
from openro.ads import book, campaign, daily, money


class PausingAndStopping(Case):
    def test_pause_and_go_on(self):
        self.begin("--budget 10 --days 2")
        self.assertIn("paused all of it", self.do("pause"))
        self.assertEqual(self.world.only["status"], "PAUSED")
        self.assertIn("the person asked for it", self.do("check"))
        self.assertIn("paused all of it", self.do("pause"))
        self.assertIn("RUNNING", self.do("start"))
        self.assertEqual((self.world.only["status"], limits.spent("usd")), ("ACTIVE", 10.0))

    def test_a_game_that_is_not_open_any_more(self):
        """Taken down or closed: whoever clicks an ad finds nothing, so nothing is spent until it is back."""
        self.begin("--budget 10 --days 2")
        game = store.games()[SLUG]
        store.save_game(SLUG, {**game, "page": {"public": False}})
        self.assertIn("paused all of it. The game is not open to everyone", self.do("check"))
        self.assertEqual(self.world.only["status"], "PAUSED")
        self.assertIn("./ro page show", self.do("check"))
        self.assertIn("The game is not open to everyone", self.do("start", 1))
        self.assertEqual(self.world.only["status"], "PAUSED")
        store.save_game(SLUG, {**game, "page": {"public": True}})
        self.do("start")
        self.assertIn("Nothing to change", self.do("check"))

    def test_an_old_look_at_the_page_never_pauses_a_game_that_is_open(self):
        store.save_game(SLUG, {**store.games()[SLUG], "page": {"public": False, "icon": True}})  # Roblox itself says it is open
        self.begin("--budget 10 --days 2")
        self.assertEqual(store.games()[SLUG]["page"], {"public": True, "icon": True})
        self.assertIn("Nothing to change", self.do("check"))

    def test_pause_looks_again_even_when_the_list_says_paused(self):
        self.begin("--budget 10 --days 2")
        self.do("pause")
        self.world.only["status"] = "ACTIVE"
        self.assertIn("paused all of it", self.do("pause"))
        self.assertEqual(self.world.only["status"], "PAUSED")

    def test_nothing_runs(self):
        for verb in ("check", "pause", "stop"):
            self.assertIn("No ads of ours run now", self.do(verb))
        self.assertIn("No ads so far", self.do(""))

    def two_games(self) -> None:
        store.save_game("kite-hill", {"name": "Kite Hill", "slug": "kite-hill", "universeId": 888})
        for name in (SLUG, "kite-hill"):
            self.begin(f"--game {name} --budget 10 --days 2")

    def test_a_problem_with_one_game_never_stops_the_others(self):
        self.two_games()
        self.world.trouble(f"PATCH .*{next(iter(self.world.campaigns))}", 500, 12)
        said = self.do("pause", 1)
        self.assertEqual([one["status"] for one in self.world.campaigns.values()], ["ACTIVE", "PAUSED"], said)
        self.assertIn("COULD NOT PAUSE IT", said)
        self.assertIn("DID: paused all of it. The person asked for that", self.do("check"))  # it was not forgotten
        self.assertEqual([one["status"] for one in self.world.campaigns.values()], ["PAUSED", "PAUSED"])

    def test_an_answer_nobody_thought_of(self):
        """Our own code breaks on it. That one is paused to be safe, and the others are still looked after."""
        self.two_games()
        real = daily.judge

        def odd(row, *rest):
            if row["slug"] == SLUG:
                raise AttributeError("odd")
            real(row, *rest)
        with mock.patch.object(daily, "judge", odd):
            said = self.do("check", 1)
        self.assertIn("nobody thought of (AttributeError", said)
        self.assertIn("DID: paused it, to be safe", said)
        self.assertIn("Kite Hill:\nDay 1 of 2", said)
        self.assertEqual([one["status"] for one in self.world.campaigns.values()], ["PAUSED", "ACTIVE"])
        self.assertIn("They can be read again. Ask the person", self.do("check"))
        self.assertEqual([one["status"] for one in self.world.campaigns.values()], ["PAUSED", "ACTIVE"])

    def test_one_that_cannot_be_ended_never_keeps_the_next_one_running(self):
        """Our list is lost, so they are found by their names. The first one says no, again and again."""
        self.two_games()
        book._file().unlink()
        first = next(iter(self.world.campaigns))
        self.world.trouble(f"PATCH .*{first}", 403)
        said = self.do("stop", 1)
        self.assertEqual([one["status"] for one in self.world.campaigns.values()], ["ACTIVE", "CANCELLED"], said)
        self.world.trouble("GET .*/campaigns$", 403)  # the first game cannot be looked at
        self.assertIn("NOT EVERYTHING", self.do("stop", 1))
        self.assertEqual(self.world.can_cost(), [])

    def test_a_stop_that_fails_always_says_so(self):
        """Whatever goes wrong, the person hears that something may still run and where they can end it."""
        self.begin("--budget 10 --days 2")
        for what, words in ((TypeError("odd"), "nobody thought of (TypeError: odd)"), (store.Stop("Another run is busy."), "busy")):
            for part, name in ((campaign, "strays"), (store, "only_one")):
                with self.subTest(what=what, name=name), mock.patch.object(part, name, side_effect=what):
                    said = self.do(f"stop --game {SLUG}", 1)
                    self.assertIn(words, said)
                    self.assertIn(f"NOT EVERYTHING IS CERTAIN TO BE STOPPED. Run this again in a few minutes: ./ro ads stop --game "
                                  f"{SLUG}\nTELL THE PERSON:", said)
                    self.assertIn("https://create.roblox.com/advertise", said)

    def test_stop_everything_also_finds_what_the_list_does_not_know(self):
        self.two_games()
        self.world.campaigns["old"] = {**self.world.only_first(), "id": "old", "name": "My first try"}
        self.world.ads["old"] = []
        book._file().unlink()
        said = self.do("stop")
        self.assertEqual([one["status"] for one in self.world.campaigns.values()], ["CANCELLED", "CANCELLED", "ACTIVE"], said)
        self.assertIn('LEFT ALONE: the campaign "My first try"', said)
        self.assertIn("all the ads of mine that I could find are stopped", said)
        del self.world.campaigns["old"]

    def test_stop_everything_when_one_cannot_be_stopped(self):
        self.two_games()
        self.world.trouble("PATCH", 500, 8)
        said = self.do("stop", 1)
        self.assertIn("NOT EVERYTHING IS CERTAIN TO BE STOPPED", said)
        self.assertIn("https://create.roblox.com/advertise", said)
        self.assertEqual(self.world.can_cost(), [])  # the second look by name got through

    def test_stop_everything_with_a_damaged_list(self):
        self.two_games()
        path = store.private_home() / "ads.json"
        store.write_text(path, "{oops")
        said = self.do("stop", 1)
        path.unlink()
        self.assertIn("damaged", said)
        self.assertEqual(self.world.can_cost(), [])

    def test_stop_without_any_key_or_ads(self):
        """Nobody looked, so nobody says that everything is stopped."""
        store.forget_key("roblox-ads")
        said = self.do("stop")
        self.assertIn("not connected on this computer", said)
        self.assertNotIn("TELL THE PERSON", said)
        self.assertEqual(self.world.asked, [])

    def test_a_key_that_was_taken_away(self):
        self.begin("--budget 10 --days 2")
        self.world.key_state["enabled"] = False
        said = self.do("check", 1)
        self.assertIn("./ro connect roblox-ads --again", said)
        self.assertEqual(money.held(self.rows()[0]["mark"]), 1000)
        self.assertIn("NOT EVERYTHING", self.do("stop", 1))

    def test_a_campaign_that_is_gone_keeps_its_money_aside(self):
        self.begin("--budget 10 --days 2")
        kept, self.world.campaigns = self.world.campaigns, {}
        self.assertIn("does not show the campaign", self.do("check", 1))
        self.assertEqual(limits.spent("usd"), 10.0)
        self.world.campaigns = kept


class WhateverIsBroken(Case):
    """Pausing and stopping matter most when something is wrong. And what nobody can look after does not run."""

    def setUp(self):
        super().setUp()
        self.begin("--budget 20 --days 3")

    def status(self) -> str:
        return self.world.only["status"]

    def test_nothing_about_it_can_be_read(self):
        for line, wanted in (("check", "PAUSED"), ("pause", "PAUSED"), ("stop", "CANCELLED")):
            with self.subTest(line):
                self.world.trouble("GET", 500, 80)
                self.try_to(line)
                self.world.troubles.clear()
                self.assertEqual(self.status(), wanted)
                self.assertIn({"check": "They can be read again", "pause": "the person asked for it", "stop": "has ended"}[line],
                              self.do("check"))
                self.anew()

    def test_the_limits_cannot_be_read(self):
        path = store.private_home() / "limits.json"
        text = path.read_text(encoding="utf-8")
        store.write_text(path, text[:20])
        self.assertIn("DID: paused it, to be safe", self.do("check", 1))
        self.assertEqual(self.status(), "PAUSED")
        store.write_text(path, text)
        self.assertIn("They can be read again. Ask the person", self.do("check"))
        self.assertEqual(self.status(), "PAUSED")
        self.do("start")
        self.assertEqual(self.status(), "ACTIVE")

    def test_our_list_is_damaged_or_gone(self):
        for text in ("{}", "[]", "null", '{"campaigns": [5]}', '{"campaigns": [{"slug": "x"}]}', '{"campaigns": [], "plans": [5]}',
                     '{"campaigns": [], "plans": [{"slug": "x"}]}', "{oops", None):
            for line, wanted in (("check", "PAUSED"), ("pause", "PAUSED"), ("stop", "CANCELLED")):
                with self.subTest(text=text, line=line):
                    path = book._file()
                    path.unlink() if text is None else store.write_text(path, text)
                    said = self.do(line, int(text is not None))
                    self.assertEqual((self.status(), "No ads of ours" in said), (wanted, False), said)
                    path.unlink(missing_ok=True)
                    self.assertIn("STOPPED for good" if line != "stop" else "No ads of ours run now", self.do("stop"))
                    self.assertEqual(self.world.can_cost(), [])
                    self.anew()

    def test_the_folder_of_the_game_and_every_list_are_gone(self):
        shutil.rmtree(store.games_home())
        for name in ("ads.json", "spending.jsonl"):
            (store.private_home() / name).unlink()
        self.assertIn("all the ads of mine that I could find are stopped", self.do("stop"))
        self.assertEqual(self.status(), "CANCELLED")

    def test_by_name_when_its_folder_was_moved_or_another_game_is_broken(self):
        for line, wanted in (("check", "ACTIVE"), ("pause", "PAUSED"), ("stop", "CANCELLED")):
            for what in ("moved", "broken"):
                with self.subTest(line, what=what):
                    store.save_game("kite-hill", {"name": "Kite Hill", "slug": "kite-hill", "universeId": 888})
                    if what == "moved":
                        shutil.move(str(store.game_dir(SLUG)), str(self.temp / "backup"))
                    else:
                        store.write_text(store.game_dir("kite-hill") / "game.json", '{"name": "Kite')
                    self.do(f"{line} --game {SLUG}")
                    self.assertEqual(self.status(), wanted)
                    self.anew()

    def test_the_folder_of_the_game_was_renamed(self):
        """The old short name is in the name of the campaign and in our list. The game on Roblox is still the same one."""
        for lost in (False, True):
            for line, wanted in (("check", "PAUSED" if lost else "ACTIVE"), ("pause", "PAUSED"), ("stop", "CANCELLED")):
                with self.subTest(line, lost=lost):
                    shutil.move(str(store.game_dir(SLUG)), str(store.game_dir("lemonade")))
                    if lost:
                        book._file().unlink()
                    said = self.do(f"{line} --game lemonade")
                    self.assertEqual((self.status(), "No ads of ours" in said), (wanted, False), said)
                    self.anew()

    def test_with_a_name_only_that_game(self):
        self.do("stop")
        self.world.campaigns.clear()
        PausingAndStopping.two_games(self)
        for line, wanted in (("pause", "PAUSED"), ("stop", "CANCELLED")):
            self.do(f"{line} --game kite-hill")
            self.assertEqual([one["status"] for one in self.world.campaigns.values()], ["ACTIVE", wanted])

    def test_a_game_that_is_not_on_roblox_has_nothing_to_stop(self):
        """Its ads can only be looked for by name then. Those of another game are left alone."""
        store.save_game("kite-hill", {"name": "Kite Hill", "slug": "kite-hill"})
        for line in ("pause", "stop"):
            self.assertIn("No ads of ours", self.do(f"{line} --game kite-hill"))
            self.assertEqual(self.status(), "ACTIVE")

    def test_a_game_of_somebody_else_is_no_reason_to_worry(self):
        """Roblox does not list the ads of a game this key may not advertise. So nothing of ours can be there."""
        store.save_game("kite-hill", {"name": "Kite Hill", "slug": "kite-hill", "universeId": 999})
        self.world.has_account = False
        for line in ("check", "pause", "stop"):
            self.do(line)
        self.assertEqual(self.world.can_cost(), [])

    # ------------------------------------------------ what the person asked for comes first
    def test_a_pause_of_the_person_is_never_undone(self):
        self.world.trouble("metrics", 500, 4)
        self.do("check")
        self.do("pause")
        self.assertIn("the person asked for it", self.do("check"))
        self.assertEqual(self.status(), "PAUSED")
        self.do("start")
        self.assertEqual(self.status(), "ACTIVE")

    def test_a_no_the_check_cannot_see_is_never_undone(self):
        """It paused them itself, because nothing could be read. Meanwhile the person said no, in a way it does not notice."""
        def on_the_page():
            self.world.only["status"] = "PAUSED"

        def yes_taken_back_and_given_for_something_else():
            store.write_json(store.private_home() / "limits.json", {})
            self.allow(20)
        for no in (on_the_page, yes_taken_back_and_given_for_something_else):
            with self.subTest(no.__name__):
                self.world.trouble("metrics", 500, 4)
                self.assertIn("paused all of it", self.do("check"))
                no()
                for _ in range(2):
                    self.later(days=1)
                    self.do("check")
                    self.assertEqual(self.status(), "PAUSED")
                self.anew()

    def test_a_pause_before_anybody_knows_if_it_is_there(self):
        self.do("stop")
        self.world.campaigns.clear()
        self.world.trouble("POST .*/campaigns$", "lost", 4)
        self.world.trouble("GET .*/campaigns$", 500, 20, after=4)  # the first four are the look before anything is made
        self.begin("--budget 20 --days 3", 1)
        self.do("pause", 1)
        self.world.troubles.clear()
        self.assertEqual(self.status(), "ACTIVE")
        self.assertIn("DID: paused all of it. The person asked for that", self.do("check"))
        self.assertEqual(self.status(), "PAUSED")
        self.do("start")
        self.assertEqual(self.status(), "ACTIVE")


if __name__ == "__main__":
    unittest.main()
