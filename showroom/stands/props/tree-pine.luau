-- A tall pine tree, about 18 studs high. snow = true puts snow on it.
-- local pine = TreePine({ color = Color3.fromRGB(52, 142, 98), snow = false })
-- pine:PivotTo(CFrame.new(0, 0, -20)) pine.Parent = workspace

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
	local needles = options.color or Color3.fromRGB(52, 142, 98)
	local pine = Instance.new("Model")
	pine.Name = "Pine"
	local new = CFrame.new

	add(pine, "Cylinder", Vector3.new(1.9, 5, 1.9), new(0, 2.5, 0), Color3.fromRGB(150, 102, 64))
	add(pine, "Egg", Vector3.new(3.4, 1.5, 3.4), new(0, 0.2, 0), Color3.fromRGB(122, 80, 50))
	-- How wide each skirt is and how high it hangs, from the ground up. Each one is a flat round with a bell on it.
	for index, layer in { { 10.6, 4.6 }, { 8.8, 7.7 }, { 7, 10.6 }, { 5, 13.2 } } do
		local wide, high = layer[1], layer[2]
		local tone = needles:Lerp(Color3.fromRGB(190, 226, 110), (index - 1) * 0.1)
		add(pine, "Egg", Vector3.new(wide, 2.9, wide), new(0, high, 0), tone:Lerp(Color3.fromRGB(10, 50, 70), 0.24))
		add(pine, "Egg", Vector3.new(wide * 0.86, 5.4, wide * 0.86), new(0, high + 1, 0), tone)
		if options.snow then
			add(
				pine,
				"Egg",
				Vector3.new(wide * 0.74, 3.4, wide * 0.74),
				new(0.1, high + 2.15, 0),
				Color3.fromRGB(246, 250, 255)
			)
		end
	end
	add(
		pine,
		"Egg",
		Vector3.new(2.6, 5.4, 2.6),
		new(0, 15.7, 0),
		if options.snow then Color3.fromRGB(246, 250, 255) else needles:Lerp(Color3.fromRGB(190, 226, 110), 0.4)
	)
	pine.WorldPivot = CFrame.new()
	return pine
end
