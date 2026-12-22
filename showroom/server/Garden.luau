-- Everything green, and the small things that make a place look lived in. All of it is made of the pieces on the stands,
-- in the colors of each island, so it also shows what their color option can do.
local ReplicatedStorage = game:GetService("ReplicatedStorage")

local Layout = require(ReplicatedStorage.Shared.Layout)
local props = ReplicatedStorage.Shared.Stands.props

local new, turn = CFrame.new, CFrame.Angles
local function rgb(red, green, blue)
	return Color3.fromRGB(red, green, blue)
end

-- { piece, how many, room around its middle, size from, size to, its options }. High ones only grow near the edge, so
-- nothing hides a stand from somebody who comes over the bridge.
local HIGH = { ["tree-pine"] = true, ["tree-round"] = true, ["tree-palm"] = true, crystal = true, mushroom = true }
local PLANTS = {
	effect = {
		{ "crystal", 7, 5, 0.9, 1.7, { color = rgb(176, 128, 255) } },
		{ "tree-pine", 11, 4.5, 0.8, 1.35, { color = rgb(74, 122, 170) } },
		{ "mushroom", 6, 4.5, 0.6, 1, { color = rgb(160, 110, 240) } },
		{ "rocks", 7, 4.5, 0.6, 1.1, { color = rgb(158, 150, 190) } },
		{ "bush", 9, 3.5, 0.7, 1.1, { color = rgb(112, 170, 120), blossoms = rgb(200, 160, 255) } },
	},
	prop = {
		{ "tree-round", 9, 5.5, 0.8, 1.3 },
		{ "tree-pine", 6, 4.5, 0.8, 1.2 },
		{ "bush", 10, 3.5, 0.7, 1.1 },
		{ "flowers", 12, 2.5, 0.8, 1.2, { color = rgb(255, 214, 90) } },
		{ "rocks", 5, 4.5, 0.6, 1 },
	},
	screen = {
		{ "tree-palm", 7, 4.5, 0.8, 1.1 },
		{ "crystal", 3, 5, 0.6, 0.9, { color = rgb(120, 210, 255) } },
		{ "flowers", 8, 2.5, 0.8, 1.2, { color = rgb(120, 190, 255) } },
		{ "bush", 5, 3.5, 0.6, 0.9, { blossoms = rgb(150, 210, 255) } },
	},
	mood = {
		{ "tree-round", 7, 5, 0.7, 1, { color = rgb(246, 156, 62), fruit = rgb(255, 214, 90) } },
		{ "bush", 5, 3.5, 0.6, 0.9, { color = rgb(232, 126, 58), blossoms = rgb(255, 226, 120) } },
		{ "flowers", 7, 2.5, 0.8, 1.2, { color = rgb(255, 150, 70) } },
	},
	sound = {
		{ "tree-round", 9, 5, 0.7, 1.05, { color = rgb(255, 156, 200), fruit = rgb(255, 236, 246) } },
		{ "bush", 6, 3.5, 0.6, 0.9, { color = rgb(238, 120, 172), blossoms = rgb(255, 240, 250) } },
		{ "mushroom", 4, 4.5, 0.5, 0.8, { color = rgb(255, 110, 170) } },
		{ "flowers", 8, 2.5, 0.8, 1.2, { color = rgb(255, 130, 190) } },
	},
}

local Garden = {}

local function plant(map, name, options, scale, place)
	local made = require(props[name])(options)
	if scale ~= 1 then
		made:ScaleTo(scale)
	end
	made:PivotTo(place)
	made.Parent = map
end

-- Puts plants where no stand, no path and no other plant is.
local function grow(map, area, stands, name, luck)
	local middle = Layout.middle(area)
	-- The first thing that takes room is the sign with the island's name.
	local used = { { (middle * new(12.5, 0, area.radius - 8)).Position, 9 } }
	local function free(at, room)
		if Layout.taken(stands, at, room) then
			return false
		end
		for _, other in used do
			if (other[1] - at).Magnitude < other[2] + room then
				return false
			end
		end
		return true
	end
	for _, kind in PLANTS[name] do
		local count = 0
		for _ = 1, kind[2] * 14 do
			local scale = luck:NextNumber(kind[4], kind[5])
			local room = kind[3] * scale
			local angle = luck:NextNumber(0, math.pi * 2)
			local away = (area.radius - 3 - room * 0.5)
				* math.sqrt(luck:NextNumber(if HIGH[kind[1]] then 0.7 else 0.02, 1))
			local at = middle * new(math.sin(angle) * away, 0, math.cos(angle) * away)
			if free(at.Position, room) then
				count += 1
				table.insert(used, { at.Position, room })
				plant(map, kind[1], kind[6], scale, at * turn(0, luck:NextNumber(0, math.pi * 2), 0))
			end
			if count == kind[2] then
				break
			end
		end
	end
end

-- around: degrees from north on the plaza, away: from its middle. Everything there looks at the signpost.
local function onPlaza(map, name, around, away, options, scale)
	local at = turn(0, -math.rad(around), 0) * new(0, 0, -away) * turn(0, math.pi, 0)
	plant(map, name, options, scale or 1, at)
end

function Garden.build(map, stands)
	local home, luck = Instance.new("Model"), Random.new(11)
	home.Name = "Garden"
	for _, name in Layout.order do
		grow(home, Layout.areas[name], stands, name, luck)
	end
	-- The plaza: between two bridges a tree, and next to every bridge a lamp in the color of its island.
	for _, name in Layout.order do
		local area = Layout.areas[name]
		onPlaza(
			home,
			"street-lamp",
			area.angle + 21,
			28.5,
			{ color = area.color:Lerp(Color3.new(1, 1, 1), 0.45) },
			0.85
		)
	end
	for index, around in { 41, 104, -104, -31 } do
		onPlaza(home, "tree-round", around, 28.5, if index % 2 == 0 then { color = rgb(132, 204, 96) } else nil, 0.95)
	end
	for index = 1, 6 do
		onPlaza(home, "flowers", index * 60 + 12, 7.5, { color = Layout.areas[Layout.order[index % 5 + 1]].color }, 1.1)
		onPlaza(home, "bench", index * 60 - 18, 15, { color = Layout.areas[Layout.order[index % 5 + 1]].color }, 1)
	end
	-- The start: something nice on both sides of the way.
	local start = Layout.middle(Layout.start)
	for _, thing in
		{
			{ "lantern", 8.5, 16.5, 1.1 },
			{ "flowers", 12.5, 12, 1.4 },
			{ "bush", 17, 5, 0.9 },
			{ "flowers", -10, 6, 1.1, { color = rgb(255, 214, 90) } },
			{ "tree-round", 15, -9, 0.9 },
			{ "tree-round", -15, -10, 0.8, { color = rgb(132, 204, 96) } },
			{ "rocks", 5, -17, 0.8 },
		}
	do
		-- Here z is counted towards the plaza, and x to the right of somebody who walks there.
		plant(
			home,
			thing[1],
			thing[5],
			thing[4],
			start * turn(0, math.pi, 0) * new(thing[2], 0, -thing[3]) * turn(0, math.pi, 0)
		)
	end
	home.Parent = map
end

return Garden
