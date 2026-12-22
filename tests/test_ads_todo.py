"""What `./ro today` says about ads: the right thing at the right moment, and hardly ever a word about money."""

from __future__ import annotations

import datetime as dt
import unittest

from test_ads_case import SLUG, Case  # first: it makes openro importable

from openro import store
from openro.ads import book, rules, todo
from openro.roblox import state


class Todo(Case):
    def setUp(self):
        super().setUp()
        self.numbers()

    def todo(self, **page) -> list[tuple]:
        """(who, rank, how) of everything it wants. It never asks Roblox for that."""
        asked = len(self.world.asked)
        found = todo(SLUG, {**store.games()[SLUG], "page": {"public": True, **page}})
        self.assertEqual(len(self.world.asked), asked)
        for one in found:
            self.assertEqual(set(one), {"who", "do", "why", "how", "rank"})
            self.assertTrue(one["how"].startswith("./ro "), one)
        return [(one["who"], one["rank"], one["how"]) for one in found]

    def row(self, **more) -> None:
        store.write_json(book._file(), {"campaigns": [{
            "mark": "00000000", "slug": SLUG, "game": "Lemon Island", "state": "running", "total": 2000, "name": "x",
            "days": 3, "universe": "777", "checked": book.now().isoformat(), **more}]})

    def test_a_first_small_ad_only_when_players_like_the_game(self):
        self.assertEqual(self.todo(), [("agent", 45, "./ro ads plan")])
        self.assertEqual(self.todo(public=False), [])
        for worse in ({"day": 7.9}, {"minutes": 9.9}, {"few": True}, {"ago": 15}):
            with self.subTest(worse=worse):
                self.numbers(**worse)
                self.assertEqual(self.todo(), [])
        store.write_text(store.game_dir(SLUG) / "reports" / f"stats-{store.today()}.json", "{}")
        self.assertEqual(self.todo(), [])
        self.assertFalse(rules.liked({"numbers": {"nextDay": {"now": None, "usual": 8}, "minutes": {"problem": "x"}}}))

    def test_without_money_it_asks_once_in_a_while_and_last_of_all(self):
        self.allow(0)
        self.assertEqual(self.todo(), [("person", 90, "./ro ads plan")])
        self.do("plan")
        self.assertEqual(self.todo(), [])
        state.save(SLUG, {}, adsAsked=str(dt.date.today() - dt.timedelta(days=31)))
        self.assertEqual(len(self.todo()), 1)

    def test_not_for_children(self):
        self.row()
        store.save_person({"age": "under-13"})
        self.assertEqual(self.todo(), [])

    def test_right_after_the_start_there_is_nothing_to_do(self):
        self.begin("--budget 10 --days 2")
        self.assertEqual(self.todo(), [])

    def test_ads_that_run_are_looked_at_once_a_day(self):
        self.row()
        self.assertEqual(self.todo(), [])
        self.row(checked=(book.now() - dt.timedelta(hours=21)).isoformat())
        self.assertEqual(self.todo(), [("agent", 8, f"./ro ads check --game {SLUG}")])

    def test_every_state(self):
        old = (book.now() - dt.timedelta(days=6)).isoformat()
        for more, expected in (
                ({"state": "asking"}, ("agent", 3, "start")), ({"state": "asking", "stopping": old}, ("agent", 3, "check")),
                ({"state": "asking", "why": "asked"}, ("agent", 3, "check")),
                ({"state": "over", "ended": old}, ("agent", 18, "check")),
                ({"state": "over", "ended": book.now().isoformat()}, None), ({"state": "closed", "used": 5}, None),
                ({"state": "paused", "why": "different", "different": "x"}, ("agent", 5, "stop")),
                ({"state": "paused", "why": "asked"}, None), ({"refused": True}, ("agent", 9, "stop"))):
            with self.subTest(more=more):
                self.row(**more)
                self.assertEqual(self.todo(), [(*expected[:2], f"./ro ads {expected[2]} --game {SLUG}")] if expected else [])
        self.row(state="paused", why="no yes")
        self.assertEqual(self.todo(), [("person", 26, "./ro allow")])

    def test_it_never_asks_for_more_money(self):
        self.begin("--budget 20 --days 3")
        self.later(hours=1)
        self.world.credit = 0
        self.assertIn("ad credit is used up", self.do("check"))
        self.assertEqual(self.todo(), [])


if __name__ == "__main__":
    unittest.main()
