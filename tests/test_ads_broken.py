"""Stopping Roblox ads while something about them is broken: never silent, never running on."""

from __future__ import annotations

import shutil
import unittest
from unittest import mock

from test_ads_case import SLUG, Case  # first: it makes openro importable

from openro import limits, store
from openro.ads import book, campaign, daily, money



class WhateverIsBroken(Case):
    """Pausing and stopping matter most when something is wrong. And what nobody can look after does not run."""

    def setUp(self):
        super().setUp()
        self.begin("--budget 20 --days 3")

    def two_games(self) -> None:
        store.save_game("kite-hill", {"name": "Kite Hill", "slug": "kite-hill", "universeId": 888})
        for name in (SLUG, "kite-hill"):
            self.begin(f"--game {name} --budget 10 --days 2")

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
        self.two_games()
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
