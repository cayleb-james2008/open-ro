-- Things a player sets: a switch and a stepper from 0 to 10.
local Button = require(script.Parent.Button)
local Make = require(script.Parent.Make)
local Sounds = require(script.Parent.Parent.Sounds)
local Theme = require(script.Parent.Theme)
local Basics = require(script.Parent.Basics)

local STEPS = 10

local Controls = {}

-- Words on the left, the thing to press on the right.
local function line(parent, options, name, wide)
	local box = Make.common(Make.frame(nil, name), options, Make.nameOf(options.text, name), UDim2.new(1, 0, 0, 48))
	box.Parent = parent
	local words = Basics.text(box, { text = options.text or "", size = UDim2.new(1, -wide - 10, 1, 0) })
	words.TextYAlignment = Enum.TextYAlignment.Center
	return box
end

function Controls.toggle(parent, options)
	local on = options.on == true
	local box = line(parent, options, "Toggle", 72)
	local switch = Make.new("TextButton", {
		Name = "Switch",
		Text = "",
		AutoButtonColor = false,
		BackgroundTransparency = 1,
		BorderSizePixel = 0,
		Size = UDim2.fromOffset(72, 48),
		Position = UDim2.fromScale(1, 0),
		AnchorPoint = Vector2.new(1, 0),
	}, box)
	local track = Make.frame(switch, "Track", UDim2.fromOffset(68, 34), UDim2.fromOffset(2, 7))
	local back = Make.plate(track)
	local knob = Make.frame(track, "Knob", UDim2.fromOffset(34, 34))
	local front = Make.plate(knob)
	Theme.paint(switch, function(theme)
		local round = if theme.corner > 4 then "full" else 0
		local color = if on then Theme.color("good") else Theme.color("well")
		back.paint({
			color = Theme.shade(color, -0.1),
			low = color,
			edge = theme.colors.edge,
			corner = round,
			outline = 2,
		})
		front.paint({
			color = theme.colors.light,
			low = Theme.shade(theme.colors.light, -0.12),
			edge = theme.colors.edge,
			corner = round,
			outline = 2,
		})
	end)

	local function set(value)
		on = value
		Theme.again(switch)
		Make.tween(knob, 0.16, { Position = UDim2.fromOffset(if on then 34 else 0, 0) }, "Back")
	end
	switch.Activated:Connect(function()
		set(not on)
		Sounds.play("tap")
		if options.change then
			options.change(on)
		end
	end)
	set(on)
	return box, set
end

function Controls.stepper(parent, options)
	local step = 0
	local box = line(parent, options, "Stepper", 236)
	local row = Make.frame(box, "Steps", UDim2.fromOffset(236, 48), UDim2.fromScale(1, 0))
	row.AnchorPoint = Vector2.new(1, 0)
	local less, more
	local dots = Make.frame(row, "Dots", UDim2.fromOffset(124, 26), UDim2.fromOffset(56, 11))
	for index = 1, STEPS do
		Make.frame(dots, `Dot{index}`, UDim2.fromOffset(9, 26), UDim2.fromOffset((index - 1) * 12.7, 0))
	end
	Theme.paint(dots, function(theme)
		for index = 1, STEPS do
			local dot = dots[`Dot{index}`]
			dot.BackgroundTransparency = 0
			dot.BackgroundColor3 = if index <= step then Theme.color("main") else theme.colors.well
			Make.round(dot, if theme.corner > 4 then "full" else 0)
		end
	end)

	local function set(value)
		step = math.round(math.clamp(value, 0, 1) * STEPS)
		less({ disabled = step == 0 })
		more({ disabled = step == STEPS })
		Theme.again(dots)
	end
	local function press(change)
		return function()
			set((step + change) / STEPS)
			if options.change then
				options.change(step / STEPS)
			end
		end
	end
	local size = UDim2.fromOffset(48, 48)
	_, less = Button.make(
		row,
		{ name = "Less", icon = "minus", color = "plain", size = size, press = press(-1), sound = "tap" }
	)
	_, more = Button.make(row, {
		name = "More",
		icon = "plus",
		color = "plain",
		size = size,
		position = UDim2.fromScale(1, 0),
		anchor = Vector2.new(1, 0),
		press = press(1),
		sound = "tap",
	})
	set(options.value or 0)
	return box, set
end

return Controls
