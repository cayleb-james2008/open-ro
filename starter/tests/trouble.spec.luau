--!nonstrict
-- When saving goes wrong: everybody can still play, is told about it, and nothing that was there is lost.
local World = require("./World")
local check = require("./check")("trouble")

local ID = 1001
local PLACE = `Players/User_{ID}`
local GOOD = '{"save":{"coins":70}}'

local function open(cloud, start, changes, studio)
	local rules = {
		newSave = function()
			return { coins = 0 }
		end,
	}
	for key, value in changes or {} do
		rules[key] = value
	end
	return World.new({ rules = rules, cloud = cloud, start = start, studio = studio })
end

-- Somebody plays with 5 coins on a save that is not theirs to write, and leaves.
local function playAnyway(world, words, message)
	local person = world.join(ID)
	check.that(person.await(words, 40), `{message}: they are told`)
	local session = world.session(person)
	if not check.that(session, `{message}: they can play`) then
		return
	end
	check.same(session.canSave, false, `{message}: the game knows it is not saved`)
	check.same(person.load("Core.Link").own.canSave, false, `{message}: their screen knows it is not saved`)
	session.save.coins = 5
	world.step(50)
	world.leave(person)
	world.step(5)
end

do -- a save that is no save at all
	local world = open()
	world.cloud.saves[PLACE] = '"just words"'
	playAnyway(world, "It is safe", "a save that is no table")
	check.same(world.cloud.saves[PLACE], '"just words"', "what cannot be read is never written over")
	check.warned(world, "was left alone", "the maker hears about it")
end

do -- fixSave cannot make sense of it
	for message, fixSave in
		{
			["fixSave says no"] = function()
				return nil
			end,
			["fixSave stops with a mistake"] = function(save)
				return save.pets.first.name
			end,
		}
	do
		local world = open(nil, nil, { fixSave = fixSave })
		world.cloud.saves[PLACE] = GOOD
		playAnyway(world, "It is safe", message)
		check.same(world.cloud.saves[PLACE], GOOD, `{message}: the save stays as it was`)
		check.warned(world, "was left alone", `{message}: the maker hears about it`)
	end
end

do -- a mistake in newSave would lose everything, so the game does not even start
	local world = open(nil, nil, { newSave = false })
	check.that(string.find(world.mistakes[1] or "", "needs a newSave function", 1, true), "without newSave it says so")
end

do -- the data store does not answer at all
	local world = open()
	world.cloud.saves[PLACE], world.cloud.down = GOOD, true
	playAnyway(world, "could not be loaded", "the data store is down")
	world.cloud.down = false
	world.step(100)
	check.same(world.cloud.saves[PLACE], GOOD, "a save that could not be loaded is never written")
	check.warned(world, "could not be loaded", "the maker hears about it")

	local person = world.join(ID)
	world.step(1)
	check.same(world.session(person).save.coins, 70, "on the next visit everything is there")
end

do -- it answers again after a few seconds
	local world = open()
	world.cloud.saves[PLACE], world.cloud.down = GOOD, true
	local person = world.join(ID)
	world.step(4)
	world.cloud.down = false
	world.step(6)
	check.same(world.session(person).save.coins, 70, "a short failure while loading is waited out")

	world.session(person).save.coins = 71
	world.cloud.down = true
	world.leave(person)
	world.step(4)
	world.cloud.down = false
	world.step(6)
	check.same(world.saved(ID).save.coins, 71, "a short failure while leaving is waited out")
	check.quiet(world, "short failures")
end

do -- the write arrived, but the answer got lost
	local world = open()
	world.cloud.lost = 1
	local person = world.join(ID)
	world.step(3)
	check.that(
		world.session(person) and world.session(person).canSave,
		"a lost answer while loading is no second owner"
	)
	world.session(person).save.coins = 9
	world.cloud.lost = 1
	world.step(42)
	check.that(world.session(person).canSave, "a lost answer while saving is no second owner")
	world.cloud.lost = 1
	world.leave(person)
	world.step(5)
	check.same(world.saved(ID).save.coins, 9, "a lost answer loses nothing")
	check.quiet(world, "lost answers")
end

do -- a server hangs so long that another one takes the save, and then wakes up
	local first = open()
	local person = first.join(ID)
	first.step(1)
	first.session(person).save.coins = 10
	first.step(41)

	local second = open(first.cloud, first.time() + 200)
	local there = second.join(ID)
	second.step(2)
	check.same(second.session(there).save.coins, 10, "a save without a sign of life can be taken")
	second.session(there).save.coins = 50
	second.step(41)

	first.session(person).save.coins = 999
	first.step(41)
	check.same(first.saved(ID).save.coins, 50, "who lost the save does not write it any more")
	check.reads(person, "playing somewhere else", "who lost the save is told")
	first.leave(person)
	first.step(2)
	check.same(first.saved(ID).lock.id, second.session(there).mark, "leaving there does not give it free here")
	second.leave(there)
	second.step(2)
	check.same(second.saved(ID).save.coins, 50, "the visit that owns it goes on saving")
	check.quiet(first, "the server that hung")
	check.quiet(second, "the server that took over")
end

do -- Studio before the game may use the data store
	local world = open(nil, nil, nil, true)
	world.cloud.closed = true
	local person = world.join(ID)
	world.step(1)
	check.that(world.session(person), "in Studio nobody waits for a data store that is not there")
	check.reads(person, "Playing in Studio", "in Studio it says that nothing is saved")
	world.leave(person)
	world.step(1)
	check.that(world.close(), "a test in Studio stops at once")
	check.same(next(world.cloud.saves), nil, "nothing was written")
	check.quiet(world, "a test in Studio")
end

do -- a mistake in the game's own functions does not cost anybody their progress
	local world = open(nil, nil, {
		joined = function()
			error("oh no")
		end,
		left = function()
			error("oh no")
		end,
		tick = function()
			error("oh no")
		end,
		view = function()
			error("oh no")
		end,
	})
	local person = world.join(ID)
	world.step(2)
	world.session(person).save.coins = 31
	world.leave(person)
	world.step(1)
	check.same(world.saved(ID).save.coins, 31, "mistakes in joined, left, tick and view do not stop saving")
	check.same(#world.mistakes, 0, "each mistake is caught")
	check.that(#world.warnings > 3, "each mistake is reported")
end

return check.finish()
