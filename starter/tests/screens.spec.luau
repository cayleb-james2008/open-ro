--!nonstrict
-- What a game shows fits every device in every theme.
local Stage = require("./Stage")
local World = require("./World")
local check = require("./check")("screens")

local open, full = Stage.open, Stage.full

do -- a new game: a settings button and nothing else
	for device in World.devices do
		local world, person = open(device)
		local buttons = {}
		for _, object in person.gui:GetDescendants() do
			if object:IsA("GuiButton") and person.visible(object) then
				table.insert(buttons, object.Name)
			end
		end
		check.same(table.concat(buttons, " "), "Settings", `{device}: a new game has only a settings button`)
		local size = person.find("Hud.Buttons.Settings").AbsoluteSize
		check.that(size.X <= 4 * size.Y and size.Y >= 44, `{device}: it is as wide as its words, not {size}`)
		check.screen(person, `{device}: a new game`)
		person.press("Hud.Buttons.Settings")
		world.step(0.5)
		check.that(person.visible("Menus.Settings.Music.More"), `{device}: the settings open`)
		check.screen(person, `{device}: the settings`)
		check.quiet(world, `{device}: a new game`)
	end
end

local STRIP =
	{ "Numbers.coin", "Numbers.gem", "Buttons.Shop", "Buttons.Settings", "Buttons.Quests", "Buttons.Petsandfriends" }

-- Every number and menu button is in Roblox's strip, right of Roblox's own buttons.
local function inStrip(person, where)
	local layer = person.gui.Hud
	local at, size = layer.AbsolutePosition, layer.AbsoluteSize
	for _, name in STRIP do
		local one = person.find(`Hud.{name}`)
		local from, to = one.AbsolutePosition, one.AbsolutePosition + one.AbsoluteSize
		local inside = from.X >= at.X and to.X <= at.X + size.X and from.Y >= at.Y and to.Y <= at.Y + size.Y
		check.that(inside, `{where}: {name} is in the strip`)
	end
end

local function tour(device, theme)
	local world, person = open(device, { theme = theme, build = full })
	local where = `{device}, {theme}`
	world.step(1)
	check.screen(person, `{where}: everything at once`)
	inStrip(person, where)
	for _, name in { "Petsandfriends", "Quests", "Shop" } do
		person.press(`Hud.Buttons.{name}`)
		world.step(0.5)
		check.screen(person, `{where}: the menu {name}`)
	end
	person.press("Menus.Shop.Close")
	check.quiet(world, where)
end
for device in World.devices do
	tour(device, "bubble")
end
for _, theme in { "jungle", "space", "spooky", "blocks" } do
	tour("small", theme)
	tour("computer", theme)
end

do -- Roblox's own buttons take more room, as with voice chat: the numbers go below the strip
	for _, device in { "phone", "small" } do
		local world, person = open(device, { build = full })
		person.device.strip = 300
		person.resize(person.device[1], person.device[2])
		check.screen(person, `{device}: many buttons of Roblox`)
		check.that(person.find("Hud.Numbers.coin").AbsolutePosition.Y >= 0, `{device}: the numbers make room`)
		check.quiet(world, `{device}: many buttons of Roblox`)
	end
end

do -- the window gets another size
	local world, person = open("computer", { build = full })
	for _, size in { { 1024, 600 }, { 2560, 1440 }, { 1280, 1024 } } do
		person.resize(size[1], size[2])
		world.step(0.5)
		check.screen(person, `a window of {size[1]} by {size[2]}`)
		person.press("Hud.Buttons.Quests")
		world.step(0.5)
		check.screen(person, `a menu in a window of {size[1]} by {size[2]}`)
		person.press("Menus.Quests.Close")
	end
end

return check.finish()
