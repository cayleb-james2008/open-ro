-- Drawn icons: circles, bars and squares on a grid of 100 by 100, so nothing has to be uploaded.
-- A shape is { x, y, width, height, turn, round, color }: x and y are its middle, turn is in degrees,
-- round goes from 0 (square) to 1 (circle or pill). Without a color it takes the icon's own.
-- over = true draws it on top, without an edge around it. To add one, copy a line and change its numbers.
local Make = require(script.Parent.Make)
local Theme = require(script.Parent.Theme)

local EDGE = 7 -- how thick the dark edge is, on the same grid

local function star(x, y, reach, thick)
	-- Five bars from every second point to the next. Their crossing makes the points.
	local shapes = { { x, y, reach * 0.95, reach * 0.95, 0, 1 } }
	for point = 0, 4 do
		local from, to = math.rad(72 * point - 90), math.rad(72 * (point + 2) - 90)
		local across, down = math.cos(from) + math.cos(to), math.sin(from) + math.sin(to)
		local turn = math.deg(math.atan2(math.sin(to) - math.sin(from), math.cos(to) - math.cos(from)))
		table.insert(shapes, { x + across * reach / 2, y + down * reach / 2, 1.902 * reach + thick, thick, turn, 1 })
	end
	return shapes
end

local function gear()
	local shapes = { { 50, 50, 64, 64, 0, 1 } }
	for tooth = 0, 7 do
		local angle = math.rad(45 * tooth)
		table.insert(shapes, { 50 + 35 * math.cos(angle), 50 + 35 * math.sin(angle), 20, 19, 45 * tooth, 0.4 })
	end
	table.insert(shapes, { 50, 50, 26, 26, 0, 1, "edge", over = true })
	return shapes
end

local ICONS = {
	coin = {
		{ 50, 50, 86, 86, 0, 1 },
		{ 50, 50, 62, 62, 0, 1, "dark", over = true },
		{ 50, 52, 56, 56, 0, 1, over = true },
		{ 50, 52, 13, 32, 0, 0.8, "dark", over = true },
		{ 30, 28, 9, 20, 45, 1, "light", over = true },
		color = "gold",
	},
	gem = {
		{ 50, 50, 62, 62, 45, 0.2 },
		{ 50, 50, 36, 36, 45, 0.15, "pale", over = true },
		{ 36, 36, 9, 26, 45, 1, "light", over = true },
		color = "sky",
	},
	star = star(50, 53, 37, 15),
	heart = {
		{ 33.5, 37, 46, 46, 0, 1 },
		{ 66.5, 37, 46, 46, 0, 1 },
		{ 50, 53, 47, 47, 45, 0.15 },
		{ 28, 32, 10, 20, 45, 1, "light", over = true },
		color = "bad",
	},
	bolt = {
		{ 46, 30, 54, 25, 122, 0.25 },
		{ 50, 50, 50, 22, 0, 0.25 },
		{ 53, 70, 54, 22, 122, 0.25 },
		color = "gold",
	},
	gear = gear(),
	bag = {
		{ 50, 32, 46, 50, 0, 1 },
		{ 50, 34, 24, 34, 0, 1, "edge", over = true },
		{ 50, 62, 74, 58, 0, 0.35 },
		{ 34, 48, 8, 8, 0, 1, "edge", over = true },
		{ 66, 48, 8, 8, 0, 1, "edge", over = true },
	},
	close = { { 50, 50, 92, 24, 45, 0.7 }, { 50, 50, 92, 24, -45, 0.7 } },
	plus = { { 50, 50, 80, 26, 0, 0.6 }, { 50, 50, 26, 80, 0, 0.6 } },
	minus = { { 50, 50, 80, 26, 0, 0.6 } },
	check = { { 30, 60, 46, 23, 45, 0.6 }, { 60, 49, 80, 23, -52, 0.6 } },
	lock = {
		{ 50, 34, 50, 56, 0, 1 },
		{ 50, 38, 26, 38, 0, 1, "edge", over = true },
		{ 50, 65, 70, 54, 0, 0.35 },
		{ 50, 60, 16, 16, 0, 1, "edge", over = true },
		{ 50, 71, 9, 18, 0, 1, "edge", over = true },
	},
	arrow = { { 40, 50, 64, 24, 0, 0.5 }, { 66, 36, 50, 24, 45, 0.6 }, { 66, 64, 50, 24, -45, 0.6 } },
	up = { { 50, 60, 24, 64, 0, 0.5 }, { 36, 34, 50, 24, -45, 0.6 }, { 64, 34, 50, 24, 45, 0.6 } },
	trophy = {
		{ 50, 32, 84, 34, 0, 1 },
		{ 50, 32, 64, 16, 0, 1, "edge", over = true },
		{ 50, 34, 50, 54, 0, 0.6 },
		{ 50, 66, 16, 28, 0, 0.3 },
		{ 50, 85, 50, 17, 0, 0.5 },
		{ 37, 28, 9, 26, 0, 1, "light", over = true },
		color = "gold",
	},
	gift = {
		{ 36, 20, 30, 21, 28, 1, "gold" },
		{ 64, 20, 30, 21, -28, 1, "gold" },
		{ 50, 66, 74, 50, 0, 0.2 },
		{ 50, 42, 88, 23, 0, 0.35 },
		{ 50, 60, 16, 62, 0, 0, "gold", over = true },
		color = "bad",
	},
	music = {
		{ 27, 76, 32, 26, -18, 1 },
		{ 71, 68, 32, 26, -18, 1 },
		{ 38, 48, 11, 54, 0, 0.6 },
		{ 82, 40, 11, 54, 0, 0.6 },
		{ 60, 20, 56, 19, -10, 0.5 },
	},
	sound = {
		{ 22, 50, 26, 34, 0, 0.35 },
		{ 38, 50, 18, 52, 0, 0.35 },
		{ 51, 50, 15, 74, 0, 0.6 },
		{ 71, 50, 11, 32, 0, 1 },
		{ 88, 50, 11, 58, 0, 1 },
	},
	clock = {
		{ 50, 50, 88, 88, 0, 1 },
		{ 50, 50, 66, 66, 0, 1, "light", over = true },
		{ 50, 39, 10, 32, 0, 1, "edge", over = true },
		{ 59, 54, 27, 10, 25, 1, "edge", over = true },
		color = "sky",
	},
	person = { { 50, 74, 78, 46, 0, 0.8 }, { 50, 30, 44, 44, 0, 1 } },
	map = {
		{ 50, 58, 44, 44, 45, 0.3 },
		{ 50, 38, 64, 64, 0, 1 },
		{ 50, 38, 26, 26, 0, 1, "light", over = true },
		color = "bad",
	},
	info = {
		{ 50, 50, 88, 88, 0, 1 },
		{ 50, 28, 15, 15, 0, 1, "light", over = true },
		{ 50, 60, 15, 38, 0, 0.6, "light", over = true },
		color = "main",
	},
	leaf = {
		{ 52, 46, 62, 62, -45, 0.65 },
		{ 30, 74, 34, 12, -45, 0.8 },
		{ 50, 49, 10, 46, 45, 0.8, "light", over = true },
		color = "good",
	},
	sword = {
		{ 60, 40, 20, 66, 45, 0.35 },
		{ 36, 64, 48, 14, -45, 0.4, "gold" },
		{ 24, 76, 16, 28, 45, 0.4, "dark" },
		color = "plain",
	},
	shield = {
		{ 50, 36, 68, 48, 0, 0.3 },
		{ 50, 58, 48, 48, 45, 0.2 },
		{ 50, 48, 16, 38, 0, 0.5, "light", over = true },
		color = "sky",
	},
	flame = {
		{ 50, 62, 62, 62, 0, 1 },
		{ 50, 40, 44, 54, 45, 0.3 },
		{ 50, 66, 34, 36, 0, 1, "gold", over = true },
		color = "bad",
	},
}
ICONS.star.color = "gold"
table.insert(ICONS.star, { 39, 44, 8, 17, 40, 1, "light", over = true })

local Icons = { names = {} }
for name in ICONS do
	table.insert(Icons.names, name)
end
table.sort(Icons.names)

local function place(parent, shape, more)
	local frame = Make.frame(parent, "Shape")
	frame.AnchorPoint = Vector2.new(0.5, 0.5)
	frame.Position = UDim2.fromScale(shape[1] / 100, shape[2] / 100)
	frame.Size = UDim2.fromScale((shape[3] + more) / 100, (shape[4] + more) / 100)
	frame.Rotation = shape[5]
	frame.BackgroundTransparency = 0
	Make.new("UICorner", { CornerRadius = UDim.new(shape[6] / 2, 0) }, frame)
	return frame
end

-- Fills `parent` with an icon. A number or an address from Roblox is shown as the picture it stands for.
-- Returns the function that paints it.
function Icons.draw(parent, name, color)
	if type(name) == "number" or string.find(name, "://", 1, true) then
		local picture = Make.new("ImageLabel", {
			Name = "Picture",
			Size = UDim2.fromScale(1, 1),
			BackgroundTransparency = 1,
			BorderSizePixel = 0,
			ScaleType = Enum.ScaleType.Fit,
			Image = if type(name) == "number" then `rbxassetid://{name}` else name,
		}, parent)
		return function()
			picture.ImageColor3 = if color then Theme.color(color) else Color3.new(1, 1, 1)
		end
	end
	local shapes = ICONS[name]
	if not shapes then
		error(
			`There is no icon called "{name}". There is: {table.concat(Icons.names, ", ")}. Or give the number of a picture`,
			3
		)
	end
	local edges, fills = {}, {}
	for _, shape in ipairs(shapes) do -- ipairs leaves out `color`
		if not shape.over then
			table.insert(edges, place(parent, shape, 2 * EDGE))
		end
	end
	for _, shape in ipairs(shapes) do
		fills[place(parent, shape, 0)] = shape[7] or "own"
	end
	return function()
		local own = Theme.color(color or shapes.color or "light")
		local edge = Theme.color("rim")
		local tones = {
			own = own,
			dark = Theme.shade(own, -0.24),
			pale = Theme.shade(own, 0.35),
			edge = edge,
			light = Color3.new(1, 1, 1),
			gold = Theme.color("gold"),
		}
		for _, frame in edges do
			frame.BackgroundColor3 = edge
		end
		for frame, tone in fills do
			frame.BackgroundColor3 = tones[tone]
		end
	end
end

return Icons
