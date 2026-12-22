"""Games that were not made here: their own remotes, saves and receipts. These cases come from the check before this one."""

import unittest

from test_check_case import Case

HANDLER = """
local remote = game.ReplicatedStorage.Remote
remote.OnServerEvent:Connect(function(player, payload)
    local data = profiles[player]
    %s
end)
"""
HELPERS = """
local function typed(n) local m: number = math.floor(n) return m end
local function added(n) local t = 0 t += n return t end
local function second(n) return true, n end
local function once(n) return n end
local function twice(n) return once(n) end
local function ranged(v) if type(v) ~= 'number' or v < 1 then return nil end return math.floor(v) end
local PRICES = { sword = 5 }
local function price(id) return PRICES[id] or 0 end
local function roll(count) local made = count * 1 return { entries = made, salvaged = made * 3 } end
"""
BUMP = """
local function bump(data, amount, isSet)
    {first}
    if isSet then
        data.coins = math.max(data.coins, amount)
    else
        data.coins += amount
    end
    {last}
end
"""
WORLD = """local world = payload.world
    if world < 1 or world > data.highestWorld then return end
    """
STORE = 'local store = game:GetService("DataStoreService"):GetDataStore("x")\n'
MARKET = 'local market = game:GetService("MarketplaceService")\n'
RETRY = "local function retry(fn) local ok = pcall(fn) return ok end\n"
RECEIPT = STORE + MARKET + RETRY + """market.ProcessReceipt = function(info)
    %s
    return Enum.ProductPurchaseDecision.PurchaseGranted
end
"""
GIVE = "profiles[info.PlayerId].coins += 100\n    "
SET = "pcall(function() store:SetAsync(info.PurchaseId, true) end)"
LATER = "return Enum.ProductPurchaseDecision.NotProcessedYet"


class Old(Case):
    def server(self, text: str, **more):
        """A game with nothing but this on the server."""
        return self.folder({"src/server/main.server.luau": text,
                            **{f"src/server/{name}.luau": code for name, code in more.items()}})

    def catches(self, words: str, text: str) -> None:
        self.finds(words, self.server(text))

    def quiet(self, text: str, **more) -> None:
        self.quiet_folder(self.server(text, **more))

    def test_amounts_the_device_sent(self):
        for body in (
                "data.coins += payload.amount",
                "if payload.amount > 0 then data.coins += payload.amount end",
                "data.coins = math.max(data.coins, payload.amount)",
                "print(`reached the end`)\n    data.coins += payload.amount",
                "if payload.amount < 0 then return end\n    data.coins = data.coins + payload.amount - 1",
                "if payload.amount < 0 then return end\n    data.coins = if data.vip then data.coins - 1 else payload.amount",
                "data.coins += typed(payload.amount)", "data.coins += added(payload.amount)",
                "data.coins += twice(payload.amount)", "local ok, got = second(payload.amount)\n    data.coins += got",
                "local result = roll(payload.count)\n    data.coins += result.salvaged"):
            with self.subTest(body=body):
                self.catches("added to coins", HELPERS + HANDLER % body)

    def test_amounts_the_server_checked(self):
        for body in (
                WORLD + "data.questCoins = math.max(data.questCoins, world)",
                "if payload.amount < 0 then return end\n    data.coins = math.max(0, data.coins - payload.amount)",
                "if payload.amount < 0 or data.coins < payload.amount then return end\n    data.coins -= payload.amount",
                "if data.done then return end\n    data.done = true\n    data.coins += price(payload.id)",
                "local amount = ranged(payload.amount)\n    if not amount or data.gems < amount then return end\n"
                "    data.gems -= amount",
                "local count = payload.count\n    if count < 1 or count > 10 or data.tickets < count then return end\n"
                "    data.tickets -= count\n    data.coins += roll(count).salvaged"):
            with self.subTest(body=body):
                self.quiet(HELPERS + HANDLER % body)

    def test_a_way_the_code_never_takes(self):
        call = HANDLER % (WORLD + "bump(data, world, %s)")
        self.quiet(BUMP.format(first="", last="") + call % "true")
        self.quiet(BUMP.format(first="", last="print(isSet)") + call % "true")
        for flag, first in (("false", ""), ("data.isSet", ""), ("true", "local isSet: boolean = data.vip"),
                            ("true", "local isSet, why = data.vip, 1")):
            with self.subTest(flag=flag, first=first):
                self.catches("added to coins", BUMP.format(first=first, last="") + call % flag)

    def test_saves_that_can_fail(self):
        save = "local function save(id, v) store:SetAsync(id, v) end\n"
        self.catches("Nothing catches it", STORE + save + "save(1, 2)\n")
        self.catches("Nothing catches it", STORE + save + "pcall(save, 1, 2)\ngame.Players.PlayerRemoving:Connect(save)\n")
        self.quiet(STORE + RETRY + "local function save(id, v)\n    retry(function()\n        "
                   "store:UpdateAsync(id, function() return v end)\n        return true\n    end)\nend\nsave(1, 2)\n")

    def test_receipts_before_it_is_saved(self):
        for body in (GIVE, f"local ok = {SET}\n    {GIVE}", f"local ok = {SET}\n    if not ok then warn('no') end",
                     f"{GIVE}if info.PlayerId > 0 then\n        local ok = {SET}\n        if not ok then {LATER} end\n    end"):
            with self.subTest(body=body):
                self.catches("before what they bought is saved", RECEIPT % body)

    def test_receipts_after_it_is_saved(self):
        for body in (f"{GIVE}local ok = {SET}\n    if not ok then {LATER} end",
                     f"local ok = {SET}\n    assert(ok, 'save failed')",
                     f"local ok: boolean = {SET}\n    if not ok then {LATER} end",
                     "local ok = retry(function() return store:UpdateAsync(info.PurchaseId, function() return true end) "
                     f"end)\n    if not ok then {LATER} end"):
            with self.subTest(body=body):
                self.quiet(RECEIPT % body)
        self.quiet(STORE + MARKET + f"""
local function record(id)
    local ok = pcall(store.UpdateAsync, store, id, function() return true end)
    return ok
end
market.ProcessReceipt = function(info)
    if info.ProductId == 1 and record(info.PurchaseId) then
        return Enum.ProductPurchaseDecision.PurchaseGranted
    end
    {LATER}
end
""")

    def test_two_receipts(self):
        one = f"market.ProcessReceipt = function(info) {LATER} end\n"
        self.catches("ProcessReceipt is set twice", MARKET + one + one)

    def test_a_pass_that_was_only_tried(self):
        bought = MARKET + """%s
market.PromptGamePassPurchaseFinished:Connect(function(player, id, bought)
    %s then profiles[player].ownedGamePasses[id] = true end
end)
"""
        self.catches("keeps a pass", bought % ("", "if bought"))
        self.quiet(bought % ("", "local info = market:GetPassOwnershipAsync(player, id)\n    if bought and info.Owned"))
        self.quiet(bought % ("""local function status(player, id)
    local ok, info = pcall(function() return market:GetPassOwnershipAsync(player, id) end)
    return info
end""", "local info = status(player, id)\n    if bought and info.Owned"))
        self.quiet(bought % ("local PassCheck = require(script.Parent.PassCheck)",
                             "local active, owned = PassCheck(market, player, id)\n    if owned"),
                   PassCheck="""return function(marketplace, player, passId)
    local ok, info = pcall(function() return marketplace:GetPassOwnershipAsync(player, passId) end)
    return info.Active, info.Owned
end
""")

    def test_nothing_to_look_at_is_not_a_pass(self):
        self.finds("There is no code here", self.folder({"README.md": "empty"}))


if __name__ == "__main__":
    unittest.main()
