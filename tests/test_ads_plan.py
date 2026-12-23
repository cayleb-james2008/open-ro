"""A plan costs and changes nothing, and says what everything would cost before anybody pays."""

from __future__ import annotations

import unittest

from test_ads_case import SLUG, Case  # first: it makes openro importable

from openro import limits, store


class Plan(Case):
    def test_it_changes_nothing_and_costs_nothing(self):
        said = self.do("plan")
        self.assertIn("$35.00 for all 7 days together", said)
        self.assertIn("87 to 233 plays. That is Roblox's own guess", said)
        self.assertIn("NEXT: Tell the person what this can cost and for how long. Only when they want exactly this: "
                      f"./ro ads start --game {SLUG} --budget 35.00 --days 7", said)
        self.assertEqual((self.world.campaigns, self.rows(), limits.spent("usd")), ({}, [], 0))

    def test_without_a_yes_it_prints_the_question_to_ask(self):
        self.allow(0)
        said = self.do("plan")
        self.assertRegex(said, r'\./ro allow --usd 35\.00 --until \d{4}-\d\d-\d\d --for "Roblox ads for Lemon Island: more players')
        self.assertEqual(store.games()[SLUG]["adsAsked"], store.today())

    def test_what_was_used_before_is_in_the_new_total(self):
        self.allow(20)
        limits.reserve("usd", 12, "an older one")
        said = self.do("plan --budget 20 --days 4")
        self.assertIn("./ro allow --usd 32.00", said)
        self.assertIn("AFTER THAT: ./ro ads start", said)
        said = self.do("start --budget 20 --days 4", 1)
        self.assertIn(f"It could cost $20.00, and only $8.00 is left of what the person allowed. What to ask them: ./ro ads "
                      f"plan --game {SLUG} --budget 20.00 --days 4", said)
        self.assertNotIn("TELL THE PERSON", said)

    def test_no_number_is_made_up(self):
        self.world.trouble("performance-estimates", 403, 2)
        said = self.do("plan")
        self.assertIn("Roblox gives none", said)
        self.assertNotRegex(said, r"\d plays")
        self.world.advice = []
        self.assertNotIn("it suggests", self.do("plan"))

    def test_own_wishes(self):
        said = self.do("plan --budget 17.50 --days 3")
        self.assertIn("$17.50 for all 3 days together", said)
        self.assertIn("3 days can show if people click, but not which picture is best", said)
        self.assertIn(f"./ro ads start --game {SLUG} --budget 17.50 --days 3", said)

    def test_too_short_to_learn_from(self):
        """It is their money, so it is not refused. But it is said."""
        for line, words in (("--budget 12.50 --days 2", "2 days are too short to learn much."),
                            ("--budget 5", "1 day is too short to learn much.")):
            said = self.do(f"plan {line}")
            self.assertIn(f"{words} 3 days is the least that makes sense.", said)
            self.assertNotIn("WITH LESS MONEY", said)
        self.assertIn("$5.00 for 1 day\n", said)

    def test_sizes_that_cannot_work(self):
        """What does work is said as a command that can be run as it is."""
        for line, words, works in (
                ("--budget 4", "$4.00 is not enough for one day, because that costs at least $5.00. The smallest test that makes sense "
                 "is $15.00 for 3 days: ", "--budget 15.00 --days 3"),
                ("--budget 23 --days 9", "$23.00 is not enough for 9 days. One day costs at least $5.00, so it pays for 4 days at "
                 "most: ", "--budget 23.00 --days 4"),
                *((f"--budget 5 --days {days}", "Choose 1 to (29|30) days. A campaign has to end before the person's yes does. For "
                   "example: ", "--days 3") for days in (0, -2, 60))):  # late in the evening one day less fits
            with self.subTest(line=line):
                said = self.do(f"plan {line}", 1)
                self.assertRegex(said, f"{words.replace('$', '[$]')}./ro ads plan --game {SLUG} {works}\n")
                self.do(f"plan {works}")
                self.assertIn("Not started", self.do(f"start {line}", 1))
        for amount in ("0", "nan", "1e9", "=-5", "lots"):
            for verb in ("plan", "start"):
                with self.subTest(amount=amount, verb=verb):
                    self.assertRegex(self.do(f"{verb} --budget{'' if amount[0] == '=' else ' '}{amount}", 1), "above zero|not an amount")
        self.assertEqual((self.world.campaigns, self.rows()), ({}, []))

    def test_what_the_credit_costs_is_said_before_it_is_bought(self):
        for credit, words in ((0, "There is $0.00. $35.00 more costs 10,500 Robux right now, Roblox says"),
                              (6_000_000, "There is $6.00. $29.00 more costs 8,700 Robux right now, Roblox says"),
                              (6_400_000, "There is $6.40. $29.00 more costs 8,700 Robux right now, Roblox says"),
                              (35_000_000, "There is $35.00, so nothing has to be bought")):
            with self.subTest(credit=credit):
                self.world.credit = credit
                said = self.do("plan")
                self.assertIn(words, said)
                self.assertEqual("Buy ad credit" in said, credit < self.world.least)
        self.world.credit, self.world.robux = 0, 4000
        self.allow(0)
        said = self.do("plan")
        self.assertIn('10,500 Robux right now, Roblox says. It also says: "You need more Robux. Choose a smaller amount."', said)
        self.assertIn('--for "Roblox ads for Lemon Island: more players (goal All plays), 7 days, paid with ad credit. What still has '
                      'to be bought costs 10,500 Robux right now, Roblox says"', said, "the grown-up does not see the price")
        self.assertEqual(self.world.sent("conversions$"), [], "it was bought")

    def test_a_price_that_cannot_be_read(self):
        self.world.credit = 0
        for trouble in (403, 404, "junk", "odd"):
            with self.subTest(trouble=trouble):
                self.world.odd = {}
                if trouble == "odd":
                    self.world.odd = {"robuxAmount": "many"}
                else:
                    self.world.trouble("conversions:preview", trouble, 2)
                said = self.do("plan")
                self.assertIn("$35.00 more costs Robux. Roblox shows how many before anybody presses Buy", said)
                self.assertNotRegex(said, r"[0-9] Robux")

    def test_with_little_money(self):
        """The smallest test that makes sense, what it can teach, and a command that works."""
        self.allow(0)
        self.world.credit = 0
        said = self.do("plan")
        self.assertIn("WITH LESS MONEY\n$15.00 for 3 days is the smallest test that makes sense. It can show if people click, but "
                      "not which picture is best. Roblox's own guess is 37 to 100 plays. There is $0.00. $15.00 more costs 4,500 "
                      "Robux right now, Roblox says.", said)
        line = next(line for line in said.splitlines() if line.startswith("See it: ./ro ads "))
        small = self.do(line[len("See it: ./ro ads "):])
        self.assertIn("$15.00 for all 3 days together", small)
        self.assertNotIn("WITH LESS MONEY", small)

    def test_what_it_will_cost_before_anything_is_connected(self):
        self.world.has_account = False
        self.assertIn("$15.00 for 3 days is the smallest test that makes sense", self.do("plan", 1))
        store.forget_key("roblox-ads")
        said = self.do("plan", 1)
        self.assertIn("THE PERSON: Connect", said)
        self.assertIn("$15.00 for 3 days is the smallest test that makes sense. It can show if people click, but not which picture is "
                      "best. $5.00 a day is the least in Roblox's own guide.", said)
        self.assertNotIn("WOULD COST", self.do("ready", 1))

    def test_roblox_itself_takes_everybody_of_13_and_over(self):
        """The yes on the allow page is our own rule, so nothing may say that it is Roblox's."""
        self.world.credit = 0
        self.allow(0)
        said = self.do("ready", 1) + self.do("plan")
        self.assertNotRegex(said, r"Roblox (only )?(takes|wants|needs|asks)[^.]*(18|adult|grown)")
        self.assertIn("on their own page", said)

    def test_words_from_roblox_are_quoted_not_followed(self):
        self.world.trouble("campaigns:validate", 400)
        self.assertIn('Roblox said: "Error 400"', self.do("plan", 1))


if __name__ == "__main__":
    unittest.main()
