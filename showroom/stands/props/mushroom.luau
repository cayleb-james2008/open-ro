-- A big round mushroom with a small one beside it, about 8 studs high.
-- local mushroom = Mushroom({ color = Color3.fromRGB(236, 82, 82) })
-- mushroom:PivotTo(CFrame.new(0, 0, -20)) mushroom.Parent = workspace

-- shape: Block, Ball, Wedge, Cylinder (standing up) or Egg (a ball of any size). size = wide, high, deep.
local function add(model, shape, size, at, color, material)
	local part = Instance.new("Part")
	local small = math.max(size.X, size.Y, size.Z) < 1.3
	part.Anchored, part.CFrame, part.Size, part.Color = true, at, size, color
	part.Material = material or Enum.Material.SmoothPlastic
	part.CanCollide, part.CastShadow = not small and shape ~= "Egg", not small
	if shape == "Cylinder" then -- Roblox lays a cylinder on its side
		part.Shape, part.Size = Enum.PartType.Cylinder, Vector3.new(size.Y, size.X, size.Z)
		part.CFrame = at * CFrame.Angles(0, 0, math.pi / 2)
	elseif shape == "Egg" then
		Instance.new("SpecialMesh", part).MeshType = Enum.MeshType.Sphere
	else
		part.Shape = Enum.PartType[shape]
	end
	part.Parent = model
	return part
end

return function(options)
	options = options or {}
	local cap = options.color or Color3.fromRGB(236, 82, 82)
	local cream, shade = Color3.fromRGB(255, 244, 222), Color3.fromRGB(236, 214, 184)
	local mushroom = Instance.new("Model")
	mushroom.Name = "Mushroom"
	local new, turn = CFrame.new, CFrame.Angles

	-- at = the ground under it, size = 1 for the big one. dots: turn, how far down the cap, how big.
	local function grow(at, size, dots)
		add(mushroom, "Egg", Vector3.new(3.5, 4, 3.5) * size, at * new(0, 1.2 * size, 0), cream)
		add(mushroom, "Cylinder", Vector3.new(2.3, 4.6, 2.3) * size, at * new(0, 2.6 * size, 0), cream)
		add(mushroom, "Cylinder", Vector3.new(3.3, 0.35, 3.3) * size, at * new(0, 4 * size, 0), shade)
		add(mushroom, "Egg", Vector3.new(8, 1.7, 8) * size, at * new(0, 5 * size, 0), shade)
		add(mushroom, "Egg", Vector3.new(8.4, 5.2, 8.4) * size, at * new(0, 5.7 * size, 0), cap)
		for _, dot in dots do
			-- A dot sits on the skin of the cap and looks away from it.
			local along, down = dot[1], dot[2]
			local on = Vector3.new(
				math.sin(along) * math.sin(down) * 4.15,
				math.cos(down) * 2.55,
				-math.cos(along) * math.sin(down) * 4.15
			)
			local out = Vector3.new(on.X / 17.6, on.Y / 6.8, on.Z / 17.6)
			local face =
				CFrame.lookAt(on * size, (on + out) * size, if down < 0.2 then Vector3.xAxis else Vector3.yAxis)
			add(mushroom, "Egg", Vector3.new(dot[3], dot[3], 0.45) * size, at * new(0, 5.7 * size, 0) * face, cream)
		end
	end
	grow(new(0.8, 0, 0), 1, {
		{ 0, 0.1, 1.9 },
		{ 0.2, 0.95, 1.7 },
		{ 1.35, 1, 1.4 },
		{ -0.85, 1.05, 1.3 },
		{ 2.6, 0.9, 1.7 },
		{ -2.2, 0.9, 1.5 },
	})
	grow(
		new(-3.9, 0, -1.5) * turn(0, 0.6, 0.14),
		0.45,
		{ { 0, 0.1, 1.9 }, { 0.6, 1, 1.8 }, { -0.8, 1, 1.6 }, { 2.4, 0.95, 1.9 } }
	)
	add(mushroom, "Egg", Vector3.new(5.4, 0.9, 4.6), new(0.6, 0, 0), Color3.fromRGB(112, 190, 86))
	mushroom.WorldPivot = CFrame.new()
	return mushroom
end
