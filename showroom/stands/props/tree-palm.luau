-- A bent palm tree with coconuts, about 15 studs high.
-- local palm = TreePalm({ color = Color3.fromRGB(92, 190, 84) })
-- palm:PivotTo(CFrame.new(0, 0, -20)) palm.Parent = workspace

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
	local green = options.color or Color3.fromRGB(92, 190, 84)
	local dark = green:Lerp(Color3.fromRGB(10, 80, 80), 0.28)
	local palm = Instance.new("Model")
	palm.Name = "Palm"
	local new, turn = CFrame.new, CFrame.Angles

	add(palm, "Egg", Vector3.new(4.4, 1.6, 4.4), new(0, 0, 0), Color3.fromRGB(238, 214, 150))
	-- The trunk: short pieces, each one leaning a little more than the one below.
	local at = turn(0, 0, 0.3)
	for index = 1, 7 do
		local wide = 2 - index * 0.11
		at *= turn(0, 0, -0.075) * new(0, 0.95, 0)
		add(
			palm,
			"Cylinder",
			Vector3.new(wide, 2.05, wide),
			at,
			if index % 2 == 0 then Color3.fromRGB(196, 150, 98) else Color3.fromRGB(174, 128, 82)
		)
		at *= new(0, 0.95, 0)
	end
	local top = new(at.Position)
	for index = 0, 7 do
		local lift = if index % 2 == 0 then 0.5 else 0.12
		local leaf = top * turn(0, index * math.pi / 4 + 0.2, 0) * turn(lift, 0, 0)
		local tone = if index % 2 == 0 then green else dark
		add(palm, "Egg", Vector3.new(2.1, 0.7, 4.6), leaf * new(0, 0.1, -2), tone)
		add(
			palm,
			"Egg",
			Vector3.new(1.9, 0.6, 4.8),
			leaf * new(0, 0.1, -3.8) * turn(-0.85, 0, 0) * new(0, 0, -1.9),
			tone
		)
	end
	add(palm, "Egg", Vector3.new(2, 1.5, 2), top * new(0, 0.2, 0), dark)
	for index = 0, 2 do
		add(
			palm,
			"Ball",
			Vector3.one * 1.25,
			top * turn(0, index * 2.1 + 0.5, 0) * new(0, -0.7, -0.95),
			Color3.fromRGB(122, 78, 48)
		)
	end
	palm.WorldPivot = CFrame.new()
	return palm
end
