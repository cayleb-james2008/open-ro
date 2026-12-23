-- The theme in use. Each thing on the screen says once how it is painted, and is painted again when the theme changes.
local ReplicatedStorage = game:GetService("ReplicatedStorage")

local GameConfig = require(ReplicatedStorage.Shared.GameConfig)
local Themes = require(ReplicatedStorage.Shared.Core.Themes)

local WHITE, BLACK = Color3.new(1, 1, 1), Color3.new(0, 0, 0)
-- Which font and how large, in pixels on a phone.
local LOOKS = {
	small = { "body", 15 },
	body = { "body", 18 },
	title = { "title", 24 },
	huge = { "title", 46 },
	button = { "buttons", 20 },
}

local Theme = { names = {}, name = nil, now = nil }
local painters = {}
for name in Themes do
	table.insert(Theme.names, name)
end
table.sort(Theme.names)

function Theme.paint(object, paint)
	if not painters[object] then
		object.Destroying:Once(function()
			painters[object] = nil
		end)
	end
	painters[object] = paint
	paint(Theme.now)
end

function Theme.again(object)
	if painters[object] then
		painters[object](Theme.now)
	end
end

function Theme.set(name)
	if not Themes[name] then
		error(`There is no theme called "{name}". There is: {table.concat(Theme.names, ", ")}`, 2)
	end
	Theme.name, Theme.now = name, Themes[name]
	for _, paint in table.clone(painters) do
		paint(Theme.now)
	end
end

-- A color by its name in the theme. A Color3 stays what it is.
function Theme.color(wanted)
	if typeof(wanted) == "Color3" then
		return wanted
	end
	local found = Theme.now.colors[wanted]
	if not found then
		error(`There is no color called "{wanted}". Use main, good, bad, gold, sky, plain or a Color3`, 3)
	end
	return found
end

-- Lighter for an amount above 0, darker below.
function Theme.shade(color, amount)
	return color:Lerp(if amount > 0 then WHITE else BLACK, math.abs(amount))
end

function Theme.font(look)
	local row = LOOKS[look]
	if not row then
		error(`There is no look called "{look}". Use small, body, title or huge`, 3)
	end
	local font = Theme.now[row[1]]
	return font.face, math.round(row[2] * font.scale)
end

local function bright(color)
	local function part(value)
		return if value <= 0.04045 then value / 12.92 else ((value + 0.055) / 1.055) ^ 2.4
	end
	return 0.2126 * part(color.R) + 0.7152 * part(color.G) + 0.0722 * part(color.B)
end

-- How well two colors can be told apart, from 1 to 21. Words need 4.5 or more.
function Theme.contrast(a, b)
	local high, low = math.max(bright(a), bright(b)), math.min(bright(a), bright(b))
	return (high + 0.05) / (low + 0.05)
end

-- The color of words on a ground, and of the edge around them where the ground alone is not enough.
function Theme.words(ground)
	local colors = Theme.now.colors
	if ground == "world" then
		return colors.light, colors.rim
	elseif ground == "panel" or ground == "panelLow" then
		return colors.ink, nil
	end
	local color = Theme.color(ground)
	if bright(color) > 0.7 then
		return if Theme.contrast(colors.ink, color) > 4.5 then colors.ink else colors.pill, nil
	end
	return colors.light, Theme.shade(color, -0.62)
end

Theme.set(if Themes[GameConfig.theme] then GameConfig.theme else "bubble")
if Theme.name ~= GameConfig.theme then
	warn(`GameConfig.theme "{GameConfig.theme}" is not a theme. There is: {table.concat(Theme.names, ", ")}`)
end

return Theme
