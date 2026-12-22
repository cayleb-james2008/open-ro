-- A finish arch with a chequered board, about 15 studs high and 22 wide. Players run through it.
-- local arch = FinishArch({ text = "FINISH", color = Color3.fromRGB(255, 92, 92) })
-- arch:PivotTo(CFrame.new(0, 0, -20)) arch.Parent = workspace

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
	local paint = options.color or Color3.fromRGB(255, 92, 92)
	local white, black = Color3.fromRGB(252, 252, 255), Color3.fromRGB(50, 54, 78)
	local gold = Color3.fromRGB(255, 204, 76)
	local arch = Instance.new("Model")
	arch.Name = "FinishArch"
	local new = CFrame.new

	for _, side in { -1, 1 } do
		local at = new(side * 9, 0, 0)
		add(arch, "Cylinder", Vector3.new(4, 1, 4), at * new(0, 0.5, 0), black)
		add(arch, "Cylinder", Vector3.new(3.2, 0.7, 3.2), at * new(0, 1.3, 0), gold)
		for index = 0, 4 do
			add(
				arch,
				"Cylinder",
				Vector3.new(2, 1.9, 2),
				at * new(0, 2.5 + index * 1.9, 0),
				if index % 2 == 0 then paint else white
			)
		end
		add(arch, "Ball", Vector3.one * 3, at * new(0, 14.4, 0), gold)
	end
	local board = add(arch, "Block", Vector3.new(19.4, 3, 1), new(0, 11.7, 0), paint)
	for _, high in { 9.85, 13.55 } do
		add(arch, "Block", Vector3.new(19.4, 0.8, 1.3), new(0, high, 0), white)
	end
	-- The chequered line on the ground.
	for index = 0, 7 do
		for row = 0, 1 do
			if (index + row) % 2 == 0 then
				add(
					arch,
					"Block",
					Vector3.new(1.75, 0.08, 1.75),
					new(index * 1.75 - 6.12, 0.07, row * 1.75 - 0.87),
					black
				).CanCollide =
					false
			end
		end
	end
	add(arch, "Block", Vector3.new(14, 0.08, 3.5), new(0, 0.04, 0), white).CanCollide = false

	for _, face in { Enum.NormalId.Front, Enum.NormalId.Back } do
		local screen = Instance.new("SurfaceGui")
		screen.Face, screen.SizingMode, screen.PixelsPerStud = face, Enum.SurfaceGuiSizingMode.PixelsPerStud, 40
		local words = Instance.new("TextLabel")
		words.Size, words.BackgroundTransparency = UDim2.fromScale(1, 1), 1
		words.FontFace = Font.new("rbxasset://fonts/families/FredokaOne.json")
		words.Text, words.TextScaled, words.TextColor3 = options.text or "FINISH", true, white
		words.Parent, screen.Parent = screen, board
	end
	arch.WorldPivot = CFrame.new()
	return arch
end
