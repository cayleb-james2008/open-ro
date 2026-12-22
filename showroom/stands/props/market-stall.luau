-- A market stall with a striped roof and fruit to sell, about 11 studs wide.
-- local stall = MarketStall({ color = Color3.fromRGB(240, 96, 84) }) -- the stripes
-- stall:PivotTo(CFrame.new(0, 0, -20)) stall.Parent = workspace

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
	local stripe, cream = options.color or Color3.fromRGB(240, 96, 84), Color3.fromRGB(255, 248, 230)
	local wood, dark = Color3.fromRGB(198, 142, 90), Color3.fromRGB(150, 100, 62)
	local stall = Instance.new("Model")
	stall.Name = "MarketStall"
	local new, turn = CFrame.new, CFrame.Angles

	for _, side in { -4.9, 4.9 } do
		add(stall, "Cylinder", Vector3.new(0.7, 8, 0.7), new(side, 4, -2.6), dark)
		add(stall, "Cylinder", Vector3.new(0.7, 10, 0.7), new(side, 5, 2.8), dark)
	end
	add(stall, "Block", Vector3.new(9.2, 3, 2.4), new(0, 1.5, -1.6), dark)
	for index = 0, 4 do
		add(
			stall,
			"Block",
			Vector3.new(1.7, 2.7, 0.3),
			new(index * 1.85 - 3.7, 1.45, -2.9),
			if index % 2 == 0 then wood else wood:Lerp(cream, 0.25)
		)
	end
	add(stall, "Block", Vector3.new(10.6, 0.45, 3.3), new(0, 3.15, -1.7), wood)

	-- The roof leans to the front. Each stripe ends in a round flap.
	local roof = new(0, 9.1, 0) * turn(-0.27, 0, 0)
	for index = 0, 6 do
		local across, tone = index * 1.75 - 5.25, if index % 2 == 0 then stripe else cream
		add(stall, "Block", Vector3.new(1.75, 0.4, 8), roof * new(across, 0, 0), tone)
		add(
			stall,
			"Cylinder",
			Vector3.new(1.75, 0.38, 1.75),
			roof * new(across, -0.1, -4) * turn(math.pi / 2 + 0.27, 0, 0),
			tone
		)
	end

	-- Two boxes, one with apples and one with lemons.
	for _, box in { { -2.4, Color3.fromRGB(232, 74, 66) }, { 2.4, Color3.fromRGB(255, 214, 70) } } do
		add(
			stall,
			"Block",
			Vector3.new(3.4, 0.9, 2.2),
			new(box[1], 3.8, -1.7) * turn(0.12, 0, 0),
			wood:Lerp(cream, 0.35)
		)
		for _, spot in { { -1.05, -0.45 }, { 0, -0.55 }, { 1.05, -0.45 }, { -0.5, 0.35 }, { 0.55, 0.4 } } do
			add(stall, "Ball", Vector3.one * 1.1, new(box[1] + spot[1], 4.35, -1.7 + spot[2]), box[2])
		end
	end
	stall.WorldPivot = CFrame.new()
	return stall
end
