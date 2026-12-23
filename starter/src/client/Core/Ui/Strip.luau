-- The strip at the top of the screen: the game's numbers on the left, its menu buttons on the right.
-- It uses the part of Roblox's own strip that is free.
local ContextActionService = game:GetService("ContextActionService")
local GuiService = game:GetService("GuiService")
local UserInputService = game:GetService("UserInputService")

local Button = require(script.Parent.Button)
local Device = require(script.Parent.Parent.Device)
local Icons = require(script.Parent.Icons)
local Layers = require(script.Parent.Layers)
local Make = require(script.Parent.Make)
local Settings = require(script.Parent.Parent.Settings)
local Sounds = require(script.Parent.Parent.Sounds)
local Theme = require(script.Parent.Theme)
local short = require(script.Parent.short)

local HIGH, GAP = 58, 8 -- how high Roblox's strip is on everything but a TV

local Strip = { below = 0 } -- below: pixels the numbers take under the strip when they did not fit into it
local listeners = {}

local gui = Layers.gui("Hud", 20, "TopbarSafeInsets")
local numbers, scaleNumbers = Layers.scaled(gui, "Numbers")
local buttons, scaleButtons = Layers.scaled(gui, "Buttons")
local list = Make.list(numbers, "Horizontal", GAP, "Left", "Center")
Make.list(buttons, "Horizontal", GAP, "Right", "Center")
Make.pad(numbers, 6, 6, 0)
Make.pad(buttons, 6, 6, 0)

local function width(row)
	local total = 0
	for _, child in row:GetChildren() do
		if child:IsA("GuiObject") and child.Visible then
			total += child.AbsoluteSize.X + GAP
		end
	end
	return total
end

local function arrange()
	local size = gui.AbsoluteSize
	local scale = math.max(size.Y / HIGH, 0.6)
	scaleNumbers(scale)
	scaleButtons(scale)
	local full = width(numbers) + width(buttons) + 24 > size.X
	numbers.Position = if full then UDim2.fromScale(0, 1) else UDim2.new()
	list.HorizontalAlignment = Enum.HorizontalAlignment[if full then "Right" else "Left"]
	Strip.below = if full then size.Y else 0
	for _, run in listeners do
		run()
	end
end

-- The free stretch in the middle of the strip, as left and right in pixels of the whole screen. nil when the numbers
-- had to go below.
function Strip.free()
	if Strip.below > 0 then
		return nil
	end
	local from = gui.AbsolutePosition.X
	return from + width(numbers) + GAP, from + gui.AbsoluteSize.X - width(buttons) - GAP, HIGH
end

function Strip.watch(run)
	table.insert(listeners, run)
	run()
end

local function added(child)
	if child:IsA("GuiObject") then
		child:GetPropertyChangedSignal("AbsoluteSize"):Connect(arrange)
		child:GetPropertyChangedSignal("Visible"):Connect(arrange)
		arrange()
	end
end

-- A number that is always on the screen. It counts to a new value instead of jumping there.
function Strip.counter(options)
	local name = Make.nameOf(options.icon, "Counter")
	local box = Make.common(Make.frame(nil, name), options, name, UDim2.fromOffset(98, 44))
	local pill = Make.frame(box, "Pill", UDim2.fromOffset(90, 36), UDim2.fromOffset(8, 4))
	local plate = Make.plate(pill, "X")
	local picture = Make.frame(box, "Icon", UDim2.fromOffset(40, 40), UDim2.fromOffset(0, 2))
	local label = Make.label(plate.face, "Value", UDim2.new(0, 38, 1, 0))
	plate.padding.PaddingLeft, plate.padding.PaddingRight = UDim.new(0, 36), UDim.new(0, 12)
	for _, part in { box, pill, label } do
		part.AutomaticSize = Enum.AutomaticSize.X
	end
	local paintIcon = Icons.draw(picture, options.icon or "coin", options.color)
	Theme.paint(box, function(theme)
		plate.paint({
			color = Theme.shade(theme.colors.pill, 0.1),
			low = theme.colors.pill,
			edge = if theme.glow then theme.colors.edge else Theme.shade(theme.colors.edge, -0.2),
			corner = if theme.corner > 4 then "full" else 0,
			outline = 2,
			least = 90,
		})
		paintIcon()
		Make.write(label, "button", theme.colors.light, theme.colors.rim)
	end)

	local goal = options.value or 0
	local shown, counting = goal, false
	label.Text = short(shown)
	box.Parent = numbers
	local function count()
		counting = true
		while shown ~= goal do
			local gap = goal - shown
			local step = gap * math.min(1, task.wait() * 9)
			shown = if math.abs(gap) <= 1 then goal else shown + step
			label.Text = short(shown)
			Sounds.play("count")
		end
		counting = false
	end
	return box,
		function(number)
			if number ~= number then
				return -- something was divided by nothing. Counting up to that would never end
			elseif number > goal and not Settings.calm() then
				picture.Rotation = -18
				Make.tween(picture, 0.6, { Rotation = 0 }, "Elastic")
			end
			goal = number
			if Settings.calm() then
				shown, label.Text = goal, short(goal)
			elseif not counting then
				task.spawn(count)
			end
		end
end

-- A menu button. A phone has little room here, so it shows only the icon.
function Strip.button(options)
	local more, text = table.clone(options), options.text or ""
	more.high = 44
	local button, set = Button.make(buttons, more)
	local function show()
		set({ text = if options.icon and Device.kind() == "phone" then "" else text })
	end
	Device.watch(show)
	return button, function(change)
		text = change.text or text
		set(change)
		show()
	end
end

-- With a controller: up on the cross goes to these buttons, and a gold ring shows where you are.
local function guide()
	local ring = Make.frame(nil, "Ring", UDim2.new(1, 10, 1, 10), UDim2.fromOffset(-5, -5))
	local stroke = Make.new("UIStroke", { ApplyStrokeMode = Enum.ApplyStrokeMode.Border, Thickness = 4 }, ring)
	Theme.paint(ring, function(theme)
		stroke.Color = theme.colors.gold
		Make.round(ring, theme.corner)
	end)
	Layers.playerGui.SelectionImageObject = ring

	local hint = Make.new("ImageLabel", {
		Name = "Hint",
		BackgroundTransparency = 1,
		BorderSizePixel = 0,
		Size = UDim2.fromOffset(30, 30),
		LayoutOrder = -1,
	}, buttons)
	Device.watch(function()
		hint.Visible = Device.gamepad()
		if hint.Visible then
			hint.Image = UserInputService:GetImageForKeyCode(Enum.KeyCode.DPadUp)
		end
	end)
	ContextActionService:BindActionAtPriority("GoToButtons", function(_, state)
		if state ~= Enum.UserInputState.Begin or GuiService.SelectedObject then
			return Enum.ContextActionResult.Pass
		end
		GuiService:Select(buttons)
		return Enum.ContextActionResult.Sink
	end, false, 2000, Enum.KeyCode.DPadUp)
end

guide()
gui:GetPropertyChangedSignal("AbsoluteSize"):Connect(arrange)
for _, row in { numbers, buttons } do
	row.ChildAdded:Connect(added)
end
arrange()

return Strip
