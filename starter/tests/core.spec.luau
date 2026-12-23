--!nonstrict
-- What the server's core does for the game: events, parts, the view, the clock, and the numbers for Roblox's pages.
local roblox = require("@lune/roblox")
local World = require("./World")
local check = require("./check")("core")

local ID = 1001

-- Returns the world, `core`, and a list the game writes into.
local function open(rules, options)
	local log, core = {}, nil
	local start = rules.start
	rules.newSave = rules.newSave or function()
		return { coins = 0 }
	end
	function rules.start(given)
		core = given
		if start then
			start(given, log)
		end
	end
	options = options or {}
	options.rules = rules
	local world = World.new(options)
	return world, core, log
end

local function logged(world, name)
	local found = {}
	for _, one in world.cloud.logged do
		if one.name == name then
			table.insert(found, one)
		end
	end
	return found
end

do -- events, in the order they happen
	local world, core, log = open({
		start = function(core, log)
			for _, name in { "joined", "left", "died", "earned" } do
				core.on(name, function(session, ...)
					table.insert(log, table.concat({ name, session.id, ... }, " "))
				end)
			end
		end,
	})
	local person = world.join(ID)
	world.step(1)
	core.fire("earned", world.session(person), "coins", 5, "coin on the ground")
	person.player.Character:FindFirstChildOfClass("Humanoid").Health = 0
	world.step(6)
	person.player.Character:FindFirstChildOfClass("Humanoid").Health = 0
	world.step(1)
	world.leave(person)
	world.step(1)
	check.same(
		table.concat(log, ", "),
		"joined 1001, earned 1001 coins 5 coin on the ground, died 1001, died 1001, left 1001",
		"the game hears what happens, also about a new body"
	)
	check.quiet(world, "events")
end

do -- a part has its own requests, view and clock
	local ticks, asked = 0, 0
	local world, core = open({
		view = function(session)
			return { coins = session.save.coins }
		end,
	})
	core.use("pets", {
		requests = {
			feed = {
				run = function()
					asked += 1
					return false, "notHungry"
				end,
			},
		},
		view = function(session)
			return { fed = asked, of = session.id }
		end,
		tick = function(seconds)
			ticks += seconds
		end,
	})
	local ran, problem = pcall(core.use, "pets", {})
	check.that(not ran and string.find(problem, "twice", 1, true), "the same part twice is a mistake that is told")
	local person = world.join(ID)
	world.step(1)
	check.same(person.view().coins, 0, "the game's own part of the view is there")
	check.same(person.view().pets.of, ID, "a part has its corner of the view under its name")
	person.ask("feed")
	world.step(0.5)
	check.same(asked, 1, "a part gets its requests")
	check.reads(person, "Not hungry", "its answer can be read without a sentence in the config")
	local before = ticks
	world.step(10)
	check.that(math.abs(ticks - before - 10) < 0.2, `the clock of a part runs evenly: {ticks - before} seconds in 10`)
	check.quiet(world, "a part")
end

do -- many changes are one message
	local sent = 0
	local world, core = open({
		view = function()
			sent += 1
			return { list = { 1, 2, 3 } }
		end,
	})
	local person = world.join(ID)
	world.step(1)
	sent = 0
	for _ = 1, 1000 do
		core.changed(world.session(person))
	end
	world.step(1)
	check.that(sent >= 1 and sent <= 2, `a thousand changes at once are sent together, not {sent} times`)
	check.same(#person.view().list, 3, "lists arrive as lists")
end

do -- near
	local world, core = open({})
	local person = world.join(ID)
	world.step(1)
	local session, part = world.session(person), world.objects.new("Part", world.game:GetService("Workspace"))
	part.CFrame = roblox.CFrame.new(0, 3, 12)
	check.same(core.near(session, part, 15), true, "close enough to a part")
	check.same(core.near(session, part, 5), false, "too far from a part")
	check.same(core.near(session, roblox.Vector3.new(0, 3, 0), 5), true, "close enough to a position")
	person.player.Character:FindFirstChildOfClass("Humanoid").Health = 0
	check.same(core.near(session, part, 15), false, "who is dead is near nothing")
	person.player.Character:Destroy()
	check.same(core.near(session, part, 15), false, "who has no body is near nothing")
end

do -- a world that takes its time
	local world
	world = World.new({
		before = function(given)
			world = given
		end,
		rules = {
			newSave = function()
				return {}
			end,
			start = function()
				world.clock.task.wait(3)
				world.built = true
			end,
		},
	})
	local person = world.join(ID)
	world.step(1)
	check.same(person.player.Character, nil, "nobody falls through a world that is not there yet")
	world.step(4)
	check.that(world.built and person.player.Character, "they get a body when it is ready")
	check.quiet(world, "a slow start")

	local stuck
	stuck = World.new({
		before = function(given)
			stuck = given
		end,
		rules = {
			newSave = function()
				return {}
			end,
			start = function()
				while true do
					stuck.clock.task.wait(1)
				end
			end,
		},
	})
	local waiting = stuck.join(ID)
	stuck.step(12)
	check.that(waiting.player.Character and stuck.session(waiting), "a start that never ends keeps nobody out for ever")
	check.warned(stuck, "Put loops in task.spawn", "the maker is told what to do about it")
end

do -- first steps, money and everything else
	local config = { steps = { "firstCoin", "firstPet" }, currencies = { "coins" } }
	local world, core = open({}, { config = config })
	local person = world.join(ID)
	world.step(1)
	local session = world.session(person)
	for _ = 1, 3 do
		core.log("firstCoin", session)
	end
	core.log("firstPet", session)
	local steps = logged(world, "step")
	check.same(#steps, 2, "a first step counts once")
	check.same(`{steps[1][1]} {steps[1][2]}`, "1 firstCoin", "it is counted with its place in the list")
	for _ = 1, 40 do
		session.save.coins += 5
		core.fire("earned", session, "coins", 5, "Gameplay")
	end
	core.fire("spent", session, "coins", 50, "Shop")
	core.fire("earned", session, "wood", 9, "Gameplay")
	check.same(#logged(world, "money"), 0, "small amounts are collected first")
	world.step(61)
	local money = logged(world, "money")
	check.same(#money, 2, "a minute later they are sent together")
	local amounts = { [money[1][3]] = tostring(money[1][1]), [money[2][3]] = tostring(money[2][1]) }
	check.same(amounts[200], "Enum.AnalyticsEconomyFlowType.Source", "what came in is counted")
	check.same(amounts[50], "Enum.AnalyticsEconomyFlowType.Sink", "what went out is counted")
	core.log("coins", session, { change = -20, item = "red hat" })
	world.leave(person)
	world.step(1)
	check.same(logged(world, "money")[3][3], 20, "leaving sends what is left")
	local again = world.join(ID)
	world.step(1)
	core.log("firstCoin", world.session(again))
	core.log("wave", world.session(again), 7)
	check.same(#logged(world, "step"), 2, "a first step never counts again, also on the next visit")
	check.same(logged(world, "custom")[1][2], 7, "anything else is counted by its name")
	check.quiet(world, "numbers")

	local studio, tester = open({}, { studio = true, config = config })
	local somebody = studio.join(ID)
	studio.step(1)
	tester.log("firstCoin", studio.session(somebody))
	check.same(#studio.cloud.logged, 0, "a test in Studio is not counted")
end

return check.finish()
