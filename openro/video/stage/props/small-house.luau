-- A cosy little house, about 14 studs high. The door is in the front.
-- local house = SmallHouse({ color = Color3.fromRGB(236, 100, 88), walls = Color3.fromRGB(255, 244, 220) })
-- house:PivotTo(CFrame.new(0, 0, -20)) house.Parent = workspace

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
	local roof = options.color or Color3.fromRGB(236, 100, 88)
	local walls = options.walls or Color3.fromRGB(255, 244, 220)
	local wood, dark = Color3.fromRGB(176, 120, 76), Color3.fromRGB(132, 88, 58)
	local white, pane = Color3.fromRGB(255, 255, 250), Color3.fromRGB(140, 214, 248)
	local stone = Color3.fromRGB(182, 184, 198)
	local house = Instance.new("Model")
	house.Name = "SmallHouse"
	local new, turn = CFrame.new, CFrame.Angles

	add(house, "Block", Vector3.new(12, 0.9, 11), new(0, 0.45, 0), stone)
	add(house, "Block", Vector3.new(11, 6.6, 10), new(0, 4.1, 0), walls)
	for _, spot in { { -5.5, -5 }, { 5.5, -5 }, { -5.5, 5 }, { 5.5, 5 } } do
		add(house, "Cylinder", Vector3.new(1.1, 6.8, 1.1), new(spot[1], 4.2, spot[2]), wood)
	end
	-- The points of the wall under the roof, front and back.
	for _, side in { -1, 1 } do
		add(
			house,
			"Wedge",
			Vector3.new(9.8, 5, 5.5),
			new(side * 2.75, 9.9, 0) * turn(0, side * math.pi / 2, 0) * turn(0, math.pi, 0),
			walls
		)
		local half = new(0, 13.3, 0) * turn(0, 0, side * -0.76)
		add(house, "Block", Vector3.new(9.2, 0.8, 12.4), half * new(side * 4.4, 0, 0), roof)
		add(
			house,
			"Cylinder",
			Vector3.new(1.15, 12.4, 1.15),
			half * new(side * 8.9, 0, 0) * turn(math.pi / 2, 0, 0),
			roof:Lerp(Color3.new(1, 1, 1), 0.3)
		)
	end
	add(
		house,
		"Cylinder",
		Vector3.new(1.3, 12.8, 1.3),
		new(0, 13.4, 0) * turn(math.pi / 2, 0, 0),
		roof:Lerp(Color3.new(1, 1, 1), 0.3)
	)

	-- The door has a round top.
	add(house, "Block", Vector3.new(3.6, 4.2, 0.5), new(0, 2.9, -5.05), dark)
	add(house, "Cylinder", Vector3.new(3.6, 0.5, 3.6), new(0, 5, -5.05) * turn(math.pi / 2, 0, 0), dark)
	add(house, "Block", Vector3.new(2.8, 4.1, 0.5), new(0, 2.85, -5.2), roof)
	add(house, "Cylinder", Vector3.new(2.8, 0.5, 2.8), new(0, 4.9, -5.2) * turn(math.pi / 2, 0, 0), roof)
	add(house, "Ball", Vector3.one * 0.5, new(0.95, 3.2, -5.5), Color3.fromRGB(255, 206, 80))
	add(house, "Cylinder", Vector3.new(4.6, 0.5, 4.6), new(0, 0.35, -5.6), stone:Lerp(white, 0.4))
	for _, side in { -3.75, 3.75 } do
		add(house, "Block", Vector3.new(2.3, 2.5, 0.4), new(side, 4.7, -5.05), white)
		add(house, "Block", Vector3.new(1.75, 1.95, 0.4), new(side, 4.7, -5.15), pane)
		add(house, "Block", Vector3.new(0.22, 2, 0.44), new(side, 4.7, -5.2), white)
		add(house, "Block", Vector3.new(2.6, 0.7, 0.9), new(side, 3.2, -5.4), wood)
		add(house, "Egg", Vector3.new(2.5, 1, 1), new(side, 3.65, -5.45), Color3.fromRGB(112, 190, 86))
	end
	add(house, "Cylinder", Vector3.new(2.3, 0.4, 2.3), new(0, 9.4, -5) * turn(math.pi / 2, 0, 0), white)
	add(house, "Cylinder", Vector3.new(1.7, 0.4, 1.7), new(0, 9.4, -5.1) * turn(math.pi / 2, 0, 0), pane)
	add(house, "Block", Vector3.new(1.8, 5, 1.8), new(3.6, 12.4, 2.4), stone)
	add(house, "Block", Vector3.new(2.3, 0.6, 2.3), new(3.6, 15, 2.4), stone:Lerp(white, 0.4))
	house.WorldPivot = CFrame.new()
	return house
end
