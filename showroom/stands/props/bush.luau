-- A round bush with little blossoms, about 4 studs high.
-- local bush = Bush({ color = Color3.fromRGB(98, 184, 78), blossoms = Color3.fromRGB(255, 160, 200) })
-- bush:PivotTo(CFrame.new(0, 0, -20)) bush.Parent = workspace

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
	local leaves = options.color or Color3.fromRGB(98, 184, 78)
	local dark, light = leaves:Lerp(Color3.fromRGB(20, 70, 70), 0.3), leaves:Lerp(Color3.fromRGB(255, 240, 120), 0.35)
	local bush = Instance.new("Model")
	bush.Name = "Bush"

	for _, leaf in
		{
			{ 4.2, 3.4, 4, -2.1, 1.1, 0.3, dark },
			{ 4.4, 3.6, 4, 2.1, 1.2, 0.2, dark },
			{ 3.8, 3, 3.4, 0.3, 0.9, -1.6, dark },
			{ 5.4, 4.8, 4.8, 0, 1.9, 0, leaves },
			{ 3.2, 2.6, 3, -1, 3.2, 0, light },
		}
	do
		add(bush, "Egg", Vector3.new(leaf[1], leaf[2], leaf[3]), CFrame.new(leaf[4], leaf[5], leaf[6]), leaf[7])
	end
	local blossoms = options.blossoms or Color3.fromRGB(255, 160, 200)
	for _, spot in
		{
			{ -2.9, 1.9, -1.5 },
			{ -0.9, 2.5, -2.1 },
			{ 1.1, 3.3, -1.7 },
			{ 2.7, 2.1, -1.6 },
			{ 0.6, 1.3, -3 },
			{ 3.6, 1.7, 1.3 },
			{ -1.6, 3.8, 1.2 },
		}
	do
		add(bush, "Ball", Vector3.one * 0.62, CFrame.new(spot[1], spot[2], spot[3]), blossoms)
	end
	bush.WorldPivot = CFrame.new()
	return bush
end
