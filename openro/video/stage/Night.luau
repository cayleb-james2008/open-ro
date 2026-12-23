-- What makes a night look like a film and not like a dark day: warm windows, strings of lights, pools of colour on the ground.
local make = require(script.Parent.Make)

local new, vec, rgb = CFrame.new, Vector3.new, Color3.fromRGB
local BALL, NEON = Enum.PartType.Ball, Enum.Material.Neon
local PANE, WARM = rgb(140, 214, 248), rgb(255, 196, 116)
local BULBS = { rgb(255, 86, 92), rgb(255, 202, 84), rgb(96, 226, 138), rgb(196, 120, 255) }

local Night = {}

local function lamp(part, color, range, bright)
	local light = Instance.new("PointLight")
	light.Color, light.Range, light.Brightness, light.Parent = color, range, bright, part
end

local function bulb(home, at, count, big)
	return make(home, Vector3.one * big, at, BULBS[count % #BULBS + 1], { shape = BALL, material = NEON, shadow = false })
end

-- The windows of a house are on, and they shine onto the ground.
function Night.lit(house)
	for _, part in house:GetDescendants() do
		if part:IsA("BasePart") and part.Color == PANE then
			part.Color, part.Material = WARM, NEON
			lamp(part, WARM, 14, 0.4)
		end
	end
end

-- A string of coloured bulbs that hangs a little, from one point to another.
function Night.string(home, from, to, count)
	for index = 0, count do
		local part = index / count
		local at = from:Lerp(to, part) - vec(0, math.sin(part * math.pi) * 0.8, 0)
		bulb(home, new(at), index, 0.65)
	end
end

-- Bulbs that wind around a pine. size: how much bigger than the model the tree is.
function Night.tree(home, x, z, size)
	for index = 1, 22 do
		local angle, high = index * 2.4, 4 + index * 0.52
		local wide = math.max(1.2, 5.6 - index * 0.2)
		bulb(home, new(x + math.cos(angle) * wide * size, high * size, z + math.sin(angle) * wide * size), index, 0.6 * size)
	end
end

-- Coloured light without a lamp that could be seen: it falls on the ground and makes it deep.
function Night.pool(home, at, color, range)
	lamp(make(home, Vector3.one, new(at), color, { clear = 1, shadow = false }), color, range or 24, 0.45)
end

return Night
