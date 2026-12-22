-- Small helpers the showroom is built with.
local FONT = Font.new("rbxasset://fonts/families/FredokaOne.json")

local Build = {}

-- shape: Block, Ball, Wedge, Cylinder (standing up) or Egg (a ball of any size). size = wide, high, deep.
-- `more` holds other properties.
function Build.part(parent, shape, size, at, color, more)
	local part = Instance.new("Part")
	part.Anchored, part.Size, part.CFrame, part.Color = true, size, at, color
	part.Material = Enum.Material.SmoothPlastic
	if shape == "Cylinder" then -- Roblox lays a cylinder on its side
		part.Shape, part.Size = Enum.PartType.Cylinder, Vector3.new(size.Y, size.X, size.Z)
		part.CFrame = at * CFrame.Angles(0, 0, math.pi / 2)
	elseif shape == "Egg" then
		part.CanCollide, part.CanQuery = false, false
		Instance.new("SpecialMesh", part).MeshType = Enum.MeshType.Sphere
	else
		part.Shape = Enum.PartType[shape]
	end
	for key, value in more or {} do
		part[key] = value
	end
	part.Parent = parent
	return part
end

-- A picture on one side of a part. Everything on it is counted in shares of its size, from 0 to 1.
function Build.face(part, side, pixels, seen)
	local gui = Instance.new("SurfaceGui")
	gui.Face = Enum.NormalId[side or "Front"]
	gui.SizingMode, gui.PixelsPerStud = Enum.SurfaceGuiSizingMode.PixelsPerStud, pixels or 40
	gui.LightInfluence, gui.MaxDistance = 0, seen or 140
	gui.ClipsDescendants = true
	gui.Parent = part
	return gui
end

-- round: from 0, a sharp corner, to 0.5, a circle.
function Build.box(parent, color, x, y, wide, high, round, order)
	local box = Instance.new("Frame")
	box.BorderSizePixel, box.BackgroundColor3, box.ZIndex = 0, color, order or 1
	box.Position, box.Size = UDim2.fromScale(x, y), UDim2.fromScale(wide, high)
	if round and round > 0 then
		Instance.new("UICorner", box).CornerRadius = UDim.new(round, 0)
	end
	box.Parent = parent
	return box
end

function Build.words(parent, text, color, x, y, wide, high, side)
	local label = Instance.new("TextLabel")
	label.BackgroundTransparency, label.TextScaled, label.ZIndex = 1, true, 5
	label.Position, label.Size = UDim2.fromScale(x, y), UDim2.fromScale(wide, high)
	label.FontFace, label.Text, label.TextColor3 = FONT, text, color
	label.TextXAlignment = Enum.TextXAlignment[side or "Center"]
	label.Parent = parent
	return label
end

return Build
