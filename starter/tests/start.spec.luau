--!nonstrict
-- This game as it is, with its own rules, screens and config: it starts without a mistake, fits the screen, and keeps
-- what players have. The other files test the core with small stand-in games, so they do not change with yours.
local World = require("./World")
local check = require("./check")("start")

local NAMES = " newSave fixSave view start joined left tick requests products passes "
local MINUTE = 60

for _, device in { "phone", "tablet", "computer", "tv" } do
	local world = World.new()
	local person = world.join(1001, { device = device })
	world.step(3)
	check.quiet(world, `{device}: the game starts`)
	check.that(world.session(person), `{device}: the player's save has loaded`)
	check.that(person.player.Character, `{device}: the player has a body`)
	check.screen(person, `{device}: the first thing a player sees`)
	person.press("Hud.Buttons.Settings")
	world.step(1)
	check.that(person.visible("Menus.Settings"), `{device}: the settings open`)
	person.press("Menus.Settings.Close")
	world.step(MINUTE)
	check.quiet(world, `{device}: a minute later`)
end

do -- two players, a server that closes, and the next visit
	local cloud = World.cloud()
	local world = World.new({ cloud = cloud })
	world.join(1001)
	world.join(1002, { device = "computer" })
	world.step(5)
	check.that(world.close(), "the server closes in time")
	check.quiet(world, "two players")
	for _, id in { 1001, 1002 } do
		check.that(world.saved(id), `player {id} is saved`)
	end

	local later = World.new({ cloud = cloud, start = world.time() + MINUTE })
	local person = later.join(1001)
	later.step(3)
	check.same(later.session(person).canSave, true, "fixSave can read what was saved")
	check.quiet(later, "the next visit")
end

do -- names in src/server/Game that the core does not know are misspelled
	for name in World.new().load("Game") do
		check.that(string.find(NAMES, ` {name} `, 1, true), `src/server/Game has "{name}", which nothing uses`)
	end
end

return check.finish()
