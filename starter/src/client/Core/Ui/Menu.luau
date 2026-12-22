-- ui.menu({ title, icon, color, size, button, build, opened }) -> { open(), close(), toggle(), isOpen(), body }
-- A window in the middle of the screen. One is open at a time. The X, a tap next to it, or B closes it.
-- The world behind it gets dark, but not the strip at the top: the numbers stay readable and its buttons work.
local ContextActionService = game:GetService("ContextActionService")
local GuiService = game:GetService("GuiService")

local Button = require(script.Parent.Button)
local Decor = require(script.Parent.Decor)
local Device = require(script.Parent.Parent.Device)
local Icons = require(script.Parent.Icons)
local Layers = require(script.Parent.Layers)
local Make = require(script.Parent.Make)
local Settings = require(script.Parent.Parent.Settings)
local Sounds = require(script.Parent.Parent.Sounds)
local Strip = require(script.Parent.Strip)
local Theme = require(script.Parent.Theme)

local SIZES = { small = Vector2.new(390, 310), medium = Vector2.new(580, 440), large = Vector2.new(800, 540) }
local PHONE = 640 -- on a phone no window is wider: the jump button is next to it
local HEAD = 56 -- the strip with the title
local EDGE = 10 -- between the window's edge and what is inside

local gui = Layers.gui("Menus", 30)
local shade = Make.frame(Layers.gui("Shade", 15), "Shade", UDim2.new(1, 400, 1, 400), UDim2.fromOffset(-200, -200))
shade.BackgroundColor3, shade.Active, shade.Visible = Color3.new(0, 0, 0), true, false
local current = nil

local function darken()
	if not shade.Visible then
		shade.Visible = true
		shade.BackgroundTransparency = if Settings.calm() then 0.5 else 1
		Make.tween(shade, 0.2, { BackgroundTransparency = 0.5 })
	end
end
shade.InputBegan:Connect(function(input)
	local kind = input.UserInputType
	if current and (kind == Enum.UserInputType.MouseButton1 or kind == Enum.UserInputType.Touch) then
		Sounds.play("close")
		current.close()
	end
end)

-- The window's own ground, the title and the sunken part that holds the content.
local function paintWindow(parts, theme, color)
	local colors = theme.colors
	local line = if theme.glow then 2 else theme.outline + 1
	local high = if color then Theme.shade(Theme.color(color), 0.12) else colors.frame
	local low = if color then Theme.shade(Theme.color(color), -0.16) else colors.frameLow
	parts.plate.paint({
		color = high,
		low = low,
		edge = colors.edge,
		corner = theme.corner + 6,
		outline = line,
		lip = if theme.lip > 0 then theme.lip + 1 else 0,
	})
	Decor(parts.back, parts.behind, theme, high, low)
	parts.inside.paint({
		color = colors.panelLow,
		low = Theme.shade(colors.panelLow, if theme.glow then 0.05 else -0.04),
		edge = if theme.glow then colors.line else Theme.shade(low, -0.35),
		corner = math.max(0, theme.corner - 1),
		outline = if theme.glow then 1 else 3,
	})
	Make.write(parts.title, "title", colors.light, colors.rim)
	parts.limit.MaxTextSize = math.round(parts.title.TextSize * 1.2)
	parts.body.ScrollBarImageColor3 = if theme.glow then colors.edge else colors.frame
	if parts.paintIcon then
		parts.paintIcon()
	end
end

local function build(window, options)
	local parts = { behind = Make.frame(window, "Behind") }
	local ground = Make.frame(window, "Ground")
	parts.plate = Make.plate(ground)
	parts.back = Make.frame(parts.plate.face, "Decor")
	local icon = options.icon and Make.frame(window, "Icon", UDim2.fromOffset(40, 40), UDim2.fromOffset(16, 9))
	parts.paintIcon = icon and Icons.draw(icon, options.icon)
	local left = if icon then 64 else 20
	parts.title = Make.label(window, "Title", UDim2.new(1, -left - 60, 0, 38), UDim2.fromOffset(left, 11))
	parts.title.Text, parts.title.TextXAlignment = options.title or "Menu", Enum.TextXAlignment.Left
	parts.title.TextScaled = true -- a long title gets smaller instead of running under the X
	parts.limit = Make.new("UITextSizeConstraint", { MinTextSize = 14, MaxTextSize = 28 }, parts.title)
	local place, size = UDim2.fromOffset(EDGE + 3, HEAD), UDim2.new(1, -2 * EDGE - 6, 1, -HEAD - EDGE - 9)
	parts.inside = Make.plate(Make.frame(window, "Inside", size, place))

	local body = Make.new("ScrollingFrame", {
		Name = "Body",
		Position = place + UDim2.fromOffset(3, 3),
		Size = size - UDim2.fromOffset(6, 6),
		BackgroundTransparency = 1,
		BorderSizePixel = 0,
		CanvasSize = UDim2.new(),
		AutomaticCanvasSize = Enum.AutomaticSize.Y,
		ScrollingDirection = Enum.ScrollingDirection.Y,
		ScrollBarThickness = 7,
		VerticalScrollBarInset = Enum.ScrollBarInset.ScrollBar,
	}, window)
	body:SetAttribute("Ground", "panelLow")
	Make.list(body, "Vertical", 10, "Center")
	Make.pad(body, 12, 12, 12)
	parts.body = body
	return parts
end

return function(options)
	local name = Make.nameOf(options.title, "Menu")
	local window = Make.frame(gui, name, nil, UDim2.new(0.5, 0, 0.5, 2))
	window.AnchorPoint, window.Active, window.Visible = Vector2.new(0.5, 0.5), true, false
	local scale = Make.new("UIScale", {}, window)
	local parts = build(window, options)
	local handle = { body = parts.body }

	Button.make(window, {
		name = "Close",
		icon = "close",
		color = "bad",
		size = UDim2.fromOffset(46, 46),
		position = UDim2.new(1, 7, 0, -7),
		anchor = Vector2.new(1, 0),
		sound = "close",
		press = function()
			handle.close()
		end,
	}).SelectionOrder =
		100
	Theme.paint(window, function(theme)
		paintWindow(parts, theme, options.color)
	end)
	local function fit()
		local wanted, full = SIZES[options.size or "medium"], Device.scale()
		local room = gui.AbsoluteSize / full - Vector2.new(24, 22)
		local most = if Device.kind() == "phone" then PHONE else room.X
		window.Size = UDim2.fromOffset(math.min(wanted.X, room.X, most), math.min(wanted.Y, room.Y))
		scale.Scale = full
	end
	Device.watch(fit)
	gui:GetPropertyChangedSignal("AbsoluteSize"):Connect(fit)

	function handle.isOpen()
		return current == handle
	end
	function handle.close()
		if current ~= handle then
			return
		end
		current = nil
		window.Visible, shade.Visible = false, false
		ContextActionService:UnbindAction("CloseMenu")
		if Device.gamepad() then
			GuiService.SelectedObject = nil
		end
	end
	function handle.open()
		if current == handle then
			return
		elseif current then
			current.close()
		end
		current = handle
		window.Visible = true
		darken()
		Sounds.play("open")
		if options.opened then
			task.spawn(options.opened, parts.body)
		end
		if not Settings.calm() then
			scale.Scale = Device.scale() * 0.82
			Make.tween(scale, 0.26, { Scale = Device.scale() }, "Back")
		end
		if Device.gamepad() then
			task.delay(0, function() -- in the next frame, when everything in it has its place
				if current == handle then
					GuiService:Select(window)
				end
			end)
		end
		ContextActionService:BindActionAtPriority("CloseMenu", function(_, state)
			if state == Enum.UserInputState.Begin then
				Sounds.play("close")
				handle.close()
			end
			return Enum.ContextActionResult.Sink
		end, false, 3000, Enum.KeyCode.ButtonB)
	end
	function handle.toggle()
		if current == handle then
			handle.close()
		else
			handle.open()
		end
	end

	if options.button ~= false then
		handle.button, handle.setButton = Strip.button({
			name = name,
			icon = options.icon,
			text = options.title,
			color = options.color,
			order = options.order,
			press = handle.toggle,
		})
	end
	if options.build then
		task.spawn(options.build, parts.body)
	end
	return handle
end
