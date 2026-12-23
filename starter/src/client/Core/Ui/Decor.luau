-- What makes a window belong to its theme: gloss, planks, lines, drips or studs. Drawn again when the theme changes.
local Make = require(script.Parent.Make)
local Theme = require(script.Parent.Theme)

local WHITE = Color3.new(1, 1, 1)
local Draw = {}

local function bar(parent, color, size, position, round, clear)
	local frame = Make.frame(parent, "Bar", size, position)
	frame.BackgroundColor3, frame.BackgroundTransparency = color, clear or 0
	if round ~= 0 then
		Make.round(frame, round)
	end
	return frame
end

-- Two soft shines and a few bubbles.
function Draw.gloss(back, _, theme)
	bar(back, WHITE, UDim2.new(1, -24, 0, 12), UDim2.fromOffset(12, 7), "full", 0.72)
	for _, spot in { { 0.52, 30, 15 }, { 0.6, 14, 8 }, { 0.68, 34, 10 }, { 0.8, 22, 18 } } do
		bar(back, WHITE, UDim2.fromOffset(spot[3], spot[3]), UDim2.new(spot[1], 0, 0, spot[2]), "full", 0.8)
	end
	bar(back, theme.colors.edge, UDim2.new(1, -24, 0, 4), UDim2.new(0, 12, 1, -9), "full", 0.8)
end

-- Boards with nails.
function Draw.planks(back, _, _, high, low)
	local dark = Theme.shade(low, -0.3)
	for _, down in { 0.115, 0.34, 0.58, 0.82 } do
		bar(back, dark, UDim2.new(1, 0, 0, 3), UDim2.fromScale(0, down), 0, 0.35)
	end
	for _, place in { UDim2.new(0, 7, 1, -15), UDim2.new(1, -16, 1, -15) } do
		local nail = bar(back, dark, UDim2.fromOffset(9, 9), place, "full")
		bar(nail, Theme.shade(high, 0.4), UDim2.fromOffset(4, 4), UDim2.fromOffset(2, 2), "full")
	end
end

-- Corners of light, as on the screen of a space ship.
function Draw.lines(back, window, theme)
	local color = theme.colors.edge
	for across = 0, 1 do
		for down = 0, 1 do
			local corner = Make.frame(
				window,
				"Corner",
				UDim2.fromOffset(30, 30),
				UDim2.new(across, across * 10 - 5, down, down * 10 - 5)
			)
			corner.AnchorPoint = Vector2.new(across, down)
			local flat = bar(corner, color, UDim2.new(1, 0, 0, 4), UDim2.fromScale(0, down), 2)
			local tall = bar(corner, color, UDim2.new(0, 4, 1, 0), UDim2.fromScale(across, 0), 2)
			flat.AnchorPoint, tall.AnchorPoint = Vector2.new(0, down), Vector2.new(across, 0)
		end
	end
	for index = 0, 5 do
		bar(back, color, UDim2.fromOffset(16, 4), UDim2.new(1, -190 + index * 21, 0, 26), 2, 0.25 + index * 0.13)
	end
end

-- Slime that runs down from the lower edge.
function Draw.drips(_, window, theme, _, low)
	for index, long in { 13, 24, 9, 18, 29, 12, 21 } do
		local wide = 13 + index % 3 * 5
		local place = UDim2.new(0.05 + 0.135 * (index - 1), 0, 1, -10)
		local edge = bar(window, theme.colors.edge, UDim2.fromOffset(wide + 6, long + 13), place, "full")
		local drip = bar(edge, low, UDim2.new(1, -6, 1, -3), UDim2.fromOffset(3, 0), "full")
		bar(drip, WHITE, UDim2.fromOffset(3, 7), UDim2.new(0, 3, 1, -13), "full", 0.5)
	end
end

-- The round tops of toy bricks.
function Draw.studs(_, window, theme, high)
	for index = 0, 5 do
		local edge =
			bar(window, theme.colors.edge, UDim2.fromOffset(44, 13), UDim2.new(0.03 + index * 0.135, 0, 0, -9), 4)
		local stud = bar(edge, high, UDim2.new(1, -8, 1, -4), UDim2.fromOffset(4, 4), 2)
		bar(stud, WHITE, UDim2.new(1, -8, 0, 3), UDim2.fromOffset(4, 2), 0, 0.45)
	end
end

-- back lies on the window's own ground, behind lies under the whole window. high and low are the window's colors.
return function(back, behind, theme, high, low)
	back:ClearAllChildren()
	behind:ClearAllChildren()
	Draw[theme.decor](back, behind, theme, high, low)
end
