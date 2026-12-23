"""Can anything ever cost more than the person allowed? Crashes at every moment, lost answers, several runs at once, numbers
that make no sense and files that get lost. What must always be true is in test_ads_case.Case.covered. Everything mixed is in
test_ads_histories.
"""

from __future__ import annotations

import datetime as dt
import itertools
import os
import re
import subprocess
import sys
import unittest

from test_ads_case import Case  # first: it makes openro importable

from openro import limits, store

SIZE, CENTS = "--budget 20 --days 3", 2000
NEW = "POST .*/campaigns$"  # the request that makes the campaign
LIST = "GET .*/campaigns$"  # the one that looks for it by its name
LOST = (("lost", 1), ("lost", 3), ("dead", 1), ("junk", 1), (500, 2), (503, 1))
THEN = (({}, "start"), ({"minutes": 20}, "start"), ({"hours": 25}, "start"), ({}, "check"), ({}, "stop"))
RUNNER = "import sys; from openro import cli; from openro.ads import roblox; " \
         "roblox.HOSTS.update(apis=sys.argv[1], games=sys.argv[1] + '/games-host'); sys.exit(cli.main(sys.argv[2:]))"


# Hundreds of starts against the stand-in. Windows runs out of network ports partway and every test after it fails.
HEAVY = unittest.skipIf(os.name == "nt", "runs on Linux and Mac: too many connections for Windows")


class NoWayToOverspend(Case):
    def start(self, code: int | None = 0) -> str:
        """Once more, or after a pause. The first time is self.begin: a plan, and then the start."""
        got, said = self.try_to(f"start {SIZE}")
        if code is not None:
            self.assertEqual(got, code, said)
        return said

    def runs_once(self) -> None:
        """Exactly one campaign can cost anything, and exactly its budget is set aside."""
        self.covered()
        self.assertEqual([cents for _, cents in self.world.can_cost()], [CENTS])
        self.assertEqual(limits.spent("usd"), CENTS / 100)
        self.assertEqual(len(self.rows("running")), 1)

    # ------------------------------------------------ crashes
    @HEAVY
    def test_the_computer_goes_off_at_any_moment_of_a_start(self):
        for moment in itertools.count(1):
            for wait, line in THEN:
                with self.subTest(moment=moment, then=line, wait=wait):
                    self.do(f"plan {SIZE}")
                    crashed = self.crash(moment, f"start {SIZE}")
                    self.covered()
                    self.later(**wait)
                    if line == "start":
                        self.try_to(f"start {SIZE}")
                        self.runs_once()
                    else:
                        self.try_to(line)
                        self.covered()
                        if line == "stop" and not self.rows("asking"):
                            self.assertEqual(self.world.can_cost(), [])
                    self.anew()
            if not crashed:
                break
        self.assertGreater(moment, 20, "it hardly did anything")

    @HEAVY
    def test_the_computer_goes_off_at_any_moment_of_a_stop(self):
        for moment in itertools.count(1):
            with self.subTest(moment=moment):
                self.begin(SIZE)
                crashed = self.crash(moment, "stop")
                self.covered()
                self.do("stop")
                self.assertEqual(self.world.can_cost(), [])
                self.anew()
            if not crashed:
                break

    @HEAVY
    def test_the_computer_goes_off_at_any_moment_of_the_last_check(self):
        for moment in itertools.count(1):
            with self.subTest(moment=moment):
                self.begin(SIZE)
                self.later(hours=1)
                self.world.spend_a_bit(700)
                self.do("stop")
                self.later(days=4)
                crashed = self.crash(moment, "check")
                self.covered()
                self.do("check")
                self.assertEqual((limits.spent("usd"), self.rows("over")), (7.0, []))
                self.anew()
            if not crashed:
                break

    # ------------------------------------------------ answers that get lost
    def test_a_lost_answer_never_makes_a_second_one(self):
        for what, times in LOST:
            with self.subTest(what=what, times=times):
                self.do(f"plan {SIZE}")
                self.world.trouble(NEW, what, times)
                self.start(None)
                self.covered()
                self.start(None)
                self.runs_once()
                self.anew()

    def test_made_but_nobody_can_tell(self):
        """The answer is lost, and looking for it does not work either. The money has to stay set aside."""
        self.world.trouble(NEW, "lost", 4)
        self.world.trouble(LIST, 500, 8, after=4)  # the first four are the look before anything is made
        said = self.begin(SIZE, 1)
        self.world.troubles.clear()
        self.assertIn("nothing is made twice", said)
        self.assertEqual(len(self.rows("asking")), 1)
        self.covered()
        self.start()
        self.runs_once()

    def test_never_made_and_nobody_can_tell(self):
        """It stays set aside for a day. Then it is certain that there is no campaign, and the money is free again."""
        self.world.trouble(NEW, "dead", 4)
        self.begin(SIZE, 1)
        self.covered()
        self.later(hours=23)
        self.do("check")
        self.assertEqual(len(self.rows("asking")), 1)
        self.later(hours=2)
        self.assertIn("never made", self.do("check"))
        self.assertEqual((self.rows(), limits.spent("usd"), self.world.can_cost()), ([], 0, []))

    def test_stopped_while_nobody_can_tell(self):
        self.world.trouble(NEW, "lost", 4)
        self.world.trouble(LIST, 500, 8, after=4)  # the first four are the look before anything is made
        self.assertIn("nothing is made twice", self.begin(SIZE, 1))
        self.world.troubles.clear()
        self.world.trouble(LIST, 500, 8)
        self.do("stop", 1)
        self.world.troubles.clear()
        self.do("check")
        self.assertEqual((self.world.can_cost(), self.rows("asking", "running", "paused")), ([], []))

    # ------------------------------------------------ several runs at once
    def test_several_programs_at_once_make_one_campaign(self):
        self.do(f"plan {SIZE}")
        runs = [subprocess.Popen([sys.executable, "-c", RUNNER, self.base, "ads", "start", *SIZE.split()],
                                 cwd=store.ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for _ in range(5)]
        said = [run.communicate(timeout=60)[0] for run in runs]
        self.printed += "".join(said)
        self.assertEqual(sorted(run.returncode for run in runs), [0, 1, 1, 1, 1], said)
        self.runs_once()

    # ------------------------------------------------ numbers that make no sense
    def test_odd_numbers_pause_it_and_good_ones_let_it_go_on(self):
        for odd in (float("nan"), float("inf"), -1, "12 dollars", None, True, [], 1e30):
            with self.subTest(odd=odd):
                self.begin(SIZE)
                self.later(days=1, hours=2)
                self.world.spend_a_bit(300)
                self.world.odd = {"SponsoredAdsSpendUsd": odd}
                said = self.do("check")
                self.assertIn("cannot be read right now", said)
                self.assertEqual(self.rows("paused")[0]["why"], "blind")
                self.world.odd = {}
                self.assertIn("They can be read again. Ask the person", self.do("check"))
                self.assertEqual(self.world.only["status"], "PAUSED")  # only a person says that it may go on
                self.do("start")
                self.runs_once()
                self.anew()

    def test_no_numbers_because_roblox_is_down(self):
        self.begin(SIZE)
        self.later(days=1)
        self.world.trouble("metrics", 500, 4)
        self.assertIn("paused all of it", self.do("check"))
        self.assertEqual(len(self.rows("paused")), 1)

    def test_more_spent_than_the_budget_stops_it_and_is_counted(self):
        self.begin(SIZE)
        self.later(hours=30)
        self.world.spend_a_bit(CENTS)
        self.world.goes_over(1.5)
        self.most += 1000
        self.assertIn("The whole budget is used", self.do("check"))
        self.assertEqual(self.world.can_cost(), [])
        self.later(days=4)
        self.do("check")
        self.assertEqual(limits.spent("usd"), CENTS * 1.5 / 100)

    def test_the_numbers_of_the_last_day_are_waited_for(self):
        """The numbers of a day come up to two days after it has ended. That is also true for the day it was stopped on."""
        self.world.late = dt.timedelta(hours=47)
        self.begin(SIZE)
        self.later(hours=1)
        self.world.spend_a_bit(300)
        self.later(hours=25 - self.world.now().hour)  # to one o'clock at night
        self.world.spend_a_bit(900)
        self.do("stop")
        for _ in range(20):
            self.do("check")
            self.covered()
            self.later(hours=6)
        self.assertEqual((limits.spent("usd"), self.rows("over")), (12.0, []))

    # ------------------------------------------------ files that get lost
    def test_the_list_of_spending_gets_lost(self):
        """Our own list still knows what every campaign took, so that counts again before anything new can start."""
        for damage in ("gone", "cut short"):
            with self.subTest(damage):
                path = limits.spending_file()
                self.begin(SIZE)
                text = path.read_text(encoding="utf-8")

                def lose(damage=damage, path=path, text=text):
                    path.unlink() if damage == "gone" else path.write_text(text[:-20], encoding="utf-8")
                lose()
                self.do("check")
                self.runs_once()
                self.later(hours=1)
                self.world.spend_a_bit(CENTS)
                self.do("stop")
                lose()
                self.do("check")
                self.assertEqual(limits.spent("usd"), CENTS / 100, "it has ended, but nobody knows yet what it cost")
                self.later(days=4)
                self.do("check")
                lose()
                self.allow(CENTS * 1.5 / 100)
                self.assertIn("is left of", self.begin(SIZE, 1), "what the first one cost was forgotten")
                self.assertEqual((self.world.can_cost(), limits.spent("usd")), ([], CENTS / 100))
                self.anew()

    def test_the_list_of_spending_cannot_be_read(self):
        """Nobody knows what is left, so nothing runs. After that the person may begin a new list, with new money only."""
        self.begin(SIZE)
        self.later(hours=1)
        self.world.spend_a_bit(CENTS)
        self.do("stop")
        self.later(days=4)
        self.do("check")
        self.allow(100)
        self.begin(SIZE)
        with limits.spending_file().open("a", encoding="utf-8") as file:
            file.write("twenty dollars\n")
        said = self.do("check", 1)
        self.assertIn("nobody knows how much was spent", said)
        self.assertIn("DID: paused it, to be safe", said)
        self.assertIn("nobody knows how much was spent", self.start(1))
        self.assertIn("STOPPED for good", self.do("stop"))
        self.assertIsNotNone(limits.take_back())
        self.assertIn("$0.00 is left", self.begin(SIZE, 1))
        self.assertEqual(self.world.can_cost(), [])
        self.allow(CENTS * 2 / 100)
        self.start()  # the first one does not count any more. The second one does, because its last numbers are not final yet
        self.assertEqual((len(self.world.can_cost()), limits.spent("usd")), (1, CENTS * 2 / 100))
        self.assertIn("is left", self.do(f"plan {SIZE}"))

    def test_no_room_to_count_it_again(self):
        self.begin(SIZE)
        limits.spending_file().unlink()
        self.allow(5)
        self.assertIn("only $5.00 is left", self.do("check"))
        self.assertEqual(self.rows("paused")[0]["why"], "no yes")
        limits.allow("usd", CENTS / 100)
        self.start()
        self.runs_once()

    def test_the_list_of_campaigns_gets_lost(self):
        """Or they start again on another computer. One campaign for a game is enough."""
        self.begin(SIZE)
        (store.private_home() / "ads.json").unlink()
        said = self.begin(SIZE, 1)
        self.assertIn("not in the list on this computer", said)
        self.assertEqual([cents for _, cents in self.world.can_cost()], [CENTS])
        self.assertEqual(limits.spent("usd"), CENTS / 100)
        self.do(re.search(r"\./ro ads (stop --game \S+)", said)[1])
        self.assertEqual(self.world.can_cost(), [])
        self.allow(CENTS * 2 / 100)
        self.start()
        self.assertEqual([cents for _, cents in self.world.can_cost()], [CENTS])

    # ------------------------------------------------ the person's yes
    def test_the_yes_ends_or_is_lowered(self):
        for name, change in (("lowered", lambda: self.allow(5)), ("taken back", lambda: self.allow(0)),
                             ("over", lambda: self.allow(50, days=-1))):
            with self.subTest(name):
                self.begin(SIZE)
                change()
                self.assertIn("yes to spend has ended or was lowered", self.do("check"))
                self.assertEqual(self.rows("paused")[0]["why"], "no yes")
                self.assertIn("nothing goes on", self.start(1))
                self.assertEqual(len(self.rows("paused")), 1)
                self.allow(50)
                self.start()
                self.runs_once()
                self.anew()


if __name__ == "__main__":
    unittest.main()
