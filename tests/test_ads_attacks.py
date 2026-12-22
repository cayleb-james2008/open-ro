"""Ways somebody found to make ads cost more than the person allowed. Each one got through once. test_ads_overspend.py has
the ones that never did, and ways to keep a pause or a stop from working are in test_ads_stop.py.
"""

from __future__ import annotations

import datetime as dt
import itertools
import unittest
from unittest import mock

import test_ads_case as case  # first: it makes openro importable
import test_ads_standin as standin

from openro import limits
from openro.ads import book, web

NEW, ONE = "POST .*/campaigns$", "GET .*/campaigns/[^/]+$"
SIZE = "--budget 20 --days 3"


class Attacks(case.Case):
    def start(self, code: int = 0, size: str = SIZE) -> str:
        """Once more, or after a pause. The first time is self.begin: a plan, and then the start."""
        return self.do(f"start {size}", code)

    def status(self) -> str:
        return self.world.only["status"]

    def answers(self, method: str, path: str, change) -> None:
        """From now on Roblox answers this request in another way. change(what it would say) gives the new answer."""
        def around(real):
            return lambda world, one, *more: change(one, real(world, one, *more))
        self.patch(mock.patch.object(standin, "ROUTES", [
            (verb, pattern, scope, around(run) if (verb, pattern) == (method, path) else run)
            for verb, pattern, scope, run in standin.ROUTES]))

    # ------------------------------------------------ a budget that somebody raised
    def raised_while_paused(self) -> None:
        self.begin(SIZE)
        self.do("pause")
        self.world.only["budget"]["amountMicros"] = "400000000"

    def lower_it_again(self) -> None:
        self.world.only["budget"]["amountMicros"] = "20000000"

    def test_a_raised_budget_is_seen_before_it_goes_on(self):
        self.raised_while_paused()
        self.assertIn("its budget is $400.00, not $20.00", self.start(1))
        self.assertEqual((self.status(), self.world.uncovered), ("PAUSED", []))
        self.lower_it_again()
        self.start()
        self.assertEqual(self.status(), "ACTIVE")

    def test_it_is_never_on_not_even_for_a_moment(self):
        for moment in itertools.count(1):
            with self.subTest(moment=moment):
                self.raised_while_paused()
                crashed = self.crash(moment, "start")
                self.assertEqual((self.status(), self.world.uncovered), ("PAUSED", []))
                self.lower_it_again()
                self.anew()
            if not crashed:
                return

    # ------------------------------------------------ was it made or not?
    def test_a_no_after_a_lost_answer_says_nothing(self):
        """The first try was carried out and nobody heard it. Then Roblox says no to the second try, in whatever way."""
        for then in ("moved", 400, 401, 403, 404, 408, 410, 422, 451):
            with self.subTest(then=then):
                self.world.trouble(NEW, "lost")
                self.world.trouble(NEW, then)
                self.begin(SIZE)
                self.assertEqual((len(self.world.campaigns), len(self.rows("running")), limits.spent("usd")), (1, 1, 20.0))
                self.anew()

    def test_a_no_in_a_later_run_says_nothing_about_the_first_one(self):
        """The answer got lost, and the list does not show the campaign yet. Then the next run is told no."""
        hidden = [True]
        self.answers("GET", standin.C, lambda one, real: (200, {"campaigns": []}) if hidden[0] else real)
        self.world.trouble(NEW, "lost", 4)
        self.begin(SIZE, 1)
        for status in (401, 403, 404, 451):
            self.world.trouble(NEW, status)
            self.assertIn("nothing is made twice", self.start(1))
            self.assertEqual((len(self.world.campaigns), limits.spent("usd")), (1, 20.0), status)
        hidden[0] = False
        self.start()
        self.assertEqual((len(self.world.campaigns), len(self.rows("running"))), (1, 1))

    def test_one_that_got_a_number_is_never_given_up(self):
        """Roblox says "not found" also for what somebody may not see right now."""
        self.world.trouble(ONE, 500, 4)
        self.begin(SIZE, 1)
        self.later(hours=25)
        self.world.trouble(ONE, 404)
        self.assertIn("does not show the campaign", self.do("check", 1))
        self.assertEqual((limits.spent("usd"), self.status()), (20.0, "PAUSED"))
        self.assertIn("They can be read again. Ask the person", self.do("check"))  # there it is again
        self.assertEqual(self.status(), "PAUSED")
        self.do("start")
        self.assertEqual(self.status(), "ACTIVE")

    def test_one_that_shows_up_after_it_was_given_up(self):
        hidden = [True]
        self.answers("GET", standin.C, lambda one, real: (200, {"campaigns": []}) if hidden[0] else real)
        self.world.trouble(NEW, "lost", 4)
        self.begin(SIZE, 1)
        self.later(hours=25)
        self.assertIn("never made", self.do("check"))
        hidden[0] = False
        self.assertIn("not in the list on this computer", self.do("check"))
        self.assertEqual(self.status(), "PAUSED")
        self.assertIn("STOPPED for good", self.do("stop"))
        self.assertEqual(self.world.can_cost(), [])

    # ------------------------------------------------ not what was asked for
    def test_other_numbers_than_the_first_time(self):
        """Fifty dollars were asked for first. Somebody who then says five never gets the fifty."""
        for before in ("asking", "paused"):
            with self.subTest(before):
                self.world.trouble(NEW, "dead", 4 if before == "asking" else 0)
                self.begin("--budget 50 --days 7", int(before == "asking"))
                if before == "paused":
                    self.do("pause")
                for size in ("--budget 5 --days 1", "--budget 50 --days 6", "--budget 49"):
                    self.assertIn("$50.00 for 7 days, and that never changes", self.start(1, size))
                self.assertNotIn("ACTIVE", [one["status"] for one in self.world.campaigns.values()])
                self.start(0, "--budget 50 --days 7")
                self.assertEqual(self.status(), "ACTIVE")
                self.anew()

    def test_an_end_that_is_too_late_or_cannot_be_read(self):
        late = f"{self.world.now() + dt.timedelta(days=25):%Y-%m-%dT%H:%M:%SZ}"
        for end, words in ((late, "longer than 2 days"), ("soon", "no end date that can be read")):
            with self.subTest(end=end):
                self.answers("GET", standin.C + "/([^/]+)", lambda one, real, end=end: (real[0], {
                    **real[1], "schedule": {**real[1]["schedule"], "endTime": end}}))
                self.assertIn(words, self.begin("--budget 10 --days 2", 1))
                self.assertEqual(self.status(), "PAUSED")
                self.anew()

    def test_off_only_counts_when_roblox_confirms_it(self):
        """It answers without an error, and the campaign is still on."""
        def ignored(one, real):
            self.world.only["status"] = "ACTIVE"
            return 200, {**real[1], "status": "ACTIVE"}
        self.begin(SIZE)
        self.answers("PATCH", standin.C + "/([^/]+)", ignored)
        for line, words in (("pause", "COULD NOT PAUSE IT"), ("stop", "NOT EVERYTHING IS CERTAIN TO BE STOPPED")):
            said = self.do(line, 1)
            self.assertIn("Roblox did not confirm that it is off", said)
            self.assertIn(words, said)

    # ------------------------------------------------ the person's yes
    def test_a_yes_that_now_ends_before_the_ads_do(self):
        for line in ("check", "start"):
            with self.subTest(line):
                self.begin("--budget 35 --days 7")
                if line == "start":
                    self.do("pause")
                self.allow(50, days=1)
                self.assertIn("the person's yes ends before that", self.do(line, int(line == "start")))
                self.assertEqual(self.status(), "PAUSED")
                self.assertNotIn({"status": "ACTIVE"}, [one["body"] for one in self.world.sent("PATCH")], "it was on for a moment")
                self.allow(50, days=9)
                self.do("start")
                self.assertEqual(self.status(), "ACTIVE")
                self.anew()

    def test_nothing_new_after_one_that_cost_too_much(self):
        self.begin("--budget 45 --days 3")
        self.later(hours=1)
        self.world.spend_a_bit(4500)
        self.world.goes_over(1.2)
        self.do("check")
        self.later(days=4)
        self.assertIn("No new one can start until you allow more", self.do("check"))
        self.assertIn("only $5.00 is left of the $50.00", self.begin("--budget 5 --days 1", 1))  # nine more were spent
        self.assertEqual(self.world.can_cost(), [])
        self.allow(54)
        self.assertIn("$0.00 is left", self.start(1, "--budget 5 --days 1"))
        self.assertEqual(limits.spent("usd"), 54)

    # ------------------------------------------------ what it cost
    def a_few_days(self, count: int, cents: int = 500) -> None:
        self.begin("--budget 35 --days 7")
        self.later(hours=1)
        for _ in range(count):
            self.world.spend_a_bit(cents)
            self.later(days=1)

    def test_no_line_about_the_cost_is_not_a_cost_of_zero(self):
        self.a_few_days(3, 1000)
        self.answers("POST", r"/analytics-query-api/v1/universes/(\d+)/metrics", lambda one, real: real if one["body"]["metric"]
                     != "SponsoredAdsSpendUsd" else (200, {"done": True, "response": {"values": []}}))
        self.do("stop")
        self.later(days=4)
        self.assertIn("Its money stays set aside", self.do("check"))
        self.later(days=6)
        self.assertIn("never said what it cost, so all $35.00 count as used: 300 views", self.do("check"))
        self.assertEqual(limits.spent("usd"), 35)

    def test_it_never_goes_on_while_the_cost_cannot_be_read(self):
        self.a_few_days(1)
        self.world.odd = {"SponsoredAdsSpendUsd": "12 dollars"}
        self.assertIn("cannot be read right now", self.do("check"))
        self.assertIn("what it cost still cannot be read", self.start(1, ""))
        self.assertEqual(self.status(), "PAUSED")
        self.world.odd = {}
        self.start(0, "")
        self.assertEqual(self.status(), "ACTIVE")

    # ------------------------------------------------ a computer with a wrong clock
    def wrong_clock(self, line: str, days: int) -> str:
        with mock.patch.object(web, "clock", lambda: self.world.now() + dt.timedelta(days=days)):
            return self.do(line)

    def test_a_clock_that_is_days_off(self):
        """Money comes back three days after the end. By Roblox's clock, whatever this computer thinks."""
        self.world.late = dt.timedelta(hours=47)
        for stop, check in ((0, 5), (-5, 0)):
            with self.subTest(stop=stop, check=check):
                self.a_few_days(5)
                self.wrong_clock("stop", stop)
                self.assertIn("final in about", self.wrong_clock("check", check))
                self.assertEqual(limits.spent("usd"), 35)
                self.later(days=4)
                self.assertIn("It cost $25.00", self.wrong_clock("check", check))
                self.anew()
                self.world.late = dt.timedelta(hours=47)

    def test_the_clock_is_only_read_from_a_private_answer(self):
        """A public one can be an old copy from somewhere on the way."""
        hours = {"x-api-key": case.KEY}
        with mock.patch.object(web, "clock", lambda: self.world.now() - dt.timedelta(days=2)):
            for headers, off in (({}, 0), (hours, 2)):
                web.once("GET", f"{self.base}/ads-management/v1/campaigns", headers)
                self.assertEqual(round(web.ahead / dt.timedelta(days=1)), off)
            self.assertLess(abs(book.now() - self.world.now()), dt.timedelta(minutes=1))


if __name__ == "__main__":
    unittest.main()
