-- A wooden sign with your own words on it, about 7 studs high.
-- local sign = Sign({ text = "Lemon Shop", color = Color3.fromRGB(255, 244, 214) })
-- sign:PivotTo(CFrame.new(0, 0, -20)) sign.Parent = workspace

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
	local board = options.color or Color3.fromRGB(255, 244, 214)
	local wood, dark = Color3.fromRGB(176, 122, 76), Color3.fromRGB(134, 88, 54)
	local sign = Instance.new("Model")
	sign.Name = "Sign"
	local new, turn = CFrame.new, CFrame.Angles

	for _, side in { -2.4, 2.4 } do
		add(sign, "Cylinder", Vector3.new(0.75, 6.4, 0.75), new(side, 3.2, 0.35), dark)
		add(sign, "Ball", Vector3.one * 1.05, new(side, 6.5, 0.35), wood)
	end
	add(sign, "Block", Vector3.new(7.4, 3.5, 0.45), new(0, 4.1, 0), wood)
	for _, side in { -3.7, 3.7 } do
		add(sign, "Cylinder", Vector3.new(3.5, 0.44, 3.5), new(side, 4.1, 0) * turn(math.pi / 2, 0, 0), wood)
	end
	local face = add(sign, "Block", Vector3.new(7.8, 2.8, 0.3), new(0, 4.1, -0.2), board)
	for _, side in { -3.9, 3.9 } do
		add(sign, "Cylinder", Vector3.new(2.8, 0.29, 2.8), new(side, 4.1, -0.2) * turn(math.pi / 2, 0, 0), board)
	end
	add(sign, "Egg", Vector3.new(3.4, 1.6, 2.2), new(-2.3, 0.2, 0.2), Color3.fromRGB(104, 184, 82))
	add(sign, "Egg", Vector3.new(2.6, 1.2, 2), new(2.5, 0.1, 0.3), Color3.fromRGB(82, 158, 76))

	local screen = Instance.new("SurfaceGui")
	screen.Face, screen.SizingMode, screen.PixelsPerStud =
		Enum.NormalId.Front, Enum.SurfaceGuiSizingMode.PixelsPerStud, 60
	local words = Instance.new("TextLabel")
	words.Size, words.BackgroundTransparency = UDim2.fromScale(1, 1), 1
	words.FontFace = Font.new("rbxasset://fonts/families/FredokaOne.json")
	words.Text, words.TextScaled, words.TextColor3 = options.text or "Hello!", true, Color3.fromRGB(92, 58, 36)
	local edge = Instance.new("UIPadding")
	edge.PaddingTop, edge.PaddingBottom = UDim.new(0.14, 0), UDim.new(0.14, 0)
	edge.Parent = words
	words.Parent, screen.Parent = screen, face
	sign.WorldPivot = CFrame.new()
	return sign
end
