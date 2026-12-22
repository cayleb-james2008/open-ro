-- The small pictures on the stands for menus and for light, painted from flat shapes.
local Build = require(script.Parent.Build)

local WHITE, INK, SOFT = Color3.new(1, 1, 1), Color3.fromRGB(32, 52, 94), Color3.fromRGB(221, 235, 255)
local GOLD, GOOD, BAD = Color3.fromRGB(255, 185, 46), Color3.fromRGB(53, 199, 89), Color3.fromRGB(255, 84, 104)
local TILES =
	{ GOLD, Color3.fromRGB(47, 155, 255), GOOD, BAD, Color3.fromRGB(170, 110, 255), Color3.fromRGB(31, 191, 234) }

local Pictures = {}

-- What is inside a menu, in shares of the window: x, y, wide, high, color, roundness.
local function tiles(window, across, down, top)
	for index = 0, across * down - 1 do
		local wide, high = 0.92 / across, (0.94 - top) / down
		local x, y = 0.04 + index % across * wide, top + index // across * high
		Build.box(window, WHITE, x + 0.01, y + 0.015, wide - 0.02, high - 0.03, 0.12, 3)
		Build.box(window, TILES[index % #TILES + 1], x + wide * 0.28, y + high * 0.2, wide * 0.44, high * 0.46, 0.3, 4)
	end
end
local function lines(window, count, top, color)
	local high = (0.94 - top) / count
	for index = 0, count - 1 do
		local y = top + index * high
		Build.box(window, WHITE, 0.05, y + 0.012, 0.9, high - 0.024, 0.16, 3)
		Build.box(window, TILES[index % #TILES + 1], 0.08, y + high * 0.2, 0.09, high * 0.6, 0.3, 4)
		Build.box(window, SOFT, 0.21, y + high * 0.52, 0.5, high * 0.22, 0.5, 4)
		Build.box(window, color, 0.21, y + high * 0.52, 0.42 - index * 0.1, high * 0.22, 0.5, 5)
		Build.box(window, INK, 0.21, y + high * 0.2, 0.3, high * 0.18, 0.5, 4)
	end
end
local function buttons(window, y, high, colors)
	local wide = 0.9 / #colors
	for index, color in colors do
		Build.box(window, color, 0.05 + (index - 1) * wide + 0.02, y, wide - 0.04, high, 0.3, 4)
	end
end

local Inside = {
	inventory = function(window)
		tiles(window, 4, 2, 0.22)
	end,
	["daily-gift"] = function(window)
		tiles(window, 7, 1, 0.3)
		buttons(window, 0.76, 0.16, { GOOD })
	end,
	["quest-list"] = function(window)
		lines(window, 3, 0.22, GOOD)
	end,
	["round-results"] = function(window)
		for index, high in { 0.34, 0.5, 0.24 } do
			Build.box(window, ({ SOFT, GOLD, BAD })[index], 0.2 + (index - 1) * 0.21, 0.92 - high, 0.19, high, 0.08, 3)
			Build.box(window, TILES[index + 1], 0.24 + (index - 1) * 0.21, 0.78 - high, 0.11, 0.14, 0.5, 4)
		end
	end,
	["top-list"] = function(window)
		lines(window, 5, 0.22, GOLD)
	end,
	confirm = function(window)
		Build.box(window, INK, 0.2, 0.36, 0.6, 0.07, 0.5, 3)
		Build.box(window, SOFT, 0.28, 0.48, 0.44, 0.06, 0.5, 3)
		buttons(window, 0.68, 0.2, { GOOD, BAD })
	end,
}

-- Things that have no window: they lie over the game.
local Free = {}
Free["speech-box"] = function(sky, color)
	Build.box(sky, WHITE, 0.06, 0.5, 0.88, 0.42, 0.14, 2)
	Build.box(sky, color, 0.1, 0.42, 0.3, 0.13, 0.4, 3)
	Build.box(sky, INK, 0.12, 0.62, 0.7, 0.05, 0.5, 3)
	Build.box(sky, SOFT, 0.12, 0.71, 0.5, 0.05, 0.5, 3)
	Build.box(sky, GOOD, 0.5, 0.8, 0.19, 0.09, 0.4, 3)
	Build.box(sky, GOLD, 0.71, 0.8, 0.19, 0.09, 0.4, 3)
	Build.box(sky, GOLD, 0.64, 0.12, 0.2, 0.3, 0.5, 2)
end
Free["first-steps"] = function(sky, color)
	Build.box(sky, WHITE, 0.2, 0.08, 0.6, 0.2, 0.3, 2)
	Build.box(sky, INK, 0.27, 0.15, 0.46, 0.06, 0.5, 3)
	Build.box(sky, color, 0.46, 0.38, 0.08, 0.2, 0.2, 3)
	local tip = Build.box(sky, color, 0.43, 0.47, 0.14, 0.2, 0.1, 3)
	tip.Rotation = 45
	Build.box(sky, GOLD, 0.35, 0.78, 0.3, 0.12, 0.5, 2)
end
Free["boss-health"] = function(sky)
	Build.box(sky, INK, 0.1, 0.16, 0.8, 0.16, 0.5, 2)
	Build.box(sky, BAD, 0.115, 0.18, 0.5, 0.12, 0.5, 3)
	Build.box(sky, Color3.fromRGB(150, 90, 220), 0.32, 0.44, 0.36, 0.5, 0.4, 2)
	for _, x in { 0.41, 0.53 } do
		Build.box(sky, WHITE, x, 0.6, 0.06, 0.1, 0.5, 3)
	end
end
Free["new-item"] = function(sky)
	for index = 0, 5 do
		Build.box(sky, Color3.fromRGB(255, 224, 130), -0.1, 0.44, 1.2, 0.09, 0, 2).Rotation = index * 30
	end
	Build.box(sky, GOLD, 0.35, 0.26, 0.3, 0.44, 0.3, 3)
	Build.box(sky, WHITE, 0.42, 0.36, 0.16, 0.24, 0.5, 4)
	Build.box(sky, GOOD, 0.33, 0.8, 0.34, 0.14, 0.4, 4)
end

function Pictures.screen(gui, name, color)
	local sky = Build.box(gui, Color3.fromRGB(142, 204, 255), 0, 0, 1, 1)
	Build.box(sky, Color3.fromRGB(126, 200, 104), -0.1, 0.72, 1.2, 0.6, 0.3)
	if Free[name] then
		return Free[name](sky, color)
	end
	Build.box(sky, INK, 0.1, 0.07, 0.8, 0.86, 0.09, 2)
	local window = Build.box(sky, color, 0.112, 0.087, 0.776, 0.826, 0.08, 2)
	Build.box(window, WHITE, 0.05, 0.06, 0.4, 0.08, 0.5, 3)
	Build.box(window, BAD, 0.88, 0.035, 0.09, 0.13, 0.3, 3)
	Build.box(window, SOFT, 0.025, 0.19, 0.95, 0.78, 0.05, 2)
	Inside[name](window)
end

-- A small landscape in the colors the mood gives to its fog, its ground and its sun.
function Pictures.mood(gui, mood)
	local low = if mood.air.Density > 0 then mood.air.Color else Color3.fromRGB(52, 44, 96)
	local high = mood.air.Decay:Lerp(low, 0.15)
	local sky = Build.box(gui, WHITE, 0, 0, 1, 1)
	local fade = Instance.new("UIGradient")
	fade.Color, fade.Rotation = ColorSequence.new(high, low), 90
	fade.Parent = sky
	local night = mood.sky.StarCount > 1000
	local luck = Random.new(8)
	for _ = 1, if night then 26 else 0 do
		local wide = luck:NextNumber(0.006, 0.016)
		Build.box(sky, WHITE, luck:NextNumber(0.03, 0.97), luck:NextNumber(0.04, 0.6), wide, wide * 1.47, 0.5, 2)
	end
	local top = mood.light.ColorShift_Top
	if mood.sky.CelestialBodiesShown then
		local moon = mood.sky.SunAngularSize == 0
		local wide = (if moon then mood.sky.MoonAngularSize else mood.sky.SunAngularSize) * 0.011
		local x, y = if moon then 0.62 else 0.66, if mood.name == "sunset" then 0.42 else 0.14
		Build.box(sky, top:Lerp(WHITE, 0.3), x - wide * 0.3, y - wide * 0.44, wide * 1.6, wide * 1.6 * 1.47, 0.5, 2).BackgroundTransparency =
			0.6
		Build.box(sky, top:Lerp(WHITE, if moon then 0.7 else 0.45), x, y, wide, wide * 1.47, 0.5, 3)
	end
	-- Three hills, darker towards the front.
	local ground = (if mood.name == "winter" then WHITE else Color3.fromRGB(104, 176, 84)):Lerp(
		mood.light.OutdoorAmbient,
		0.45
	)
	for index, hill in { { -0.25, 0.66, 0.9 }, { 0.4, 0.7, 1 }, { -0.1, 0.8, 1.3 } } do
		local tone = ground:Lerp(low, 0.45 - index * 0.13):Lerp(high, if night then 0.35 else 0)
		Build.box(sky, tone, hill[1], hill[2], hill[3], hill[3] * 0.9, 0.5, 3 + index)
	end
end

return Pictures
