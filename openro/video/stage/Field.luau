-- Open land outside the town: grass and trees, or snow and tall ice. Good for a fight, a journey or a camp.
local make = require(script.Parent.Make)
local Night = require(script.Parent.Night)

local new, turn, vec, rgb = CFrame.new, CFrame.Angles, Vector3.new, Color3.fromRGB
local BALL, CYLINDER, NEON = Enum.PartType.Ball, Enum.PartType.Cylinder, Enum.Material.Neon

local function dice(one, two)
	local value = math.sin(one * 91.7 + two * 47.3) * 9731.77
	return value - math.floor(value)
end

-- put(home, name, x, z, degrees, size, options) places a model of the props folder.
return function(home, put, dark, snow)
	local grass = if snow and dark then rgb(104, 118, 160) elseif snow then rgb(224, 234, 248) else rgb(118, 186, 90)
	local ground =
		{ make(home, vec(4, 620, 620), new(0, -2, 0) * turn(0, 0, math.pi / 2), grass, { shape = CYLINDER }) }
	make(
		home,
		vec(4.1, 30, 30),
		new(0, -2, 0) * turn(0, 0, math.pi / 2),
		if snow and dark then rgb(84, 96, 138) elseif snow then rgb(198, 216, 240) else rgb(206, 184, 132),
		{ shape = CYLINDER, shadow = false }
	)
	for index = 1, 13 do -- hills far away
		local angle, wide = index / 13 * math.pi * 2, 90 + dice(index, 1) * 80
		make(
			home,
			vec(wide, wide * 0.7, wide),
			new(math.sin(angle) * 250, -10, math.cos(angle) * 250),
			grass:Lerp(rgb(110, 146, 196), 0.4),
			{ shape = BALL, shadow = false }
		)
	end
	for index = 1, 26 do -- a ring of trees, open to the camera
		local angle = math.rad(60 + index / 26 * 240)
		local far = 34 + dice(index, 2) * 46
		local x, z = math.sin(angle) * far, math.cos(angle) * far
		put(
			home,
			if snow then "tree-pine" else "tree-round",
			x,
			z,
			index * 50,
			1 + dice(index, 3) * 0.7,
			{ snow = snow }
		)
		if dark and snow and index % 2 == 0 then
			Night.tree(home, x, z, 1 + dice(index, 3) * 0.7)
		end
	end
	if dark and snow then -- a village behind: lit windows, strings of lights, lamps and colour on the snow
		for index, x in { -30, -11, 11, 30 } do
			local house = put(home, "small-house", x, -44 - index % 2 * 5, 180, 1.3, { color = rgb(236, 242, 255) })
			Night.lit(house)
			local z = -36.5 - index % 2 * 5
			Night.string(home, vec(x - 8, 11, z), vec(x + 8, 11, z), 11)
		end
		for _, side in { -1, 1 } do
			put(home, "street-lamp", side * 10, -15, 0, 1)
			Night.pool(home, vec(side * 9, 3, 2), rgb(255, 176, 104))
			Night.pool(home, vec(side * 14, 3, -22), rgb(178, 96, 255), 30)
		end
		return ground
	end
	for index = 1, 9 do -- near ones, low, so that nobody disappears behind them
		local side = if index % 2 == 0 then 1 else -1
		local x, z = side * (12 + dice(index, 4) * 9), 8 - index * 4.2
		if snow then
			local high = 5 + dice(index, 5) * 9
			local ice = make(
				home,
				vec(1.8 + dice(index, 6) * 1.6, high, 1.8),
				new(x, high * 0.4, z) * turn(dice(index, 7) * 0.5 - 0.25, index, side * -0.22),
				rgb(150, 214, 250),
				{ clear = 0.15, material = if dark then NEON else Enum.Material.Glass }
			)
			if dark then
				ice.Color = rgb(70, 130, 190)
				local light = Instance.new("PointLight")
				light.Color, light.Range, light.Brightness, light.Parent = rgb(120, 200, 255), 18, 0.7, ice
			end
		else
			put(home, if index % 3 == 0 then "rocks" else "flowers", x, z, index * 40, 0.8)
		end
	end
	return ground
end
