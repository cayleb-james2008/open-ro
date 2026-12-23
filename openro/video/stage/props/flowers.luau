-- A small bed of flowers, about 3 studs high.
-- local flowers = Flowers({ color = Color3.fromRGB(255, 132, 170) })
-- flowers:PivotTo(CFrame.new(0, 0, -20)) flowers.Parent = workspace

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
	local petals = options.color or Color3.fromRGB(255, 132, 170)
	local stem, leaf = Color3.fromRGB(92, 164, 76), Color3.fromRGB(116, 194, 88)
	local yellow = Color3.fromRGB(255, 206, 74)
	local bed = Instance.new("Model")
	bed.Name = "Flowers"
	local new, turn = CFrame.new, CFrame.Angles

	add(bed, "Egg", Vector3.new(5.4, 1, 4), new(0, 0, 0), stem)
	-- Two open flowers: a stem, six petals and a middle, turned a little to the front.
	for _, spot in { { -1.3, 2.9, 0.2, Color3.fromRGB(255, 250, 240) }, { 0.7, 2.2, -0.7, petals } } do
		add(bed, "Cylinder", Vector3.new(0.24, spot[2], 0.24), new(spot[1], spot[2] / 2, spot[3]), stem)
		local face = new(spot[1], spot[2] + 0.1, spot[3]) * turn(-0.75, 0, 0)
		for index = 0, 5 do
			add(
				bed,
				"Egg",
				Vector3.new(0.72, 0.26, 1.05),
				face * turn(0, index * math.pi / 3, 0) * new(0, 0, -0.68) * turn(0.2, 0, 0),
				spot[4]
			)
		end
		add(bed, "Egg", Vector3.new(0.86, 0.6, 0.86), face * new(0, 0.1, 0), yellow)
	end
	-- Two closed ones.
	for _, spot in { { 1.9, 2.7, 0.3, yellow }, { -0.3, 1.8, 0.9, petals } } do
		add(bed, "Cylinder", Vector3.new(0.24, spot[2], 0.24), new(spot[1], spot[2] / 2, spot[3]), stem)
		for index = 0, 2 do
			add(
				bed,
				"Egg",
				Vector3.new(0.74, 1.3, 0.62),
				new(spot[1], spot[2] + 0.3, spot[3]) * turn(0, index * 2.1, 0) * new(0, 0, -0.24) * turn(-0.16, 0, 0),
				spot[4]
			)
		end
	end
	for index, spot in { { -2, 0.3 }, { -0.5, -0.9 }, { 1.4, -0.3 }, { 2.4, 0.6 }, { 0.6, 0.6 } } do
		add(
			bed,
			"Egg",
			Vector3.new(0.55, 1.9, 0.26),
			new(spot[1], 0.9, spot[2]) * turn(0, index, 0) * turn(-0.35, 0, 0.25),
			leaf
		)
	end
	bed.WorldPivot = CFrame.new()
	return bed
end
