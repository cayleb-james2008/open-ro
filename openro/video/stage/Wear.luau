-- What somebody wears that is made of parts: hats, some hair, and what hangs on the chest. It fits everybody, and nobody has to own it.
-- home is the character, on is its head or its body.
local make = require(script.Parent.Make)

local new, turn, vec = CFrame.new, CFrame.Angles, Vector3.new
local GOLD, NEON = Color3.fromRGB(255, 200, 60), Enum.Material.Neon

local DARK, RED = Color3.fromRGB(48, 34, 30), Color3.fromRGB(196, 50, 60)
local BALL = { shape = Enum.PartType.Ball }

-- { size, place, color, material, shape }
return function(kind, tint, on, home)
	local pieces = {}
	local function add(size, at, paint, more)
		local part = make(home, size, on.CFrame * at, paint, more)
		table.insert(pieces, part)
	end
	local round = { shape = Enum.PartType.Cylinder }
	local up = turn(0, 0, math.pi / 2)
	if kind == "crown" then
		add(vec(0.42, 1.5, 1.5), new(0, 0.62, 0) * up, tint or GOLD, round)
		for index = 1, 6 do
			local angle = index / 6 * math.pi * 2
			add(
				vec(0.3, 0.62, 0.3),
				new(math.sin(angle) * 0.6, 1.02, math.cos(angle) * 0.6) * turn(0, angle, 0),
				tint or GOLD,
				{ material = tint and NEON or nil }
			)
		end
	elseif kind == "wizard" then
		add(vec(0.16, 2.7, 2.7), new(0, 0.55, 0) * up, tint or Color3.fromRGB(70, 60, 160), round)
		for index = 0, 4 do
			local wide = 1.5 - index * 0.29
			add(
				vec(0.5, wide, wide),
				new(index * index * 0.03, 0.85 + index * 0.42, 0) * up,
				tint or Color3.fromRGB(70, 60, 160),
				round
			)
		end
		add(vec(0.24, 1.56, 1.56), new(0, 0.74, 0) * up, GOLD, round)
	elseif kind == "top hat" then
		add(vec(0.14, 2.1, 2.1), new(0, 0.58, 0) * up, tint or Color3.fromRGB(28, 28, 36), round)
		add(vec(1.3, 1.36, 1.36), new(0, 1.2, 0) * up, tint or Color3.fromRGB(28, 28, 36), round)
		add(vec(0.26, 1.42, 1.42), new(0, 0.78, 0) * up, Color3.fromRGB(196, 50, 60), round)
	elseif kind == "police" or kind == "cap" then
		local paint = tint or (kind == "police" and Color3.fromRGB(34, 48, 96) or Color3.fromRGB(214, 56, 60))
		add(vec(0.6, 1.36, 1.36), new(0, 0.62, 0) * up, paint, round)
		add(vec(1.3, 0.12, 0.8), new(0, 0.42, -0.86), kind == "police" and Color3.fromRGB(20, 22, 30) or paint)
		if kind == "police" then
			add(vec(0.3, 1.7, 1.7), new(0, 0.86, 0) * up, paint, round)
			add(vec(0.4, 0.4, 0.1), new(0, 0.66, -0.7), GOLD)
		end
	elseif kind == "horns" then
		for _, side in { -1, 1 } do
			add(
				vec(0.34, 0.8, 0.34),
				new(side * 0.5, 0.75, 0) * turn(0, 0, side * -0.5),
				tint or Color3.fromRGB(236, 226, 206)
			)
			add(
				vec(0.24, 0.6, 0.24),
				new(side * 0.78, 1.25, 0) * turn(0, 0, side * -0.1),
				tint or Color3.fromRGB(236, 226, 206)
			)
		end
	elseif kind == "halo" then
		for index = 1, 14 do
			local angle = index / 14 * math.pi * 2
			add(
				vec(0.4, 0.14, 0.14),
				new(math.sin(angle) * 0.75, 1.25, math.cos(angle) * 0.75) * turn(0, angle, 0),
				tint or GOLD,
				{ material = NEON }
			)
		end
	elseif kind == "afro" then
		add(vec(2, 2, 2), new(0, 0.62, 0.38), tint or DARK, BALL)
		for _, side in { -1, 1 } do
			add(vec(1.36, 1.5, 1.36), new(side * 0.52, 0.24, 0.4), tint or DARK, BALL)
		end
	elseif kind == "puffs" then
		add(vec(1.34, 0.8, 1.3), new(0, 0.42, 0.1), tint or DARK, BALL)
		for _, side in { -1, 1 } do
			add(vec(0.95, 0.95, 0.95), new(side * 0.74, 0.8, 0.2), tint or DARK, BALL)
		end
	elseif kind == "buzz" then
		add(vec(1.3, 0.86, 1.26), new(0, 0.34, 0.09), tint or DARK, BALL)
	elseif kind == "scarf" then
		local cloth = { material = Enum.Material.Fabric }
		add(vec(1.8, 0.4, 1.36), new(0, 0.86, 0), tint or RED, cloth)
		add(vec(0.44, 1.2, 0.22), new(-0.68, 0.2, -0.62) * turn(0, 0, 0.06), tint or RED, cloth)
	elseif kind == "gem" then
		add(vec(0.52, 0.52, 0.16), new(0.05, 0.12, -0.54) * turn(0, 0, math.pi / 4), tint or GOLD, { material = NEON })
	elseif kind == "cape" then
		add(vec(2.1, 3.5, 0.12), new(0, -0.7, 0.86) * turn(-0.14, 0, 0), tint or RED)
		add(vec(2.3, 0.4, 1.3), new(0, 0.96, 0.05), tint or RED)
	else
		error(
			`There is no "{kind}" to wear. Hats: crown, wizard, top hat, cap, police, horns, halo. Also: scarf, gem, cape`,
			0
		)
	end
	for _, part in pieces do
		part.Anchored = false
		local weld = Instance.new("WeldConstraint")
		weld.Part0, weld.Part1, weld.Parent = on, part, part
	end
end
