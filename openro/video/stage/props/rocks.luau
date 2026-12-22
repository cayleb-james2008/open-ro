-- Three mossy rocks, about 4 studs high.
-- local rocks = Rocks({ color = Color3.fromRGB(168, 172, 186), moss = Color3.fromRGB(122, 190, 84) })
-- rocks:PivotTo(CFrame.new(0, 0, -20)) rocks.Parent = workspace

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
	local stone = options.color or Color3.fromRGB(168, 172, 186)
	local moss = options.moss or Color3.fromRGB(122, 190, 84)
	local dark, light = stone:Lerp(Color3.fromRGB(60, 60, 100), 0.25), stone:Lerp(Color3.new(1, 1, 1), 0.28)
	local rocks = Instance.new("Model")
	rocks.Name = "Rocks"
	local new, turn = CFrame.new, CFrame.Angles

	-- Each rock is three blocks turned against each other, so it gets many flat sides.
	for _, rock in
		{
			{ 4.4, 3.6, 4, 0, 1.4, 0.4, 0.2, stone },
			{ 3, 2.4, 2.8, 3, 0.9, -0.6, 0.9, light },
			{ 2.6, 1.8, 2.4, -2.7, 0.6, -0.9, 0.5, dark },
		}
	do
		local at = new(rock[4], rock[5], rock[6]) * turn(0, rock[7], 0)
		local size = Vector3.new(rock[1], rock[2], rock[3])
		add(rocks, "Block", size, at * turn(0.24, 0, -0.18), rock[8])
		add(rocks, "Block", size * 0.96, at * turn(-0.2, 0.75, 0.24), rock[8]:Lerp(dark, 0.3))
		add(
			rocks,
			"Block",
			size * Vector3.new(1.12, 0.7, 1.12),
			at * new(0, -0.3, 0) * turn(0.1, 1.3, 0.16),
			rock[8]:Lerp(dark, 0.15)
		)
		add(
			rocks,
			"Egg",
			size * Vector3.new(0.94, 0.4, 0.94),
			at * new(0, rock[2] * 0.5, 0) * turn(0.05, 0, 0.08),
			moss
		)
	end
	for _, spot in { { 1.6, -2.6, 0.9 }, { -0.6, -2.8, 0.6 }, { 4.6, 1, 0.8 } } do
		add(rocks, "Egg", Vector3.new(spot[3] * 1.3, spot[3], spot[3]), new(spot[1], spot[3] * 0.3, spot[2]), light)
	end
	rocks.WorldPivot = CFrame.new()
	return rocks
end
