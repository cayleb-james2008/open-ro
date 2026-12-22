"""Looking after Roblox ads: the daily check, and what is left at the end. Pausing and stopping are in test_ads_stop.py."""

from __future__ import annotations

import datetime as dt
import itertools
import unittest

from test_ads_case import Case  # first: it makes openro importable

from openro import limits
from openro.ads import book, results


class Looking(Case):
    ALLOWED = 100.0

    def setUp(self):
        super().setUp()
        self.begin("--days 7")

    def results(self, *ads, days=range(1, 4)) -> None:
        """(views, clicks, dollars) of every ad, the same on each of these days."""
        for number, (views, clicks, usd) in enumerate(ads):
            for day in days:
                self.world.result(self.world.only["id"], number, day, views, clicks, usd)

    def state(self) -> list[str]:
        return [ad["status"] for ad in self.world.ads[self.world.only["id"]]]

    def test_the_first_days_nothing_is_changed(self):
        self.assertIn("no numbers yet", self.do("check"))
        self.later(days=2)
        self.results((3000, 150, 1), (3000, 10, 1), (3000, 140, 1), days=(0, 1))
        said = self.do("check")
        self.assertIn("Day 3 of 7. $6.00 of $35.00 used, 18,000 views, 600 clicks.", said)
        self.assertIn("3 full days", said)
        self.assertEqual(self.state(), ["ACTIVE"] * 3)

    def four_ads(self) -> None:
        """The second one is bad and the fourth one is weak."""
        self.world.page += ["14"]
        self.do("stop")
        self.begin("--days 7")
        self.world.campaigns = dict(list(self.world.campaigns.items())[1:])
        self.results((3000, 150, .5), (3000, 10, .5), (3000, 140, .5), (3000, 30, .5))
        self.later(days=5, hours=1)

    def test_one_clearly_worse_ad_a_day_is_switched_off_and_two_stay(self):
        self.four_ads()
        said = self.do("check")
        self.assertIn("DID: switched off one ad", said)
        self.assertIn("Picture 12 was clicked by 0.3% of the people who saw it, and picture 11 by 5.0%", said)
        self.assertEqual(self.state(), ["ACTIVE", "PAUSED", "ACTIVE", "ACTIVE"])
        self.assertIn("already switched off within the last day", self.do("check"))
        self.later(hours=24)
        self.assertIn("Picture 14", self.do("check"))
        self.assertEqual(self.state(), ["ACTIVE", "PAUSED", "ACTIVE", "PAUSED"])

    def test_never_two_on_one_day_when_the_computer_goes_off(self):
        for moment in itertools.count(1):
            with self.subTest(moment=moment):
                self.four_ads()
                crashed = self.crash(moment, "check")
                self.do("check")
                self.assertLessEqual(self.state().count("PAUSED"), 1)
                self.anew()
            if not crashed:
                return

    def test_never_two_shortly_before_and_after_midnight(self):
        self.four_ads()
        now = self.world.now()
        self.later(seconds=(now.replace(hour=23, minute=58, second=0, microsecond=0) - now).total_seconds())
        self.do("check")
        self.later(minutes=4)
        self.assertIn("already switched off within the last day", self.do("check"))
        self.assertEqual(self.state().count("PAUSED"), 1)

    def test_slow_numbers_and_many_ads(self):
        """The numbers of some ads may be missing when there are many. The cost still has to be all of it."""
        self.do("stop")
        self.world.page = [str(number) for number in range(100, 114)]
        self.begin("--days 7")
        self.world.campaigns = dict(list(self.world.campaigns.items())[1:])
        self.world.slow = True
        self.results(*[(100, 1, .25)] * 14, days=(0,))
        self.later(days=1)
        self.assertIn("$3.50 of $35.00 used, 1,000 views", self.do("check"))

    def test_the_ads_the_game_cannot_pay_for(self):
        self.later(hours=2)
        self.world.credit = 200_000
        said = self.do("check")
        self.assertIn("ad credit is used up", said)

    def test_refused_pictures_are_named_with_the_reason(self):
        ad = self.world.ads[self.world.only["id"]][1]
        ad.update(reviewStatus="REJECTED", reviewIssues=[{"code": "X", "message": "Too much text\non it."}])
        said = self.do("check")
        self.assertIn('Roblox refused picture 12. It said: "Too much text on it."', said)
        self.world.review = "REJECTED"
        self.later(hours=1)
        self.assertIn("promises something the game does not have", self.do("check"))
        self.assertTrue(self.rows()[0]["refused"])

    def test_paused_by_somebody_else(self):
        self.world.only["status"] = "PAUSED"
        said = self.do("check")
        self.assertIn("Somebody paused it", said)
        self.assertEqual(self.world.only["status"], "PAUSED")
        self.do("start")
        self.assertEqual(self.world.only["status"], "ACTIVE")

    def test_somebody_raised_the_budget_by_hand(self):
        self.world.only["budget"]["amountMicros"] = "60000000"
        said = self.do("check")
        self.assertIn("its budget is $60.00, not $35.00", said)
        self.assertEqual(self.world.only["status"], "PAUSED")
        self.assertIn("It stays paused", self.do("check"))
        self.world.only["status"] = "ACTIVE"  # and somebody switched it on again
        self.assertIn("paused all of it", self.do("check"))
        self.world.only["budget"]["amountMicros"] = "35000000"
        self.do("stop")

    def test_a_lower_budget_or_another_picture_by_hand_is_fine(self):
        self.world.only["budget"]["amountMicros"] = "30000000"
        self.world.only["creativeAssetIds"].append("99")
        self.assertIn("Nothing to change", self.do("check"))

    def test_the_end(self):
        self.results((3000, 150, 2.105), (3000, 140, 1), (3000, 130, 1), days=(1, 2))
        self.later(days=8)
        said = self.do("check")
        self.assertRegex(said, "It has ended. Its numbers are final in about [2-4] days[.]")
        self.assertEqual(limits.spent("usd"), 35.0)
        self.later(days=4)
        said = self.do("check")
        self.assertIn("DONE. It cost $8.21 of $35.00: 18,000 views, 840 clicks. $26.79 is free again.", said)
        self.assertIn("./ro stats", said)
        self.assertEqual((limits.spent("usd"), self.rows("closed")[0]["used"]), (8.21, 821))
        self.assertIn("No ads of ours run now", self.do("check"))
        self.assertIn("closed, cost $8.21 of $35.00", self.do(""))

    def test_a_lower_number_later_never_frees_more(self):
        """Once six dollars were seen, it cost at least six dollars, whatever a later answer says."""
        self.results((3000, 150, 3), days=(0, 1))
        self.later(days=2)
        self.assertIn("$6.00 of $35.00 used", self.do("check"))
        self.world.goes_over(.5)
        self.assertIn("$6.00 of $35.00 used", self.do("check"))
        self.do("stop")
        self.later(days=4)
        self.assertIn("It cost $6.00 of $35.00", self.do("check"))
        self.assertEqual(limits.spent("usd"), 6.0)

    def test_somebody_made_it_longer_after_it_had_ended(self):
        """For us it is over, so nobody looks after it any more. Then it may not run either."""
        self.later(days=8)
        self.assertIn("It has ended", self.do("check"))
        self.world.only["schedule"]["endTime"] = f"{self.world.now() + dt.timedelta(days=5):%Y-%m-%dT%H:%M:%SZ}"
        self.assertIn("It has ended", self.do("check"))
        self.assertEqual((self.world.only["status"], limits.spent("usd")), ("CANCELLED", 35))

    def test_shown_but_no_number_ever_comes(self):
        """Nobody can say what it cost, so in the end all of it counts as used."""
        self.later(days=12)
        self.assertIn("says nothing about what it cost", self.do("check"))
        self.later(days=9)
        self.assertIn("Roblox never said what it cost, so all $35.00 count as used", self.do("check"))
        self.assertEqual(limits.spent("usd"), 35)

    def test_never_shown_costs_nothing(self):
        self.do("stop")
        self.later(days=4)
        self.world.ads[self.world.only["id"]] = []
        row = self.rows("over")[0]
        book.save({**row, "shown": False})
        self.assertIn("It cost $0.00 of $35.00", self.do("check"))
        self.assertEqual(limits.spent("usd"), 0)


class HowMuchIsAsked(Case):
    def test_only_the_days_it_ran(self):
        self.begin("--budget 10 --days 2")
        self.later(days=30)
        self.world.only["schedule"]["endTime"] = "2026-12-01T00:00:00Z"
        row = {**self.rows()[0], "ended": f"{book.now() - dt.timedelta(days=20):%Y-%m-%dT%H:%M:%SZ}"}
        results.read(row)
        asked = self.world.sent("metrics")[-1]["body"]
        self.assertLess(asked["endTime"], f"{book.now() - dt.timedelta(days=18):%Y-%m-%d}")


if __name__ == "__main__":
    unittest.main()
