-- A wooden crate, 4 studs wide.
-- local crate = Crate({ color = Color3.fromRGB(214, 160, 100) })
-- crate:PivotTo(CFrame.new(0, 0, -20)) crate.Parent = workspace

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
	local wood = options.color or Color3.fromRGB(214, 160, 100)
	local frame, dark = wood:Lerp(Color3.fromRGB(110, 60, 40), 0.35), wood:Lerp(Color3.fromRGB(90, 40, 40), 0.55)
	local crate = Instance.new("Model")
	crate.Name = "Crate"
	local new, turn = CFrame.new, CFrame.Angles

	add(crate, "Block", Vector3.new(3.6, 3.6, 3.6), new(0, 2, 0), wood)
	for side = 0, 3 do
		local face = new(0, 2, 0) * turn(0, side * math.pi / 2, 0)
		add(crate, "Block", Vector3.new(0.7, 4, 0.7), face * new(1.65, 0, -1.65), frame)
		add(crate, "Block", Vector3.new(2.7, 0.62, 0.5), face * new(0, 1.69, -1.72), frame)
		add(crate, "Block", Vector3.new(2.7, 0.62, 0.5), face * new(0, -1.69, -1.72), frame)
		add(crate, "Block", Vector3.new(0.6, 3.7, 0.3), face * new(0, 0, -1.75) * turn(0, 0, 0.8), dark)
	end
	for _, across in { -0.92, 0.92 } do
		add(crate, "Block", Vector3.new(0.14, 0.12, 2.6), new(across, 3.8, 0), dark)
	end
	crate.WorldPivot = CFrame.new()
	return crate
end
