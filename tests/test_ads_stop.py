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


if __name__ == "__main__":
    unittest.main()
