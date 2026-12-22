--!nonstrict
-- The names every script finds in Roblox (game, task, Instance, Enum and so on), made of stand-ins.
local roblox = require("@lune/roblox")

local DATA = "Axes BrickColor CFrame Color3 ColorSequence ColorSequenceKeypoint Content Enum Faces Font NumberRange "
	.. "NumberSequence NumberSequenceKeypoint PhysicalProperties Ray Rect Region3 UDim UDim2 Vector2 Vector3"

local Globals = {}

-- The same numbers every time, so a test that fails will fail again.
function Globals.random(seed)
	local state = (seed or 1) * 7919 % 2147483646 + 1
	local random = {}
	function random.NextNumber(_, low, high)
		state = state * 48271 % 2147483647
		return (low or 0) + state / 2147483647 * ((high or 1) - (low or 0))
	end
	function random.NextInteger(_, low, high)
		assert(low <= high, "NextInteger needs the lower number first")
		return math.floor(random:NextNumber(low, high + 1))
	end
	function random.Shuffle(_, list)
		for index = #list, 2, -1 do
			local other = random:NextInteger(1, index)
			list[index], list[other] = list[other], list[index]
		end
	end
	return random
end

local function tweenInfo(seconds, style, direction, times, back, delay)
	return {
		isTweenInfo = true,
		Time = seconds or 1,
		EasingStyle = style or roblox.Enum.EasingStyle.Quad,
		EasingDirection = direction or roblox.Enum.EasingDirection.Out,
		RepeatCount = times or 0,
		Reverses = back or false,
		DelayTime = delay or 0,
	}
end

-- side: { objects, clock, game, began, warnings, seed }
function Globals.make(side)
	local objects, clock = side.objects, side.clock
	local names = {
		game = side.game,
		workspace = side.game:GetService("Workspace"),
		task = clock.task,
		Instance = { new = objects.new },
		TweenInfo = { new = tweenInfo },
		Random = {
			new = function(seed)
				side.seed = (side.seed or 0) + 1
				return Globals.random(seed or side.seed)
			end,
		},
		os = {
			clock = function()
				return clock.now
			end,
			time = function(date)
				return if date then os.time(date) else math.floor(side.began + clock.now)
			end,
			date = os.date,
		},
		warn = function(...)
			local words = {}
			for _, word in { ... } do
				table.insert(words, tostring(word))
			end
			table.insert(side.warnings, table.concat(words, " "))
		end,
		type = function(value)
			return if objects.is(value) then "userdata" else type(value)
		end,
		typeof = function(value)
			return if objects.is(value) then "Instance" else typeof(value)
		end,
	}
	for name in string.gmatch(DATA, "%w+") do
		names[name] = roblox[name]
	end
	return names
end

return Globals
