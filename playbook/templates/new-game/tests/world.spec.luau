-- Builds the map with Lune's Roblox instances, which reject bad properties and types.
local roblox = require("@lune/roblox")
local Check = require("./harness/check")
local load = require("./harness/loader")
local Config = require("../src/shared/Config")
local check = Check.check

local WorldBuilder = load("src/server/WorldBuilder.luau", {
	Instance = roblox.Instance,
	Vector3 = roblox.Vector3,
	Color3 = roblox.Color3,
	Enum = roblox.Enum,
})

local root = roblox.Instance.new("Folder")
local hub = WorldBuilder.buildHub(root, Config.reach)
local views = {}
for index = 1, 8 do
	views[index] = WorldBuilder.buildPlot(root, index, Config.maxSlots, Config.reach)
end
check("stand has a sell prompt", hub.sellPrompt.Parent == hub.stand)
check("every slot exists", #views[1].slots == Config.maxSlots)

local floors = {}
for _, item in root:GetDescendants() do
	if item:IsA("Part") then
		local top = item.Position.Y + item.Size.Y / 2
		if math.abs(top) < 0.01 then
			table.insert(floors, item)
		end
	end
end

local function standsOnFloor(x, z)
	for _, floor in floors do
		if
			math.abs(x - floor.Position.X) <= floor.Size.X / 2
			and math.abs(z - floor.Position.Z) <= floor.Size.Z / 2
		then
			return true
		end
	end
	return false
end

-- Walk from the hub to each plot: along the walkway, over the bridge, onto the plot.
for index = 1, 8 do
	local center = WorldBuilder.plotCenter(index)
	local gap
	local side = math.sign(center.X)
	for x = 0, math.abs(center.X) do
		if not standsOnFloor(x * side, -18) then
			gap = gap or `walkway x={x * side}`
		end
	end
	for z = -18, center.Z, -1 do
		if not standsOnFloor(center.X, z) then
			gap = gap or `bridge z={z}`
		end
	end
	check(`plot {index} is reachable on foot`, gap == nil, gap)
end

local view = views[1].slots[1]
WorldBuilder.showTree(view, Config.trees.apple, 0.5)
check("growing fruit cannot be picked", view.prompt.Enabled == false)
WorldBuilder.showTree(view, Config.trees.apple, 1)
check("ripe fruit can be picked", view.prompt.Enabled == true)
check("ripe fruit shows its colour", view.fruit.Color.R > view.fruit.Color.G)
WorldBuilder.showTree(view, nil, 0)
check("empty slot is hidden", view.crown.Transparency == 1 and not view.trunk.CanCollide)

Check.done("world")
