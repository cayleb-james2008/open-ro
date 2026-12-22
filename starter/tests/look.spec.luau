--!nonstrict
-- The light, the colors and the ground a new game starts on.
local World = require("./World")
local check = require("./check")("look")

local function open(config)
	local core, server
	local world = World.new({
		config = config,
		rules = {
			newSave = function()
				return {}
			end,
			start = function(given)
				server = given
			end,
		},
		screens = {
			start = function(given)
				core = given
			end,
		},
	})
	local person = world.join(1001)
	world.step(1)
	return world, person, core, server
end

do -- every mood, for everybody and for one player
	local world, person, core, server = open({ look = "sunny" })
	local lighting = person.game:GetService("Lighting")
	local names, seen = server.look.names, {}
	check.that(#names >= 6, "there are at least six moods")
	check.same(core.look.now, "sunny", "GameConfig.look is the first mood")
	for _, name in names do
		server.look.set(name)
		world.step(0.2)
		check.same(core.look.now, name, `{name}: everybody gets it`)
		local air = lighting:FindFirstChildOfClass("Atmosphere")
		local key = `{lighting.ClockTime} {lighting.Ambient} {air and air.Color}`
		check.that(not seen[key], `{name} looks different from {seen[key]}`)
		seen[key] = name
	end
	core.look.set("sunny")
	world.step(0.2)
	local noon = lighting.ClockTime
	server.look.set("night", 2)
	world.step(1)
	check.that(lighting.ClockTime ~= noon, "a mood can fade in")
	world.step(2)
	local slowly = lighting.ClockTime
	core.look.set("sunny")
	core.look.set("night")
	check.same(lighting.ClockTime, slowly, "after fading it is the same as at once")
	for _, class in { "Atmosphere", "Sky", "BloomEffect", "ColorCorrectionEffect", "SunRaysEffect" } do
		local count = 0
		for _, child in lighting:GetChildren() do
			count += if child.ClassName == class then 1 else 0
		end
		check.that(count <= 1, `there is never more than one {class}`)
	end
	local ran, problem = pcall(server.look.set, "sunnny")
	check.that(
		not ran and string.find(tostring(problem), "underwater", 1, true),
		"a wrong name says which ones there are"
	)
	check.quiet(world, "moods")
end

do -- the look made in Studio stays
	local world, person = open({ look = false })
	check.same(person.game:GetService("Lighting"):FindFirstChildOfClass("Sky"), nil, "look = false changes nothing")
	check.quiet(world, "look = false")
end

do -- words can be read in every theme
	local world, person, core = open()
	local Theme = person.load("Core.Ui.Theme")
	check.that(#core.ui.themes >= 5, "there are at least five themes")
	local roles
	for _, name in core.ui.themes do
		core.ui.setTheme(name)
		local colors, count = Theme.now.colors, 0
		for _ in colors do
			count += 1
		end
		roles = roles or count
		check.same(count, roles, `{name} has every color`)
		for _, ground in { "panel", "panelLow" } do
			for _, ink in { "ink", "soft" } do
				local much = Theme.contrast(colors[ink], colors[ground])
				check.that(much >= 4.5, `{name}: {ink} on {ground} is hard to read: {much}`)
			end
		end
		for _, ground in { "main", "good", "bad", "gold", "sky", "plain", "pill" } do
			local ink, edge = Theme.words(ground)
			local much = Theme.contrast(ink, edge or colors[ground])
			check.that(much >= 4.5, `{name}: words on {ground} are hard to read: {much}`)
		end
		local ink, edge = Theme.words("world")
		check.that(Theme.contrast(ink, edge) >= 7, `{name}: words over the world are hard to read`)
	end
	check.quiet(world, "themes")

	local wrong = open({ theme = "bubbel" })
	check.warned(wrong, "bubble", "a theme with a wrong name is reported")
end

-- What the ground looks like after the start. put(world, workspace) runs before it, build(world, workspace) in `start`.
local function ground(put, build)
	local world, workspace
	world = World.new({
		before = function(given)
			world, workspace = given, given.game:GetService("Workspace")
			world.terrain.filled = 0
			if put then
				put(world, workspace)
			end
		end,
		rules = {
			newSave = function()
				return {}
			end,
			start = function()
				if build then
					build(world, workspace)
				end
			end,
		},
	})
	return world, workspace:FindFirstChildWhichIsA("SpawnLocation", true), workspace:FindFirstChild("Field")
end

local function map(spawn)
	return function(world, workspace)
		local model = world.objects.new("Model", workspace)
		model.Name = "Map"
		if spawn then
			world.objects.new("SpawnLocation", model).Name = "Start"
		end
	end
end

do -- a new game has a field and a place to arrive
	local world, spawn, field = ground()
	check.that(world.terrain.filled > 1000, "a new game has a field of grass")
	check.that(spawn and field, "a new game has a place to arrive")
	check.that(spawn and math.abs(spawn.CFrame.Position.Y) < 1, "it lies on the ground")
	check.quiet(world, "a new field")
end

do -- a world from Studio, or made in `start`
	for name, given in { ["kept from Studio"] = { put = map(true) }, ["made in start"] = { build = map(true) } } do
		local world, spawn, field = ground(given.put, given.build)
		check.same(world.terrain.filled, 0, `a map {name}: no grass is laid over it`)
		check.same(field, nil, `a map {name}: the field stands aside`)
		check.same(spawn.Name, "Start", `a map {name}: players arrive where it says`)
		check.quiet(world, `a map {name}`)
	end
	local world, spawn = ground(map(false))
	check.same(spawn, nil, "a map without a place to arrive gets none that may be wrong")
	check.warned(world, "Map has no SpawnLocation", "but the maker is told")

	local hills, arrive = ground(function(given)
		given.terrain.filled = 5000
	end)
	check.same(hills.terrain.filled, 5000, "terrain from Studio stays as it is")
	check.that(arrive, "terrain from Studio without a place to arrive gets one")
end

return check.finish()
