"""An ad only ever starts with the game, the amount and the days of a plan that the person saw: once, and within a week.

What the grown-up allowed is a ceiling on top of that, never something to aim for. That every campaign was in a plan, and
every plan became one campaign at most, is also looked at after each other test of the ads (test_ads_case.Case.tearDown).
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import io
import itertools
import unittest
from unittest import mock

from test_ads_case import SLUG, Case  # first: it makes openro importable

from openro import ads, limits, store
from openro.ads import book, web


class OnlyWhatWasPlanned(Case):
    def made(self) -> tuple[int, int]:
        """(dollars, days) of the only campaign there is on Roblox."""
        return int(self.world.only["budget"]["amountMicros"]) // 1_000_000, self.world.only["schedule"]["durationInDays"]

    def refused(self, *words: str, line: str = "start") -> str:
        """Nothing starts and nothing is set aside, and it says what to run next."""
        before = len(self.world.campaigns), limits.spent("usd")
        said = self.do(line, 1)
        for one in ("Not started", "./ro ads plan", *words):
            self.assertIn(one, said)
        self.assertEqual((len(self.world.campaigns), limits.spent("usd")), before)
        return said

    # ------------------------------------------------ the amount and the days
    def test_a_start_takes_exactly_the_last_plan(self):
        """Fifty dollars are allowed and fifteen were planned. Whatever Roblox suggests, it never becomes more than fifteen."""
        for advice in (["5000000", "10000000"], ["10000000", "20000000"], ["90000000"], []):
            for size in ("", " --budget 15", " --days 3", " --budget 15 --days 3"):
                with self.subTest(advice=advice, size=size):
                    self.world.advice = advice
                    self.do("plan --budget 40 --days 7")
                    self.do("plan --budget 15 --days 3")
                    self.do("start" + size)
                    self.assertEqual((self.made(), limits.spent("usd")), ((15, 3), 15))
                    self.anew()

    def test_a_plan_without_numbers_starts_as_it_was_shown(self):
        said = self.do("plan")
        self.assertIn("$35.00 for all 7 days together", said)
        self.world.advice = ["6000000"]  # meanwhile Roblox suggests something else
        self.do("start")
        self.assertEqual(self.made(), (35, 7))

    def test_without_a_plan_nothing_starts(self):
        for size in ("", " --budget 15 --days 3"):
            self.refused("a plan that the person saw", line="start" + size)
        self.assertEqual(self.world.asked, [])

    def test_other_numbers_than_the_plan(self):
        """More is refused. Less is too, because nobody saw that either."""
        self.do("plan --budget 15 --days 3")
        for size in ("--budget 35 --days 7", "--budget 15.01", "--days 4", "--budget 10 --days 2", "--budget 14", "--days 2"):
            with self.subTest(size=size):
                asked = f"./ro ads plan --game {SLUG} " + size.replace("35", "35.00").replace("10 ", "10.00 ").replace("14", "14.00")
                self.refused("The person saw a plan for $15.00 in 3 days", asked, f"./ro ads start --game {SLUG} --budget 15.00 --days 3",
                             line=f"start {size}")
        self.do("start")
        self.assertEqual(self.made(), (15, 3))

    def test_the_limit_is_never_what_a_plan_aims_for(self):
        for allowed, advice, plan in ((50, "10000000", "$35.00 for all 7 days"), (17, "5000000", "$15.00 for all 3 days"),
                                      (29.5, "8000000", "$25.00 for all 5 days"), (1000, "10000000", "$70.00 for all 7 days")):
            with self.subTest(allowed=allowed, advice=advice):
                self.allow(allowed)
                self.world.advice = [advice]
                self.assertIn(plan, self.do("plan"))

    def test_the_question_is_for_the_plan_and_not_for_the_old_limit(self):
        """Their yes to fifty dollars has ended. A plan for fifteen asks for fifteen."""
        self.allow(50, days=-1)
        self.assertIn("./ro allow --usd 15.00 ", self.do("plan --budget 15 --days 3"))

    def test_the_last_plan_is_another_one_than_the_paused_ad(self):
        """Forty dollars were too much, so they paused it and saw a smaller plan. Their yes to that never wakes up the forty."""
        for before in ("asking", "paused"):
            with self.subTest(before):
                self.do("plan --budget 40 --days 7")
                self.world.trouble("POST .*/campaigns$", "dead", 4 if before == "asking" else 0)
                self.do("start", int(before == "asking"))
                self.do("pause")
                self.allow(60)  # so the money is not what stops it
                self.do("plan --budget 15 --days 3")
                for size in ("", " --budget 15", " --days 3", " --budget 15 --days 3", " --budget 40"):
                    said = self.do("start" + size, 1)
                    self.assertIn("There are ads for Lemon Island already: $40.00 for 7 days, and that never changes", said)
                    self.assertNotIn("ACTIVE", [one["status"] for one in self.world.campaigns.values()])
                self.assertIn(f"Go on with those: ./ro ads start --game {SLUG} --budget 40.00 --days 7\n", said)
                self.assertIn(f"end them first: ./ro ads stop --game {SLUG}\n", said)
                if before == "paused":
                    self.do("stop")
                    self.do("start")
                    self.assertEqual([one["status"] for one in self.world.campaigns.values()], ["CANCELLED", "ACTIVE"])
                    self.assertEqual(self.world.made[-1], (1500, 3))
                else:
                    self.do("start --budget 40 --days 7")
                    self.assertEqual(self.made(), (40, 7))
                self.anew()

    def test_the_first_ad_was_made_after_all_when_a_smaller_plan_was_shown(self):
        """Its answer got lost. Then it runs, and nobody may say that nothing was started."""
        self.do("plan --budget 40 --days 7")
        self.world.trouble("POST .*/campaigns$", "lost", 4)
        self.world.trouble("GET .*/campaigns$", 500, 8, after=4)  # the first four are the look before anything is made
        self.do("start", 1)
        self.world.troubles.clear()
        self.do("plan --budget 10 --days 2")
        said = self.do("start", 1)
        self.assertIn("Roblox ads for Lemon Island run already: $40.00 for 7 days. How they do: ./ro ads check", said)
        self.assertIn(f"end them first: ./ro ads stop --game {SLUG}\n", said)
        self.assertNotIn("Not started", said)
        self.assertEqual((self.made(), self.world.only["status"], limits.spent("usd")), ((40, 7), "ACTIVE", 40))

    # ------------------------------------------------ for how long a plan counts
    def test_a_plan_counts_for_a_week(self):
        for days, fine in ((6.9, True), (7.1, False)):
            for off in (0, -20, 20):  # days that the clock of this computer is wrong
                with self.subTest(days=days, off=off):
                    self.do("plan --budget 15 --days 3")
                    self.later(days=days)
                    with mock.patch.object(web, "clock", lambda off=off: self.world.now() + dt.timedelta(days=off)):
                        if fine:
                            self.do("start")
                        else:
                            self.refused("older than 7 days", f"./ro ads plan --game {SLUG} --budget 15.00 --days 3")
                    self.anew()

    def test_a_plan_from_a_day_that_has_not_come_yet(self):
        """Then nobody knows how old it is, so it is shown again."""
        self.do("plan --budget 15 --days 3")
        seen = {**book.last_plan(), "shown": (book.now() + dt.timedelta(days=8)).isoformat()}
        store.write_json(book._file(), {"campaigns": [], "plans": [seen]})
        self.refused("older than 7 days")

    def test_a_second_ad_needs_a_plan_of_its_own(self):
        for wait in ({}, {"days": 4}):
            with self.subTest(wait=wait):
                self.do("plan --budget 15 --days 1")
                self.do("start")
                self.do("stop") if not wait else self.later(**wait)
                self.do("check")
                self.refused("each plan is for one ad")
                self.do("plan --budget 15 --days 1")
                self.do("start")
                self.assertEqual(len(self.world.campaigns), 2)
                self.anew()

    def test_a_plan_still_counts_when_no_ad_was_made_from_it(self):
        self.do("plan --budget 15 --days 3")
        self.world.trouble("POST .*/campaigns$", 403)
        self.do("start", 1)
        self.do("start")
        self.assertEqual(self.made(), (15, 3))

    def test_a_list_that_got_lost_holds_no_plan(self):
        self.do("plan --budget 15 --days 3")
        book._file().unlink()
        self.refused("a plan that the person saw")

    def test_the_computer_goes_off_at_any_moment_of_a_plan(self):
        for moment in itertools.count(1):
            with self.subTest(moment=moment):
                crashed = self.crash(moment, "plan --budget 15 --days 3")
                got, _ = self.try_to("start")
                self.assertEqual([one for one in self.world.made if one != (1500, 3)], [])
                self.assertEqual(len(self.world.made), int(not got))
                self.anew()
            if not crashed:
                return

    def test_who_asks_for_another_plan_does_not_mean_the_one_before(self):
        """Forty dollars were shown. They want less, and that plan does not work out. Then the forty do not count either."""
        for before in ("shown", "paused"):
            for line, trouble in (("plan --budget 4", None), ("plan --budget lots", None), ("plan --days 99", None),
                                  ("plan --budget 15 --days 3", "campaign-options"), ("plan --budget 15 --days 3", "recommendations")):
                with self.subTest(before=before, line=line, trouble=trouble):
                    self.do("plan --budget 40 --days 7")
                    if before == "paused":
                        self.do("start")
                        self.do("pause")
                    if trouble:
                        self.world.trouble(trouble, 500, 4)
                    self.do(line, 1)
                    self.assertIn("Not started", self.do("start", 1))
                    self.assertNotIn("ACTIVE", [one["status"] for one in self.world.campaigns.values()])
                    self.anew()

    def test_the_computer_goes_off_while_a_smaller_plan_is_shown(self):
        """They may have seen the smaller one already. So the bigger one never starts, whatever was written down."""
        for before in ("shown", "paused"):
            for moment in itertools.count(1):
                with self.subTest(before=before, moment=moment):
                    self.do("plan --budget 40 --days 7")
                    if before == "paused":
                        self.do("start")
                        self.do("pause")
                    printed = len(self.printed)
                    crashed = self.crash(moment, "plan --budget 15 --days 3")
                    self.try_to("start")
                    on = [int(one["budget"]["amountMicros"]) // 10_000 for one in self.world.campaigns.values() if one["status"] == "ACTIVE"]
                    if "$15.00" in self.printed[printed:]:
                        self.assertNotIn(4000, on)
                    self.anew()
                if not crashed:
                    break

    def test_a_plan_that_never_left_the_program_was_not_shown(self):
        """Nobody reads it any more, so the text cannot be handed over."""
        class Gone(io.StringIO):
            def flush(self):
                raise BrokenPipeError

        with contextlib.redirect_stdout(Gone()), self.assertRaises(BrokenPipeError):
            ads.run(argparse.Namespace(verb="plan", game=None, budget="15", days=3))
        self.refused("a plan that the person saw")

    # ------------------------------------------------ the game
    def test_a_plan_is_for_one_game(self):
        """And without a name, `start` means the game of the last plan, not the one that was worked on last."""
        store.save_game("kite-hill", {"name": "Kite Hill", "slug": "kite-hill", "universeId": 888, "placeId": 889})
        self.do("plan --game kite-hill --budget 20 --days 4")
        self.do("start --game kite-hill")
        self.do("stop --game kite-hill")
        self.world.campaigns.clear()
        self.do(f"plan --game {SLUG} --budget 15 --days 3")
        self.refused("each plan is for one ad", "--game kite-hill", line="start --game kite-hill")
        store.save_game("kite-hill", store.games()["kite-hill"])  # the last one that was worked on
        self.do("start")
        self.assertIn(f" {SLUG} ", self.world.only["name"])
        self.do("pause")
        store.save_game("kite-hill", store.games()["kite-hill"])
        self.assertIn("RUNNING. Roblox ads for Lemon Island", self.do("start"))

    def test_the_folder_is_for_another_game_on_roblox_now(self):
        self.do("plan --budget 15 --days 3")
        self.world.game = "999"
        store.save_game(SLUG, {**store.games()[SLUG], "universeId": 999})
        self.refused("a plan that the person saw")

    # ------------------------------------------------ after a pause
    def test_after_a_pause_it_is_never_more_or_longer(self):
        """Somebody changed it on Roblox's page meanwhile. Then it is not what was planned any more."""
        longer = f"{self.world.now() + dt.timedelta(days=9):%Y-%m-%dT%H:%M:%SZ}"
        for name, change, words in (("budget", {"amountMicros": "16000000"}, "its budget is $16.00, not $15.00"),
                                    ("schedule", {"endTime": longer}, "longer than 3 days")):
            for paused in (True, False):
                with self.subTest(name, paused=paused):
                    self.do("plan --budget 15 --days 3")
                    self.do("start")
                    if paused:
                        self.do("pause")
                    kept = dict(self.world.only[name])
                    self.world.only[name].update(change)
                    self.assertIn(words, self.do("start", 1) if paused else self.do("check"))
                    self.assertEqual(self.world.only["status"], "PAUSED")
                    self.world.only[name] = kept
                    self.do("start")
                    self.assertEqual(self.world.only["status"], "ACTIVE")
                    self.anew()


if __name__ == "__main__":
    unittest.main()