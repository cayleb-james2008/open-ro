-- A small round bridge you can walk over, 16 studs long and 8 wide. It goes from the front to the back.
-- local bridge = Bridge({ color = Color3.fromRGB(206, 148, 94) })
-- bridge:PivotTo(CFrame.new(0, 0, -20)) bridge.Parent = workspace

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
	local wood = options.color or Color3.fromRGB(206, 148, 94)
	local light, dark = wood:Lerp(Color3.fromRGB(255, 236, 190), 0.3), wood:Lerp(Color3.fromRGB(90, 40, 40), 0.4)
	local bridge = Instance.new("Model")
	bridge.Name = "Bridge"
	local new, turn = CFrame.new, CFrame.Angles

	-- The planks lie on a big circle whose middle is far below.
	local round = 17
	local function on(angle, across, high)
		return new(0, 2.4 - round, 0) * turn(angle, 0, 0) * new(across, round + high, 0)
	end
	for index = -4, 4 do
		add(bridge, "Block", Vector3.new(8, 0.5, 1.86), on(index * 0.112, 0, 0), if index % 2 == 0 then wood else light)
	end
	for _, side in { -3.8, 3.8 } do
		for _, angle in { -0.29, 0, 0.29 } do
			add(bridge, "Block", Vector3.new(0.6, 0.8, 5.3), on(angle, side, -0.4), dark)
		end
		for _, angle in { -0.44, -0.15, 0.15, 0.44 } do
			add(bridge, "Cylinder", Vector3.new(0.7, 3.4, 0.7), on(angle, side, 1.5), dark)
			add(bridge, "Ball", Vector3.one * 1.05, on(angle, side, 3.3), light)
		end
		for _, angle in { -0.295, 0, 0.295 } do
			add(bridge, "Cylinder", Vector3.new(0.5, 5.4, 0.5), on(angle, side, 2.4) * turn(math.pi / 2, 0, 0), wood)
		end
	end
	bridge.WorldPivot = CFrame.new()
	return bridge
end
