--!nonstrict
-- Growth helpers: friend boost, server-wide gift buff timers, and ConfigService experiment fallback.
local World = require("./World")
local check = require("./check")("growth")

local function open(rules)
	local core
	local world = World.new({
		rules = {
			newSave = function()
				return { coins = 0 }
			end,
			start = function(given)
				core = given
				if rules and rules.start then
					rules.start(given)
				end
			end,
		},
	})
	return world, core
end

do -- friendBoost caps and falls back safely when IsFriendsWith is unavailable
	local world, core = open()
	local alice = world.join(2001)
	world.join(2002)
	world.step(1)
	local boost = core.growth.friendBoost(world.session(alice))
	check.same(boost.multiplier, 1, "no friends detected returns 1x")
	check.same(boost.friends, 0, "friend count defaults to 0 safely")

	local custom = core.growth.friendBoost(world.session(alice), { perFriend = 0.25, maxFriends = 3 })
	check.same(custom.bonus, 0, "custom options apply cleanly with 0 friends")
	check.quiet(world, "friendBoost")
end

do -- server-wide gift buff timer sets, extends, expires, and reports active snapshots
	local world, core = open()
	core.growth.clear()
	local seenBuff = nil
	core.on("buff", function(entry)
		seenBuff = entry
	end)
	world.join(2003)
	world.step(1)

	check.same(core.growth.buffMultiplier("Luck"), 1, "inactive buff is 1x")
	local first = core.growth.grantBuff("Luck", 2, 60, "Alex")
	check.same(first.multiplier, 2, "buff activates with requested multiplier")
	check.same(core.growth.buffMultiplier("Luck"), 2, "buffMultiplier reflects active buff")
	check.that(first.remaining >= 59 and first.remaining <= 60, "buff starts with full remaining time")

	local extended = core.growth.grantBuff("Luck", 2, 60, "Sam")
	check.that(extended.remaining >= 119 and extended.remaining <= 120, "same-tier gift extends existing timer")

	local active = core.growth.activeBuffs()
	check.that(active.Luck ~= nil, "activeBuffs includes live buff")
	check.that(seenBuff ~= nil and seenBuff.name == "Luck", "buff event fires on grant")

	world.step(125)
	check.same(core.growth.buff("Luck"), nil, "buff clears after expiry")
	check.same(core.growth.buffMultiplier("Luck"), 1, "expired buff returns 1x")
	check.same(core.growth.activeBuffs().Luck, nil, "activeBuffs omits expired buff")
	check.quiet(world, "buff timers")
end

do -- experiment falls back cleanly when ConfigService is absent or errors
	local world, core = open()
	local player = world.join(2004)
	world.step(1)
	local session = world.session(player)
	check.same(core.growth.experiment(session, "starterPackPrice", 99), 99, "missing ConfigService returns default")
	check.same(core.growth.experiment(session, "", "fallback"), "fallback", "empty key returns default")
	check.same(core.growth.experiment(nil, "anyKey", true), true, "nil session returns default")
	check.quiet(world, "experiment fallback")
end

return check.finish()
