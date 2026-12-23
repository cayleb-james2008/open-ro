--!nonstrict
-- Progress is kept: from visit to visit, from server to server, and when a server vanishes.
local World = require("./World")
local check = require("./check")("saves")

local ID = 1001

local function open(cloud, start, changes)
	local rules = {
		newSave = function()
			return { version = 2, coins = 0, pets = {} }
		end,
		fixSave = function(save)
			if save.version == 1 then
				save.coins, save.gold, save.version = save.gold, nil, 2
			end
			return save
		end,
		view = function(session)
			return { coins = session.save.coins }
		end,
	}
	for key, value in changes or {} do
		rules[key] = value
	end
	return World.new({ rules = rules, cloud = cloud, start = start })
end

local function coins(id)
	return function(world)
		local saved = world.saved(id or ID)
		return saved and saved.save.coins
	end
end
local savedCoins = coins()

do -- a first visit, and coming back
	local world = open()
	local person = world.join(ID)
	check.that(world.session(person) == nil, "nobody plays before the save is there")
	world.step(1)
	local session = world.session(person)
	check.same(session.save.coins, 0, "a new player starts with newSave")
	session.save.coins = 5
	table.insert(session.save.pets, "cat")
	world.leave(person)
	world.step(1)
	check.same(savedCoins(world), 5, "leaving saves")
	check.that(world.saved(ID).lock == nil, "leaving gives the save free")

	local again = world.join(ID)
	world.step(1)
	check.same(world.session(again).save.coins, 5, "coming back finds the coins")
	check.same(world.session(again).save.pets[1], "cat", "coming back finds the pets")
	check.same(again.view().coins, 5, "their screen knows it too")
	check.quiet(world, "a first visit and a second")
end

do -- the same player leaves and comes back at once
	local world = open()
	world.cloud.slow = 1.5
	local first = world.join(ID)
	world.step(4)
	world.session(first).save.coins = 8
	world.leave(first)
	local second = world.join(ID)
	world.step(12)
	check.same(world.session(second).save.coins, 8, "coming back at once waits for the last write")
	check.quiet(world, "coming back at once")
end

do -- from one server to the next, while the first still writes
	local first = open()
	first.cloud.slow = 2
	local person = first.join(ID)
	first.step(5)
	first.session(person).save.coins = 12
	local second = open(first.cloud, first.time())
	first.leave(person)
	local there = second.join(ID)
	for _ = 1, 40 do
		first.step(0.5)
		second.step(0.5)
	end
	check.same(second.session(there).save.coins, 12, "the next server gets what the last one wrote")
	check.quiet(first, "the server they left")
	check.quiet(second, "the server they came to")
end

do -- a server vanishes
	local first = open()
	local person = first.join(ID)
	first.step(5)
	first.session(person).save.coins = 10
	first.step(40)
	check.same(savedCoins(first), 10, "progress is written while they play")
	first.session(person).save.coins = 99
	first.step(5)
	first.crash()

	local second = open(first.cloud, first.time())
	local there = second.join(ID)
	second.step(1)
	check.that(second.session(there) == nil, "nobody gets a save that another server may still write")
	check.reads(there, "still being saved somewhere else", "the player is told why it takes so long")
	second.step(130)
	check.that(second.session(there), "after two minutes without a sign of life the save is free")
	check.same(second.session(there).save.coins, 10, "a crash loses less than a minute")
	check.quiet(second, "after a crash")
end

do -- an older save, and something new in newSave
	local world = open()
	world.cloud.saves[`Players/User_{ID}`] = '{"save":{"version":1,"gold":70}}'
	local person = world.join(ID)
	world.step(1)
	local save = world.session(person).save
	check.same(save.coins, 70, "fixSave turns the old save into a new one")
	check.same(save.gold, nil, "fixSave removes what is no longer used")
	check.same(type(save.pets), "table", "what is new in newSave reaches old players")
	world.leave(person)
	world.step(1)
	check.same(world.saved(ID).save.version, 2, "the repaired save is written")
	check.quiet(world, "an older save")
end

do -- Roblox closes the server with everybody on it
	local world = open()
	world.cloud.slow = 1
	local people = {}
	for id = 1, 10 do
		people[id] = world.join(id)
	end
	world.step(5)
	for id, person in people do
		world.session(person).save.coins = id * 3
	end
	check.that(world.close(), "everybody is saved before Roblox stops the server")
	local right = 0
	for id = 1, 10 do
		right += if coins(id)(world) == id * 3 and world.saved(id).lock == nil then 1 else 0
	end
	check.same(right, 10, "a server that closes saves everybody")
	check.quiet(world, "closing")
end

do -- they leave before the save has come
	local world = open()
	world.cloud.saves[`Players/User_{ID}`] = '{"save":{"version":2,"coins":44,"pets":["dog"]}}'
	world.cloud.slow = 2
	local person = world.join(ID)
	world.step(0.5)
	world.leave(person)
	world.step(10)
	local saved = world.saved(ID)
	check.same(saved.save.coins, 44, "leaving while it loads changes nothing")
	check.that(saved.lock == nil, "leaving while it loads gives the save free")
	check.quiet(world, "leaving while it loads")
end

do -- the last thing the game does for a player still counts
	local world = open(nil, nil, {
		left = function(session)
			session.save.coins += 1000
		end,
	})
	local person = world.join(ID)
	world.step(1)
	world.leave(person)
	world.step(1)
	check.same(savedCoins(world), 1000, "what `left` changes is saved")
end

do -- something that cannot be saved does not stop the rest
	local world = open()
	local person = world.join(ID)
	world.step(1)
	local save = world.session(person).save
	save.coins, save.level = 20, 3
	world.step(41)
	save.coins, save.level = 21, 0 / 0
	save.home = person.player
	world.leave(person)
	world.step(1)
	local saved = world.saved(ID).save
	check.same(saved.coins, 21, "the rest of the save is written")
	check.same(saved.level, 3, "a broken number stays as it was saved last")
	check.same(saved.home, nil, "something that is no number, word or table is left out")
	check.warned(world, "save.level cannot be saved", "the maker is told where the mistake is")
end

do -- a prepared save, for pictures of the middle and the end of the game. Only in Studio, and it is never written
	for _, studio in { true, false } do
		local rules = {
			newSave = function()
				return { coins = 0, level = 1 }
			end,
		}
		local world = World.new({ rules = rules, studio = studio })
		world.game:GetService("Workspace"):SetAttribute("OpenRoSave", '{"coins":9000}')
		local person = world.join(ID)
		world.step(1)
		local session = world.session(person)
		check.same(session.save.coins, if studio then 9000 else 0, "only Studio takes a prepared save")
		check.same(session.save.level, 1, "what it leaves out is as for a new player")
		session.save.coins = 9999
		world.leave(person)
		world.step(1)
		check.same(world.saved(ID) == nil, studio, "a prepared save is never written")
	end
end

return check.finish()
