"""What every test of the ads starts with: a person's folder, a saved key, a game, a yes to spend, and a pretend Roblox.

After each test it looks at what must always be true, whatever went wrong in between: nothing was asked for that was not
set aside first, what is set aside stays inside what the person allowed, every ad has the amount and the days of a plan that
was shown and that no other ad was made from, and no key was printed or saved elsewhere.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import io
import json
import os
import re
import shlex
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from openro import ads, files, limits, store  # noqa: E402
from openro.ads import book, money, roblox, web  # noqa: E402
from test_ads_door import serve  # noqa: E402
from test_ads_standin import KEY, RobloxAds  # noqa: E402

SLUG = "lemon-island"
SHOWN = re.compile(r"most cost  \$([\d,.]+) for (?:all )?(\d+) day")  # what the person reads in a plan


class Crash(BaseException):
    """The computer goes off: nothing after this line runs, no `except` helps."""


def days_of(world) -> SimpleNamespace:
    """`datetime` for limits.py, where today is the day of the pretend clock. That is how a yes comes to its end in a test."""
    class Day(dt.date):
        @classmethod
        def today(cls):
            return world.now().astimezone().date()
    return SimpleNamespace(date=Day, timedelta=dt.timedelta)


# Hundreds of starts against the stand-in. Windows runs out of network ports partway and every test after it fails.
HEAVY = unittest.skipIf(os.name == "nt", "runs on Linux and Mac: too many connections for Windows")


class Case(unittest.TestCase):
    ALLOWED = 50.0

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp, self.printed, self.slept, self.most, self.shown = Path(temp.name), "", [], 0, []
        self.patch(mock.patch.dict(os.environ, {"OPENRO_GAMES": str(self.temp / "games"), "OPENRO_HOME": str(self.temp / "home")}))
        self.world = RobloxAds()
        server, self.base = serve(self.world)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.patch(mock.patch.dict(roblox.HOSTS, {"apis": self.base, "games": self.base + "/games-host"}))
        store.save_key("roblox-ads", KEY)
        self.patch(mock.patch.object(web, "sleep", self.slept.append))
        self.patch(mock.patch.object(web, "clock", self.world.now))
        self.patch(mock.patch.object(web, "ahead", dt.timedelta()))
        self.patch(mock.patch.object(store, "now", lambda: self.world.now().astimezone().isoformat(timespec="seconds")))
        self.patch(mock.patch.object(store, "today", lambda: self.today().isoformat()))
        self.patch(mock.patch.object(limits, "dt", days_of(self.world)))
        store.save_person({"adult": True})
        store.save_game(SLUG, {"name": "Lemon Island", "slug": SLUG, "universeId": 777, "placeId": 778})
        if self.ALLOWED:
            self.allow(self.ALLOWED)

    def patch(self, one):
        self.addCleanup(one.stop)
        return one.start()

    def today(self) -> dt.date:
        return self.world.now().astimezone().date()

    def allow(self, dollars: float, days: int = 30) -> None:
        self.most = max(self.most, dollars)
        limits.allow("usd", dollars, (self.today() + dt.timedelta(days=days)).isoformat())

    def numbers(self, ago: int = 0, day: float = 9, minutes: float = 12, few: bool = False) -> None:
        """The last look at the game's numbers: similar games have 8 percent back the next day and visits of 10 minutes."""
        folder = store.game_dir(SLUG) / "reports"
        for path in folder.glob("stats-*.json"):
            path.unlink()
        store.write_json(folder / f"stats-{dt.date.today() - dt.timedelta(days=ago)}.json", {"numbers": {
            "nextDay": {"now": {"value": day, "few": few}, "usual": 8},
            "minutes": {"now": {"value": minutes, "few": False}, "usual": 10}}})

    def later(self, **ahead) -> None:
        self.world.ahead += dt.timedelta(**ahead)

    def anew(self) -> None:
        """The same test once more from the beginning, after everything that must always be true was looked at."""
        try:
            self.tearDown()
        finally:
            self.doCleanups()
            self.setUp()

    def begin(self, size: str = "", code: int = 0) -> str:
        """The person sees a plan and wants it. Returns what the start says."""
        self.do(f"plan {size}")
        return self.do(f"start {size}", code)

    def do(self, line: str, code: int = 0) -> str:
        """Runs `./ro ads <line>` the way an agent does and returns everything it printed."""
        got, said = self.try_to(line)
        self.assertEqual(got, code, said)
        return said

    def try_to(self, line: str) -> tuple[int, str]:
        """(exit code, everything it printed)"""
        parser = argparse.ArgumentParser(prog="ads")
        ads.add_args(parser)
        web.ahead = dt.timedelta()  # every command is a program of its own
        said = io.StringIO()
        try:
            with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
                args = parser.parse_args(shlex.split(line))
                try:
                    got = int(ads.run(args) or 0)
                except store.Stop as problem:
                    print(problem)
                    got = 1
        finally:
            self.printed += said.getvalue()
            self.shown += [(money.cents(total.replace(",", "")), int(days)) for total, days in SHOWN.findall(said.getvalue())]
        return got, said.getvalue()

    def crash(self, moment: int, line: str) -> bool:
        """Runs it, and the computer goes off just before or just after the n-th thing it writes down or sends."""
        count = [0]

        def around(real):
            def step(*given, **named):
                count[0] += 1
                if count[0] == moment:
                    raise Crash
                done = real(*given, **named)
                count[0] += 1
                if count[0] == moment:
                    raise Crash
                return done
            return step

        with mock.patch.object(files, "write_text", around(files.write_text)), \
                mock.patch.object(store, "append_line", around(store.append_line)), \
                mock.patch.object(web, "once", around(web.once)):
            try:
                self.try_to(line)
            except Crash:
                return True
        return False

    def covered(self) -> None:
        """The money rule: whatever can still cost something is set aside, inside what the person allowed, and what was
        really spent is never more than what is counted."""
        for mark, cents in self.world.can_cost():
            self.assertGreaterEqual(money.held(mark), cents, "a campaign could cost more than what is set aside for it")
        self.assertLessEqual(limits.spent("usd"), self.most, "more is set aside than the person ever allowed")
        self.assertLessEqual(self.world.really_spent(), money.cents(limits.spent("usd")), "more was spent than is counted")

    def rows(self, *states) -> list[dict]:
        return book.rows(states=states)

    def tearDown(self):
        self.assertEqual(self.world.uncovered, [], "asked for before the money was set aside")
        self.assertFalse(Counter(self.world.made) - Counter(self.shown), "an ad that was in no plan, or two from one plan")
        self.assertFalse(self.world.troubles, "a planned trouble never happened")
        if not self.world.change_new:
            self.covered()
        self.assertNotIn(KEY, self.printed, "the key was printed")
        for path in self.temp.rglob("*"):
            if path.is_file() and path.parent.name != "keys":
                self.assertNotIn(KEY.encode(), path.read_bytes(), f"the key is in {path}")
        for one in self.world.asked:
            headers = {name: value for name, value in one["headers"].items() if name != "x-api-key"}
            self.assertNotIn(KEY, one["url"] + json.dumps(headers), "the key is in an address or another header")
            if one["path"].startswith("/games-host"):
                self.assertNotIn("x-api-key", one["headers"], "the key went to an address that does not need it")
