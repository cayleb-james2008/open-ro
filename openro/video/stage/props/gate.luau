-- A wooden gate between two stone towers, about 15 studs high and 20 wide. Its two doors open.
-- local gate = Gate({ color = Color3.fromRGB(92, 140, 230) }) -- the roofs and flags
-- gate:PivotTo(CFrame.new(0, 0, -20)) gate.Parent = workspace
-- gate.LeftDoor:PivotTo(gate.LeftDoor:GetPivot() * CFrame.Angles(0, math.rad(95), 0)) -- opens it; the right one with -95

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
	local paint = options.color or Color3.fromRGB(92, 140, 230)
	local stone, light = Color3.fromRGB(186, 188, 202), Color3.fromRGB(216, 218, 228)
	local wood, dark = Color3.fromRGB(190, 134, 84), Color3.fromRGB(126, 84, 56)
	local gold = Color3.fromRGB(255, 200, 80)
	local gate = Instance.new("Model")
	gate.Name = "Gate"
	local new, turn = CFrame.new, CFrame.Angles

	for _, side in { -1, 1 } do
		local at = new(side * 7.6, 0, 0)
		add(gate, "Cylinder", Vector3.new(5.4, 1, 5.4), at * new(0, 0.5, 0), stone:Lerp(dark, 0.2))
		add(gate, "Cylinder", Vector3.new(4.6, 10, 4.6), at * new(0, 5, 0), stone)
		add(gate, "Cylinder", Vector3.new(5.5, 1.2, 5.5), at * new(0, 10.2, 0), light)
		-- The pointed roof: three rounds, each one smaller.
		add(
			gate,
			"Cylinder",
			Vector3.new(6, 0.6, 6),
			at * new(0, 11.1, 0),
			paint:Lerp(Color3.fromRGB(20, 20, 80), 0.25)
		)
		add(gate, "Egg", Vector3.new(5.6, 4.6, 5.6), at * new(0, 11.4, 0), paint)
		add(gate, "Egg", Vector3.new(3, 4.6, 3), at * new(0, 13, 0), paint)
		add(gate, "Ball", Vector3.one * 1, at * new(0, 15.5, 0), gold)
		for index, spot in { { 0.5, 3 }, { -0.7, 5.4 }, { 0.3, 7.8 } } do
			add(
				gate,
				"Block",
				Vector3.new(1.5, 0.75, 0.4),
				at * turn(0, spot[1], 0) * new(0, spot[2], -2.22),
				if index == 2 then light else stone:Lerp(dark, 0.18)
			)
		end

		-- A door of three planks. Its pivot is the hinge at the tower.
		local door = Instance.new("Model")
		door.Name = if side < 0 then "RightDoor" else "LeftDoor"
		for index = 0, 2 do
			add(
				door,
				"Block",
				Vector3.new(1.72, 7.6 + index * 0.5, 0.6),
				new(side * (4.5 - index * 1.76), 4 + index * 0.25, 0),
				if index == 1 then wood:Lerp(light, 0.2) else wood
			)
		end
		for _, high in { 2, 6 } do
			add(door, "Block", Vector3.new(4.9, 0.6, 0.85), new(side * 2.8, high, 0), dark)
		end
		add(door, "Ball", Vector3.one * 0.8, new(side * 0.85, 4, -0.6), gold)
		door.WorldPivot = new(side * 5.35, 0, 0)
		door.Parent = gate
	end
	-- The beam over the doors.
	add(gate, "Block", Vector3.new(11, 1.3, 1.6), new(0, 9.4, 0), dark)
	add(gate, "Cylinder", Vector3.new(2.7, 0.5, 2.7), new(0, 9.5, -0.75) * turn(math.pi / 2, 0, 0), gold)
	add(gate, "Cylinder", Vector3.new(2, 0.5, 2), new(0, 9.5, -0.9) * turn(math.pi / 2, 0, 0), paint)
	gate.WorldPivot = CFrame.new()
	return gate
end
