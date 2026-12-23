-- Small helpers that everything on the screen is made with.
local TweenService = game:GetService("TweenService")

local Theme = require(script.Parent.Theme)

local WHITE = Color3.new(1, 1, 1)

local Make = {}
local count = 0

function Make.new(class, properties, parent)
	local object = Instance.new(class)
	for key, value in properties do
		object[key] = value
	end
	object.Parent = parent
	return object
end

-- An empty box that shows nothing by itself.
function Make.frame(parent, name, size, position)
	return Make.new("Frame", {
		Name = name,
		Size = size or UDim2.fromScale(1, 1),
		Position = position or UDim2.new(),
		BackgroundTransparency = 1,
		BorderSizePixel = 0,
	}, parent)
end

function Make.label(parent, name, size, position)
	return Make.new("TextLabel", {
		Name = name,
		Size = size or UDim2.fromScale(1, 1),
		Position = position or UDim2.new(),
		BackgroundTransparency = 1,
		BorderSizePixel = 0,
		Text = "",
	}, parent)
end

-- What every maker understands: name, size, position, anchor, order and visible.
-- Without an order, things keep the order they were made in.
function Make.common(object, options, name, size)
	count += 1
	object.Name = options.name or name
	object.Size = options.size or size
	object.Position = options.position or UDim2.new()
	object.AnchorPoint = options.anchor or Vector2.zero
	object.LayoutOrder = options.order or count
	object.Visible = options.visible ~= false
	return object
end

-- "Buy, 50 coins" becomes Buy50coins, so a button can be found by its name.
function Make.nameOf(text, otherwise)
	local short = string.gsub(text or "", "[^%w]", "")
	return if short == "" then otherwise else short
end

function Make.list(parent, direction, gap, across, down)
	return Make.new("UIListLayout", {
		FillDirection = Enum.FillDirection[direction],
		SortOrder = Enum.SortOrder.LayoutOrder,
		Padding = UDim.new(0, gap),
		HorizontalAlignment = Enum.HorizontalAlignment[across or "Left"],
		VerticalAlignment = Enum.VerticalAlignment[down or "Top"],
	}, parent)
end

function Make.pad(parent, left, right, top, bottom)
	return Make.new("UIPadding", {
		PaddingLeft = UDim.new(0, left),
		PaddingRight = UDim.new(0, right or left),
		PaddingTop = UDim.new(0, top or left),
		PaddingBottom = UDim.new(0, bottom or top or left),
	}, parent)
end

-- Rounds a frame. "full" makes it a circle or a pill.
function Make.round(object, radius)
	local corner = object:FindFirstChildOfClass("UICorner") or Make.new("UICorner", {}, object)
	corner.CornerRadius = if radius == "full" then UDim.new(0.5, 0) else UDim.new(0, math.max(0, radius))
	return corner
end

-- Fills a frame from one color at the top to another at the bottom. `shine` makes the upper part look like glass.
function Make.fill(object, top, bottom, shine)
	local gradient = object:FindFirstChildOfClass("UIGradient") or Make.new("UIGradient", { Rotation = 90 }, object)
	object.BackgroundColor3, object.BackgroundTransparency = WHITE, 0
	gradient.Color = if shine
		then ColorSequence.new({
			ColorSequenceKeypoint.new(0, top:Lerp(WHITE, 0.46)),
			ColorSequenceKeypoint.new(0.43, top:Lerp(WHITE, 0.2)),
			ColorSequenceKeypoint.new(0.49, top:Lerp(bottom, 0.55)),
			ColorSequenceKeypoint.new(1, bottom),
		})
		else ColorSequence.new(top, bottom)
end

-- Words with a font of the theme. `edge` is the color of the outline, or nil for none.
function Make.write(label, look, color, edge)
	label.FontFace, label.TextSize = Theme.font(look)
	label.TextColor3 = color
	local stroke = label:FindFirstChildOfClass("UIStroke")
	if edge and not stroke then
		stroke = Make.new("UIStroke", {
			LineJoinMode = Enum.LineJoinMode.Round,
			StrokeSizingMode = Enum.StrokeSizingMode.ScaledSize, -- so it fits however large the words are drawn
			Thickness = 0.095,
		}, label)
	end
	if stroke then
		stroke.Enabled = edge ~= nil
		stroke.Color = edge or color
	end
end

-- A raised plate: a dark edge, in it a darker lip, in that a bright face. What it carries goes into plate.face.
-- With `auto` ("X" or "XY") it becomes as large as what is in there: every frame sizes itself by the one inside it.
-- Never put a share of the width (UDim2.fromScale) into something that sizes itself: Roblox makes both as wide as
-- the screen allows.
function Make.plate(parent, auto)
	local function level(above, name)
		local frame = Make.frame(above, name)
		if auto then
			frame.AutomaticSize = Enum.AutomaticSize[auto]
		end
		return frame, Make.new("UIPadding", {}, frame)
	end
	local edge, border = level(parent, "Edge")
	local lip, below = level(edge, "Lip")
	local face, padding = level(lip, "Face")
	local plate = { edge = edge, face = face, padding = padding }

	-- look: color, low (at the bottom), edge, corner, outline, lip, down (how far it is pressed), gloss,
	-- least (with `auto`: the least width)
	function plate.paint(look)
		local line, thick, down = UDim.new(0, look.outline), look.lip or 0, look.down or 0
		local inner = if look.corner == "full" then "full" else look.corner - look.outline
		border.PaddingLeft, border.PaddingRight, border.PaddingTop, border.PaddingBottom = line, line, line, line
		below.PaddingTop, below.PaddingBottom = UDim.new(0, down), UDim.new(0, thick - down)
		if auto then
			local high = if auto == "X" then 1 else 0
			edge.Size = UDim2.new(0, look.least or 0, high, 0)
			lip.Size = UDim2.new(0, math.max(0, (look.least or 0) - 2 * look.outline), high, 0)
			face.Size = lip.Size
		end
		edge.BackgroundColor3, edge.BackgroundTransparency = look.edge, 0
		lip.BackgroundColor3, lip.BackgroundTransparency = Theme.shade(look.color, -0.34), 0
		Make.fill(face, look.color, look.low or look.color, look.gloss)
		Make.round(edge, look.corner)
		Make.round(lip, inner)
		Make.round(face, inner)
	end
	return plate
end

-- What is under this: a color of the theme, or "world" when nothing is. Words choose their color by it.
function Make.ground(object)
	while object and object:IsA("GuiObject") do
		local ground = object:GetAttribute("Ground")
		if ground then
			return ground
		end
		object = object.Parent
	end
	return "world"
end

function Make.isRow(object)
	local list = object:FindFirstChildOfClass("UIListLayout")
	return list ~= nil and list.FillDirection == Enum.FillDirection.Horizontal
end

function Make.tween(object, seconds, goal, style, direction)
	local info = TweenInfo.new(seconds, Enum.EasingStyle[style or "Quad"], Enum.EasingDirection[direction or "Out"])
	local tween = TweenService:Create(object, info, goal)
	tween:Play()
	return tween
end

return Make
