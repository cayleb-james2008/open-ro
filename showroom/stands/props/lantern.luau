-- A small lantern that really gives light, about 5 studs high.
-- local lantern = Lantern({ color = Color3.fromRGB(255, 200, 96) }) -- the color of its light
-- lantern:PivotTo(CFrame.new(0, 0, -20)) lantern.Parent = workspace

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
	local glow = options.color or Color3.fromRGB(255, 200, 96)
	local metal, light = Color3.fromRGB(70, 78, 112), Color3.fromRGB(104, 114, 156)
	local lantern = Instance.new("Model")
	lantern.Name = "Lantern"
	local new, turn = CFrame.new, CFrame.Angles

	add(lantern, "Cylinder", Vector3.new(3, 0.5, 3), new(0, 0.25, 0), metal)
	add(lantern, "Cylinder", Vector3.new(2.5, 0.4, 2.5), new(0, 0.65, 0), light)
	local flame = add(lantern, "Egg", Vector3.new(1.5, 1.9, 1.5), new(0, 1.85, 0), glow, Enum.Material.Neon)
	local lamp = Instance.new("PointLight")
	lamp.Color, lamp.Range, lamp.Brightness = glow:Lerp(Color3.new(1, 1, 1), 0.3), 14, 0.7
	lamp.Parent = flame
	for index = 0, 3 do
		add(
			lantern,
			"Cylinder",
			Vector3.new(0.3, 2.3, 0.3),
			turn(0, index * math.pi / 2 + math.pi / 4, 0) * new(0, 1.9, -1.05),
			metal
		)
	end
	add(lantern, "Cylinder", Vector3.new(3, 0.36, 3), new(0, 3.05, 0), metal)
	add(lantern, "Egg", Vector3.new(2.7, 1.7, 2.7), new(0, 3.2, 0), light)
	add(lantern, "Cylinder", Vector3.new(0.8, 0.4, 0.8), new(0, 4.1, 0), metal)
	-- The ring to carry it with.
	for index = 0, 5 do
		local around = new(0, 4.85, 0) * turn(0, 0, index * math.pi / 3)
		add(lantern, "Cylinder", Vector3.new(0.22, 0.66, 0.22), around * new(0.56, 0, 0), metal)
	end
	lantern.WorldPivot = CFrame.new()
	return lantern
end
