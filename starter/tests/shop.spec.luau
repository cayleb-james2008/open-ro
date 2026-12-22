--!nonstrict
-- The shop shows only what can really be bought, at the price Roblox asks from this player.
local World = require("./World")
local check = require("./check")("shop")

local ID = 1001
local IDS = { passes = { vip = 55, speed = 56 }, products = { coinPack = 11, luckyBox = 12, gone = 13 } }
local SHOP = {
	{ key = "vip", icon = "star", text = "Twice as many coins, for ever." },
	{ key = "speed", title = "Fast shoes" },
	{ key = "coinPack", title = "500 coins", icon = "coin" },
	{ key = "luckyBox", title = "Lucky box", random = true },
	{ key = "gone", title = "Old thing" },
	{ key = "later", title = "Not made yet" },
}

local function open(changes)
	changes = changes or {}
	local cloud = World.cloud()
	cloud.items = {
		[55] = { Name = "VIP", Description = "From Roblox", PriceInRobux = 199, IsForSale = true },
		[56] = { Name = "Speed", Description = "Run faster", PriceInRobux = 49, IsForSale = false },
		[11] = { Name = "Coins", Description = "Many coins", PriceInRobux = 25, IsForSale = false },
		[12] = { Name = "Box", Description = "Open it", PriceInRobux = 30 },
		[13] = { Name = "Old", Description = "" },
	}
	if changes.cloud then
		changes.cloud(cloud)
	end
	local function nothing() end
	local world = World.new({
		cloud = cloud,
		studio = changes.studio,
		ids = changes.ids or IDS,
		config = { shop = changes.shop or SHOP },
		rules = {
			newSave = function()
				return {}
			end,
			products = { coinPack = nothing, luckyBox = nothing, gone = nothing },
			passes = { "vip", "speed" },
		},
	})
	return world, world.join(ID, { device = changes.device })
end

local function shows(person, key)
	return person.visible(`Menus.Shop.Body.{key}`)
end

do -- what can be bought and what cannot
	local world, person = open()
	world.step(2)
	check.that(person.visible("Hud.Buttons.Shop"), "there is something to buy, so there is a button")
	person.press("Hud.Buttons.Shop")
	world.step(0.5)
	check.that(shows(person, "vip"), "a pass for sale is shown")
	check.that(shows(person, "coinPack"), "a product is shown, whatever Roblox says about IsForSale")
	check.that(shows(person, "luckyBox"), "something decided by luck is shown to who may buy it")
	check.that(not shows(person, "speed"), "a pass that is not for sale is hidden")
	check.that(not shows(person, "gone"), "something without a price is hidden")
	check.same(person.find("Menus.Shop.Body.later"), nil, "something without a number is not there at all")
	check.reads(person, "199 Robux", "the price comes from Roblox")
	check.reads(person, "VIP", "without a title it has its name from Roblox")
	check.reads(person, "Twice as many coins, for ever.", "the game's own words come first")
	check.reads(person, "Many coins", "without words it has those from Roblox")
	check.screen(person, "the shop")

	person.press("Menus.Shop.Body.vip.Buy")
	person.press("Menus.Shop.Body.coinPack.Buy")
	check.same(table.concat(person.prompted, ","), "55,11", "the buttons ask Roblox to sell the right things")

	world.payPass(person, 55)
	world.step(1)
	check.that(shows(person, "vip"), "a pass they own stays there")
	check.same(person.find("Menus.Shop.Body.vip.Buy").Interactable, false, "a pass they own cannot be bought again")
	check.that(string.find(person.words("Menus.Shop.Body.vip"), "Yours", 1, true), "it says that it is theirs")
	check.quiet(world, "the shop")
end

-- Nothing in the shop, and no button that leads to it.
local function empty(person, message)
	check.that(not person.visible("Hud.Buttons.Shop"), `{message}: no shop button`)
	for _, entry in SHOP do
		check.that(not shows(person, entry.key), `{message}: {entry.key} is hidden`)
	end
end

do -- the empty start of every game
	local world, person = open({ ids = { passes = {}, products = {} } })
	world.step(3)
	empty(person, "without numbers")
	local other, second = open({ shop = {} })
	other.step(3)
	empty(second, "without a list")
end

do -- nothing is sold when it could not be saved
	local world, person = open({
		cloud = function(cloud)
			cloud.down = true
		end,
	})
	world.step(3)
	empty(person, "while the save loads")
	world.step(30)
	empty(person, "without saving")

	local studio, tester = open({
		studio = true,
		cloud = function(cloud)
			cloud.closed = true
		end,
	})
	studio.step(5)
	empty(tester, "in Studio without saving")
end

do -- the save is taken by another server while the shop is open
	local world, person = open()
	world.step(2)
	person.press("Hud.Buttons.Shop")
	world.step(1)
	world.cloud.saves[`Players/User_{ID}`] = '{"lock":{"id":"another server","at":1900000000}}'
	world.step(45)
	empty(person, "after losing the save")
	check.that(not person.visible("Menus.Shop"), "the shop closes when nothing can be sold any more")
end

do -- luck is not for everybody
	local world, person = open({
		cloud = function(cloud)
			cloud.restricted[ID] = true
		end,
	})
	world.step(2)
	person.press("Hud.Buttons.Shop")
	world.step(0.5)
	check.that(not shows(person, "luckyBox"), "who may not buy things decided by luck does not see them")
	check.that(shows(person, "coinPack"), "who may not buy things decided by luck sees the rest")
end

do -- Roblox does not know the prices at first
	local world, person = open({
		cloud = function(cloud)
			cloud.marketDown = true
		end,
	})
	world.step(5)
	empty(person, "without prices")
	world.cloud.marketDown = false
	world.step(30)
	person.press("Hud.Buttons.Shop")
	world.step(0.5)
	check.that(shows(person, "coinPack"), "it is shown as soon as the price is known")
end

do -- on every device
	for device in World.devices do
		local world, person = open({ device = device })
		world.step(2)
		person.press("Hud.Buttons.Shop")
		world.step(0.6)
		check.screen(person, `the shop on a {device}`)
	end
end

return check.finish()
