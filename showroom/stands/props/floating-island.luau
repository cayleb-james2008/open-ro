-- A small island that floats in the sky, 18 studs wide. You can stand on it: the grass is where you put it.
-- local island = FloatingIsland({ color = Color3.fromRGB(122, 200, 88) }) -- the grass
-- island:PivotTo(CFrame.new(0, 30, -40)) island.Parent = workspace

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
	local grass = options.color or Color3.fromRGB(122, 200, 88)
	local edge = grass:Lerp(Color3.fromRGB(20, 100, 80), 0.3)
	local earth, dark = Color3.fromRGB(178, 126, 84), Color3.fromRGB(140, 96, 72)
	local stone = Color3.fromRGB(150, 146, 166)
	local island = Instance.new("Model")
	island.Name = "FloatingIsland"
	local new, turn = CFrame.new, CFrame.Angles

	add(island, "Cylinder", Vector3.new(18, 1.4, 18), new(0, -0.7, 0), grass)
	add(island, "Cylinder", Vector3.new(18.5, 0.7, 18.5), new(0, -1.15, 0), edge)
	-- Grass hangs over the edge in round drops.
	for index = 0, 11 do
		local around = turn(0, index * math.pi / 6, 0)
		add(island, "Egg", Vector3.new(3.4, 2 + index % 3 * 0.7, 1.4), around * new(0, -1.6, -8.7), edge)
	end
	-- Earth and stone, each piece smaller and lower than the one above.
	for _, lump in
		{
			{ 17, 5, 17, 0, -2.6, 0, earth },
			{ 12.5, 6.4, 12.5, 0.8, -5, 0.3, dark },
			{ 6.4, 5, 6, -4, -5, -2.2, earth },
			{ 5.6, 5.4, 5.6, 4.6, -5.2, 2.4, earth },
			{ 7.6, 7, 7.4, 0, -8, 0.4, stone },
			{ 3.8, 6, 3.8, 0.6, -11, 0.2, stone:Lerp(dark, 0.4) },
			{ 2.6, 4, 2.6, -3, -8, 1.2, stone },
		}
	do
		add(island, "Egg", Vector3.new(lump[1], lump[2], lump[3]), new(lump[4], lump[5], lump[6]), lump[7])
	end
	-- A little life on top.
	add(island, "Egg", Vector3.new(4.6, 0.8, 3.6), new(4.6, 0, 3.6), grass:Lerp(Color3.fromRGB(255, 240, 120), 0.3))
	add(island, "Egg", Vector3.new(2.6, 1.9, 2.2), new(-5.4, 0.4, 4.4), stone:Lerp(Color3.new(1, 1, 1), 0.35))
	add(island, "Egg", Vector3.new(1.6, 1.1, 1.5), new(-3.7, 0.2, 5.4), stone:Lerp(Color3.new(1, 1, 1), 0.2))
	for index, spot in { { 5.4, -4.4 }, { 6.4, -3.2 }, { -6.4, -2.6 }, { -2.4, 6.8 }, { 3.2, 6.6 } } do
		add(
			island,
			"Ball",
			Vector3.one * 0.7,
			new(spot[1], 0.35, spot[2]),
			if index % 2 == 0 then Color3.fromRGB(255, 220, 96) else Color3.fromRGB(255, 160, 200)
		)
	end
	island.WorldPivot = CFrame.new()
	return island
end
