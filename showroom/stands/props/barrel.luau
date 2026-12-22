-- A round barrel, about 5 studs high.
-- local barrel = Barrel({ color = Color3.fromRGB(188, 128, 78) })
-- barrel:PivotTo(CFrame.new(0, 0, -20)) barrel.Parent = workspace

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
	local wood = options.color or Color3.fromRGB(188, 128, 78)
	local dark, light = wood:Lerp(Color3.fromRGB(60, 20, 30), 0.3), wood:Lerp(Color3.fromRGB(255, 220, 160), 0.3)
	local metal = Color3.fromRGB(96, 106, 142)
	local barrel = Instance.new("Model")
	barrel.Name = "Barrel"
	local new, turn = CFrame.new, CFrame.Angles

	for index, wide in { 3.3, 3.8, 4, 3.8, 3.3 } do
		add(
			barrel,
			"Cylinder",
			Vector3.new(wide, 1, wide),
			new(0, index - 0.5, 0),
			if index == 3 then light elseif index % 2 == 0 then wood else dark
		)
	end
	for _, band in { { 0.45, 3.5 }, { 1.45, 4 }, { 3.55, 4 }, { 4.55, 3.5 } } do
		add(barrel, "Cylinder", Vector3.new(band[2], 0.42, band[2]), new(0, band[1], 0), metal)
	end
	add(barrel, "Cylinder", Vector3.new(2.8, 0.2, 2.8), new(0, 5.02, 0), light)
	add(barrel, "Cylinder", Vector3.new(0.7, 0.3, 0.7), new(0.6, 5.1, -0.5), dark)
	-- The cork where the juice comes out.
	add(
		barrel,
		"Cylinder",
		Vector3.new(0.75, 0.6, 0.75),
		new(0, 1.5, -2.1) * turn(math.pi / 2, 0, 0),
		Color3.fromRGB(240, 206, 150)
	)
	barrel.WorldPivot = CFrame.new()
	return barrel
end
