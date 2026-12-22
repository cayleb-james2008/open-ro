-- A round pedestal to show something on: a pet, a prize, a new item. The top is 3 studs high and 5 wide.
-- local pedestal = Pedestal({ color = Color3.fromRGB(255, 200, 80) }) -- the light around its edge
-- pedestal:PivotTo(CFrame.new(0, 0, -20)) pedestal.Parent = workspace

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
	local glow = options.color or Color3.fromRGB(255, 200, 80)
	local white, shade = Color3.fromRGB(248, 248, 255), Color3.fromRGB(196, 200, 224)
	local pedestal = Instance.new("Model")
	pedestal.Name = "Pedestal"
	local new, turn = CFrame.new, CFrame.Angles

	add(pedestal, "Cylinder", Vector3.new(6.6, 0.6, 6.6), new(0, 0.3, 0), shade)
	add(pedestal, "Cylinder", Vector3.new(5.8, 0.5, 5.8), new(0, 0.8, 0), white)
	add(pedestal, "Cylinder", Vector3.new(4.2, 1.7, 4.2), new(0, 1.6, 0), shade)
	for index = 0, 7 do
		add(
			pedestal,
			"Cylinder",
			Vector3.new(0.7, 1.4, 0.7),
			turn(0, index * math.pi / 4, 0) * new(0, 1.65, -2.05),
			white
		)
	end
	add(pedestal, "Cylinder", Vector3.new(5.2, 0.34, 5.2), new(0, 2.44, 0), white)
	local ring = add(pedestal, "Cylinder", Vector3.new(5.45, 0.2, 5.45), new(0, 2.66, 0), glow, Enum.Material.Neon)
	add(pedestal, "Cylinder", Vector3.new(5.2, 0.3, 5.2), new(0, 2.85, 0), white)
	local light = Instance.new("PointLight")
	light.Color, light.Range, light.Brightness = glow, 12, 1
	light.Parent = ring
	pedestal.WorldPivot = CFrame.new()
	return pedestal
end
