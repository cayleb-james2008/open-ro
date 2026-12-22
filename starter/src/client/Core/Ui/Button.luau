-- ui.button(parent, { text, icon, color, press, disabled }) -> button, set({ text, icon, color, disabled })
local Device = require(script.Parent.Parent.Device)
local Icons = require(script.Parent.Icons)
local Make = require(script.Parent.Make)
local Sounds = require(script.Parent.Parent.Sounds)
local Theme = require(script.Parent.Theme)

local HIGH = 48 -- pixels on a phone. A thumb needs 44
local TWICE = 0.12 -- seconds in which a second press is an accident

local Button = {}

-- options.sound names another sound for the press. options.high makes it lower or higher.
function Button.make(parent, options)
	local state = {
		text = options.text or "",
		icon = options.icon,
		color = options.color or "main",
		disabled = options.disabled == true,
	}
	local high = options.high or HIGH
	local button = Make.new("TextButton", {
		Text = "",
		AutoButtonColor = false,
		BackgroundTransparency = 1,
		BorderSizePixel = 0,
	})
	local name = Make.nameOf(options.text, Make.nameOf(options.icon, "Button"))
	Make.common(button, options, name, UDim2.fromOffset(high, high))
	-- Without a size it is as wide as its words need, also after a translation.
	local free = options.size == nil
	button.AutomaticSize = if free then Enum.AutomaticSize.X else Enum.AutomaticSize.None

	local plate = Make.plate(button, if free then "X" else nil)
	Make.list(plate.face, "Horizontal", 7, "Center", "Center")
	local picture = Make.frame(plate.face, "Icon", UDim2.fromOffset(high * 0.6, high * 0.6))
	picture.LayoutOrder = 1
	local words = Make.label(plate.face, "Words", UDim2.fromScale(if free then 0 else 1, 1))
	words.LayoutOrder = 2
	words.AutomaticSize = button.AutomaticSize
	local limit = nil
	if not free then
		-- A fixed size: long words get smaller instead of being cut off.
		words.TextScaled = true
		limit = Make.new("UITextSizeConstraint", { MinTextSize = 11, MaxTextSize = 20 }, words)
	end

	local drawn, paintIcon = nil, nil
	local function paint(theme)
		local pressed = button.GuiState == Enum.GuiState.Press and not state.disabled
		local hover = button.GuiState == Enum.GuiState.Hover and not state.disabled and not Device.touch()
		local color = Theme.color(state.color)
		if state.disabled then
			color = color:Lerp(Theme.color("well"), 0.72)
		elseif hover then
			color = Theme.shade(color, 0.12)
		elseif pressed then
			color = Theme.shade(color, -0.08)
		end
		local lip = if theme.lip > 0 then math.min(theme.lip, high // 8) else 0
		plate.paint({
			color = Theme.shade(color, 0.14),
			low = color,
			edge = if theme.glow then Theme.shade(color, 0.42) else theme.colors.edge,
			corner = math.min(theme.corner, high // 3),
			outline = math.min(theme.outline, 3),
			lip = lip,
			down = if pressed then math.min(lip, 4) else 0, -- pressing pushes the face down onto its lip
			gloss = theme.decor == "gloss" and not state.disabled,
			least = high,
		})

		if state.icon ~= drawn then
			picture:ClearAllChildren()
			drawn = state.icon
			paintIcon = drawn and Icons.draw(picture, drawn, options.iconColor)
		end
		if paintIcon then
			paintIcon()
		end
		picture.Visible = drawn ~= nil
		words.Text, words.Visible = state.text, state.text ~= ""
		local ink, edge = Theme.words(color)
		if state.disabled then
			ink, edge = Theme.words(color:Lerp(Theme.color("well"), 0.2))
		end
		Make.write(words, "button", ink, edge)
		if limit then
			limit.MaxTextSize = words.TextSize
		end
		local side = UDim.new(0, if state.text == "" then 0 elseif free then 13 else 5)
		plate.padding.PaddingLeft, plate.padding.PaddingRight = side, side
		if not free then
			words.Size = UDim2.new(1, if drawn then -(high * 0.6 + 7) else 0, 1, -2)
		end
		button.Interactable = not state.disabled
	end
	Theme.paint(button, paint)
	button:GetPropertyChangedSignal("GuiState"):Connect(function()
		if button.GuiState == Enum.GuiState.Hover and Device.kind() == "computer" then
			Sounds.play("hover")
		end
		Theme.again(button)
	end)

	local last = -1
	button.Activated:Connect(function()
		if state.disabled or os.clock() - last < TWICE then
			return
		end
		last = os.clock()
		Sounds.play(options.sound or "click")
		if options.press then
			options.press()
		end
	end)
	button.Parent = parent

	return button, function(change)
		for key, value in change do
			state[key] = value
		end
		Theme.again(button)
	end
end

return Button
