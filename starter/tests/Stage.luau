--!nonstrict
-- A stand-in game for looking at screens: empty, or with everything a real game might show at once.
local roblox = require("@lune/roblox")
local World = require("./World")

local Stage = {}

-- Returns the world, the player and core.ui. Options: theme, build(ui, core), calm.
function Stage.open(device, options)
	options = options or {}
	local ui
	local cloud = World.cloud()
	cloud.items[55] = { Name = "VIP", Description = "More of everything", PriceInRobux = 199, IsForSale = true }
	local world = World.new({
		cloud = cloud,
		config = { theme = options.theme, shop = if options.build then { { key = "vip", icon = "star" } } else {} },
		ids = { passes = { vip = 55 }, products = {} },
		rules = {
			passes = { "vip" },
			newSave = function()
				return {}
			end,
		},
		screens = {
			start = function(core)
				ui = core.ui
				if options.build then
					options.build(ui, core)
				end
			end,
		},
	})
	local person = world.join(1001, { device = device, calm = options.calm })
	world.step(1)
	return world, person, ui
end

function Stage.full(ui)
	local _, coins = ui.counter({ icon = "coin", value = 1250000 })
	ui.counter({ icon = "gem", value = 9999 })
	coins(9875000)
	ui.menu({
		title = "Pets and friends",
		icon = "heart",
		color = "bad",
		size = "large",
		build = function(body)
			local grid = ui.grid(body)
			for index, name in { "Cat", "Dog", "Tortoise", "Hippopotamus", "Owl", "Bear" } do
				local pet = ui.panel(grid, { name = name })
				ui.text(pet, { text = name, look = "title" })
				ui.icon(pet, { icon = "star", pixels = 52 })
				ui.button(pet, { text = "Equip", size = roblox.UDim2.new(1, 0, 0, 44), disabled = index == 2 })
			end
		end,
	})
	ui.menu({
		title = "Quests",
		icon = "check",
		color = "gold",
		build = function(body)
			for index = 1, 5 do
				local quest = ui.panel(body, { name = `Quest{index}` })
				ui.text(quest, { text = "Find ten blue flowers in the forest behind the old mill" })
				ui.bar(quest, { value = index, max = 5, text = `{index} of 5` })
			end
			ui.toggle(body, { text = "Show quests on the map" })
			ui.stepper(body, { text = "How many at once", value = 0.3 })
			ui.card(body, { icon = "gift", title = "A gift", text = "Come back tomorrow", button = { text = "Open" } })
		end,
	})
	local top = ui.panel(ui.place("top"), { name = "Quest" })
	ui.text(top, { text = "Find the golden key", look = "title", align = "center" })
	ui.bar(top, { value = 1, max = 3, text = "1 of 3" })
	ui.button(ui.place("left"), { text = "Daily gift", icon = "gift" })
	ui.text(ui.place("right"), { text = "Wave 7", look = "title", align = "right" })
	ui.button(ui.place("bottom"), { text = "Open the door", icon = "lock" })
	ui.toast("Welcome back!")
	ui.toast("You do not have enough coins for that yet, but you are getting closer.", { color = "bad" })
end

return Stage
