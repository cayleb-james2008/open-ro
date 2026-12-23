"""What real servers taught: people from nowhere, adverts, cheats, children under 13 and pings at everyone."""

import re
import unittest

from test_discord_case import MEMBERS, AtTheGate, Case, store

PING_ALL = 1 << 17


class Lessons(Case):
    def build(self, **server) -> str:
        self.g = self.link(**server)
        return self.do("setup")

    def rule(self, name: str) -> dict:
        return next(rule for rule in self.world.rules[self.g] if rule["name"] == name)

    def everyone(self, g: str) -> int:
        return int(self.world.guilds[g]["roles"][0]["permissions"])

    def test_a_brand_new_account_has_to_wait_five_minutes(self):
        self.build()
        self.assertEqual(self.world.guilds[self.g]["verification_level"], 2)

    def test_adverts_selling_and_cheats_are_blocked(self):
        self.build()
        words = self.rule("Ads, selling and cheats")["trigger_metadata"]["keyword_filter"]
        found = re.compile("|".join(re.escape(word.strip("*")) for word in words), re.I)
        for text in ("commissions open!!", "selling account cheap", "pay me on PayPal", "free dupe script here"):
            self.assertRegex(text, found)
        for text in ("I love the new trading island", "can you sell fish in the game?", "that script was funny"):
            self.assertNotRegex(text, found)

    def test_an_age_under_13_only_tells_the_team(self):
        self.build()
        rule = self.rule("Possible under-13")
        pattern = re.compile(rule["trigger_metadata"]["regex_patterns"][0])
        for text in ("im 11", "I am 9 btw", "i'm 12"):
            self.assertRegex(text, pattern)
        for text in ("I am 13", "im 100 coins short", "I am 1st"):
            self.assertNotRegex(text, pattern)
        self.assertEqual([step["type"] for step in rule["actions"]], [2], "nothing is blocked, a person looks")

    def test_in_a_new_server_nobody_can_ping_everyone_also_in_channels_made_later(self):
        self.build()
        self.assertEqual(self.everyone(self.g), MEMBERS & ~PING_ALL)
        later = self.world.channels[self.world.add_channel(self.g, "made-later")]
        self.assertFalse(self.world.can(later, "MENTION_EVERYONE"))

    def test_ping_choices_are_sent_with_numbers(self):
        """The shape that is known to work on real Discord: 1 for the question, 2, 3, 4 for its choices."""
        self.build(community=True)
        sent = next(row["body"] for row in self.world.seen if row["route"].startswith("PUT ")
                    and row["route"].endswith("/onboarding"))
        self.assertEqual(sent["prompts"][0]["id"], "1")
        self.assertEqual([option.get("id") for option in sent["prompts"][0]["options"]], ["2", "3", "4"])

    def test_a_server_people_use_keeps_what_everyone_may_do(self):
        g = self.link()
        self.world.people = 40
        self.do("setup")
        self.assertEqual(self.everyone(g), MEMBERS)


class Everyone(AtTheGate):
    def test_only_the_ping_right_can_be_taken_from_everyone(self):
        path = f"guilds/{self.g}/roles/{self.g}"
        self.gate.get(f"guilds/{self.g}")
        for body in ({"permissions": str(MEMBERS)}, {"permissions": "0"}, {"permissions": "8"},
                     {"permissions": str(MEMBERS & ~PING_ALL), "name": "x"}):
            with self.subTest(body=body), self.assertRaises(store.Stop):
                self.gate.write("PATCH", path, body, ("setup",), "x")
        self.gate.write("PATCH", path, {"permissions": str(MEMBERS & ~PING_ALL)}, ("setup",), "x")


if __name__ == "__main__":
    unittest.main()
