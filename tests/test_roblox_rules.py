"""Roblox's rules for words and for luck: what may not be on the page, and what may not be sold without the chances."""

import unittest

from test_roblox_case import Case, png  # it puts the folder of openro on the path

from openro import store

# Everything on Roblox's own page about paid random items that a thing for sale could be called or do.
ON_THE_PAGE = (
    "Spin a wheel for a prize", "Hatch an egg for a pet", "Open a chest for loot",
    "Potion for ability with random duration", "Upgrade spell with some chance of working",
    "better chance of a higher-quality result", "Luck boosts", "Pity system", "Enhanced resource drops", "Rate-up scroll",
    "Keys to open boxes", "re-roll tokens", "spin tickets", "lucky potion", "Magic fishing rod", "Paid shop refresh")
ELSEWHERE = (
    "Mystery Box", "Lucky Spin", "Pet Egg", "Loot Crate", "5 Rerolls", "Lottery Ticket", "Jackpot", "Slot Machine",
    "Scratch Card", "Weapon Case", "Blind Box", "Blind Bag", "Card Pack", "10 Summons", "Prize Draw", "Gamble 100 Coins",
    "Dice", "Shop Restock", "Caja Misteriosa", "Caixa Misteriosa", "Überraschung", "Surpresa", "Loteria", "Lotería")
NO_LUCK = (
    "500 Coins", "VIP", "Fast Shoes", "Chestnut Hat", "Starter Pack", "2x Coins Boost", "Extra Pet Slot", "Roller Skates",
    "Refreshing Lemonade", "Wheelbarrow", "Better Backpack", "Drawing Pad", "Lemon Pet", "Boombox", "Tote Bag",
    "Watering Can", "Second Garden")


class Luck(Case):
    def test_luck_is_only_sold_when_the_chances_are_shown(self):
        for name in ON_THE_PAGE + ELSEWHERE:
            with self.subTest(name=name):
                said = self.do(f'sell add product --name "{name}" --price 25', 1)
                self.assertIn("exact chance in percent", said)
                self.assertIn("https://create.roblox.com/docs/production/monetization/paid-random-items", said)
        self.assertIn("random", self.do("sell add product --name Hat --price 5 --description 'a random hat'", 1))
        self.assertEqual(self.world.asked, [])

    def test_with_the_chances_or_without_luck_it_is_fine(self):
        said = self.do("sell add product --name 'Pet Egg' --price 5 --odds-shown")
        self.assertIn("the game has to show every chance before they pay", said)
        self.do("sell add product --name 'Egg Hat' --price 5 --always-same")
        for n, name in enumerate(NO_LUCK):
            self.do(f"sell add product --name '{name}' --price 5 --key thing{n} "
                    "--description 'Use it in case you fall, and draw a line with it.'")
        self.assertEqual(len(self.world.sold["product"]), len(NO_LUCK) + 2)


class Words(Case):
    def describe(self, words: str, code: int = 0) -> str:
        return self.do(f"page set --description-file {self.file('words.txt', words)}", code)

    def test_no_other_site_and_no_discord_in_the_words(self):
        for words in ("Join our Discord!", "We have a discord.", "disc0rd: lemon", "d1scord: lemon", "D.I.S.C.O.R.D",
                      "See https://example.com/x", "lemon.gg/join", "www.example.org", "http://roblox.com.example.com/",
                      "https://roblox.com.example.zz/", "evil-roblox.com/games", "a https://discord.gg/abc123 b",
                      "roblox.com/x/discord.gg/lemon", "youtu.be/dQw4w9WgXcQ", "linktr.ee/lemon", "lemon.fun is our site",
                      "beacons.ai/lemon", "lemon.info", "tiktok.com/@lemon", "Send bugs to lemon@example.com", "LEMON.COM"):
            with self.subTest(words=words):
                said = self.describe(words, 1)
                self.assertIn("--discord LINK", said)
                self.assertIn("https://create.roblox.com/docs/production/promotion/social-media-links", said)
        self.assertIn("The name says", self.do("page set --name 'Lemon discord'", 1))
        self.do(f"page picture thumbnail {self.file('join-our-discord.gg-lemon.png', png(1920, 1080))}", 1)
        self.assertIn('The name of the file says "discord"', self.printed)
        self.assertEqual(self.world.asked, [])

    def test_under_16_nobody_is_sent_to_a_link_roblox_refuses(self):
        for age, told in (("under-13", False), ("13-15", False), ("16-17", True), ("18+", True)):
            with self.subTest(age):
                store.save_person({**store.person(), "age": age})
                self.printed = ""
                self.do("page set --name 'Lemon discord'", 1)
                self.assertEqual("--discord LINK" in self.printed, told, self.printed)
                self.assertEqual("Take it out." in self.printed, not told, self.printed)

    def test_words_that_only_look_like_a_link_are_fine(self):
        for words in ("Also play https://www.roblox.com/games/123/Lemon and roblox.com/games/5",
                      "Update 1.5. It is fun... Go!", "Join our community server. The link is on this page.",
                      "Play Lemon.io with friends. v2.0 is here", "Fun and/or games 24/7", "Mr.Lemon came.Be nice",
                      "Drive 100km/h", "Follow us on social media for merch. Links on our game's page",
                      "The red wire is cordless"):
            with self.subTest(words=words):
                self.describe(words)
                self.assertEqual(self.live["description"], words)


if __name__ == "__main__":
    unittest.main()