-- Short messages and big moments: ui.toast("Saved", { color, icon, seconds }), ui.banner("You win!", "Three in a row").
local TextChatService = game:GetService("TextChatService")

local Device = require(script.Parent.Parent.Device)
local Icons = require(script.Parent.Icons)
local Layers = require(script.Parent.Layers)
local Make = require(script.Parent.Make)
local Settings = require(script.Parent.Parent.Settings)
local Sounds = require(script.Parent.Parent.Sounds)
local Theme = require(script.Parent.Theme)
local place = require(script.Parent.Spots)

local MOST = { phone = 2 } -- messages on the screen together, 3 on everything larger. The others wait
local ICON = { good = "check", bad = "close", gold = "star" }

local Messages = {}
local area, scaleArea = Layers.scaled(Layers.gui("Messages", 40), "Area")
local column = Make.frame(area, "Toasts")
column.AnchorPoint = Vector2.new(0.5, 0)
local list = Make.list(column, "Vertical", 8, "Center")
Device.watch(function()
	scaleArea(Device.scale())
end)

local waiting, showing = {}, {}
local banner = nil -- while it is on the screen, new messages wait

-- Below what the game itself put at the top.
local top = place("top")
local function settle()
	column.Size = UDim2.new(0, top.Size.X.Offset, 1, 0)
	column.Position = top.Position + UDim2.fromOffset(0, top.AbsoluteSize.Y / Device.scale() + 9)
end
for _, key in { "AbsoluteSize", "Size", "Position" } do
	top:GetPropertyChangedSignal(key):Connect(settle)
end
settle()

-- A message is as wide as its words. One that does not fit into a line gets the whole width and more lines.
local function fit(words)
	local most = column.Size.X.Offset - 70
	local function check()
		if not words.TextWrapped and words.TextBounds.X > most * Device.scale() then
			words.TextWrapped, words.AutomaticSize, words.Size = true, Enum.AutomaticSize.Y, UDim2.fromOffset(most, 0)
		end
	end
	words:GetPropertyChangedSignal("TextBounds"):Connect(check)
	check()
end

local function toast(entry)
	local plate = Make.plate(nil, "XY")
	local box = Make.common(plate.edge, {}, "Toast", UDim2.new())
	Make.list(plate.face, "Horizontal", 9, "Center", "Center")
	local pad = plate.padding
	pad.PaddingLeft, pad.PaddingRight, pad.PaddingTop, pad.PaddingBottom =
		UDim.new(0, 11), UDim.new(0, 15), UDim.new(0, 5), UDim.new(0, 5)
	local picture = Make.frame(plate.face, "Icon", UDim2.fromOffset(26, 26))
	local paintIcon = Icons.draw(picture, entry.icon)
	local words = Make.label(plate.face, "Words", UDim2.new())
	words.LayoutOrder, words.AutomaticSize = 2, Enum.AutomaticSize.XY
	words.TextXAlignment = Enum.TextXAlignment.Left
	words.Text = entry.text
	Theme.paint(box, function(theme)
		local color = Theme.color(entry.color)
		plate.paint({
			color = Theme.shade(color, 0.1),
			low = color,
			edge = if theme.glow then Theme.shade(color, 0.42) else theme.colors.edge,
			corner = math.min(theme.corner, 16),
			outline = math.min(theme.outline, 3),
			lip = math.min(theme.lip, 3),
			gloss = theme.decor == "gloss",
		})
		paintIcon()
		Make.write(words, "body", Theme.words(color))
	end)
	box.Parent = column
	fit(words)
	return box, picture
end

local function nudge(picture)
	if not Settings.calm() then
		picture.Rotation = -25
		Make.tween(picture, 0.6, { Rotation = 0 }, "Elastic")
	end
end

local function pump()
	while not banner and #showing < (MOST[Device.kind()] or 3) and waiting[1] do
		local entry = table.remove(waiting, 1)
		table.insert(showing, entry)
		entry.box, entry.picture = toast(entry)
		nudge(entry.picture)
		Sounds.play(entry.sound or if entry.color == "bad" or entry.color == "good" then entry.color else "notice")
		task.spawn(function()
			entry.ends = os.clock() + entry.seconds
			while os.clock() < entry.ends do
				task.wait(0.1)
			end
			table.remove(showing, table.find(showing, entry))
			entry.box:Destroy()
			pump()
		end)
	end
end

-- The same words again do not stack up: the message that is there stays a little longer.
function Messages.toast(text, options)
	options = options or {}
	local seconds = options.seconds or math.clamp(1.6 + #text * 0.045, 2.2, 7)
	for _, entry in showing do
		if entry.text == text then
			entry.ends = os.clock() + seconds
			return nudge(entry.picture)
		end
	end
	for _, entry in waiting do
		if entry.text == text then
			return
		end
	end
	local color = options.color or "main"
	table.insert(waiting, {
		text = text,
		color = color,
		icon = options.icon or ICON[color] or "info",
		seconds = seconds,
		sound = options.sound,
	})
	pump()
end

local turn = 0

-- How far down the chat reaches. It is in the top left corner, where the words of a banner would run into it.
local function chatEnd()
	local chat = TextChatService:FindFirstChildOfClass("ChatWindowConfiguration")
	if not (chat and chat.Enabled) then
		return 0
	end
	return (chat.AbsolutePosition.Y + chat.AbsoluteSize.Y - area.AbsolutePosition.Y) / Device.scale()
end

-- A big moment across the whole screen. It never stops anybody from playing.
function Messages.banner(title, text, options)
	options = options or {}
	if banner then
		banner:Destroy()
	end
	turn += 1
	local mine, calm = turn, Settings.calm()
	-- In the upper part of the screen, below the messages that are there and below the chat.
	local low = math.max(column.Position.Y.Offset + list.AbsoluteContentSize.Y / Device.scale() + 60, chatEnd() + 56)
	banner = Make.frame(area, "Banner", UDim2.new(1, 0, 0, 104))
	banner.AnchorPoint = Vector2.new(0.5, 0.5)
	banner.Position = UDim2.new(0.5, 0, 0, math.max(low, area.AbsoluteSize.Y / Device.scale() * 0.3))
	local scale = Make.new("UIScale", {}, banner)
	local ribbon = Make.frame(banner, "Ribbon")
	local rows = Make.frame(banner, "Rows")
	Make.list(rows, "Vertical", 0, "Center", "Center")
	-- On a touch screen the words stay in the middle, clear of the thumbstick and the jump button.
	local across = if Device.touch() then UDim.new(0.54, 0) else UDim.new(1, -40)
	local head = Make.label(rows, "Title", UDim2.new(across, UDim.new(0, 56)))
	local words = Make.label(rows, "Text", UDim2.new(across, UDim.new(0, 26)))
	words.TextWrapped, words.AutomaticSize = true, Enum.AutomaticSize.Y
	head.Text, words.Text = title, text or ""
	words.LayoutOrder, words.Visible = 2, words.Text ~= ""
	head.TextScaled = true
	local limit = Make.new("UITextSizeConstraint", { MinTextSize = 20, MaxTextSize = 50 }, head)
	Theme.paint(banner, function(theme)
		local color = Theme.color(options.color or "gold")
		Make.fill(ribbon, Theme.shade(color, 0.08), Theme.shade(color, -0.12))
		-- The ribbon fades out on both sides.
		local gradient = ribbon:FindFirstChildOfClass("UIGradient")
		gradient.Rotation = 0
		gradient.Color = ColorSequence.new(color)
		gradient.Transparency = NumberSequence.new({
			NumberSequenceKeypoint.new(0, 1),
			NumberSequenceKeypoint.new(0.25, 0.12),
			NumberSequenceKeypoint.new(0.75, 0.12),
			NumberSequenceKeypoint.new(1, 1),
		})
		Make.write(head, "huge", theme.colors.light, theme.colors.rim)
		limit.MaxTextSize = head.TextSize
		Make.write(words, "body", theme.colors.light, theme.colors.rim)
	end)
	Sounds.play("big")
	if not calm then
		scale.Scale = 0.5
		Make.tween(scale, 0.4, { Scale = 1 }, "Back")
	end
	task.delay(options.seconds or 2.6, function()
		if mine == turn then
			local last = banner
			banner = nil
			if not calm then
				Make.tween(scale, 0.18, { Scale = 0.01 }, "Quad", "In")
				task.wait(0.18)
			end
			last:Destroy()
			pump()
		end
	end)
end

return Messages
