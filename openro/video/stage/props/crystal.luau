-- A cluster of glowing crystals, about 9 studs high.
-- local crystal = Crystal({ color = Color3.fromRGB(120, 210, 255) })
-- crystal:PivotTo(CFrame.new(0, 0, -20)) crystal.Parent = workspace

-- shape: Block, Ball, Wedge, CornerWedge, Cylinder (standing up) or Egg (a ball of any size). size = wide, high, deep.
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
	local color = options.color or Color3.fromRGB(120, 210, 255)
	local deep, pale = color:Lerp(Color3.fromRGB(70, 60, 200), 0.4), color:Lerp(Color3.new(1, 1, 1), 0.45)
	local stone = Color3.fromRGB(130, 132, 158)
	local crystal = Instance.new("Model")
	crystal.Name = "Crystal"
	local new, turn = CFrame.new, CFrame.Angles

	-- One crystal: a square column with a pointed roof of four corner pieces, whose tips meet in the middle.
	local function grow(at, wide, high, tone)
		at *= turn(0, math.pi / 4, 0)
		local body = add(crystal, "Block", Vector3.new(wide, high, wide), at * new(0, high / 2, 0), tone)
		add(
			crystal,
			"Block",
			Vector3.new(wide * 0.3, high * 0.8, 0.1),
			at * new(wide * 0.22, high * 0.52, -wide / 2 - 0.02),
			pale,
			Enum.Material.Neon
		)
		for side = 0, 3 do
			local corner = at
				* new(0, high + wide * 0.55, 0)
				* turn(0, side * math.pi / 2, 0)
				* new(-wide / 4, 0, wide / 4)
			add(
				crystal,
				"CornerWedge",
				Vector3.new(wide / 2, wide * 1.1, wide / 2),
				corner,
				if side % 2 == 0 then pale else color
			)
		end
		return body
	end
	local heart = grow(new(0, 0, 0.3) * turn(0.03, 0, -0.04), 2.4, 6, color)
	grow(new(1.7, 0, -0.6) * turn(-0.2, 0.3, -0.38), 1.6, 3.9, deep)
	grow(new(-1.8, 0, -0.3) * turn(-0.12, -0.2, 0.42), 1.7, 3.4, deep)
	grow(new(0.3, 0, -1.9) * turn(-0.5, 0.2, -0.08), 1.2, 2.2, color)
	local light = Instance.new("PointLight")
	light.Color, light.Range, light.Brightness = color, 18, 1.4
	light.Parent = heart
	for _, rock in
		{
			{ 3.4, 1.6, 2.6, 2.1, 0.6 },
			{ 3.6, 1.5, 2.8, -2.2, 0.8 },
			{ 2.6, 1.3, 2.2, 1.5, -2 },
			{ 2.8, 1.2, 2, -1.4, -2.1 },
		}
	do
		add(crystal, "Egg", Vector3.new(rock[1], rock[2], rock[3]), new(rock[4], 0.25, rock[5]), stone)
	end
	crystal.WorldPivot = CFrame.new()
	return crystal
end
