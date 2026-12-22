-- A round tree with apples, about 17 studs high.
-- local tree = TreeRound({ color = Color3.fromRGB(98, 184, 78), fruit = Color3.fromRGB(240, 82, 74) })
-- tree:PivotTo(CFrame.new(0, 0, -20)) tree.Parent = workspace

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
	local leaves = options.color or Color3.fromRGB(98, 184, 78)
	local fruit = options.fruit or Color3.fromRGB(240, 82, 74)
	local dark, light = leaves:Lerp(Color3.fromRGB(20, 70, 70), 0.3), leaves:Lerp(Color3.fromRGB(255, 240, 120), 0.35)
	local bark, shade = Color3.fromRGB(156, 106, 66), Color3.fromRGB(126, 82, 52)
	local tree = Instance.new("Model")
	tree.Name = "RoundTree"
	local new, turn = CFrame.new, CFrame.Angles

	add(tree, "Cylinder", Vector3.new(2, 8, 2), new(0, 4, 0), bark)
	for index = 0, 3 do
		local around = turn(0, index * math.pi / 2 + 0.4, 0)
		add(tree, "Egg", Vector3.new(1.5, 1.5, 3), around * new(0, 0.3, -1), if index % 2 == 0 then bark else shade)
	end
	add(tree, "Cylinder", Vector3.new(0.9, 4, 0.9), new(1.3, 7.2, 0) * turn(0, 0, -0.75), shade)
	add(tree, "Cylinder", Vector3.new(0.8, 3.6, 0.8), new(-1.2, 6.9, -0.3) * turn(0.2, 0, 0.8), shade)

	for _, leaf in
		{
			{ 7.4, 5.6, 7.2, 3.6, 9.4, 0.4, dark },
			{ 7.2, 5.4, 7, -3.7, 9.2, 0.6, dark },
			{ 6.8, 5.2, 6.6, 0.2, 9, -3.5, dark },
			{ 6.8, 5.2, 6.6, 0, 9.4, 3.5, dark },
			{ 10.6, 7.6, 10.4, 0, 11.6, 0, leaves },
			{ 6, 4.6, 5.8, 2.6, 13.4, -1.4, leaves },
			{ 6.6, 4.8, 6.4, -1.3, 14.3, 0.2, light },
		}
	do
		add(tree, "Egg", Vector3.new(leaf[1], leaf[2], leaf[3]), new(leaf[4], leaf[5], leaf[6]), leaf[7])
	end
	for _, spot in
		{
			{ -3.6, 10.6, -4 },
			{ 1.3, 9.2, -6.3 },
			{ 4.6, 11.5, -3.2 },
			{ 5.7, 9.4, 2.4 },
			{ -5.3, 9.8, 3 },
			{ 0.6, 12.9, -4.4 },
		}
	do
		add(tree, "Ball", Vector3.one * 1.15, new(spot[1], spot[2], spot[3]), fruit)
	end
	tree.WorldPivot = CFrame.new()
	return tree
end
