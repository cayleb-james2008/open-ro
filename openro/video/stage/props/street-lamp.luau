-- A street lamp with two warm lights, about 14 studs high.
-- local lamp = StreetLamp({ color = Color3.fromRGB(255, 214, 128) }) -- the color of its light
-- lamp:PivotTo(CFrame.new(0, 0, -20)) lamp.Parent = workspace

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
	local glow = options.color or Color3.fromRGB(255, 214, 128)
	local metal, light = Color3.fromRGB(62, 74, 112), Color3.fromRGB(96, 110, 156)
	local lamp = Instance.new("Model")
	lamp.Name = "StreetLamp"
	local new, turn = CFrame.new, CFrame.Angles

	add(lamp, "Cylinder", Vector3.new(3, 0.7, 3), new(0, 0.35, 0), metal)
	add(lamp, "Cylinder", Vector3.new(2.1, 0.8, 2.1), new(0, 1.05, 0), light)
	add(lamp, "Cylinder", Vector3.new(0.85, 11, 0.85), new(0, 6.6, 0), metal)
	add(lamp, "Egg", Vector3.new(1.7, 0.9, 1.7), new(0, 2, 0), metal)
	add(lamp, "Egg", Vector3.new(1.5, 0.8, 1.5), new(0, 9.4, 0), light)
	add(lamp, "Cylinder", Vector3.new(0.45, 5.4, 0.45), new(0, 11.4, 0) * turn(0, 0, math.pi / 2), metal)
	add(lamp, "Egg", Vector3.new(1.5, 1.2, 1.5), new(0, 12.1, 0), light)
	add(lamp, "Ball", Vector3.one * 0.9, new(0, 13.1, 0), Color3.fromRGB(255, 200, 90))
	for _, side in { -2.7, 2.7 } do
		add(lamp, "Ball", Vector3.one * 0.75, new(side, 11.4, 0), metal)
		add(lamp, "Cylinder", Vector3.new(0.2, 0.8, 0.2), new(side, 11, 0), metal)
		local globe = add(lamp, "Egg", Vector3.new(1.8, 2.1, 1.8), new(side, 9.5, 0), glow, Enum.Material.Neon)
		add(lamp, "Egg", Vector3.new(2.3, 1.4, 2.3), new(side, 10.45, 0), metal)
		local bulb = Instance.new("PointLight")
		bulb.Color, bulb.Range, bulb.Brightness = glow:Lerp(Color3.new(1, 1, 1), 0.3), 22, 0.5
		bulb.Parent = globe
	end
	lamp.WorldPivot = CFrame.new()
	return lamp
end
