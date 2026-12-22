-- One stand: a round base with a rim of light, and a slanted board in front with its number and its name.
local Build = require(script.Parent.Build)

local CREAM, NIGHT, DARK = Color3.fromRGB(250, 243, 228), Color3.fromRGB(64, 54, 112), Color3.fromRGB(38, 31, 70)
local WHITE = Color3.new(1, 1, 1)

local Stand = { TOP = 0.9 } -- studs from the ground to the top of a base

-- row: its line in stands.json. stand: its place, from Layout. Returns the model, called by its number.
function Stand.build(parent, row, stand, color)
	local model, new = Instance.new("Model"), CFrame.new
	local place, wide = stand.place, stand.base * 2
	model.Name = tostring(row.number)
	-- Light effects need something dark under and behind them, also at noon.
	local floor = if row.kind == "effect" then NIGHT else CREAM
	Build.part(
		model,
		"Cylinder",
		Vector3.new(wide, 0.55, wide),
		place * new(0, 0.275, 0),
		color,
		{ Material = Enum.Material.Neon, CastShadow = false }
	)
	local base = Build.part(
		model,
		"Cylinder",
		Vector3.new(wide - 0.8, Stand.TOP, wide - 0.8),
		place * new(0, Stand.TOP / 2, 0),
		floor
	)
	base.Name = "Base"
	model.PrimaryPart = base

	-- The board is low, so it never hides what it is about, and smaller on a small stand.
	local across = math.clamp(stand.base * 0.7 + 1.3, 3.9, 6.2)
	local high = across * 0.36
	local board = place * new(0, 0, -stand.base - 0.3)
	Build.part(model, "Block", Vector3.new(across * 0.5, 1.1, 0.6), board * new(0, 0.55, 0.2), DARK)
	local plate = board * new(0, 0.9 + high * 0.38, 0) * CFrame.Angles(math.rad(48), 0, 0)
	Build.part(model, "Block", Vector3.new(across + 0.3, high + 0.3, 0.3), plate * new(0, 0, 0.12), color)
	local face =
		Build.face(Build.part(model, "Block", Vector3.new(across, high, 0.3), plate, DARK), "Front", 280 / across, 90)
	local light = color:Lerp(WHITE, 0.35)
	Build.words(face, tostring(row.number), light, 0.03, 0.08, 0.37, 0.84)
	Build.words(face, row.title, WHITE, 0.43, 0.22, 0.54, 0.56, "Left")
	model.Parent = parent
	return model
end

return Stand
