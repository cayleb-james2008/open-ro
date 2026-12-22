--!nonstrict
-- A cheater can send anything. Only what the game asked for gets through, in the right form and not too often.
local World = require("./World")
local check = require("./check")("requests")

local ID = 1001
local asked = {}
local task -- the clock of the world that is open

local function note(name, answer, reason)
	return function(_, ...)
		table.insert(asked, name)
		asked[name] = { ... }
		return answer, reason
	end
end

local function open()
	table.clear(asked)
	local world = World.new({
		config = { messages = { notEnough = "You need more coins." } },
		rules = {
			newSave = function()
				return { coins = 0 }
			end,
			start = function(core)
				core.use("garden", {
					requests = { water = { args = { "integer" }, run = note("water", true) } },
				})
			end,
			requests = {
				buy = { args = { "string" }, run = note("buy", true) },
				count = { args = { "integer" }, run = note("count", true) },
				speed = { args = { "number" }, run = note("speed", true) },
				go = { args = { "Vector3" }, run = note("go", true) },
				use = { args = { "Instance" }, run = note("use", true) },
				say = { args = { "string", "boolean?" }, run = note("say", true) },
				nothing = { run = note("nothing", true) },
				poor = { run = note("poor", false, "notEnough") },
				lucky = { run = note("lucky", true, "You found a key!") },
				slowly = {
					every = 1,
					run = note("slowly", true),
				},
				broken = {
					run = function()
						error("oh no")
					end,
				},
				waits = {
					every = 0,
					run = function()
						table.insert(asked, "waits")
						task.wait(2)
						return true
					end,
				},
			},
		},
	})
	task = world.clock.task
	return world
end

local function count(name)
	local times = 0
	for _, one in ipairs(asked) do
		times += if one == name then 1 else 0
	end
	return times
end

-- Sends straight through the remote, as a cheater does.
local function sender(world, person)
	local remote = person.game:GetService("ReplicatedStorage"):FindFirstChild("Link"):FindFirstChild("Ask")
	return function(...)
		remote:FireServer(...)
		world.step(0.2)
	end
end

do -- the right form gets through
	local world = open()
	local person = world.join(ID)
	world.step(1)
	local vector = person.game:GetService("Workspace"):FindFirstChildOfClass("Terrain")
	person.ask("buy", "sword")
	person.ask("count", 3)
	person.ask("speed", 2.5)
	person.ask("say", "hello")
	person.ask("nothing")
	person.ask("water", 4)
	person.ask("use", vector)
	world.step(0.3)
	check.same(asked.buy and asked.buy[1], "sword", "a word arrives")
	check.same(asked.count and asked.count[1], 3, "a number arrives")
	check.same(asked.speed and asked.speed[1], 2.5, "a number with a fraction arrives")
	check.same(asked.say and asked.say[1], "hello", "what may be left out may be left out")
	check.same(count("nothing"), 1, "a request without anything arrives")
	check.same(asked.water and asked.water[1], 4, "a request of a part arrives")
	check.same(tostring(asked.use and asked.use[1]), "Terrain", "an object arrives as the server's own")
	check.quiet(world, "requests as they should be")
end

do -- every wrong form is dropped
	local world = open()
	local person = world.join(ID)
	world.step(1)
	local send = sender(world, person)
	local wrong = {
		{ "buy" },
		{ "buy", 5 },
		{ "buy", true },
		{ "buy", { "sword" } },
		{ "buy", "sword", "extra" },
		{ "buy", string.rep("a", 201) },
		{ "buy", "\255\254" },
		{ "count", 1.5 },
		{ "count", 0 / 0 },
		{ "count", math.huge },
		{ "count", 1e300 },
		{ "count", "3" },
		{ "speed", -math.huge },
		{ "speed", 0 / 0 },
		{ "go", "here" },
		{ "go", { X = 1, Y = 2, Z = 3 } },
		{ "use", "Terrain" },
		{ "say", "hello", "yes" },
		{ "nothing", 1 },
		{ "neverHeardOf", 1 },
		{ "newSave" },
		{ 7 },
		{ { "buy" }, "sword" },
		{ true },
		{},
	}
	for _, given in wrong do
		send(table.unpack(given))
	end
	check.same(#asked, 0, `nothing broken gets through, not "{asked[1]}"`)
	check.same(person.words(), "", "a cheater is not told what was wrong")
	person.ask("buy", "sword")
	world.step(0.3)
	check.same(#asked, 1, "after all that the right form still works")
	check.quiet(world, "broken requests")
end

do -- before the save is there nothing counts
	local world = open()
	world.cloud.slow = 3
	local person = world.join(ID)
	world.step(1)
	person.ask("nothing")
	world.step(1)
	check.same(#asked, 0, "nobody can ask before the game knows them")
end

do -- too often
	local world = open()
	local person = world.join(ID)
	world.step(1)
	for _ = 1, 10 do
		person.ask("slowly")
	end
	world.step(0.5)
	check.same(count("slowly"), 1, "`every` keeps a request from coming too often")
	world.step(1)
	person.ask("slowly")
	world.step(0.5)
	check.same(count("slowly"), 2, "after that time it works again")

	table.clear(asked)
	for _ = 1, 500 do
		person.ask("buy", "sword")
		person.ask("nothing")
		person.ask("count", 1)
	end
	person.ask("speed", 1)
	world.step(0.1)
	check.that(#asked <= 3, `1500 requests at once do almost nothing, not {#asked}`)
	check.same(count("speed"), 0, "who sends too much is not heard for a moment")
	world.step(3)
	person.ask("speed", 1)
	world.step(0.2)
	check.same(count("speed"), 1, "a few seconds later they are heard again")
	check.quiet(world, "too many requests")
end

do -- one at a time
	local world = open()
	local person = world.join(ID)
	world.step(1)
	for _ = 1, 5 do
		person.ask("waits")
		world.step(0.2)
	end
	check.same(count("waits"), 1, "a request that is still running does not run twice")
	world.step(2)
	person.ask("waits")
	world.step(0.2)
	check.same(count("waits"), 2, "it can run again when it is done")
end

do -- what the player reads
	local world = open()
	local person = world.join(ID)
	world.step(1)
	person.ask("poor")
	world.step(0.3)
	check.reads(person, "You need more coins.", "a reason is shown in the game's own words")
	person.ask("lucky")
	world.step(0.3)
	check.reads(person, "You found a key!", "a whole sentence is shown as it is")
	person.ask("broken")
	check.that(person.await("That did not work"), "a mistake in the game is not kept from the player")
	check.warned(world, "request broken stopped with a mistake", "the maker hears about it")
end

return check.finish()
