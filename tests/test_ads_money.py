"""The money of a campaign: whole cents, a mark that ties it to what was set aside, and until when the yes counts."""

from __future__ import annotations

import datetime as dt
import unittest

from test_ads_case import Case  # first: it makes openro importable

from openro import limits, store
from openro.ads import book, money

STRANGE = ("", " ", "ten", "-1", -1, -0.01, float("nan"), float("inf"), "-inf", "1e99", 10 ** 9, None, True, [], {}, "1,000",
           "0x10", b"5")


class Amounts(Case):
    def test_only_a_plain_amount_is_an_amount(self):
        for strange in STRANGE:
            with self.subTest(strange=strange), self.assertRaises(money.Odd):
                money.cents(strange)

    def test_every_cent_is_rounded_up(self):
        self.assertEqual([money.cents(one) for one in (0, "12.34", 0.1 + 0.2, 0.001, "35.00", 19.99)], [0, 1234, 31, 1, 3500, 1999])
        self.assertEqual([money.from_micros(one) for one in ("0", "5000000", "1", "10001", "-5000000")], [0, 500, 1, 2, -500])
        self.assertEqual(money.to_micros(3500), "35000000")

    def test_roblox_amounts_are_whole_numbers_in_text(self):
        for strange in (5000000, 5e6, "5.5", "1e9", "", None, "NaN", " 5", "9" * 16, True):
            with self.subTest(strange=strange), self.assertRaises(money.Odd):
                money.from_micros(strange)


class SetAside(Case):
    def test_twice_is_once(self):
        mark = money.new_mark()
        for _ in range(3):
            money.set_aside(mark, 3500, "ads")
        self.assertEqual((money.held(mark), limits.spent("usd"), money.left()), (3500, 35.0, 1500))

    def test_two_campaigns_do_not_share_it(self):
        first, second = money.new_mark(), money.new_mark()
        money.set_aside(first, 3500, "ads")
        self.assertEqual(money.held(second), 0)
        with self.assertRaises(store.Stop):
            money.set_aside(second, 3500, "ads")
        self.assertEqual((money.held(second), limits.spent("usd")), (0, 35.0))

    def test_giving_back_twice_is_once(self):
        mark = money.new_mark()
        money.set_aside(mark, 3500, "ads")
        for _ in range(3):
            self.assertEqual(money.settle(mark, 1234, "not used"), 0)
        self.assertEqual((money.held(mark), limits.spent("usd")), (1234, 12.34))

    def test_what_went_over_is_counted_as_far_as_the_limit_reaches(self):
        mark = money.new_mark()
        money.set_aside(mark, 3500, "ads")
        self.assertEqual(money.settle(mark, 4000, "more"), 0)
        self.assertEqual(limits.spent("usd"), 40.0)
        self.assertEqual(money.settle(mark, 9000, "more"), 5000)

    def test_the_yes_is_gone_after_its_last_day_or_when_it_is_lowered(self):
        money.set_aside(money.new_mark(), 3500, "ads")
        self.assertFalse(money.yes_is_gone())
        self.allow(34.99)
        self.assertTrue(money.yes_is_gone())
        self.allow(35, days=0)
        self.assertFalse(money.yes_is_gone())
        self.later(days=1)
        self.assertTrue(money.yes_is_gone())

    def test_the_last_moment_is_the_end_of_the_last_day(self):
        self.allow(50, days=3)
        ends = money.ends().astimezone()
        self.assertEqual((ends.date(), ends.hour, ends.minute), (self.today() + dt.timedelta(days=4), 0, 0))
        limits.allow("robux", 100, str(self.today() + dt.timedelta(days=60)))  # another kind of money, with a day of its own
        self.assertEqual(money.ends(), ends)


class Moments(Case):
    def test_moments_as_roblox_writes_them(self):
        want = dt.datetime(2026, 12, 1, 8, 30, tzinfo=dt.timezone.utc)
        for text in ("2026-12-01T08:30:00Z", "2026-12-01T08:30:00.1234567Z", "2026-12-01T00:30:00-08:00", "2026-12-01 08:30:00"):
            with self.subTest(text=text):
                self.assertEqual(book.when(text), want)

    def test_a_name_of_ours_is_known_again(self):
        mark = money.new_mark()
        self.assertTrue(book.OURS.fullmatch(book.name("lemon-island", mark)))
        self.assertTrue(book.name("a" * 40, mark).endswith(mark))
        for other in ("Open-Ro", "My own ads", "Open-Ro lemon-island 2026-12-22", f"x Open-Ro lemon 2026-12-22 {mark}"):
            self.assertFalse(book.OURS.fullmatch(other), other)

    def test_a_damaged_list_stops_instead_of_starting_new(self):
        path = store.private_home() / "ads.json"
        store.write_text(path, "{oops")
        said = self.do("start", 1)
        path.unlink()
        self.assertIn("damaged", said)
        self.assertEqual((self.world.campaigns, limits.spent("usd")), ({}, 0))


if __name__ == "__main__":
    unittest.main()
