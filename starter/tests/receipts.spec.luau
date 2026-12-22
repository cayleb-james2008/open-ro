--!nonstrict
-- Somebody pays: they get it once. Not twice, and never not at all, whatever happens in between.
local World = require("./World")
local check = require("./check")("receipts")

local ID, OTHER = 1001, 1002
local COINS, BROKEN, UNKNOWN = 11, 12, 13

local function open(cloud, start)
	local events = {}
	local rules = {
		newSave = function()
			return { coins = 0 }
		end,
		start = function(core)
			core.on("bought", function(session, key)
				table.insert(events, `{session.id} {key}`)
			end)
		end,
		products = {
			coinPack = function(session)
				session.save.coins += 100
			end,
			broken = function(session)
				session.save.coins += 5000
				error("oh no")
			end,
		},
	}
	local ids = { passes = {}, products = { coinPack = COINS, broken = BROKEN } }
	local world = World.new({ rules = rules, ids = ids, cloud = cloud, start = start })
	world.events = events
	return world
end

local function coins(world, person)
	return world.session(person).save.coins
end

do -- the usual way
	local world = open()
	local person = world.join(ID)
	world.step(1)
	local payment = world.pay(person, COINS)
	world.step(1)
	check.same(coins(world, person), 100, "they get what they paid for")
	check.that(payment.done, "Roblox hears that it was given")
	check.same(world.saved(ID).save.coins, 100, "it is saved before Roblox hears that")
	check.same(table.concat(world.events, ","), "1001 coinPack", "the game is told what was bought")
	check.reads(person, "Thank you", "they are thanked")

	world.deliver(payment)
	world.step(1)
	check.same(coins(world, person), 100, "the same payment again gives nothing twice")
	world.pay(person, COINS)
	world.step(1)
	check.same(coins(world, person), 200, "a second payment counts")
	check.quiet(world, "buying")
end

do -- Roblox asks twice at the same moment
	local world = open()
	world.cloud.slow = 2
	local person = world.join(ID)
	world.step(5)
	local payment = world.pay(person, COINS)
	world.deliver(payment)
	world.step(10)
	check.same(coins(world, person), 100, "asking twice at once gives it once")
	check.that(payment.done, "asking twice at once ends well")
end

do -- the server vanishes after giving, before saving
	local first = open()
	local person = first.join(ID)
	first.step(1)
	first.cloud.slow = 5
	local payment = first.pay(person, COINS)
	first.step(1)
	check.same(coins(first, person), 100, "it is given at once")
	check.that(not payment.done, "but not reported before it is saved")
	first.crash()
	first.cloud.slow = 0.1

	local second = open(first.cloud, first.time() + 200)
	local there = second.join(ID)
	second.step(3)
	check.same(coins(second, there), 100, "after a crash it is given on the next visit")
	check.that(payment.done, "after a crash it is reported on the next visit")
end

do -- the server vanishes after saving, before Roblox hears about it
	local first = open()
	local person = first.join(ID)
	first.step(1)
	local payment = first.pay(person, COINS)
	first.step(1)
	first.crash()
	payment.done = false

	local second = open(first.cloud, first.time() + 200)
	local there = second.join(ID)
	second.step(3)
	check.same(coins(second, there), 100, "what was saved already is not given again")
	check.that(payment.done, "Roblox hears it in the end")
end

do -- they leave in the middle of it
	for _, moment in { 0, 0.5, 2.5 } do
		local world = open()
		world.cloud.slow = 1
		local person = world.join(ID)
		world.step(5)
		local payment = world.pay(person, COINS)
		world.step(moment)
		world.leave(person)
		world.step(20)
		local again = world.join(ID)
		world.step(20)
		check.same(coins(world, again), 100, `leaving {moment} seconds after paying: given once`)
		check.that(payment.done, `leaving {moment} seconds after paying: reported`)
	end
end

do -- they paid before their save was there
	local world = open()
	world.cloud.slow = 3
	local person = world.join(ID)
	local payment = world.pay(person, COINS)
	world.step(1)
	check.that(not payment.done, "nothing is given while the save loads")
	world.step(20)
	check.same(coins(world, person), 100, "it is given when the save is there")
	check.that(payment.done, "and reported")
end

do -- saving does not work
	local world = open()
	world.cloud.down = true
	local person = world.join(ID)
	world.step(30)
	local payment = world.pay(person, COINS)
	world.step(5)
	check.same(coins(world, person), 0, "without saving nothing is given")
	check.that(not payment.done, "without saving nothing is reported, so the payment is not lost")
	world.leave(person)
	world.cloud.down = false
	world.step(5)
	local again = world.join(ID)
	world.step(3)
	check.same(coins(world, again), 100, "it is given when saving works again")
	check.that(payment.done, "it is reported when saving works again")
end

do -- the data store stops just when it is needed
	local world = open()
	local person = world.join(ID)
	world.step(1)
	world.cloud.down = true
	local payment = world.pay(person, COINS)
	world.step(60)
	check.that(not payment.done, "a payment is not reported while it cannot be saved")
	world.cloud.down = false
	world.step(30)
	check.same(coins(world, person), 100, "it is given once although saving took many tries")
	check.that(payment.done, "it is reported as soon as it is saved")
end

do -- the game's own function stops halfway
	local world = open()
	local person = world.join(ID)
	world.step(1)
	world.session(person).save.coins = 7
	local payment = world.pay(person, BROKEN)
	world.step(1)
	check.same(coins(world, person), 7, "a mistake while giving leaves nothing half done")
	check.that(not payment.done, "a mistake while giving does not take the money")
	check.same(#world.events, 0, "the game is not told of a purchase that failed")
	check.warned(world, "product broken stopped with a mistake", "the maker hears about it")
end

do -- nobody wrote down what this product gives
	local world = open()
	local person = world.join(ID)
	world.step(1)
	local payment = world.pay(person, UNKNOWN)
	world.step(1)
	check.that(not payment.done, "a product nobody knows does not take the money")
	check.warned(world, "does not say what they get", "the maker hears which one it was")
end

do -- the payment of somebody who is not here
	local world = open()
	local person = world.join(ID)
	world.step(1)
	local payment = world.pay({ id = OTHER }, COINS)
	world.step(5)
	check.same(coins(world, person), 0, "nobody else gets it")
	check.that(not payment.done, "it waits for the one who paid")
	local other = world.join(OTHER)
	world.step(3)
	check.same(coins(world, other), 100, "they get it when they come")
end

return check.finish()
