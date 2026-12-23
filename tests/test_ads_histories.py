"""Can anything ever cost more than the person allowed? Here everything happens in any order: time passes, somebody clicks at
Roblox, answers get lost, the computer goes off, commands run. After every step the budgets have to be covered.
"""

from __future__ import annotations

import datetime as dt
import random
import unittest

from test_ads_case import Case
from test_ads_overspend import LIST, NEW, SIZE


class AnythingInAnyOrder(Case):
    def test_long_random_histories(self):
        for seed in range(24):
            dice, story = random.Random(seed), []
            self.world.late = dt.timedelta(hours=dice.choice((0, 24, 47)))
            with self.subTest(seed=seed):
                for _ in range(22):
                    story.append(self.something(dice))
                    try:
                        self.covered()
                    except AssertionError as problem:
                        self.fail(f"{problem}\n" + "\n".join(story))
                self.world.troubles.clear()
                self.anew()

    def something(self, dice: random.Random) -> str:
        """One random thing happens: time passes, somebody clicks, a request goes wrong, the computer goes off, a command runs."""
        what = dice.random()
        if what < .25:
            wait = {"hours": dice.choice((1, 7, 24, 49))}
            self.world.spend_a_bit(dice.randrange(900))
            self.later(**wait)
            return f"later {wait}"
        if what < .32:
            on = dice.random() < .5
            self.world.by_hand(on)
            return f"by hand, on={on}"
        if what < .45:
            trouble = (dice.choice((NEW, LIST, "metrics", ".")), dice.choice(("lost", "dead", "junk", 500, 429, 403, 400)),
                       dice.choice((1, 2, 4)), dice.randrange(3))
            self.world.trouble(*trouble)
            return f"trouble {trouble}"
        if what < .5:
            dollars = dice.choice((0, 15, 30, 50, 70))
            self.allow(dollars)
            return f"allow {dollars}"
        size = dice.choice(("--budget 20 --days 1", SIZE, "--budget 35 --days 1", "--budget 60 --days 3", "--budget 5 --days 1"))
        line = dice.choice((f"plan {size}", f"plan {SIZE}", "start", "start", f"start {size}", "check", "check", "pause", "stop"))
        if dice.random() < .3:
            moment = dice.randrange(1, 60)
            return f"{line}, crash at {moment}: {self.crash(moment, line)}"
        got, said = self.try_to(line)
        return f"{line} -> {got}: {said.strip()[-160:]!r}"


if __name__ == "__main__":
    unittest.main()
