-- The pieces menus are built from: words, cards, rows, icons and bars. README.md lists their options.
local Button = require(script.Parent.Button)
local Device = require(script.Parent.Parent.Device)
local Icons = require(script.Parent.Icons)
local Make = require(script.Parent.Make)
local Theme = require(script.Parent.Theme)

local NARROW = 330 -- a card thinner than this stands upright: picture, words and button below each other

local Basics = {}

local SIDES = { left = "Left", center = "Center", right = "Right" }

-- Words go to the same side as the stack they are in. They take as many lines as they need, or `lines` at most:
-- then they get smaller. A title in a grid is a name, so it has one line.
function Basics.text(parent, options)
	local look = options.look or "body"
	local side = options.align or parent:GetAttribute("Align") or "left"
	local lines = options.lines or if look == "title" and parent:GetAttribute("Cell") then 1 else nil
	local label = Make.label(nil, "Text")
	local alone = Make.isRow(parent) and not lines
	Make.common(label, options, "Text", if alone then UDim2.new() else UDim2.fromScale(1, 0))
	local limit = nil
	if lines then
		label.TextScaled = true
		limit = Make.new("UITextSizeConstraint", { MinTextSize = 11, MaxTextSize = 24 }, label)
	elseif not options.size then
		label.AutomaticSize = if alone then Enum.AutomaticSize.XY else Enum.AutomaticSize.Y
	end
	label.TextWrapped = not alone
	label.Text = options.text or ""
	label.TextXAlignment = Enum.TextXAlignment[SIDES[side]]
	label.Parent = parent
	Theme.paint(label, function()
		local color, edge = Theme.words(Make.ground(parent))
		if options.color then
			color = Theme.color(options.color)
		end
		Make.write(label, look, color, edge)
		if limit then
			limit.MaxTextSize = label.TextSize
			label.Size = options.size or UDim2.new(1, 0, 0, lines * label.TextSize)
		end
	end)
	return label
end

-- A flat card: a ground with a line around it and a hard shadow below.
local function sheet(object, ground)
	object:SetAttribute("Ground", ground)
	object.BackgroundTransparency = 0
	local stroke = Make.new("UIStroke", { ApplyStrokeMode = Enum.ApplyStrokeMode.Border }, object)
	local shadow = Make.new("UIShadow", {}, object)
	Theme.paint(object, function(theme)
		local color = Theme.color(ground)
		local line = if ground == "panel" then theme.colors.line else Theme.shade(color, -0.34)
		object.BackgroundColor3 = color
		Make.round(object, math.max(0, theme.corner - 4))
		stroke.Color, stroke.Thickness = line, if theme.decor == "studs" then 3 else 2
		shadow.Color = line
		shadow.Offset = UDim2.fromOffset(0, if theme.glow then 0 else 3)
		shadow.BlurRadius = UDim.new(0, if theme.glow then 9 else 0)
		shadow.Transparency = if theme.glow then 0.45 else 0
	end)
end

-- In a grid everything is in its middle, elsewhere on the left.
function Basics.panel(parent, options)
	options = options or {}
	local panel = Make.common(Make.frame(nil, "Panel"), options, "Panel", UDim2.fromScale(1, 0))
	local cell = parent:FindFirstChildOfClass("UIGridLayout") ~= nil
	local side = options.align or if cell then "center" else "left"
	panel:SetAttribute("Align", side)
	panel:SetAttribute("Cell", cell or nil)
	panel.AutomaticSize = if options.size then Enum.AutomaticSize.None else Enum.AutomaticSize.Y
	Make.list(panel, "Vertical", 8, SIDES[side])
	Make.pad(panel, options.padding or 12)
	sheet(panel, options.color or "panel")
	panel.Parent = parent
	return panel
end

local function stack(parent, options, name, direction, down)
	local box = Make.common(Make.frame(nil, name), options, name, UDim2.fromScale(1, 0))
	box:SetAttribute("Align", options.align)
	box.AutomaticSize = if options.size then Enum.AutomaticSize.None else Enum.AutomaticSize.Y
	Make.list(box, direction, options.gap or 8, SIDES[options.align or "left"], down)
	box.Parent = parent
	return box
end

function Basics.row(parent, options)
	return stack(parent, options or {}, "Row", "Horizontal", "Center")
end

function Basics.column(parent, options)
	return stack(parent, options or {}, "Column", "Vertical", "Top")
end

function Basics.grid(parent, options)
	options = options or {}
	local cell, gap = options.cell or Vector2.new(136, 172), options.gap or 10
	local box = Make.common(Make.frame(nil, "Grid"), options, "Grid", UDim2.fromScale(1, 0))
	box.AutomaticSize = if options.size then Enum.AutomaticSize.None else Enum.AutomaticSize.Y
	Make.new("UIGridLayout", {
		CellSize = UDim2.fromOffset(cell.X, cell.Y),
		CellPadding = UDim2.fromOffset(gap, gap),
		SortOrder = Enum.SortOrder.LayoutOrder,
		HorizontalAlignment = Enum.HorizontalAlignment.Center,
	}, box)
	box.Parent = parent
	return box
end

function Basics.icon(parent, options)
	local pixels = options.pixels or 32
	local box = Make.common(Make.frame(nil, "Icon"), options, "Icon", UDim2.fromOffset(pixels, pixels))
	box.Parent = parent
	Theme.paint(box, Icons.draw(box, options.icon, options.color))
	return box
end

-- A colored tile with an icon on it.
local function tile(parent, options)
	local box = Make.frame(parent, "Tile", UDim2.fromOffset(56, 56))
	local plate = Make.plate(box)
	local inside = Make.frame(box, "Inside", UDim2.fromOffset(38, 38), UDim2.fromScale(0.5, 0.5))
	inside.AnchorPoint = Vector2.new(0.5, 0.5)
	local paintIcon = Icons.draw(inside, options.icon)
	Theme.paint(box, function(theme)
		local color = Theme.color(options.color or "sky")
		plate.paint({
			color = Theme.shade(color, 0.3),
			low = color,
			edge = if theme.glow then Theme.shade(color, 0.42) else Theme.shade(color, -0.45),
			corner = math.max(0, theme.corner - 5),
			outline = 2,
			gloss = theme.decor == "gloss",
		})
		paintIcon()
	end)
	return box
end

-- A picture, two lines of words and a button: what a shop or a list of pets is made of.
function Basics.card(parent, options)
	local card =
		Make.common(Make.frame(nil, "Card"), options, Make.nameOf(options.title, "Card"), UDim2.fromScale(1, 0))
	card.AutomaticSize = if options.size then Enum.AutomaticSize.None else Enum.AutomaticSize.Y
	local list = Make.list(card, "Horizontal", 12, "Left", "Center")
	Make.pad(card, 12, 12, 10)
	sheet(card, "panel")

	local taken = 0
	if options.icon then
		tile(card, options).LayoutOrder = 1
		taken += 56 + 12
	end
	local words = Make.frame(card, "Words")
	words.LayoutOrder, words.AutomaticSize = 2, Enum.AutomaticSize.Y
	Make.list(words, "Vertical", 2)
	card.Parent = parent
	local title = Basics.text(words, { name = "Title", look = "title", text = options.title or "" })
	local text = Basics.text(words, { name = "Text", look = "small", color = "soft", text = options.text or "" })
	local button, setButton = nil, nil
	if options.button then
		local more = table.clone(options.button)
		more.order, more.size = 3, UDim2.fromOffset(132, 48)
		button, setButton = Button.make(card, more)
		taken += 132 + 12
	end

	local function arrange()
		local wide = card.AbsoluteSize.X / Device.scale()
		local upright = wide > 0 and wide < NARROW
		list.FillDirection = Enum.FillDirection[if upright then "Vertical" else "Horizontal"]
		list.HorizontalAlignment = Enum.HorizontalAlignment[if upright then "Center" else "Left"]
		list.Padding = UDim.new(0, if upright then 8 else 12)
		words.Size = UDim2.new(1, if upright then 0 else -taken, 0, 0)
		title.TextXAlignment = Enum.TextXAlignment[if upright then "Center" else "Left"]
		text.TextXAlignment = title.TextXAlignment
		if button then
			button.Size = if upright then UDim2.new(1, 0, 0, 48) else UDim2.fromOffset(132, 48)
		end
	end
	local function set(change)
		title.Text, text.Text = change.title or title.Text, change.text or text.Text
		title.Visible, text.Visible = title.Text ~= "", text.Text ~= ""
		if change.button and setButton then
			setButton(change.button)
		end
	end
	card:GetPropertyChangedSignal("AbsoluteSize"):Connect(arrange)
	arrange()
	set({})
	return card, set
end

function Basics.bar(parent, options)
	local bar = Make.common(Make.frame(nil, "Bar"), options, "Bar", UDim2.new(1, 0, 0, 28))
	local back = Make.plate(bar)
	local track = Make.frame(back.face, "Track")
	local fill = Make.frame(track, "Fill", UDim2.fromScale(0, 1))
	Make.new("UISizeConstraint", { MinSize = Vector2.new(20, 0) }, fill)
	local front = Make.plate(fill)
	local words = Make.label(bar, "Words")
	Theme.paint(bar, function(theme)
		local color = Theme.color(options.color or "good")
		local round = if theme.corner > 4 then "full" else 0
		back.paint({ color = theme.colors.pill, edge = theme.colors.edge, corner = round, outline = 2 })
		front.paint({
			color = Theme.shade(color, 0.22),
			low = color,
			edge = Theme.shade(color, -0.3),
			corner = round,
			outline = 1,
			gloss = theme.decor == "gloss",
		})
		Make.write(words, "small", theme.colors.light, theme.colors.rim)
	end)

	local function set(value, max, text)
		options.max = max or options.max or 1
		words.Text = text or words.Text
		local part = if options.max > 0 then math.clamp(value / options.max, 0, 1) else 0
		fill.Visible = part > 0
		Make.tween(fill, 0.35, { Size = UDim2.fromScale(part, 1) })
	end
	bar.Parent = parent
	set(options.value or 0, options.max, options.text)
	return bar, set
end

return Basics
