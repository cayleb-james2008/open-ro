--!nonstrict
-- Passes: owned for good, on trial, given back, or claimed by somebody who cheats.
local World = require("./World")
local check = require("./check")("passes")

local ID, VIP = 1001, 55

local function open(cloud)
	local seen = {}
	local rules = {
		newSave = function()
			return {}
		end,
		start = function(core)
			core.on("pass", function(_, key, owned)
				table.insert(seen, `{key} {owned}`)
			end)
		end,
		joined = function(session)
			table.insert(seen, `joined {session.passes.vip == true}`)
		end,
		passes = { "vip" },
	}
	local world = World.new({ rules = rules, ids = { passes = { vip = VIP }, products = {} }, cloud = cloud })
	world.seen = seen
	return world
end

local function said(world)
	return table.concat(world.seen, ", ")
end

do -- bought long ago
	local cloud = World.cloud()
	cloud.passes[`{ID} {VIP}`] = true
	local world = open(cloud)
	local person = world.join(ID)
	world.step(1)
	check.same(said(world), "joined true", "a pass is known before the game starts for them")
	check.same(person.load("Core.Link").own.passes.vip, true, "their screen knows it too")
	check.quiet(world, "a pass from before")
end

do -- bought while playing
	local world = open()
	local person = world.join(ID)
	world.step(1)
	world.payPass(person, VIP)
	world.step(2)
	check.same(said(world), "joined false, vip true", "a pass bought in the game counts at once")
	check.reads(person, "Thank you", "they are thanked")
	world.leave(person)
	world.step(1)
	check.that(not string.find(world.cloud.saves[`Players/User_{ID}`], "vip"), "a pass is never written into the save")
	check.quiet(world, "buying a pass")
end

do -- a cheater says they bought it
	local world = open()
	local person = world.join(ID)
	world.step(1)
	local market = world.game:GetService("MarketplaceService")
	world.objects.fire(market, "PromptGamePassPurchaseFinished", person.player, VIP, true)
	world.step(20)
	check.same(said(world), "joined false", "only what Roblox says counts")
end

do -- a free trial, during and after
	local cloud = World.cloud()
	cloud.passes[`{ID} {VIP}`] = true
	local world = open(cloud)
	local person = world.join(ID)
	world.step(1)
	cloud.passes[`{ID} {VIP}`] = "over"
	world.step(70)
	check.same(said(world), "joined true, vip false", "a trial that ends is noticed while they play")
	check.same(world.session(person).passes.vip, nil, "a pass that ended is gone")
	world.leave(person)
	world.step(2)
	world.join(ID)
	world.step(1)
	check.same(said(world), "joined true, vip false, joined false", "after a trial they do not have it")
end

do -- Roblox does not answer when they come
	local cloud = World.cloud()
	cloud.passes[`{ID} {VIP}`], cloud.marketDown = true, true
	local world = open(cloud)
	local person = world.join(ID)
	world.step(2)
	check.same(said(world), "joined false", "nobody waits for ever for an answer about passes")
	check.same(world.session(person).noLuck, true, "without an answer things decided by luck stay hidden")
	cloud.marketDown = false
	world.step(70)
	check.same(said(world), "joined false, vip true", "a pass is found as soon as Roblox answers again")
	cloud.marketDown = true
	world.step(130)
	check.same(said(world), "joined false, vip true", "no answer is not a no")
end

do -- a very slow answer
	local cloud = World.cloud()
	cloud.passes[`{ID} {VIP}`] = true
	cloud.slow = 8
	local world = open(cloud)
	local person = world.join(ID)
	world.step(20)
	check.that(world.session(person), "a slow answer keeps nobody out")
	world.step(20)
	check.same(world.session(person).passes.vip, true, "a slow answer still counts")
end

return check.finish()
