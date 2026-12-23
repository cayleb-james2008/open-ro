-- ui.place("top"): safe spots for something of the game's own. Clear of the chat, the thumbstick, the jump button,
-- the row of tools and the numbers. Several things put into one stack by themselves.
local Players = game:GetService("Players")
local TextChatService = game:GetService("TextChatService")

local Device = require(script.Parent.Parent.Device)
local Layers = require(script.Parent.Layers)
local Make = require(script.Parent.Make)
local Strip = require(script.Parent.Strip)

local SIDE = { top = "Center", bottom = "Center", left = "Left", right = "Right" }

local gui = Layers.gui("Stage", 10)
local area, scaleArea = Layers.scaled(gui, "Area")
local spots, lists = {}, {}
for name, side in SIDE do
	local spot = Make.frame(area, name, UDim2.new())
	spot.AutomaticSize = Enum.AutomaticSize.Y
	spots[name], lists[name] = spot, Make.list(spot, "Vertical", 8, side)
end

-- Where the chat window ends, in phone pixels. Roblox reports its size even while the player has it closed.
local chat = TextChatService:FindFirstChildOfClass("ChatWindowConfiguration")
local function chatEnd(scale)
	if chat and chat.Enabled and chat.AbsoluteSize.Y > 0 then
		return (chat.AbsolutePosition + chat.AbsoluteSize - gui.AbsolutePosition) / scale
	end
	return Vector2.zero
end

-- Roblox shows a row of tools at the bottom as soon as the player has one.
local function toolbar()
	local player = Players.LocalPlayer
	local bag, character = player:FindFirstChildOfClass("Backpack"), player.Character
	local has = bag and bag:FindFirstChildOfClass("Tool") or character and character:FindFirstChildOfClass("Tool")
	return if has then 72 else 0
end

local function put(name, wide, across, down, position)
	local spot = spots[name]
	spot.Size, spot.AnchorPoint, spot.Position = UDim2.fromOffset(wide, 0), Vector2.new(across, down), position
end

local function arrange()
	local scale, touch, phone = Device.scale(), Device.touch(), Device.kind() == "phone"
	scaleArea(scale)
	local screen, corner = gui.AbsoluteSize / scale, chatEnd(scale)
	local side = if phone then 140 else 170

	-- Top: in the middle, or as far to the right as the chat asks for.
	local topCap = if phone then 220 else 340
	local wide = math.clamp(screen.X - corner.X - side - 36, 180, topCap)
	put("top", wide, 0.5, 0, UDim2.fromOffset(math.max(screen.X / 2, corner.X + 8 + wide / 2), if phone then 4 else 8))
	-- A phone has little height. One thin thing goes up into Roblox's strip, so the game stays free to see.
	local from, to, strip = Strip.free()
	local thick = spots.top.AbsoluteSize.Y
	if phone and from and thick > 0 and thick <= strip - 6 and to - from >= 180 * scale then
		local middle = (from + to) / 2 - gui.AbsolutePosition.X
		put(
			"top",
			math.min(topCap, (to - from) / scale),
			0.5,
			0,
			UDim2.fromOffset(middle / scale, -(strip + thick) / 2 / scale)
		)
	end
	put("bottom", math.min(420, screen.X - 24), 0.5, 1, UDim2.new(0.5, 0, 1, -12 - toolbar()))

	lists.left.HorizontalAlignment = Enum.HorizontalAlignment[if phone then "Right" else "Left"]
	if phone then
		-- The chat and the thumbstick take the left side, so both are on the right, above the jump button.
		local y, high = 12 + Strip.below / scale, spots.right.AbsoluteSize.Y / scale
		put("right", side, 1, 0, UDim2.new(1, -12, 0, y))
		put("left", side, 1, 0, UDim2.new(1, -12, 0, if high > 0 then y + high + 8 else y))
	else
		-- Left: under the chat, or next to it when a thumb would rest on what is under it.
		local floor = if touch then screen.Y * 0.55 else screen.Y
		local under = corner.Y == 0 or floor - corner.Y > 130
		put(
			"left",
			side,
			0,
			0,
			if under then UDim2.fromOffset(12, corner.Y + 12) else UDim2.fromOffset(corner.X + 12, 12)
		)
		-- Right: the list of players is at the top, so it goes to the bottom, above the jump button.
		put("right", side, 1, 1, UDim2.new(1, -16, 1, if touch then -250 / scale else -20))
	end
end

Device.watch(arrange)
Strip.watch(arrange)
gui:GetPropertyChangedSignal("AbsoluteSize"):Connect(arrange)
spots.right:GetPropertyChangedSignal("AbsoluteSize"):Connect(arrange)
spots.top:GetPropertyChangedSignal("AbsoluteSize"):Connect(arrange)
if chat then
	for _, key in { "AbsoluteSize", "AbsolutePosition", "Enabled" } do
		chat:GetPropertyChangedSignal(key):Connect(arrange)
	end
end
-- Tools come and go with the character, and nobody notices half a second here.
task.spawn(function()
	local before = 0
	while true do
		task.wait(0.5)
		if toolbar() ~= before then
			before = toolbar()
			arrange()
		end
	end
end)

return function(where)
	return spots[where] or error(`There is no place called "{where}". Use top, left, right or bottom`, 2)
end
