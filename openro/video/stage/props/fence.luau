-- A piece of garden fence, 8 studs long. Put the next one 8 studs further along.
-- local fence = Fence({ color = Color3.fromRGB(255, 250, 238) })
-- fence:PivotTo(CFrame.new(0, 0, -20)) fence.Parent = workspace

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
	local paint = options.color or Color3.fromRGB(255, 250, 238)
	local shade = paint:Lerp(Color3.fromRGB(120, 100, 130), 0.22)
	local fence = Instance.new("Model")
	fence.Name = "Fence"
	local new, turn = CFrame.new, CFrame.Angles

	for _, high in { 1.05, 2.35 } do
		add(fence, "Cylinder", Vector3.new(0.42, 8, 0.42), new(0, high, 0.3) * turn(0, 0, math.pi / 2), shade)
	end
	for index = 0, 4 do
		local across, high = index * 1.45 - 2.9, if index % 2 == 0 then 2.5 else 2.8
		add(fence, "Block", Vector3.new(1.05, high, 0.4), new(across, high / 2 + 0.2, 0), paint)
		add(
			fence,
			"Cylinder",
			Vector3.new(1.05, 0.4, 1.05),
			new(across, high + 0.2, 0) * turn(math.pi / 2, 0, 0),
			paint
		)
	end
	add(fence, "Cylinder", Vector3.new(0.95, 3.7, 0.95), new(-4, 1.85, 0.2), shade)
	add(fence, "Ball", Vector3.one * 1.3, new(-4, 4, 0.2), paint)
	fence.WorldPivot = CFrame.new()
	return fence
end
