-- A wishing well with a small roof and a bucket, about 10 studs high.
-- local well = Well({ color = Color3.fromRGB(226, 98, 86) }) -- the roof
-- well:PivotTo(CFrame.new(0, 0, -20)) well.Parent = workspace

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
	local roof = options.color or Color3.fromRGB(226, 98, 86)
	local stone, light = Color3.fromRGB(178, 180, 194), Color3.fromRGB(208, 210, 220)
	local wood, dark = Color3.fromRGB(170, 116, 72), Color3.fromRGB(130, 86, 54)
	local well = Instance.new("Model")
	well.Name = "Well"
	local new, turn = CFrame.new, CFrame.Angles

	add(well, "Cylinder", Vector3.new(7, 0.6, 7), new(0, 0.3, 0), stone:Lerp(dark, 0.25))
	add(well, "Cylinder", Vector3.new(6, 2.6, 6), new(0, 1.7, 0), stone)
	for index = 0, 9 do
		local around = turn(0, index * math.pi / 5, 0)
		local high = if index % 2 == 0 then 1.1 else 2
		add(
			well,
			"Block",
			Vector3.new(1.5, 0.75, 0.4),
			around * new(0, high, -2.93),
			if index % 3 == 0 then light else stone:Lerp(dark, 0.18)
		)
	end
	add(well, "Cylinder", Vector3.new(6.7, 0.6, 6.7), new(0, 3.1, 0), light)
	add(well, "Cylinder", Vector3.new(4.9, 0.1, 4.9), new(0, 3.4, 0), Color3.fromRGB(64, 92, 140))
	add(well, "Cylinder", Vector3.new(4.5, 0.1, 4.5), new(0, 3.44, 0), Color3.fromRGB(86, 190, 236))

	for _, side in { -2.8, 2.8 } do
		add(well, "Cylinder", Vector3.new(0.7, 5.8, 0.7), new(side, 6, 0), wood)
	end
	add(well, "Cylinder", Vector3.new(0.6, 6.6, 0.6), new(0, 6.4, 0) * turn(0, 0, math.pi / 2), dark)
	add(well, "Cylinder", Vector3.new(1, 2, 1), new(0, 6.4, 0) * turn(0, 0, math.pi / 2), Color3.fromRGB(240, 220, 170))
	add(well, "Block", Vector3.new(0.3, 1.3, 0.3), new(3.4, 5.9, 0), dark)
	add(well, "Cylinder", Vector3.new(0.16, 1.5, 0.16), new(0.2, 5.6, -0.4), Color3.fromRGB(240, 220, 170))
	add(well, "Cylinder", Vector3.new(1.4, 1.2, 1.4), new(0.2, 4.3, -0.4), wood)
	add(well, "Cylinder", Vector3.new(1.55, 0.3, 1.55), new(0.2, 4.7, -0.4), Color3.fromRGB(96, 106, 142))

	for _, side in { -1, 1 } do
		local half = new(0, 10.2, 0) * turn(side * 0.68, 0, 0)
		add(well, "Block", Vector3.new(8.2, 0.5, 4.2), half * new(0, 0, side * 2), roof)
		add(
			well,
			"Block",
			Vector3.new(8.5, 0.55, 0.6),
			half * new(0, -0.02, side * 3.9),
			roof:Lerp(Color3.new(1, 1, 1), 0.35)
		)
	end
	add(
		well,
		"Cylinder",
		Vector3.new(0.8, 8.5, 0.8),
		new(0, 10.3, 0) * turn(0, 0, math.pi / 2),
		roof:Lerp(Color3.new(1, 1, 1), 0.35)
	)
	well.WorldPivot = CFrame.new()
	return well
end
