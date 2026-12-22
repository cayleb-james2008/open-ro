-- Where everything in the showroom stands. Only numbers, so the server, the screen and the tests can all ask it.
-- The start is in the south. From there you look north over the plaza to the five islands around it.
local Layout = { PLAZA = 32, GAP = 22 }

-- angle: degrees from north, clockwise. radius: the island. gap: how far it is from the plaza, when it is not GAP.
-- rows: arcs around the middle of an island, from the inside out, open towards the plaza. They are filled from left to
-- right, by number, or with the `numbers` a row names. far: from the middle. spread: degrees to each side.
-- base: from the middle of a stand to its edge. `bases` are for the few that need more room.
Layout.areas = {
	effect = {
		title = "Effects",
		color = Color3.fromRGB(150, 110, 255),
		angle = 6,
		radius = 72,
		rows = { { far = 31, count = 8, spread = 106, base = 7.5 }, { far = 59, count = 12, spread = 125, base = 7.5 } },
	},
	prop = {
		title = "Props",
		color = Color3.fromRGB(90, 200, 110),
		angle = -69,
		radius = 77,
		rows = {
			{ far = 18, spread = 80, base = 4.2, numbers = { 108, 114, 113, 115, 125 } },
			{ far = 38, spread = 112, base = 5.6, numbers = { 104, 105, 106, 107, 110, 111, 116, 118, 121, 122 } },
			{
				far = 62,
				spread = 122,
				base = 8,
				bases = { [117] = 10, [120] = 12, [123] = 10, [124] = 12 },
				numbers = { 101, 117, 102, 124, 103, 119, 109, 120, 112, 123 },
			},
		},
	},
	sound = {
		title = "Sounds & Music",
		color = Color3.fromRGB(255, 100, 160),
		angle = -138,
		radius = 50,
		gap = 32,
		rows = {
			{ far = 41, count = 16, spread = 125, base = 3.8 },
			{ far = 26, count = 13, spread = 118, base = 3.8 },
		},
	},
	screen = {
		title = "Screens",
		color = Color3.fromRGB(70, 170, 255),
		angle = 74,
		radius = 42,
		rows = { { far = 31, count = 10, spread = 120, base = 5 } },
	},
	mood = {
		title = "Moods",
		color = Color3.fromRGB(255, 160, 70),
		angle = 134,
		radius = 36,
		rows = { { far = 26, count = 8, spread = 112, base = 5 } },
	},
}
Layout.order = { "effect", "prop", "screen", "mood", "sound" }
Layout.start = { angle = 180, radius = 22, gap = 14 }

-- The area a kind of stand belongs to. Sounds and music share one.
function Layout.areaOf(kind)
	return if kind == "music" then "sound" else kind
end

-- The middle of an island on the ground. It looks away from the plaza, so its right side is right for a visitor.
function Layout.middle(island)
	local away = Layout.PLAZA + (island.gap or Layout.GAP) + island.radius
	return CFrame.Angles(0, -math.rad(island.angle), 0) * CFrame.new(0, 0, -away)
end

-- Every stand by its number: { place, base, area }. `place` is the middle of its base on the ground and looks at whoever
-- stands in front of it. list = stands.json.
function Layout.stands(list)
	local waiting, stands = {}, {}
	for _, stand in list do
		local area = Layout.areaOf(stand.kind)
		waiting[area] = waiting[area] or {}
		table.insert(waiting[area], stand.number)
	end
	for name, area in Layout.areas do
		local numbers, middle = waiting[name] or {}, Layout.middle(area)
		table.sort(numbers)
		for _, row in area.rows do
			local here = row.numbers or table.move(numbers, 1, row.count, 1, {})
			for index, number in here do
				local part = if #here > 1 then (index - 1) / (#here - 1) * 2 - 1 else 0
				local turned = middle * CFrame.Angles(0, -math.rad(part * row.spread), 0)
				-- It stands `far` out and looks back at the middle.
				local place = turned * CFrame.new(0, 0, -row.far) * CFrame.Angles(0, math.pi, 0)
				stands[number] = { place = place, base = row.bases and row.bases[number] or row.base, area = name }
				local found = table.find(numbers, number)
				if found then
					table.remove(numbers, found)
				end
			end
		end
		assert(#numbers == 0, `{name} has no room for {table.concat(numbers, ", ")}. Add them to a row in Layout`)
	end
	return stands
end

-- Where to stand to see it best.
function Layout.viewer(stand)
	return (stand.place * CFrame.new(0, 0, -stand.base - 4)).Position
end

-- True when a circle at this place touches a stand, the way to one or the way from the plaza.
function Layout.taken(stands, position, radius)
	for _, stand in stands do
		local way = (Layout.viewer(stand) - position) * Vector3.new(1, 0, 1)
		local flat = (stand.place.Position - position) * Vector3.new(1, 0, 1)
		if flat.Magnitude < stand.base + radius + 1.5 or way.Magnitude < radius + 5 then
			return true
		end
	end
	for _, name in Layout.order do
		local area = Layout.areas[name]
		local seen = CFrame.Angles(0, math.rad(area.angle), 0) * position
		if math.abs(seen.X) < radius + 8 and -seen.Z > 0 and -seen.Z < Layout.PLAZA + Layout.GAP + area.radius then
			return true
		end
	end
	return false
end

return Layout
