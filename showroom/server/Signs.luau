-- What tells people where they are: the sign at the start, the signpost on the plaza, and over every island a large
-- picture that turns slowly in the sky.
local ReplicatedStorage = game:GetService("ReplicatedStorage")

local Layout = require(ReplicatedStorage.Shared.Layout)
local Stands = ReplicatedStorage.Shared.Stands

local Build = require(script.Parent.Build)

local new, turn = CFrame.new, CFrame.Angles
local WHITE, GOLD = Color3.new(1, 1, 1), Color3.fromRGB(255, 196, 64)
local BLUE = Color3.fromRGB(47, 128, 255)
local WELCOME = { "Walk around.", "Tell your AI", "the number you like." }

local Signs = {}

local function model(parent, name)
	local made = Instance.new("Model")
	made.Name, made.Parent = name, parent
	return made
end

-- place: on the ground, looking at the people who read it.
function Signs.welcome(map, place)
	local sign = model(map, "Welcome")
	for _, side in { -5.6, 5.6 } do
		Build.part(
			sign,
			"Cylinder",
			Vector3.new(1, 10.4, 1),
			place * new(side, 5.2, 0.7),
			Color3.fromRGB(255, 250, 240)
		)
		Build.part(sign, "Ball", Vector3.one * 1.7, place * new(side, 10.9, 0.7), GOLD)
	end
	local board = place * new(0, 6, 0)
	Build.part(sign, "Block", Vector3.new(16.2, 8, 0.7), board * new(0, 0, 0.2), GOLD)
	local face = Build.face(Build.part(sign, "Block", Vector3.new(15.2, 7, 0.7), board, BLUE), "Front", 40, 400)
	for index, words in WELCOME do
		local label = Build.words(
			face,
			words,
			if index == 1 then Color3.fromRGB(255, 232, 140) else WHITE,
			0.04,
			0.05 + (index - 1) * 0.3,
			0.92,
			0.3
		)
		local edge = Instance.new("UIStroke")
		edge.Color, edge.Thickness = Color3.fromRGB(20, 44, 110), 4
		edge.Parent = label
	end
	-- A row of lamps above and below, in the colors of the islands.
	for index = 0, 9 do
		local color = Layout.areas[Layout.order[index % #Layout.order + 1]].color:Lerp(WHITE, 0.25)
		for _, high in { -3.75, 3.75 } do
			local at = board * new(-7.2 + index * 1.6, high, -0.25)
			Build.part(
				sign,
				"Ball",
				Vector3.one * 0.62,
				at,
				color,
				{ Material = Enum.Material.Neon, CastShadow = false }
			)
		end
	end
end

-- A flat tip of two wedges. at: the middle of its foot, with the tip upwards.
local function tip(parent, at, wide, high, thick, color)
	for _, side in { -1, 1 } do
		local half = at * new(side * wide / 4, high / 2, 0) * turn(0, -side * math.pi / 2, 0)
		Build.part(parent, "Wedge", Vector3.new(thick, high, wide / 2), half, color)
	end
end

-- numbers: { effect = "1–20", ... }
function Signs.post(map, numbers)
	local post = model(map, "Signpost")
	Build.part(post, "Cylinder", Vector3.new(6, 0.9, 6), new(0, 0.45, 0), Color3.fromRGB(250, 243, 228))
	Build.part(post, "Cylinder", Vector3.new(1.3, 18.6, 1.3), new(0, 9.7, 0), Color3.fromRGB(255, 250, 240))
	Build.part(post, "Ball", Vector3.one * 2.4, new(0, 19.6, 0), GOLD, { Material = Enum.Material.Neon })
	for index, name in Layout.order do
		local area = Layout.areas[name]
		local arm = new(0, 18.6 - index * 2.9, 0) * turn(0, -math.rad(area.angle), 0)
		local board = Build.part(post, "Block", Vector3.new(0.8, 2.4, 11), arm * new(0, 0, -5), area.color)
		tip(post, arm * new(0, 0, -10.5) * turn(-math.pi / 2, 0, 0) * turn(0, math.pi / 2, 0), 3.4, 2, 0.8, area.color)
		for _, side in { "Left", "Right" } do
			Build.words(Build.face(board, side, 40, 200), `{area.title}  {numbers[name]}`, WHITE, 0.05, 0.14, 0.9, 0.72)
		end
	end
end

-- At the end of every bridge stands the sign that can be copied from stand 111.
function Signs.name(map, name, numbers)
	local area = Layout.areas[name]
	local sign =
		require(Stands.props.sign)({ text = `{area.title} {numbers[name]}`, color = area.color:Lerp(WHITE, 0.62) })
	sign:ScaleTo(1.25)
	sign:PivotTo(Layout.middle(area) * new(12.5, 0, area.radius - 8) * turn(0, math.pi - 0.2, 0))
	sign.Parent = map
end

local Icon = {}
function Icon.effect(icon, color) -- a star with four long tips
	local at = new()
	Build.part(icon, "Block", Vector3.new(4.6, 4.6, 2), at, color:Lerp(WHITE, 0.25))
	for index = 0, 3 do
		tip(icon, at * turn(0, 0, index * math.pi / 2) * new(0, 2.3, 0), 4.6, 9.6, 2, color:Lerp(WHITE, 0.25))
		Build.part(
			icon,
			"Egg",
			Vector3.new(1.5, 1.5, 1.5),
			at * turn(0, 0, (index + 0.5) * math.pi / 2) * new(0, 7, 0),
			WHITE
		)
	end
end
function Icon.prop(icon) -- a crate, three times as large as stand 115
	local crate = require(Stands.props.crate)()
	crate:ScaleTo(3)
	crate:PivotTo(turn(0.35, 0.5, 0.2) * new(0, -6, 0))
	for _, part in crate:GetChildren() do
		part.Parent = icon
	end
end
function Icon.screen(icon, color) -- a window with a title and a button
	Build.part(icon, "Block", Vector3.new(19, 13, 1.4), new(), color)
	for _, side in { -1, 1 } do
		Build.part(icon, "Block", Vector3.new(17.4, 8.4, 0.4), new(0, -1.4, side * 0.7), WHITE)
		Build.part(icon, "Block", Vector3.new(8, 1.2, 0.4), new(side * -4.6, 4.6, side * 0.7), WHITE)
		Build.part(
			icon,
			"Block",
			Vector3.new(2, 2, 0.6),
			new(side * 7.6, 4.6, side * 0.7),
			Color3.fromRGB(255, 84, 104)
		)
		for index = 0, 2 do
			local tone = ({ GOLD, Color3.fromRGB(53, 199, 89), Color3.fromRGB(170, 110, 255) })[index + 1]
			Build.part(icon, "Block", Vector3.new(4.4, 5, 0.6), new((index - 1) * 5.4, -1.4, side * 0.8), tone)
		end
	end
end
function Icon.mood(icon, color) -- half a sun, half a moon
	Build.part(
		icon,
		"Cylinder",
		Vector3.new(11, 1.8, 11),
		turn(math.pi / 2, 0, 0),
		color:Lerp(Color3.fromRGB(255, 214, 90), 0.6)
	)
	for index = 0, 9 do
		tip(icon, turn(0, 0, index * math.pi / 5) * new(0, 6.3, 0), 2.6, 3.4, 1.4, color)
	end
	for _, spot in { { -3.6, -3.2, 5 }, { 0.4, -2.4, 6.4 }, { 4.2, -3.4, 4.6 } } do
		Build.part(icon, "Egg", Vector3.new(spot[3], spot[3] * 0.8, 4), new(spot[1], spot[2], 0), WHITE)
	end
end
function Icon.sound(icon, color) -- two notes with a beam
	for _, side in { -1, 1 } do
		Build.part(icon, "Egg", Vector3.new(6, 4.4, 2.6), new(side * 5 - 2.2, -6 + side, 0) * turn(0, 0, 0.35), color)
		Build.part(icon, "Block", Vector3.new(1.3, 13, 1.4), new(side * 5, side, 0), color)
	end
	Build.part(icon, "Block", Vector3.new(11.6, 3, 1.6), new(0, 6.6, 0) * turn(0, 0, math.atan(0.2)), color)
end

function Signs.icons(map)
	local home = model(map, "Icons")
	for _, name in Layout.order do
		local area, icon = Layout.areas[name], model(home, name)
		Icon[name](icon, area.color)
		local middle = Build.part(
			icon,
			"Block",
			Vector3.one,
			new(),
			WHITE,
			{ Transparency = 1, CanCollide = false, CanQuery = false }
		)
		icon.PrimaryPart = middle
		for _, part in icon:GetChildren() do
			part.CanCollide, part.CastShadow = false, false
		end
		icon:ScaleTo(if name == "effect" then 1.8 else 1.25)
		icon:PivotTo(Layout.middle(area) * new(0, 30, area.radius - 14) * turn(0, math.pi, 0))
	end
end

return Signs
