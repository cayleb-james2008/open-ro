-- Optional growth helpers for retention and monetization:
-- friend boost multipliers, server-wide gift buff timers, and ConfigService experiments.
local Players = game:GetService("Players")

local DEFAULT_PER_FRIEND = 0.10
local DEFAULT_MAX_FRIENDS = 5
local FRIEND_CACHE_SECONDS = 30

local Growth = {}
local core
local buffs = {}

local function now()
	if core and core.time then
		return core.time()
	end
	return os.time()
end

local function isFriend(player, otherId)
	local ok, result = pcall(function()
		return player:IsFriendsWith(otherId)
	end)
	return ok and result == true
end

local function countFriends(session)
	local temp = session.temp
	local cached = temp.friendBoostCache
	local t = now()
	if cached and t - cached.at < FRIEND_CACHE_SECONDS then
		return cached.count
	end
	local count = 0
	for _, other in Players:GetPlayers() do
		if other ~= session.player and isFriend(session.player, other.UserId) then
			count += 1
		end
	end
	temp.friendBoostCache = { count = count, at = t }
	return count
end

-- Returns { friends, bonus, multiplier } for a player based on friends in the same server.
-- options: { perFriend = 0.10, maxFriends = 5 }
function Growth.friendBoost(session, options)
	local opts = options or {}
	local perFriend = opts.perFriend or DEFAULT_PER_FRIEND
	local maxFriends = opts.maxFriends or DEFAULT_MAX_FRIENDS
	local count = if session and session.player then countFriends(session) else 0
	local capped = math.min(count, maxFriends)
	local bonus = capped * perFriend
	return {
		friends = count,
		counted = capped,
		bonus = bonus,
		multiplier = 1 + bonus,
	}
end

-- Grants or extends a server-wide buff timer (e.g. from a gift product or live event).
-- Extends remaining time when already active and multiplier is equal or higher.
function Growth.grantBuff(name, multiplier, durationSeconds, giverName)
	assert(type(name) == "string" and name ~= "", "buff name must be a non-empty string")
	assert(type(multiplier) == "number" and multiplier > 0, "buff multiplier must be > 0")
	assert(type(durationSeconds) == "number" and durationSeconds > 0, "buff durationSeconds must be > 0")
	local t = now()
	local current = buffs[name]
	local active = current and current.endsAt > t
	local base = if active and current.multiplier <= multiplier then current.endsAt else t
	local appliedMultiplier = if active and current.multiplier > multiplier then current.multiplier else multiplier
	local entry = {
		name = name,
		multiplier = appliedMultiplier,
		endsAt = base + durationSeconds,
		giver = giverName,
	}
	buffs[name] = entry
	if core then
		core.fire("buff", entry)
		local by = if giverName and giverName ~= "" then ` from {giverName}` else ""
		local mins = math.max(1, math.round(durationSeconds / 60))
		core.tellAll("banner", {
			title = `{name} {appliedMultiplier}x!`,
			text = `Server boost{by} (+{mins} min)`,
			color = "gold",
			seconds = 3,
		})
	end
	return Growth.buff(name)
end

-- Returns { name, multiplier, endsAt, remaining, giver } while active, or nil once expired.
function Growth.buff(name)
	local entry = buffs[name]
	if not entry then
		return nil
	end
	local remaining = entry.endsAt - now()
	if remaining <= 0 then
		buffs[name] = nil
		return nil
	end
	return {
		name = entry.name,
		multiplier = entry.multiplier,
		endsAt = entry.endsAt,
		remaining = remaining,
		giver = entry.giver,
	}
end

-- Returns active server-wide buff multiplier, or 1 if inactive.
function Growth.buffMultiplier(name)
	local active = Growth.buff(name)
	return if active then active.multiplier else 1
end

-- Returns a snapshot table of all currently active server-wide buffs.
function Growth.activeBuffs()
	local out = {}
	for name in buffs do
		local active = Growth.buff(name)
		if active then
			out[name] = active
		end
	end
	return out
end

local function fetchConfig(player)
	local okService, configService = pcall(function()
		return game:GetService("ConfigService")
	end)
	if not okService or not configService then
		return nil
	end
	local okSnap, snap = pcall(function()
		return configService:GetConfigForPlayerAsync(player)
	end)
	if not okSnap then
		return nil
	end
	return snap
end

-- Reads a ConfigService per-player experiment value with safe fallback to defaultValue.
function Growth.experiment(session, key, defaultValue)
	if not session or not session.player or type(key) ~= "string" or key == "" then
		return defaultValue
	end
	if not session.temp.configLoaded then
		session.temp.configLoaded = true
		session.temp.configSnapshot = fetchConfig(session.player)
	end
	local snapshot = session.temp.configSnapshot
	if not snapshot then
		return defaultValue
	end
	local ok, value = pcall(function()
		return snapshot:GetValue(key)
	end)
	if not ok or value == nil then
		return defaultValue
	end
	return value
end

function Growth.clear()
	table.clear(buffs)
end

function Growth.start(givenCore)
	core = givenCore
	core.on("joined", function(session)
		for _, other in Players:GetPlayers() do
			local otherSession = core.get(other)
			if otherSession then
				otherSession.temp.friendBoostCache = nil
			end
		end
		session.temp.friendBoostCache = nil
	end)
end

return Growth
