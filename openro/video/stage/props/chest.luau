-- A treasure chest with a lid that opens, about 6 studs wide.
-- local chest = Chest({ color = Color3.fromRGB(176, 104, 62) })
-- chest:PivotTo(CFrame.new(0, 0, -20)) chest.Parent = workspace
-- chest.Lid:PivotTo(chest.Lid:GetPivot() * CFrame.Angles(math.rad(105), 0, 0)) -- opens it; the lid turns on its hinge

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
	local wood = options.color or Color3.fromRGB(176, 104, 62)
	local dark, light = wood:Lerp(Color3.fromRGB(50, 10, 40), 0.35), wood:Lerp(Color3.fromRGB(255, 210, 140), 0.18)
	local gold, pale = Color3.fromRGB(255, 196, 62), Color3.fromRGB(255, 226, 120)
	local chest = Instance.new("Model")
	chest.Name = "Chest"
	local new, turn = CFrame.new, CFrame.Angles

	add(chest, "Block", Vector3.new(5.6, 2.5, 3.6), new(0, 1.45, 0), wood)
	add(chest, "Block", Vector3.new(6.1, 0.5, 4.1), new(0, 0.3, 0), dark)
	for _, side in { -1, 1 } do
		add(chest, "Block", Vector3.new(0.7, 2.85, 4), new(side * 2.05, 1.45, 0), gold)
		add(chest, "Block", Vector3.new(0.3, 0.45, 3.9), new(side * 2.75, 2.6, 0), dark)
		add(chest, "Block", Vector3.new(5.6, 0.45, 0.3), new(0, 2.6, side * 1.8), dark)
	end
	-- What is inside.
	add(chest, "Block", Vector3.new(5.2, 0.2, 3.3), new(0, 2.65, 0), Color3.fromRGB(70, 34, 40))
	add(chest, "Egg", Vector3.new(4.9, 1.7, 3), new(0, 2.6, 0.1), gold)
	for index, spot in { { -1.3, -0.7 }, { 0.3, -1 }, { 1.4, -0.4 }, { -0.4, 0.3 } } do
		add(chest, "Cylinder", Vector3.new(1, 0.22, 1), new(spot[1], 3.25, spot[2]) * turn(-0.5, index, 0.35), pale)
	end
	add(chest, "Ball", Vector3.one * 0.8, new(1, 3.4, 0.4), Color3.fromRGB(84, 206, 240))
	add(chest, "Ball", Vector3.one * 0.7, new(-1.7, 3.2, 0.5), Color3.fromRGB(240, 84, 130))

	-- The lid is a model of its own, and its pivot is the hinge at the back.
	local lid = Instance.new("Model")
	lid.Name = "Lid"
	for index = -2, 2 do
		local slab = new(0, 2.85, 0) * turn(index * 0.62, 0, 0) * new(0, 1.62, 0)
		add(lid, "Block", Vector3.new(5.6, 0.4, 1.32), slab, if index % 2 == 0 then wood else light)
		for _, side in { -2.05, 2.05 } do
			add(lid, "Block", Vector3.new(0.7, 0.45, 1.4), slab * new(side, 0.08, 0), gold)
		end
	end
	for _, side in { -2.68, 2.68 } do
		add(lid, "Block", Vector3.new(0.3, 1.5, 1.9), new(side, 3.6, 0), dark)
		add(lid, "Wedge", Vector3.new(0.3, 1.3, 0.8), new(side, 3.5, -1.33), dark)
		add(lid, "Wedge", Vector3.new(0.3, 1.3, 0.8), new(side, 3.5, 1.33) * turn(0, math.pi, 0), dark)
	end
	add(lid, "Block", Vector3.new(1.3, 1.3, 0.4), new(0, 2.8, -1.95), gold)
	add(lid, "Cylinder", Vector3.new(0.5, 0.2, 0.5), new(0, 2.8, -2.15) * turn(math.pi / 2, 0, 0), dark)
	lid.WorldPivot = new(0, 2.8, 1.8)
	lid.Parent = chest
	chest.WorldPivot = CFrame.new()
	return chest
end
