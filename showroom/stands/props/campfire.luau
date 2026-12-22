-- A campfire that burns and gives light, about 5 studs high.
-- local campfire = Campfire({ color = Color3.fromRGB(255, 142, 44) }) -- the flames
-- campfire:PivotTo(CFrame.new(0, 0, -20)) campfire.Parent = workspace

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
	local flame = options.color or Color3.fromRGB(255, 142, 44)
	local stone, wood = Color3.fromRGB(164, 168, 184), Color3.fromRGB(150, 98, 60)
	local campfire = Instance.new("Model")
	campfire.Name = "Campfire"
	local new, turn = CFrame.new, CFrame.Angles

	add(campfire, "Cylinder", Vector3.new(4.6, 0.2, 4.6), new(0, 0.1, 0), Color3.fromRGB(88, 74, 80))
	for index = 0, 7 do
		local tall = 1.1 + index % 3 * 0.22
		add(
			campfire,
			"Egg",
			Vector3.new(1.75, tall, 1.3),
			turn(0, index * math.pi / 4, 0) * new(0, 0.4, -2.5),
			stone:Lerp(Color3.new(1, 1, 1), index % 2 * 0.25)
		)
	end
	for index = 0, 3 do
		local log = turn(0, index * math.pi / 2 + 0.5, 0) * new(0, 0.95, -0.95) * turn(0.95, 0, 0)
		add(campfire, "Cylinder", Vector3.new(0.75, 2.9, 0.75), log, wood)
		add(campfire, "Cylinder", Vector3.new(0.55, 2.96, 0.55), log, Color3.fromRGB(236, 200, 146))
	end
	-- One flame is three drops inside each other, each thinner and higher than the one before, bent to the side.
	local function tongue(at, size, bend, color)
		local drop = add(campfire, "Egg", Vector3.new(1.8, 2, 1.8) * size, at, color, Enum.Material.Neon)
		add(
			campfire,
			"Egg",
			Vector3.new(1.34, 2.5, 1.34) * size,
			at * new(bend * 0.08 * size, 0.65 * size, 0) * turn(0, 0, -bend * 0.12),
			color,
			Enum.Material.Neon
		)
		add(
			campfire,
			"Egg",
			Vector3.new(0.72, 2.4, 0.72) * size,
			at * new(bend * 0.26 * size, 1.4 * size, 0) * turn(0, 0, -bend * 0.26),
			color,
			Enum.Material.Neon
		)
		return drop
	end
	local deep = flame:Lerp(Color3.fromRGB(230, 40, 20), 0.45)
	local heart = tongue(new(0.1, 1.7, 0.35), 1.25, 1, deep)
	tongue(new(-0.8, 1.5, 0), 0.8, -1, deep)
	tongue(new(0.85, 1.45, -0.1), 0.7, 1, flame)
	tongue(new(0, 1.5, -0.35), 0.95, -0.6, flame)
	tongue(new(0.1, 1.35, -0.8), 0.6, 0.6, Color3.fromRGB(255, 228, 120))
	local light = Instance.new("PointLight")
	light.Color, light.Range, light.Brightness = flame:Lerp(Color3.new(1, 1, 1), 0.3), 18, 1
	light.Parent = heart
	local sparks = Instance.new("ParticleEmitter")
	sparks.Texture = "rbxasset://textures/particles/sparkles_main.dds"
	sparks.Color, sparks.LightEmission = ColorSequence.new(Color3.fromRGB(255, 220, 130), flame), 1
	sparks.Size, sparks.Transparency = NumberSequence.new(0.35, 0), NumberSequence.new(0, 0.6)
	sparks.Rate, sparks.Lifetime, sparks.Speed = 7, NumberRange.new(1, 1.8), NumberRange.new(3, 5)
	sparks.SpreadAngle, sparks.Acceleration = Vector2.new(22, 22), Vector3.new(0.6, 1.5, 0)
	sparks.Parent = heart
	campfire.WorldPivot = CFrame.new()
	return campfire
end
