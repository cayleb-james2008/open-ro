-- A park bench for three, about 7 studs wide.
-- local bench = Bench({ color = Color3.fromRGB(240, 104, 88) })
-- bench:PivotTo(CFrame.new(0, 0, -20)) bench.Parent = workspace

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
	local paint = options.color or Color3.fromRGB(240, 104, 88)
	local light = paint:Lerp(Color3.fromRGB(255, 220, 150), 0.25)
	local metal = Color3.fromRGB(70, 78, 112)
	local bench = Instance.new("Model")
	bench.Name = "Bench"
	local new, turn = CFrame.new, CFrame.Angles

	for index, deep in { -0.95, 0, 0.95 } do
		add(bench, "Block", Vector3.new(7, 0.4, 0.82), new(0, 2.1, deep), if index == 2 then light else paint)
	end
	-- The front edge is round, so it looks soft to sit on.
	add(bench, "Cylinder", Vector3.new(0.4, 7, 0.4), new(0, 2.1, -1.36) * turn(0, 0, math.pi / 2), paint)
	local back = new(0, 2.5, 1.45) * turn(0.2, 0, 0)
	for index, high in { 0.75, 1.75 } do
		add(bench, "Block", Vector3.new(7, 0.82, 0.36), back * new(0, high, 0), if index == 1 then paint else light)
	end
	add(bench, "Cylinder", Vector3.new(0.5, 7, 0.5), back * new(0, 2.3, 0) * turn(0, 0, math.pi / 2), paint)
	for _, side in { -2.9, 2.9 } do
		add(bench, "Cylinder", Vector3.new(0.5, 2, 0.5), new(side, 1, -0.9), metal)
		add(bench, "Cylinder", Vector3.new(0.5, 4.8, 0.5), new(side, 2.3, 1.5) * turn(0.2, 0, 0), metal)
		add(bench, "Cylinder", Vector3.new(0.42, 1.6, 0.42), new(side, 2.8, -1.1), metal)
		add(bench, "Cylinder", Vector3.new(0.55, 2.9, 0.55), new(side, 3.6, 0.1) * turn(math.pi / 2, 0, 0), metal)
		add(bench, "Ball", Vector3.one * 0.75, new(side, 3.6, -1.35), metal)
	end
	bench.WorldPivot = CFrame.new()
	return bench
end
