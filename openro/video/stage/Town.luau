-- The places a story can happen in. Right is +X. Away from the camera is -Z, because that is where a camera looks.
local Props = script.Parent.props
local field = require(script.Parent.Field)
local make = require(script.Parent.Make)
local Night = require(script.Parent.Night)
local rays = require(script.Parent.Rays)

local new, turn, vec, rgb = CFrame.new, CFrame.Angles, Vector3.new, Color3.fromRGB
local WHITE, WARM = rgb(252, 250, 244), rgb(255, 214, 130)
local CYLINDER, BALL = Enum.PartType.Cylinder, Enum.PartType.Ball

local Town = { places = {} }

function Town.prop(name, options)
	local module = Props:FindFirstChild(name)
	return module and require(module)(options)
end

local function put(home, name, x, z, degrees, size, options)
	local model = Town.prop(name, options)
	if size ~= 1 then
		model:ScaleTo(size)
	end
	model:PivotTo(new(x, 0, z) * turn(0, math.rad(degrees), 0))
	model.Parent = home
	return model
end

local HOUSES = {
	{ rgb(226, 92, 84), rgb(255, 240, 214) },
	{ rgb(70, 128, 196), rgb(236, 246, 252) },
	{ rgb(96, 158, 96), rgb(252, 236, 196) },
	{ rgb(240, 156, 74), rgb(255, 250, 236) },
	{ rgb(140, 104, 186), rgb(244, 232, 252) },
}

local function row(home, side, dark, snow)
	for index = 0, 5 do
		local z, colors = 34 - index * 27, HOUSES[(index * 2 + (side > 0 and 1 or 3)) % #HOUSES + 1]
		local roof = if snow then rgb(244, 248, 255) else colors[1]
		local house = put(home, "small-house", side * 38, z, side * 90, 1.55, { color = roof, walls = colors[2] })
		if dark then
			Night.lit(house)
			Night.string(home, vec(side * 29, 10.5, z - 9), vec(side * 29, 10.5, z + 9), 12)
			Night.pool(home, vec(side * 14, 3, z), if index % 2 == 0 then rgb(178, 96, 255) else rgb(255, 176, 104))
		end
		local tree = if snow then "tree-pine" else "tree-round"
		put(home, tree, side * 27, z - 13.5, index * 70, 1.05, { snow = snow })
		put(home, "bush", side * 28, z + 8, index * 40, 0.8, snow and { color = rgb(226, 236, 248) } or nil)
		for step = 0, 2 do
			if step ~= 1 then
				put(home, "fence", side * 22.4, z - 9 + step * 9, 90, 1)
			end
		end
		if index % 2 == 0 then
			put(home, "street-lamp", side * 14.6, z - 12, 0, 1)
		end
	end
	put(home, "bench", side * 18.6, -8, side * 90, 1)
end

function Town.places.street(home, dark, snow)
	local ground = {}
	local grass = if snow and dark then rgb(104, 118, 160) elseif snow then rgb(236, 243, 252) else rgb(120, 188, 92)
	table.insert(ground, make(home, vec(700, 4, 700), new(0, -2.06, -100), grass))
	table.insert(
		ground,
		make(home, vec(25, 1, 190), new(0, -0.5, -28), if snow then rgb(150, 164, 190) else rgb(92, 98, 118))
	)
	for z = 58, if snow then 59 else -118, -12 do -- snow lies on the stripes
		make(home, vec(0.9, 0.1, 5), new(0, 0.02, z), rgb(246, 238, 206), { shadow = false })
	end
	for _, side in { -1, 1 } do
		table.insert(
			ground,
			make(
				home,
				vec(9, 1.4, 190),
				new(side * 17.4, -0.35, -28),
				if snow and dark then rgb(122, 134, 178) elseif snow then rgb(226, 234, 246) else rgb(206, 204, 200)
			)
		)
		make(home, vec(0.9, 1.5, 190), new(side * 12.8, -0.3, -28), rgb(238, 236, 230))
		row(home, side, dark, snow)
	end
	-- The square at the end of the street, so that a look along it ends at something.
	table.insert(
		ground,
		make(
			home,
			vec(1.2, 74, 74),
			new(0, -0.3, -150) * turn(0, 0, math.pi / 2),
			if snow and dark then rgb(118, 130, 174) elseif snow then rgb(222, 230, 244) else rgb(216, 206, 188),
			{ shape = CYLINDER }
		)
	)
	local tree = put(home, if snow then "tree-pine" else "tree-round", 0, -146, 0, 2.6, { snow = snow })
	if dark then
		for index = 1, 46 do
			local angle, high = index * 2.4, 8 + index * 0.62
			local wide = math.max(1.5, 13 - index * 0.24)
			make(
				home,
				Vector3.one * 0.9,
				new(math.cos(angle) * wide, high, -146 + math.sin(angle) * wide),
				Color3.fromHSV((index * 0.17) % 1, 0.55, 1),
				{ shape = BALL, material = Enum.Material.Neon, shadow = false }
			)
		end
	end
	for index, x in { -46, -16, 16, 46 } do
		local house = put(
			home,
			"small-house",
			x,
			-192,
			180,
			1.9,
			{ color = if snow then rgb(244, 248, 255) else HOUSES[index][1], walls = HOUSES[index][2] }
		)
		if dark then
			Night.lit(house)
		end
	end
	for index = 1, 9 do
		local angle = math.rad(-90 + index * 20 - 100)
		make(
			home,
			vec(150, 90 + index % 3 * 26, 150),
			new(math.sin(angle) * 330, -14, -110 + math.cos(angle) * 300),
			grass:Lerp(rgb(110, 150, 190), 0.35),
			{ shape = BALL, shadow = false }
		)
	end
	tree.Name = "Tree"
	return ground
end

function Town.places.field(home, dark, snow)
	return field(home, put, dark, snow)
end

function Town.places.room(home, dark)
	local wall, wood = rgb(120, 160, 214), rgb(196, 140, 92)
	local ground =
		{ make(home, vec(400, 2, 400), new(0, -2, -60), if dark then rgb(70, 100, 90) else rgb(120, 188, 92)) }
	for index = 0, 9 do
		table.insert(
			ground,
			make(
				home,
				vec(2.6, 1, 26),
				new(-11.7 + index * 2.6, -0.5, 0),
				wood:Lerp(rgb(150, 98, 60), index % 2 * 0.35)
			)
		)
	end
	local walls = {}
	local function side(name, pieces)
		local model = Instance.new("Model")
		model.Name, model.Parent = name, home
		for _, piece in pieces do
			make(model, piece[1], piece[2], piece[3] or wall)
		end
		table.insert(walls, model)
	end
	local cream = rgb(250, 246, 236)
	side("back", {
		{ vec(9, 14, 0.6), new(-8.5, 7, -13) },
		{ vec(9, 14, 0.6), new(8.5, 7, -13) },
		{ vec(8, 4, 0.6), new(0, 2, -13) },
		{ vec(8, 2, 0.6), new(0, 13, -13) },
		{ vec(26, 10, 0.6), new(0, 19, -13) },
		{ vec(8.8, 0.7, 1.1), new(0, 4, -12.9), cream },
		{ vec(8.8, 0.7, 1), new(0, 12, -12.9), cream },
		{ vec(0.7, 8, 1), new(-4.05, 8, -12.9), cream },
		{ vec(0.7, 8, 1), new(4.05, 8, -12.9), cream },
		{ vec(0.3, 8, 0.4), new(0, 8, -13), cream },
		{ vec(8, 0.3, 0.4), new(0, 8.6, -13), cream },
		{ vec(26, 1, 0.8), new(0, 0.5, -12.8), cream },
	})
	side("left", {
		{ vec(0.6, 24, 26), new(-13.2, 12, 0) },
		{ vec(0.8, 1, 26), new(-13, 0.5, 0), cream },
		{ vec(0.7, 9, 5.6), new(-13, 4.5, 4), cream },
		{ vec(0.9, 8.4, 4.6), new(-13, 4.2, 4), rgb(150, 98, 66) },
	})
	side("right", { { vec(0.6, 24, 26), new(13.2, 12, 0) }, { vec(0.8, 1, 26), new(13, 0.5, 0), cream } })
	side("front", { { vec(26, 24, 0.6), new(0, 12, 13.2) }, { vec(26, 1, 0.8), new(0, 0.5, 13), cream } })
	make(home, vec(0.2, 13, 13), new(0, 0.05, 1) * turn(0, 0, math.pi / 2), rgb(236, 92, 88), { shape = CYLINDER })
	make(home, vec(0.22, 9.6, 9.6), new(0, 0.08, 1) * turn(0, 0, math.pi / 2), rgb(255, 226, 170), { shape = CYLINDER })
	-- The bed, in the right corner at the back.
	make(home, vec(7, 1.6, 11.4), new(8.8, 0.9, -6.6), rgb(150, 98, 66))
	make(home, vec(7.2, 4.6, 0.7), new(8.8, 2.3, -12.2), rgb(150, 98, 66))
	make(home, vec(6.5, 1.2, 10.8), new(8.8, 2.1, -6.6), rgb(252, 252, 255))
	make(home, vec(6.8, 1.3, 7), new(8.8, 2.3, -4.5), rgb(86, 124, 220))
	make(home, vec(4.6, 0.9, 2.2), new(8.8, 3, -10.4), WHITE)
	-- Shelf, books and a lamp on the left.
	make(home, vec(5, 0.4, 2), new(-9.6, 7.4, -11.8), wood)
	for index, color in
		{ rgb(236, 92, 88), rgb(255, 200, 84), rgb(96, 180, 130), rgb(110, 130, 226), rgb(250, 250, 250) }
	do
		make(home, vec(0.6, 2 - index % 2 * 0.3, 1.4), new(-11.6 + index * 0.75, 8.5 - index % 2 * 0.15, -11.8), color)
	end
	make(home, vec(5.4, 0.5, 3.4), new(-9.4, 3.6, -10.8), wood)
	for _, x in { -11.6, -7.2 } do
		make(home, vec(0.5, 3.4, 3), new(x, 1.7, -10.8), wood)
	end
	make(home, vec(1.4, 0.4, 1.4), new(-10.4, 4.1, -11), rgb(80, 90, 130), { shape = CYLINDER })
	local lamp =
		make(home, Vector3.one * 1.6, new(-10.4, 5.5, -11), WARM, { shape = BALL, material = Enum.Material.Neon })
	for _, light in
		{
			{ lamp, WARM, 26, if dark then 1.6 else 0.5 },
			{
				make(home, Vector3.one, new(0, 12.4, 3), WARM, { clear = 1 }),
				rgb(255, 236, 206),
				34,
				if dark then 0.7 else 0.25,
			},
		}
	do
		local bulb = Instance.new("PointLight")
		bulb.Color, bulb.Range, bulb.Brightness, bulb.Shadows, bulb.Parent =
			light[2], light[3], light[4], true, light[1]
	end
	for index, x in { -13, 12, 24 } do
		put(home, "tree-pine", x, -34 - index * 5, 0, 1)
	end
	return ground, walls
end

-- Only one thing matters here: dark all around, slow light behind it.
function Town.places.spotlight(home)
	local ground = { make(home, vec(300, 1, 300), new(0, -0.5, 0), rgb(22, 24, 48)) }
	make(home, vec(300, 200, 1), new(0, 90, -40), rgb(20, 22, 46), { shadow = false })
	local shine = rays(home, 12, 80, rgb(38, 42, 88), 0)
	make(home, vec(1, 14, 14), new(0, 0, 0) * turn(0, 0, math.pi / 2), rgb(46, 50, 96), { shape = CYLINDER })
	local bulb = make(home, Vector3.one, new(0, 16, 9), WHITE, { clear = 1 })
	local light = Instance.new("PointLight")
	light.Range, light.Brightness, light.Color, light.Parent = 44, 1.1, rgb(255, 240, 214), bulb
	table.insert(
		ground,
		(make(home, vec(1, 14, 14), new(0, 0.05, 0) * turn(0, 0, math.pi / 2), rgb(46, 50, 96), { shape = CYLINDER }))
	)
	return ground, nil, function(t)
		shine(new(0, 5, -38), t * 0.1)
	end
end

return Town
