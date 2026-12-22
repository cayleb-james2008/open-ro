"""Starting Roblox ads, what is refused, and the key."""

from __future__ import annotations

import unittest

from test_ads_case import Case  # first: it makes openro importable

from openro import limits, store
from openro.ads import book, money, roblox, web
from test_ads_standin import KEY


class Start(Case):
    def test_from_nothing_to_running(self):
        self.do("plan --budget 20 --days 3")
        order = []
        self.world.hook = lambda one: order.append((self.world.label(one), money.held(self.rows()[0]["mark"]) if self.rows() else 0))
        said = self.do("start --budget 20 --days 3")
        made = self.world.only
        self.assertLess(said.index("TELL THE PERSON"), said.index("RUNNING"))
        self.assertIn("The most this can cost is $20.00", said)
        self.assertEqual((made["budget"], made["paymentType"], made["autoReloadAdCreditEnabled"], made["schedule"]["durationInDays"]),
                         ({"type": "LIFETIME", "amountMicros": "20000000"}, "ADS_CREDIT", False, 3))
        self.assertIn(("POST /ads-management/v1/campaigns", 2000), order, "the money was not set aside before the request")
        row = self.rows("running")[0]
        self.assertEqual((row["id"], row["total"], limits.spent("usd")), (made["id"], 2000, 20.0))
        self.assertLess(book.when(made["schedule"]["endTime"]), money.ends())

    def test_only_one_at_a_time_for_a_game(self):
        self.begin("--budget 10 --days 2")
        self.assertIn("run already", self.begin("--budget 10 --days 2", 1))
        self.assertEqual((len(self.world.campaigns), limits.spent("usd")), (1, 10.0))

    def test_what_is_missing_comes_first(self):
        self.world.public = False
        said = self.begin("", 1)
        self.assertIn("Not started", said)
        self.assertIn("./ro clicks release", said)
        self.assertEqual((self.world.campaigns, self.rows(), limits.spent("usd")), ({}, [], 0))

    def test_more_than_allowed_is_refused(self):
        self.allow(19.99)
        said = self.begin("--budget 20 --days 3", 1)
        self.assertIn("only $19.99 is left", said)
        self.assertEqual((self.world.campaigns, self.rows(), limits.spent("usd")), ({}, [], 0))

    def test_nobody_grown_up_said_yes(self):
        store.save_person({"age": "13-15"})
        self.assertIn("18 or older", self.begin("", 1))
        self.assertEqual((self.world.campaigns, limits.spent("usd")), ({}, 0))

    def test_a_clear_no_frees_the_money(self):
        self.do("plan --budget 10 --days 2")
        for status in (400, 401, 403, 404):
            with self.subTest(status=status):
                self.world.trouble("POST .*/campaigns$", status)
                said = self.do("start --budget 10 --days 2", 1)
                self.assertIn(f"Error {status}", said)
                self.assertEqual((self.world.campaigns, self.rows(), limits.spent("usd")), ({}, [], 0))

    def test_roblox_says_what_is_wrong_and_where_to_fix_it(self):
        self.world.credit = 5_500_000
        said = self.begin("--budget 14 --days 2", 1)
        self.assertIn('Roblox says: "Not enough ad credit.', said)
        self.assertIn("https://create.roblox.com/advertise/billing", said)
        self.assertEqual((self.world.campaigns, limits.spent("usd")), ({}, 0))

    def test_a_busy_service_is_asked_again(self):
        self.world.trouble("POST .*/campaigns$", 429, times=2)
        self.begin("--budget 10 --days 2")
        self.assertEqual((len(self.world.campaigns), self.slept), (1, [2.0, 3]))
        self.world.trouble("GET .*/campaigns/", 503, times=4)
        self.assertIn("too busy", self.do("check", 1))

    def test_a_campaign_that_comes_back_different_is_paused(self):
        cases = {
            "$99.00": {"budget": {"type": "LIFETIME", "amountMicros": "99000000"}},
            "for every single day": {"budget": {"type": "DAILY", "amountMicros": "10000000"}},
            "not paid with ad credit": {"paymentType": "CREDIT_CARD"},
            "buys new ad credit": {"autoReloadAdCreditEnabled": True},
            "no end date": {"schedule": {"startTime": "2026-12-22T00:00:00Z", "durationInDays": 0}},
            "longer than 2 days": {"schedule": {"startTime": "2026-12-22T00:00:00Z", "endTime": "2030-01-01T00:00:00Z"}},
            "another game": {"targetUniverseId": "999"},
            "other pictures": {"creativeAssetIds": ["11", "66"]},
            "another account": {"billingAccountId": "someone-else"},
            "another goal": {"objective": "NEW_PLAYS"},
            "cannot be read": {"budget": {"type": "LIFETIME", "amountMicros": "many"}},
        }
        self.allow(500)
        for words, change in cases.items():
            with self.subTest(words):
                self.world.campaigns, self.world.change_new = {}, change
                said = self.begin("--budget 10 --days 2", 1)
                self.assertIn(words, said)
                self.assertIn("paused all of it", said)
                self.assertEqual(self.world.only["status"], "PAUSED")
                self.assertIn("stays paused", self.do("start", 1))
                self.assertEqual(self.world.only["status"], "PAUSED")
                self.do("stop")
                self.assertEqual(self.world.only["status"], "CANCELLED")
                store.write_json(book._file(), {"campaigns": []})

    def test_when_even_pausing_fails_the_person_is_told(self):
        self.world.change_new = {"paymentType": "CREDIT_CARD"}
        self.world.trouble("PATCH", 500, times=4)
        said = self.begin("--budget 10 --days 2", 1)
        self.assertIn("COULD NOT PAUSE IT", said)
        self.assertIn("https://create.roblox.com/advertise", said)
        self.assertIn("paused all of it", self.do("pause"))
        self.assertEqual(self.world.only["status"], "PAUSED")
        self.assertIn("not paid with ad credit", self.do("check"))


class TheRuleInFrontOfRoblox(Case):
    """roblox.call refuses by itself, whatever the code before it does wrong."""

    def body(self, **change) -> dict:
        return {"idempotencyKey": "k", "name": "n", "objective": "PLAYS", "paymentType": "ADS_CREDIT", "billingAccountId": "b",
                "targetUniverseId": "777", "creativeAssetIds": ["11"], "budget": {"type": "LIFETIME", "amountMicros": "10000000"},
                "schedule": {"startTime": "2026-12-22T00:00:00Z", "durationInDays": 2}, "autoReloadAdCreditEnabled": False, **change}

    def refused(self, name: str, body: dict, **more) -> None:
        with self.assertRaisesRegex(store.Stop, "money rule|cannot be read"):
            roblox.call(name, {"campaign": "c", "ad": "a"}, body=body, **more)
        self.assertEqual(self.world.asked, [], "it was sent")

    def test_a_new_campaign(self):
        mark = money.new_mark()
        money.set_aside(mark, 1000, "ads")
        budget = {"type": "LIFETIME", "amountMicros": "10010000"}
        for change in ({"paymentType": "CREDIT_CARD"}, {"paymentType": None}, {"autoReloadAdCreditEnabled": True},
                       {"autoReloadAdCreditEnabled": 0}, {"budget": budget}, {"budget": {"type": "DAILY", "amountMicros": "1000000"}},
                       {"budget": {"type": "LIFETIME", "amountMicros": "0"}}, {"budget": {"type": "LIFETIME", "amountMicros": 1e7}},
                       {"budget": {"type": "LIFETIME", "amountMicros": "-5"}}, {"budget": {}}, {"extra": 1},
                       {"schedule": {"durationInDays": 0}}, {"schedule": {"durationInDays": 91}}, {"schedule": {}},
                       {"schedule": {"durationInDays": True}}, {"schedule": {"durationInDays": "2"}}):
            with self.subTest(change=change):
                self.refused("make", self.body(**change), mark=mark)
        self.refused("make", self.body(), mark="another")
        self.refused("make", self.body())

    def test_a_campaign_that_is_there(self):
        for body in ({"budget": {"amountMicros": "99000000"}}, {"status": "ACTIVE", "budget": {}}, {"autoReloadAdCreditEnabled": True},
                     {"schedule": {"durationInDays": 9}}, {}, {"status": "active"}, {"status": "PAUSED", "name": "x"}):
            self.refused("switch", body, total=1, mark="m")
        for total in (0, 1000):
            self.refused("switch", {"status": "ACTIVE"}, total=total, mark="m")
        for body in ({"status": "ACTIVE"}, {}, {"bid": 5}):
            self.refused("switch ad", body)

    def test_only_what_is_in_the_list_can_be_asked(self):
        for name in ("ad-credit", "delete", "purchase"):
            with self.assertRaisesRegex(store.Stop, "does not do that"):
                roblox.call(name)
        for wrong in ("../billing-accounts", "a/b", "", "a?b=c", "a b", "a%2Fb"):
            with self.subTest(wrong=wrong), self.assertRaisesRegex(store.Stop, "missing or wrong"):
                roblox.call("campaign", {"campaign": wrong})
        self.assertEqual(self.world.asked, [])

    def test_no_redirect_ever_gets_the_key(self):
        self.world.trouble("campaign-options", "moved")
        self.do("ready", 1)
        self.assertEqual(self.world.sent("elsewhere"), [])


class Connect(Case):
    def test_a_good_key(self):
        said = roblox.check_key(KEY)
        self.assertTrue(said.startswith("Connected"), said)

    def test_keys_that_do_not_work(self):
        def wrong(value: str = KEY) -> str:
            with self.assertRaises(store.Stop) as problem:
                roblox.check_key(value)
            self.assertNotIn(KEY, str(problem.exception))
            return str(problem.exception)
        self.assertIn("does not look like", wrong("short"))
        self.assertIn("does not look like", wrong("two words " * 5))
        self.assertIn("does not know this key", wrong("x" * 40))
        self.world.key_state["enabled"] = False
        self.assertIn("switched off", wrong())
        self.world.key_state["expired"] = True
        self.assertIn("stopped working", wrong())
        self.world.key_state = {"enabled": True, "expired": False}
        self.world.scopes["ad.campaign"] = ["read"]
        self.assertIn("ad.campaign:write", wrong())

    def test_an_answer_with_the_key_in_it_is_cleaned(self):
        self.assertEqual(web.quote(f"bad key {KEY}\n  sorry", KEY), "bad key (key hidden) sorry")


if __name__ == "__main__":
    unittest.main()
