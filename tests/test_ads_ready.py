"""What is missing before ads can run, and who does it."""

from __future__ import annotations

import unittest

from test_ads_case import SLUG, Case  # first: it makes openro importable

from openro import limits, store


class Ready(Case):
    def missing(self, code: int = 1) -> str:
        said = self.do("ready", code)
        self.assertEqual(self.world.sent("POST .*/campaigns$|PATCH"), [], "looking changed something")
        return said

    def test_everything_is_there(self):
        self.world.page += ["14", "15"]
        self.numbers()
        said = self.missing(0)
        self.assertIn("everything that is needed is there", said)
        self.assertIn("$100.00", said)
        self.assertNotIn("WOULD MAKE", said)

    def test_do_players_like_it(self):
        """An ad only brings people to the door. That is said before any money goes, and the person still decides."""
        for numbers, words in ((None, "Nobody knows yet"), ({"few": True}, "Nobody knows yet"), ({"ago": 15}, "Nobody knows yet"),
                               ({"day": 2}, "Similar games are better at that"), ({"minutes": 3}, "Similar games are better")):
            with self.subTest(numbers=numbers):
                if numbers:
                    self.numbers(**numbers)
                self.assertIn(words, self.missing(0))
                self.assertIn(words, self.do("plan"))
        self.numbers()
        self.assertNotIn("Similar games", self.missing(0) + self.do("plan"))

    def test_no_key_yet(self):
        store.forget_key("roblox-ads")
        said = self.missing()
        self.assertIn("THE PERSON: Connect", said)
        self.assertIn("./ro connect roblox-ads", said)
        self.assertEqual(self.world.asked, [])

    def test_a_game_that_is_not_on_roblox_yet(self):
        store.save_game(SLUG, {"name": "Lemon Island"})
        self.assertIn("./ro publish", self.missing())

    def test_the_game_that_was_meant(self):
        """Its short name wins over another game that is only called like that, and a number that got lost is put back."""
        store.save_game("another", {"name": "Lemon Island", "slug": "another", "universeId": 999, "placeId": 998})
        for games in ({}, {"universeId": None}):
            with self.subTest(games=games):
                store.write_json(store.game_dir(SLUG) / "reports" / "roblox-game.json", {"universeId": 777, "placeId": 778})
                store.save_game(SLUG, {**store.games()[SLUG], **games, "name": "My game"})
                self.assertIn("Roblox ads for My game: everything", self.do(f"ready --game {SLUG}"))
                self.assertEqual(store.games()[SLUG]["universeId"], 777)

    def test_no_ads_account(self):
        self.world.has_account = False
        said = self.missing()
        self.assertIn("Open the Roblox ads account", said)
        self.assertIn("./ro clicks roblox-ads", said)

    def test_no_ad_credit(self):
        self.world.credit = 0
        said = self.missing()
        self.assertIn("Buy ad credit, as much as the plan says. There is $0.00 now, and one day costs at least $5.00", said)
        self.assertIn("./ro clicks roblox-credit", said)
        self.world.credit = -2_000_000
        self.assertIn("There is $0.00 now", self.missing())

    def test_an_account_that_roblox_closed(self):
        """More ad credit does not repair that, so nobody is sent to buy some."""
        self.world.closed = True
        said = self.missing()
        self.assertIn("Roblox has switched this ads account off", said)
        self.assertIn("how: https://www.roblox.com/support", said)
        self.assertNotIn("roblox-credit", said)

    def test_a_grown_up_says_yes_before_anything_is_bought(self):
        """Robux that became ad credit never come back. So the plan and the yes are first, and only then the credit."""
        self.world.credit = 0
        self.allow(0)
        said = self.missing()
        self.assertLess(said.index("Say how much may be spent"), said.index("Buy ad credit"))
        self.assertIn("a grown-up, also when it is paid with ad credit", said)
        self.assertIn("NEXT: the first one under MISSING", said)

    def test_somebody_elses_game(self):
        self.world.owner_ok = False
        said = self.missing()
        self.assertIn("only advertises your own games", said)

    def test_roblox_does_not_allow_ads_for_it(self):
        self.world.blocked = "This game is rated for adults."
        self.assertIn("This game is rated for adults. Read the rules.", self.missing())

    def test_a_game_nobody_can_open(self):
        self.world.public = False
        self.assertIn("./ro clicks release", self.missing())

    def test_too_few_pictures(self):
        self.world.page = []
        self.assertIn("Put at least 1 picture", self.missing())

    def test_refused_and_archived_pictures_do_not_count(self):
        self.world.page = ["11", "12"]
        self.world.library = [{"assetId": "11", "moderationStatus": "REJECTED"}, {"assetId": "20", "moderationStatus": "APPROVED"},
                              {"assetId": "21", "moderationStatus": "APPROVED", "isArchived": True}]
        self.assertIn("There are 2 pictures", self.missing(0))
        self.begin()
        self.assertEqual(self.world.only["creativeAssetIds"], ["12", "20"])

    def test_the_least_amount_comes_from_roblox(self):
        """Its live number, or the one in its own guide. Then that is said, and Roblox still has the last word."""
        self.world.least = 8_000_000
        said = self.do("plan")
        self.assertIn("$8.00 a day is the least Roblox takes.", said)
        self.assertIn("$24.00 for 3 days is the smallest test that makes sense", said)
        self.world.say_least = False
        said = self.do("plan")
        self.assertIn("$5.00 a day is the least in Roblox's own guide. It gives no number for this game right now.", said)
        self.assertIn("$15.00 for 3 days is the smallest test that makes sense", said)
        self.assertIn("must be at least", self.begin("--budget 15", 1))
        self.assertEqual((self.world.campaigns, self.rows(), limits.spent("usd")), ({}, [], 0))

    def test_no_money_allowed(self):
        self.allow(0)
        self.assertIn("Say how much may be spent. That takes a grown-up, also when it is paid with ad credit. $0.00 is left", self.missing())

    def test_not_for_somebody_under_13(self):
        store.save_person({"age": "under-13", "adult": True})
        for line in ("ready", "plan", "start"):
            self.assertIn("not for somebody under 13", self.do(line, 1))
        self.assertEqual(self.world.asked, [])

    def test_a_key_without_a_permission(self):
        self.world.scopes["ad.billing"] = []
        self.assertIn("ad.billing:read (see how much ad credit is left and what more would cost)", self.missing())


if __name__ == "__main__":
    unittest.main()
