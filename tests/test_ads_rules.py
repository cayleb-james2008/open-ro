"""The daily rules: when an ad is switched off, when everything stops, and how big a campaign may be."""

from __future__ import annotations

import datetime as dt
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from openro.ads import rules  # noqa: E402

NOW = dt.datetime(2026, 12, 22, 15, 0, tzinfo=dt.timezone.utc)
STARTED = NOW - dt.timedelta(days=6)
OLD, FRESH = "2026-12-19", "2026-12-20"  # the last day that ended 48 hours ago, and the first one that did not


def ad(name: str, views: int, clicks: int, day: str = OLD, on: bool = True) -> dict:
    return {"id": name, "what": f"picture {name}", "on": on, "days": {day: {"views": views, "clicks": clicks}}}


GOOD, FINE, BAD = ad("good", 5000, 200), ad("fine", 5000, 190), ad("bad", 5000, 60)


class WhatToDoToday(unittest.TestCase):
    def decide(self, ads, spent=100, total=3500, started=STARTED, now=NOW, **more) -> rules.Step:
        step = rules.decide(total, spent, started, now, ads, **more)
        self.assertIn(step.do, ("stop all", "pause ad", "wait"))
        self.assertRegex(step.why, r"^[A-Z0-9].{20,}[.]$")
        return step

    def test_a_clearly_worse_ad_is_switched_off(self):
        step = self.decide([GOOD, FINE, BAD])
        self.assertEqual((step.do, step.ad), ("pause ad", "bad"))
        self.assertIn("1.2%", step.why)
        self.assertIn("4.0%", step.why)

    def test_the_first_three_days_are_left_alone(self):
        self.assertEqual(self.decide([GOOD, FINE, BAD], started=NOW - dt.timedelta(days=2, hours=23)).do, "wait")

    def test_a_day_counts_when_it_ended_48_hours_ago(self):
        self.assertEqual(self.decide([ad(one["id"], *one["days"][OLD].values(), day=FRESH) for one in (GOOD, FINE, BAD)]).do, "wait")
        midnight = dt.datetime(2026, 12, 22, tzinfo=dt.timezone.utc)
        self.assertEqual(rules.settled(GOOD["days"], midnight), (5000, 200))
        self.assertEqual(rules.settled(GOOD["days"], midnight - dt.timedelta(seconds=1)), (0, 0))
        west = dt.timezone(dt.timedelta(hours=-10))
        self.assertEqual(rules.settled(GOOD["days"], midnight.astimezone(west)), (5000, 200), "the zone of the clock is not the day")

    def test_two_ads_always_stay(self):
        self.assertEqual(self.decide([GOOD, BAD]).do, "wait")
        self.assertEqual(self.decide([GOOD, BAD, ad("off", 5000, 190, on=False)]).do, "wait")

    def test_only_one_a_day(self):
        self.assertEqual(self.decide([GOOD, FINE, BAD], just_cut=True).do, "wait")

    def test_the_worst_one_goes_first(self):
        self.assertEqual(self.decide([GOOD, ad("weak", 5000, 90), BAD, FINE]).ad, "bad")

    def test_luck_is_not_enough(self):
        for name, ads in {
            "too few people saw it": [GOOD, FINE, ad("bad", 1999, 5)],
            "the best one has too few clicks": [ad("good", 2400, 99), ad("fine", 2400, 95), ad("bad", 2400, 10)],
            "not even the best one would have many clicks by now": [ad("good", 5000, 110), ad("fine", 5000, 108), ad("bad", 2000, 10)],
            "the gap is small": [GOOD, FINE, ad("bad", 5000, 140)],
            "a lucky small one": [ad("tiny", 50, 25), FINE, ad("bad", 5000, 60)],
            "a big gap that can still be luck": [ad("good", 10000, 100), ad("fine", 10000, 98), ad("bad", 6000, 39)],
        }.items():
            with self.subTest(name):
                self.assertEqual(self.decide(ads).do, "wait")

    def test_while_roblox_still_learns(self):
        self.assertEqual(self.decide([GOOD, FINE, BAD], learning=True).do, "wait")

    def test_everything_stops_at_the_total_or_when_the_cost_is_unknown(self):
        for spent in (3500, 3501, 10 ** 12, None):
            with self.subTest(spent=spent):
                self.assertEqual(self.decide([GOOD, FINE, BAD], spent=spent, started=NOW).do, "stop all")

    def test_nothing_strange_ever_breaks_it(self):
        """Many random days: always one of three steps, never the last two ads, never one that is off already."""
        dice = random.Random(7)
        for _ in range(3000):
            ads = [ad(str(number), dice.choice((0, 1, 1999, 2000, 90000)), dice.choice((0, 1, 60, 100, 5000, 95000)),
                      dice.choice((OLD, FRESH)), dice.random() < .7) for number in range(dice.randrange(7))]
            step = self.decide(ads, spent=dice.choice((0, 5, 3499)), started=NOW - dt.timedelta(days=dice.randrange(9)),
                               just_cut=dice.random() < .2)
            on = [one["id"] for one in ads if one["on"]]
            if step.do == "pause ad":
                self.assertIn(step.ad, on)
                self.assertGreater(len(on), rules.KEEP)


class HowBig(unittest.TestCase):
    """rules.size(least, daily, left, room, budget, days), money in cents."""

    def test_the_usual_first_test(self):
        self.assertEqual(rules.size(500, 500, 10000, 90), (3500, 7))
        self.assertEqual(rules.size(500, 800, 10000, 90), (5600, 7))

    def test_smaller_when_less_is_left(self):
        """The least a day, for as many days as that pays for. What is left over stays left over: a limit is not a wish."""
        self.assertEqual(rules.size(500, 500, 1700, 90), (1500, 3))
        self.assertEqual(rules.size(500, 1000, 5000, 90), (3500, 7))
        self.assertEqual(rules.size(500, 1000, 2900, 90), (2500, 5))
        self.assertEqual(rules.size(500, 1000, 2900, 90, days=4), (2000, 4))
        self.assertEqual(rules.size(500, 500, 10000, 4), (2000, 4))
        self.assertEqual(rules.size(500, 500, 1000, 90, days=2), (1000, 2))

    def test_what_is_left_over_is_not_wasted_on_a_test_that_teaches_nothing(self):
        """Then the size stays what it should be, and the person is asked for it."""
        for left in (0, 499, 500, 1499):
            with self.subTest(left=left):
                self.assertEqual(rules.size(500, 500, left, 90), (3500, 7))
        self.assertEqual(rules.size(500, 500, 999, 90, days=2), (1000, 2))
        self.assertEqual(rules.size(500, 500, 999, 2), (1000, 2))

    def test_what_the_person_asked_for_wins_or_nothing(self):
        self.assertEqual(rules.size(500, 500, 0, 90, budget=2000), (2000, 4))
        self.assertEqual(rules.size(500, 500, 0, 90, budget=2000, days=3), (2000, 3))
        for budget, days in ((2000, 5), (499, None), (2000, 0), (2000, -3), (2000, 91), (0, None)):
            with self.subTest(budget=budget, days=days):
                self.assertEqual(rules.size(500, 500, 0, 90, budget, days)[0], 0)

    def test_every_size_can_work(self):
        """It is more than what is left only when that does not pay for a real test. Then nothing starts without a new yes."""
        dice = random.Random(3)
        for _ in range(5000):
            least, left, room = dice.randrange(1, 3000), dice.randrange(1, 20000), dice.randrange(0, 40)
            asked = dice.choice((None, None, 1, 5, 41))
            total, days = rules.size(least, dice.randrange(1, 5000), left, room, None, asked)
            if total:
                self.assertTrue(1 <= days <= room and total >= least * days, (least, left, room, total, days))
                self.assertTrue(total <= left or left < least * (asked or min(3, room)), (least, left, room, total, days))


class DoPlayersLikeIt(unittest.TestCase):
    def seen(self, back=20, usual=10, long=12, usual_long=9, few=False) -> dict:
        return {"numbers": {"nextDay": {"now": {"value": back, "few": few}, "usual": usual},
                            "minutes": {"now": {"value": long, "few": few}, "usual": usual_long}}}

    def test_both_numbers_have_to_be_good(self):
        self.assertTrue(rules.liked(self.seen()))
        for bad in (self.seen(back=9), self.seen(long=8), self.seen(few=True), self.seen(usual=None), self.seen(usual=0), {},
                    {"numbers": {}}, {"numbers": {"nextDay": None, "minutes": {"now": None}}}):
            with self.subTest(bad=bad):
                self.assertFalse(rules.liked(bad))


if __name__ == "__main__":
    unittest.main()
