"""What the game sells: made once and never twice, honest about luck, and in a file the game's code can read."""

import shlex
import shutil
import unittest
from unittest import mock

from test_roblox_case import Case, png

from openro import roblox, store

COINS = "sell add product --name '500 Coins' --price 49"


class Sell(Case):
    def shelf(self, kind: str) -> list[dict]:
        return list(self.world.sold[kind].values())

    def ids_file(self) -> str:
        return (store.game_dir("lemon-island") / "project/src/shared/ProductIds.luau").read_text(encoding="utf-8")

    def test_a_pass_and_a_product_end_up_where_the_game_reads_them(self):
        icon = self.file("vip.png", png(512, 512))
        said = self.do(f"sell add pass --name VIP --price 199 --description 'A gold name.' --icon {icon}")
        self.assertIn('passes = { "vip" }', said)
        self.assertIn('shop = { { key = "vip", title = "...", text = "..." } }', said)
        self.assertIn("coins500 = function(session)", self.do(COINS))
        (vip,), (coins,) = self.shelf("pass"), self.shelf("product")
        self.assertEqual((vip["price"], vip["sale"], vip["words"], len(vip["icon"]) > 100), (199, True, "A gold name.", True))
        self.assertEqual(self.ids_file().splitlines()[1:], [
            "return {", "\tpasses = {", f"\t\tvip = {vip['id']},", "\t},", "\tproducts = {", f"\t\tcoins500 = {coins['id']},",
            "\t},", "}"])
        self.assertEqual(self.saved["selling"], {"passes": {"vip": vip["id"]}, "products": {"coins500": coins["id"]}})
        self.assertFalse(self.report("unfinished/pass-vip.json").exists())

    def test_running_it_twice_never_makes_two(self):
        self.do(COINS)
        said = self.do("sell add product --name '500  coins' --price 60")
        self.assertIn("no second one was made", said)
        (coins,) = self.shelf("product")
        self.assertIn(f"./ro sell price {coins['id']} 60", said)
        self.assertEqual(coins["price"], 49)

    def test_one_made_by_hand_on_roblox_gets_its_code_name(self):
        for number in range(5):  # so the one that is meant is not on the first page of the list
            self.world.sold["pass"][number + 1] = {"id": number + 1, "name": f"Pass {number}", "price": 5, "sale": False}
        said = self.do("sell list")
        self.assertIn("(no code name yet)", said)
        self.assertIn("./ro sell add pass --number 5 --key pass4", said)
        self.do("sell add pass --number 5 --key pass4")
        self.assertIn("pass4 = 5,", self.ids_file())
        self.assertIn("not on sale", self.do("sell add pass --name 'pass 4' --price 5"))
        self.assertIn("has no pass with the number 9", self.do("sell add pass --number 9 --key hat", 1))
        self.assertIn("that nothing else has", self.do("sell add pass --number 4 --key pass4", 1))
        self.assertEqual((len(self.shelf("pass")), self.world.writes()), (5, []))

    def test_what_somebody_called_a_pass_never_becomes_part_of_a_command(self):
        for n, name in enumerate(("$1000 Cash", "`echo I RAN`", '"; rm -rf x', "日本"), 1):
            self.world.sold["pass"][n] = {"id": n, "name": name, "price": 99, "sale": True}
        commands = [line.split("./ro ")[1] for line in self.do("sell list").splitlines() if "./ro " in line]
        self.assertEqual(commands, ["sell add pass --number 1 --key cash1000", "sell add pass --number 2 --key echoIRan",
                                    "sell add pass --number 3 --key rmRfX", "sell add pass --number 4 --key NAME"])

    def test_a_command_for_later_is_safe_to_copy(self):
        self.world.trouble("POST", "dead")
        self.do("sell add pass --name '$1000 `x` Cash' --price 5 --description 'It is \"great\".'", 1)
        self.earlier("pass-xcash1000", 3)
        how = store.read_json(self.report("unfinished/pass-xcash1000.json"))["how"]
        self.assertIn("--name '$1000 `x` Cash'", how)
        self.do(how[5:])
        self.assertEqual([one["name"] for one in self.shelf("pass")], ["$1000 `x` Cash"])
        self.assertIn("lemon-island", shlex.split(how))

    def test_a_name_that_roblox_changed_is_still_found(self):
        self.world.renames["Super Coins"] = "##### Coins"
        self.world.sold["product"][5] = {"id": 5, "name": "Old Coins", "price": 49, "sale": True}
        line = "sell add product --name 'Super Coins' --price 49"
        self.world.trouble("POST", "lost")
        self.do(line)
        self.assertEqual(len(self.shelf("product")), 2)
        self.assertEqual(self.saved["selling"]["products"], {"superCoins": self.shelf("product")[1]["id"]})

    def test_one_that_shows_up_later_ends_the_waiting(self):
        self.world.trouble("POST", "lost")
        self.world.trouble("/game-passes", "empty", after=1)
        self.do("sell add pass --name VIP --price 5", 1)
        (one,) = [one for one in roblox.todo("lemon-island", self.saved) if one["rank"] == 2]
        self.do(one["how"][5:])
        self.assertEqual((len(self.shelf("pass")), [path.name for path in self.report("unfinished").iterdir()]), (1, []))

    def test_a_lost_answer_is_looked_up(self):
        self.world.trouble("POST /developer-products", "lost")
        self.do(COINS)
        self.assertEqual((len(self.shelf("product")), len(self.world.writes())), (1, 1))
        self.assertIn(f"coins500 = {self.shelf('product')[0]['id']},", self.ids_file())

    def test_it_is_not_sent_again_until_it_is_certain(self):
        for kind, name in (("pass", "vip"), ("product", "vip")):
            line = f"sell add {kind} --name VIP --price 5"
            self.world.trouble("POST", "dead")
            with self.subTest(kind=kind):
                self.assertIn("run the same command in two minutes", self.do(line, 1).lower().replace("\n", " "))
                self.assertIn("Wait two minutes", self.do(line, 1))
                self.assertEqual(self.shelf(kind), [])
                self.earlier(f"{kind}-{name}", 3)
                self.do(line)
                self.assertEqual(len(self.shelf(kind)), 1)

    def test_a_crash_between_making_and_saving_is_picked_up(self):
        with mock.patch.object(store, "save_game", side_effect=OSError("disk full")):
            self.assertIn("disk full", self.do("sell add pass --name VIP --price 5", 1))
        self.do("sell add pass --name VIP --price 5")
        self.assertEqual((len(self.shelf("pass")), self.saved["selling"]["passes"]), (1, {"vip": self.shelf("pass")[0]["id"]}))

    def test_after_a_clear_no_it_can_be_tried_again(self):
        self.world.trouble("POST", 403)
        self.assertIn("developer-product:write", self.do(COINS, 1))
        self.do(COINS)
        self.assertEqual(len(self.shelf("product")), 1)

    def test_price_and_off(self):
        self.do(COINS)
        self.assertIn("costs 30 Robux now (it was 49)", self.do("sell price coins500 30"))
        said = self.do("sell off '500 Coins'")
        self.assertIn("Take it out of the game's shop too", said)
        self.assertEqual([(one["price"], one["sale"]) for one in self.shelf("product")], [(30, False)])
        self.assertIn("NOT ON SALE", self.do("sell list"))
        self.do(said.rsplit("./ro ", 1)[1])  # the command it suggests works as it is
        self.assertEqual([(one["price"], one["sale"]) for one in self.shelf("product")], [(30, True)])
        self.assertIn('Nothing is called "hat"', self.do("sell price hat 5", 1))
        for line in ("sell price coins500 0", "sell price coins500 -5", "sell add pass --name Free --price 0"):
            self.assertIn("at least 1 Robux", self.do(line, 1))

    def test_a_lost_price_change_points_to_the_list(self):
        self.do(COINS)
        self.world.trouble("PATCH", "lost")
        self.assertIn("./ro sell list", self.do("sell price coins500 30", 1))
        self.assertEqual([one["method"] for one in self.world.writes()], ["POST", "PATCH"])

    def test_the_same_name_twice_asks_which_one(self):
        self.do("sell add pass --name Boat --price 5")
        self.do("sell add product --name Boat --price 6")
        self.assertIn("More than one", self.do("sell off boat", 1))

    def test_what_cannot_be_right_is_said_before_anything_is_sent(self):
        for line, words in ((f"sell add pass --name A --price 5 --icon {self.file('a.png', png(1024, 1024))}", "at most 512"),
                            ("sell add pass --name '日本' --price 5", "--key coinPack"),
                            ("sell add pass --name End --price 5", "--key coinPack"),
                            ("sell add pass --name A --price 5 --key 'x y'", "--key coinPack"),
                            ("sell add pass --name A --price 5 --description 'see discord.gg/x'", 'says "discord"')):
            with self.subTest(line=line):
                self.assertIn(words, self.do(line, 1))
        self.assertNotIn("7999", self.printed)  # that limit is for bigger pictures, an icon here is at most 512
        self.assertEqual(self.world.asked, [])

    def test_a_code_name_never_changes_its_meaning(self):
        self.do("sell add pass --name VIP --price 5")
        self.assertIn("already uses vip", self.do("sell add pass --name 'VIP Plus' --price 9 --key vip", 1))
        self.assertEqual(len(self.shelf("pass")), 1)

    def test_something_gone_from_roblox_is_pointed_out(self):
        self.do("sell add pass --name VIP --price 5")
        self.world.sold["pass"].clear()
        self.assertIn("NOT FOUND ON ROBLOX", self.do("sell list"))

    def test_a_game_kept_in_roblox_gets_the_number_and_no_file(self):
        shutil.rmtree(store.game_dir("lemon-island") / "project")
        store.save_game("lemon-island", {**self.saved, "theirs": True})
        said = self.do("sell add pass --name VIP --price 50")
        (vip,) = self.shelf("pass")
        self.assertIn(f"Its number is {vip['id']}.", said)
        self.assertIn(f"UserOwnsGamePassAsync(player.UserId, {vip['id']})", said)
        coins = self.do(COINS)
        self.assertIn(f"in ProcessReceipt, which gives the player what they paid for when receiptInfo.ProductId is "
                      f"{self.shelf('product')[0]['id']}", coins)
        self.world.sold["pass"][5] = {"id": 5, "name": "Old Pass", "price": 5, "sale": True}
        listed = self.do("sell list")
        self.assertIn("number 5", listed)
        for text in (said, coins, listed):
            for word in ("src/", "ProductIds", "code name", "./ro publish", "so the game can use it"):
                self.assertNotIn(word, text)
        self.assertEqual(self.saved["selling"]["passes"], {"vip": vip["id"]})
        self.assertFalse((store.game_dir("lemon-island") / "project").exists())
        self.assertIn("costs 60 Robux", self.do("sell price vip 60"))

    def test_nothing_for_sale_yet(self):
        self.assertIn("Nothing is for sale yet", self.do("sell list"))


if __name__ == "__main__":
    unittest.main()
