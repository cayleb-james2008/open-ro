-- The showroom's world. It has no rules of its own: it builds the islands and puts every piece on its stand.
local ReplicatedStorage = game:GetService("ReplicatedStorage")

local Layout = require(ReplicatedStorage.Shared.Layout)
local List = require(ReplicatedStorage.Shared.List)

local Fixtures = require(script.Fixtures)
local Garden = require(script.Garden)
local Islands = require(script.Islands)
local Signs = require(script.Signs)
local Stand = require(script.Stand)

-- "1–20" for every island, for its signs.
local function ranges()
	local low, high, said = {}, {}, {}
	for _, row in List do
		local name = Layout.areaOf(row.kind)
		low[name] = math.min(low[name] or row.number, row.number)
		high[name] = math.max(high[name] or row.number, row.number)
	end
	for name in low do
		said[name] = `{low[name]}–{high[name]}`
	end
	return said
end

local function arrival(map)
	local spawn = Instance.new("SpawnLocation")
	spawn.Name, spawn.Anchored, spawn.Neutral, spawn.Duration = "Spawn", true, true, 0
	spawn.Transparency, spawn.CanCollide, spawn.CanQuery = 1, false, false
	-- People arrive looking over the plaza.
	spawn.Size, spawn.CFrame =
		Vector3.new(8, 1, 8), Layout.middle(Layout.start) * CFrame.new(0, 0.1, 0) * CFrame.Angles(0, math.pi, 0)
	spawn.Parent = map
end

return {
	newSave = function()
		return { version = 1 }
	end,
	start = function()
		local map, home = Instance.new("Model"), Instance.new("Model")
		map.Name, home.Name = "Map", "Stands"
		Islands.build(map)
		local stands, numbers = Layout.stands(List), ranges()
		for _, row in List do
			local stand = stands[row.number]
			local color = Layout.areas[stand.area].color
			local model = Stand.build(home, row, stand, color)
			Fixtures[row.kind](model, row, stand.place * CFrame.new(0, Stand.TOP, 0), color)
		end
		home.Parent = map
		Signs.post(map, numbers)
		for _, name in Layout.order do
			Signs.name(map, name, numbers)
		end
		Signs.icons(map)
		local start = Layout.middle(Layout.start)
		-- To the left of the way, turned towards whoever arrives.
		Signs.welcome(
			map,
			start
				* CFrame.Angles(0, math.pi, 0)
				* CFrame.new(-13.5, 0, -11)
				* CFrame.Angles(0, math.pi + math.rad(28), 0)
		)
		Garden.build(map, stands)
		arrival(map)
		map.Parent = workspace
	end,
}
