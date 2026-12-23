"""Saves and shops of games made here: what is kept, what people paid for, and things decided by luck."""

import unittest

from test_check_case import NO_SHOP, Case

VIP = {"passes": '"vip"', "ids": "passes = { vip = 5 }, products = { coinPack = 11 }"}
EGG = """openEgg = {{ every = 1, run = function(session)
    {first}
    if session.save.coins < 100 then return false, "notEnough" end
    session.save.coins -= 100
    table.insert(session.save.pets, GameConfig.animals[core.random:NextInteger(1, 3)])
    return true
end }}"""
ODDS = 'return { start = function(core) core.ui.text(nil, { text = "Cat 70%, Dog 25%, Fox 5%" }) end }'
LAW = 'if session.noLuck ~= false then return false, "noLuck" end'


class Saves(Case):
    def test_saving_by_themselves(self):
        store = 'local store = game:GetService("DataStoreService"):{kind}("x")'
        found = self.catches("opens the saves at Roblox", before=store.format(kind="GetDataStore"))
        self.assertIn("core.changed(session)", found["fix"])
        ordered = store.format(kind="GetOrderedDataStore")
        found = self.catches("opens the saves at Roblox", before=f"{store.format(kind='GetDataStore')}\n{ordered}")
        self.assertIn("systems/top-lists.md", found["fix"])
        write = 'store:UpdateAsync("1", function(old) return math.max(old or 0, 5) end)'
        # A list of the best players, as in the guide. It has to stand in a pcall like every other write.
        self.quiet(before=f"{ordered}\nlocal function list() pcall(function() {write} end) end")
        self.catches("Nothing catches it", before=f"{ordered}\nlocal function list() {write} end")
        self.catches("reaches into the part of the core", before="local Saves = require(script.Parent.Core.Saves)")
        self.catches("ProcessReceipt is set here", before="""game:GetService("MarketplaceService").ProcessReceipt = function()
            return Enum.ProductPurchaseDecision.NotProcessedYet
        end""")
        self.quiet(before="local function reward(session) session.save.coins += 5 core.changed(session) end")

    def test_who_comes_back(self):
        self.catches("fixSave does not use", fix="fixSave = function(save) return { coins = 0 } end,")
        self.quiet(fix="fixSave = function(save) save.gems = save.gems or 0 return save end,")

    def test_things_that_cannot_be_saved(self):
        home = """setHome = {{ every = 1, run = function(session)
            local spot = session.player.Character:GetPivot().Position
            session.save.home = {what}
            return true
        end }}"""
        for what, kind in (("spot", "Vector3"), ("{ at = spot }", "Vector3"), ("CFrame.new(spot)", "CFrame"),
                           ("Color3.new(1, 0, 0)", "Color3")):
            with self.subTest(what=what):
                self.catches(f"puts a {kind} in the save", requests=home.format(what=what))
        self.quiet(requests=home.format(what="{ x = spot.X, y = spot.Y, z = spot.Z }"))
        # Indexing a world table by saved data must not be mistaken for writing into session.save.
        self.quiet(before="""local plotRefs = {}
local function paint(session, info)
    plotRefs[session.save.plots[1]].soil.Color = Color3.new(1, 0, 0)
    plotRefs[info].billboard.StudsOffset = Vector3.new(0, 3, 0)
end""")
        self.catches("puts a Color3 in the save",
                     requests="""paint = { every = 1, run = function(session)
            session.save.plots[1].color = Color3.new(1, 0, 0)
            return true
        end }""")

    def test_a_pass_kept_for_good(self):
        car = "car = {{ every = 1, run = function(session) {body} return true end }}"
        for body in ("if session.passes.vip then session.save.vip = true end", "session.save.vip = session.passes.vip"):
            with self.subTest(body=body):
                self.catches("keeps a pass", requests=car.format(body=body), **VIP)
        self.quiet(requests=car.format(body="if session.passes.vip then session.temp.speed = 2 end"), **VIP)
        self.quiet(requests=car.format(body="if not session.passes.vip or session.save.vipGift then return false end "
                                            "session.save.vipGift = true session.save.coins += 500"), **VIP)


class Shop(Case):
    def test_products(self):
        self.catches("does not say what they get for it", products="")
        self.quiet()
        found = self.hints("has no number at Roblox yet", ids="passes = {}, products = {}")
        self.assertIn("./ro sell add product --key coinPack", found["fix"])

    def test_passes(self):
        ids = "passes = { vip = 5 }, products = { coinPack = 11 }"
        self.catches("nothing in the game uses it", ids=ids)
        self.quiet(**VIP)
        self.hints("has no number at Roblox yet", passes='"vip"')

    def test_what_the_shop_offers(self):
        self.catches("The shop offers \"coinPak\"", shop='{ key = "coinPak", title = "500 coins" }')
        self.quiet(shop='{ key = "coinPack", title = "500 coins" }')

    def test_giving_when_the_window_closes(self):
        closed = """game:GetService("MarketplaceService").PromptProductPurchaseFinished:Connect(function(id, product, bought)
            local session = core.get(id)
            if bought then {body} end
        end)"""
        self.catches("window to buy closes", before=closed.format(body="session.save.coins += 500"))
        self.quiet(before=closed.format(body='core.tell(session, "toast", { text = "Thank you!" })'))

    def test_luck_for_robux(self):
        egg = EGG.format(first="")
        found = self.hints("never says how big the chances are and does not look", requests=egg)
        self.assertIn("Common 70%", found["fix"])
        self.assertIn("session.noLuck", found["fix"])
        self.hints("The game does not look whether", requests=egg, client=ODDS)
        self.hints("The game never says how big the chances are. Roblox", requests=EGG.format(first=LAW))
        self.quiet(requests=EGG.format(first=LAW), client=ODDS)

    def test_luck_for_coins_nobody_can_buy(self):
        self.quiet(requests=EGG.format(first=""), **NO_SHOP)

    def test_luck_later_or_at_a_prompt(self):
        two = """buy{what} = {{ every = 1, run = function(session)
            if session.save.coins < 100 then return false end
            session.save.coins -= 100
            session.save.{what} = (session.save.{what} or 0) + 1
            return true
        end }},
        use{what} = {{ every = 1, run = function(session)
            if (session.save.{what} or 0) < 1 then return false end
            session.save.{what} -= 1
            table.insert(session.save.pets, GameConfig.animals[math.random(1, 3)])
            return true
        end }}"""
        self.hints("people can buy packs with Robux", requests=two.format(what="packs"))
        self.quiet(requests=two.format(what="bait"))  # fishing with bait is a game, not a box
        self.hints("This gives something decided by luck", before="""
            workspace.Egg.Prompt.Triggered:Connect(function(player)
                local session = core.get(player)
                if session.save.coins < 100 then return end
                session.save.coins -= 100
                table.insert(session.save.pets, GameConfig.animals[math.random(1, 3)])
            end)""")

    def test_a_product_with_luck(self):
        lucky = {"products": "lucky = function(session) session.save.coins += math.random(1, 500) end",
                 "ids": "passes = {}, products = { lucky = 11 }", "client": ODDS}
        found = self.hints("does not look whether", shop='{ key = "lucky", title = "Lucky" }', **lucky)
        self.assertIn("random = true", found["fix"])
        self.quiet(shop='{ key = "lucky", title = "Lucky", random = true }', **lucky)


if __name__ == "__main__":
    unittest.main()
