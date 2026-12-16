-- Modeled pacing for a simple player who picks, sells and buys, using the real rules.
-- These are simulated numbers, not measurements of real players.
local process = require("@lune/process")
local Config = require("../src/shared/Config")
local Orchard = require("../src/shared/Orchard")
local Weather = require("../src/shared/Weather")

local PICK_SECONDS, SELL_SECONDS, RUNS, LIMIT = 2, 8, 200, 1800
local LIMITS = { apple = 90, pear = 600, fig = 1500 }

local function simulate(seed)
	math.randomseed(seed)
	local profile = Orchard.newProfile(Config)
	local first = {}
	local busy = 0
	for second = 1, LIMIT do
		Orchard.grow(profile, Config, 1, Weather.isRaining(second, Config.weather))
		if busy > 0 then
			busy -= 1
			continue
		end
		local picked = false
		for slot = 1, #profile.trees do
			if Orchard.harvest(profile, Config, slot, math.random()) then
				picked, busy = true, PICK_SECONDS - 1
				break
			end
		end
		if not picked and profile.fruit > 0 then
			Orchard.sell(profile)
			busy = SELL_SECONDS - 1
			for index = #Config.treeOrder, 1, -1 do
				local kind = Config.treeOrder[index]
				if Orchard.buyTree(profile, Config, kind) then
					first[kind] = first[kind] or second
					break
				end
			end
		end
	end
	return first
end

local times = { apple = {}, pear = {}, fig = {} }
for seed = 1, RUNS do
	local first = simulate(seed)
	for kind, list in times do
		table.insert(list, first[kind] or math.huge)
	end
end
local failed = false
for _, kind in Config.treeOrder do
	table.sort(times[kind])
	local median = times[kind][RUNS // 2]
	print(`modeled median first {kind}: {median}s (limit {LIMITS[kind]}s)`)
	failed = failed or not (median <= LIMITS[kind])
end
if failed then
	process.exit(1)
end
print("PASS sim_economy")
