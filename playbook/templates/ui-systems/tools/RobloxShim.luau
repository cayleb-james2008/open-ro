--!nocheck
--[[ Offline Roblox GUI runtime for Lune.

     Lets the ui-systems templates run unmodified outside Studio so they can be
     built, checked and rendered by verify_templates.luau. It is deliberately
     strict: assigning a property that the real class does not have, or a value
     of the wrong type, raises an error, so a template that passes here does not
     explode on a real client.

     Covers only what GUI templates use: GuiObjects, UI components, the common
     datatypes, Enum items, Random, TweenService and attributes. ]]

local Shim = {}

------------------------------------------------------------------------------
-- Datatypes
------------------------------------------------------------------------------

local function typeTag(v)
	local mt = getmetatable(v)
	return if type(mt) == "table" and rawget(mt, "__type") then mt.__type else type(v)
end
Shim.typeTag = typeTag

local UDim = { __type = "UDim" }
UDim.__index = UDim
function UDim.new(s, o)
	return setmetatable({ Scale = s or 0, Offset = o or 0 }, UDim)
end
UDim.__add = function(a, b)
	return UDim.new(a.Scale + b.Scale, a.Offset + b.Offset)
end
UDim.__sub = function(a, b)
	return UDim.new(a.Scale - b.Scale, a.Offset - b.Offset)
end
UDim.__eq = function(a, b)
	return a.Scale == b.Scale and a.Offset == b.Offset
end
UDim.__tostring = function(u)
	return `{u.Scale}, {u.Offset}`
end

local UDim2 = { __type = "UDim2" }
UDim2.__index = function(t, k)
	if k == "Width" then
		return rawget(t, "X")
	elseif k == "Height" then
		return rawget(t, "Y")
	end
	return rawget(UDim2, k)
end
function UDim2.new(xs, xo, ys, yo)
	if typeTag(xs) == "UDim" then
		return setmetatable({ X = xs, Y = xo }, UDim2)
	end
	return setmetatable({ X = UDim.new(xs or 0, xo or 0), Y = UDim.new(ys or 0, yo or 0) }, UDim2)
end
function UDim2.fromScale(x, y)
	return UDim2.new(x, 0, y, 0)
end
function UDim2.fromOffset(x, y)
	return UDim2.new(0, x, 0, y)
end
UDim2.__add = function(a, b)
	return UDim2.new(a.X + b.X, a.Y + b.Y)
end
UDim2.__sub = function(a, b)
	return UDim2.new(a.X - b.X, a.Y - b.Y)
end
UDim2.__eq = function(a, b)
	return a.X == b.X and a.Y == b.Y
end
UDim2.__tostring = function(u)
	return `\{{u.X}}, \{{u.Y}}`
end

local Vector2 = { __type = "Vector2" }
Vector2.__index = function(t, k)
	if k == "x" then
		return rawget(t, "X")
	elseif k == "y" then
		return rawget(t, "Y")
	elseif k == "Magnitude" then
		return math.sqrt(t.X * t.X + t.Y * t.Y)
	end
	return rawget(Vector2, k)
end
function Vector2.new(x, y)
	return setmetatable({ X = x or 0, Y = y or 0 }, Vector2)
end
Vector2.zero = Vector2.new(0, 0)
Vector2.one = Vector2.new(1, 1)
Vector2.__add = function(a, b)
	return Vector2.new(a.X + b.X, a.Y + b.Y)
end
Vector2.__sub = function(a, b)
	return Vector2.new(a.X - b.X, a.Y - b.Y)
end
Vector2.__mul = function(a, b)
	if type(b) == "number" then
		return Vector2.new(a.X * b, a.Y * b)
	end
	return Vector2.new(a.X * b.X, a.Y * b.Y)
end
Vector2.__eq = function(a, b)
	return a.X == b.X and a.Y == b.Y
end

local Color3 = { __type = "Color3" }
Color3.__index = Color3
function Color3.new(r, g, b)
	return setmetatable({ R = r or 0, G = g or 0, B = b or 0 }, Color3)
end
function Color3.fromRGB(r, g, b)
	return Color3.new((r or 0) / 255, (g or 0) / 255, (b or 0) / 255)
end
function Color3.fromHex(hex)
	hex = string.gsub(hex, "#", "")
	return Color3.fromRGB(tonumber(hex:sub(1, 2), 16), tonumber(hex:sub(3, 4), 16), tonumber(hex:sub(5, 6), 16))
end
function Color3.fromHSV(h, s, v)
	local i = math.floor(h * 6)
	local f = h * 6 - i
	local p, q, t = v * (1 - s), v * (1 - f * s), v * (1 - (1 - f) * s)
	local m = i % 6
	if m == 0 then
		return Color3.new(v, t, p)
	elseif m == 1 then
		return Color3.new(q, v, p)
	elseif m == 2 then
		return Color3.new(p, v, t)
	elseif m == 3 then
		return Color3.new(p, q, v)
	elseif m == 4 then
		return Color3.new(t, p, v)
	end
	return Color3.new(v, p, q)
end
function Color3:Lerp(other, a)
	return Color3.new(self.R + (other.R - self.R) * a, self.G + (other.G - self.G) * a, self.B + (other.B - self.B) * a)
end
function Color3:ToHex()
	return string.format("%02X%02X%02X", math.round(self.R * 255), math.round(self.G * 255), math.round(self.B * 255))
end
Color3.__eq = function(a, b)
	return a.R == b.R and a.G == b.G and a.B == b.B
end
Color3.__tostring = function(c)
	return `{c.R}, {c.G}, {c.B}`
end

local ColorSequenceKeypoint = { __type = "ColorSequenceKeypoint" }
ColorSequenceKeypoint.__index = ColorSequenceKeypoint
function ColorSequenceKeypoint.new(t, c)
	return setmetatable({ Time = t, Value = c }, ColorSequenceKeypoint)
end

local ColorSequence = { __type = "ColorSequence" }
ColorSequence.__index = ColorSequence
function ColorSequence.new(a, b)
	local kps
	if typeTag(a) == "Color3" then
		kps = { ColorSequenceKeypoint.new(0, a), ColorSequenceKeypoint.new(1, b or a) }
	else
		kps = a
	end
	assert(#kps >= 2 and kps[1].Time == 0 and kps[#kps].Time == 1, "ColorSequence needs keypoints at 0 and 1")
	return setmetatable({ Keypoints = kps }, ColorSequence)
end

local NumberSequenceKeypoint = { __type = "NumberSequenceKeypoint" }
NumberSequenceKeypoint.__index = NumberSequenceKeypoint
function NumberSequenceKeypoint.new(t, v, e)
	return setmetatable({ Time = t, Value = v, Envelope = e or 0 }, NumberSequenceKeypoint)
end

local NumberSequence = { __type = "NumberSequence" }
NumberSequence.__index = NumberSequence
function NumberSequence.new(a, b)
	local kps
	if type(a) == "number" then
		kps = { NumberSequenceKeypoint.new(0, a), NumberSequenceKeypoint.new(1, b or a) }
	else
		kps = a
	end
	assert(#kps >= 2 and kps[1].Time == 0 and kps[#kps].Time == 1, "NumberSequence needs keypoints at 0 and 1")
	return setmetatable({ Keypoints = kps }, NumberSequence)
end

local TweenInfo = { __type = "TweenInfo" }
TweenInfo.__index = TweenInfo
function TweenInfo.new(time, style, dir, repeats, reverses, delay)
	return setmetatable({
		Time = time or 1,
		EasingStyle = style,
		EasingDirection = dir,
		RepeatCount = repeats or 0,
		Reverses = reverses or false,
		DelayTime = delay or 0,
	}, TweenInfo)
end

-- Deterministic Random (LCG). Same seed -> same layout everywhere.
local RandomT = { __type = "Random" }
RandomT.__index = RandomT
local function lcgNext(self)
	self._s = (self._s * 1103515245 + 12345) % 2147483648
	return self._s / 2147483648
end
function RandomT.new(seed)
	return setmetatable({ _s = math.floor(math.abs(seed or 1)) % 2147483648 + 1 }, RandomT)
end
function RandomT:NextNumber(a, b)
	a, b = a or 0, b or 1
	return a + (b - a) * lcgNext(self)
end
function RandomT:NextInteger(a, b)
	return math.floor(a + (b - a + 1) * lcgNext(self))
end

------------------------------------------------------------------------------
-- Enum
------------------------------------------------------------------------------

local enumCache = {}
local EnumItem = { __type = "EnumItem" }
EnumItem.__index = EnumItem
EnumItem.__tostring = function(e)
	return `Enum.{e.EnumType}.{e.Name}`
end
local Enum = setmetatable({}, {
	__index = function(_, enumType)
		enumCache[enumType] = enumCache[enumType]
			or setmetatable({}, {
				__index = function(tbl, name)
					local item = setmetatable({ EnumType = enumType, Name = name, Value = #name }, EnumItem)
					rawset(tbl, name, item)
					return item
				end,
			})
		return enumCache[enumType]
	end,
})

------------------------------------------------------------------------------
-- Signals
------------------------------------------------------------------------------

local Signal = {}
Signal.__index = Signal
function Signal.new()
	return setmetatable({ _handlers = {} }, Signal)
end
function Signal:Connect(fn)
	assert(type(fn) == "function", "Signal:Connect expects a function")
	table.insert(self._handlers, fn)
	local handlers = self._handlers
	return {
		Connected = true,
		Disconnect = function()
			local i = table.find(handlers, fn)
			if i then
				table.remove(handlers, i)
			end
		end,
	}
end
Signal.Once = Signal.Connect
function Signal:Fire(...)
	for _, fn in table.clone(self._handlers) do
		fn(...)
	end
end
function Signal:Wait() end

local EVENTS = {
	Activated = true,
	MouseEnter = true,
	MouseLeave = true,
	MouseButton1Click = true,
	MouseButton1Down = true,
	MouseButton1Up = true,
	InputBegan = true,
	InputEnded = true,
	FocusLost = true,
	Focused = true,
	ChildAdded = true,
	ChildRemoved = true,
	Destroying = true,
	AncestryChanged = true,
	SelectionGained = true,
	SelectionLost = true,
}

------------------------------------------------------------------------------
-- Classes and their properties (name -> expected type tag or "any")
------------------------------------------------------------------------------

local GUI_OBJECT = {
	Active = "boolean",
	AnchorPoint = "Vector2",
	AutomaticSize = "EnumItem",
	BackgroundColor3 = "Color3",
	BackgroundTransparency = "number",
	BorderColor3 = "Color3",
	BorderMode = "EnumItem",
	BorderSizePixel = "number",
	ClipsDescendants = "boolean",
	Interactable = "boolean",
	LayoutOrder = "number",
	Position = "UDim2",
	Rotation = "number",
	Selectable = "boolean",
	Size = "UDim2",
	SizeConstraint = "EnumItem",
	Visible = "boolean",
	ZIndex = "number",
}
local TEXT = {
	Font = "EnumItem",
	LineHeight = "number",
	MaxVisibleGraphemes = "number",
	RichText = "boolean",
	Text = "string",
	TextColor3 = "Color3",
	TextScaled = "boolean",
	TextSize = "number",
	TextStrokeColor3 = "Color3",
	TextStrokeTransparency = "number",
	TextTransparency = "number",
	TextTruncate = "EnumItem",
	TextWrapped = "boolean",
	TextXAlignment = "EnumItem",
	TextYAlignment = "EnumItem",
}
local BUTTON = { AutoButtonColor = "boolean", Modal = "boolean", Selected = "boolean" }
local IMAGE = {
	Image = "string",
	ImageColor3 = "Color3",
	ImageRectOffset = "Vector2",
	ImageRectSize = "Vector2",
	ImageTransparency = "number",
	ResampleMode = "EnumItem",
	ScaleType = "EnumItem",
	SliceScale = "number",
	TileSize = "UDim2",
}
local TEXTBOX = {
	ClearTextOnFocus = "boolean",
	MultiLine = "boolean",
	PlaceholderColor3 = "Color3",
	PlaceholderText = "string",
	TextEditable = "boolean",
}
local SCROLL = {
	AutomaticCanvasSize = "EnumItem",
	BottomImage = "string",
	CanvasPosition = "Vector2",
	CanvasSize = "UDim2",
	ElasticBehavior = "EnumItem",
	HorizontalScrollBarInset = "EnumItem",
	MidImage = "string",
	ScrollBarImageColor3 = "Color3",
	ScrollBarImageTransparency = "number",
	ScrollBarThickness = "number",
	ScrollingDirection = "EnumItem",
	ScrollingEnabled = "boolean",
	TopImage = "string",
	VerticalScrollBarInset = "EnumItem",
}
local VIEWPORT = {
	Ambient = "Color3",
	ImageColor3 = "Color3",
	ImageTransparency = "number",
	LightColor = "Color3",
	LightDirection = "any",
}

local function merge(...)
	local out = {}
	for _, t in { ... } do
		for k, v in t do
			out[k] = v
		end
	end
	return out
end

local CLASSES = {
	Folder = { props = {}, isa = {} },
	Frame = { props = GUI_OBJECT, isa = { "GuiObject", "GuiBase2d" } },
	CanvasGroup = { props = merge(GUI_OBJECT, { GroupColor3 = "Color3", GroupTransparency = "number" }), isa = { "GuiObject", "GuiBase2d" } },
	TextLabel = { props = merge(GUI_OBJECT, TEXT), isa = { "GuiObject", "GuiBase2d" } },
	TextButton = { props = merge(GUI_OBJECT, TEXT, BUTTON), isa = { "GuiButton", "GuiObject", "GuiBase2d" } },
	TextBox = { props = merge(GUI_OBJECT, TEXT, TEXTBOX), isa = { "GuiObject", "GuiBase2d" } },
	ImageLabel = { props = merge(GUI_OBJECT, IMAGE), isa = { "GuiObject", "GuiBase2d" } },
	ImageButton = { props = merge(GUI_OBJECT, IMAGE, BUTTON), isa = { "GuiButton", "GuiObject", "GuiBase2d" } },
	ScrollingFrame = { props = merge(GUI_OBJECT, SCROLL), isa = { "GuiObject", "GuiBase2d" } },
	ViewportFrame = { props = merge(GUI_OBJECT, VIEWPORT), isa = { "GuiObject", "GuiBase2d" } },
	ScreenGui = {
		props = { DisplayOrder = "number", Enabled = "boolean", IgnoreGuiInset = "boolean", ResetOnSpawn = "boolean", ZIndexBehavior = "EnumItem", ScreenInsets = "EnumItem" },
		isa = { "LayerCollector", "GuiBase2d" },
	},
	UICorner = { props = { CornerRadius = "UDim" }, isa = { "UIComponent" } },
	UIStroke = {
		props = { ApplyStrokeMode = "EnumItem", Color = "Color3", Enabled = "boolean", LineJoinMode = "EnumItem", Thickness = "number", Transparency = "number" },
		isa = { "UIComponent" },
	},
	UIGradient = {
		props = { Color = "ColorSequence", Enabled = "boolean", Offset = "Vector2", Rotation = "number", Transparency = "NumberSequence" },
		isa = { "UIComponent" },
	},
	UIPadding = { props = { PaddingBottom = "UDim", PaddingLeft = "UDim", PaddingRight = "UDim", PaddingTop = "UDim" }, isa = { "UIComponent" } },
	UIScale = { props = { Scale = "number" }, isa = { "UIComponent" } },
	UIListLayout = {
		props = {
			FillDirection = "EnumItem",
			HorizontalAlignment = "EnumItem",
			HorizontalFlex = "EnumItem",
			ItemLineAlignment = "EnumItem",
			Padding = "UDim",
			SortOrder = "EnumItem",
			VerticalAlignment = "EnumItem",
			VerticalFlex = "EnumItem",
			Wraps = "boolean",
		},
		isa = { "UIGridStyleLayout", "UILayout", "UIComponent" },
	},
	UIGridLayout = {
		props = {
			CellPadding = "UDim2",
			CellSize = "UDim2",
			FillDirection = "EnumItem",
			FillDirectionMaxCells = "number",
			HorizontalAlignment = "EnumItem",
			SortOrder = "EnumItem",
			StartCorner = "EnumItem",
			VerticalAlignment = "EnumItem",
		},
		isa = { "UIGridStyleLayout", "UILayout", "UIComponent" },
	},
	UIAspectRatioConstraint = { props = { AspectRatio = "number", AspectType = "EnumItem", DominantAxis = "EnumItem" }, isa = { "UIConstraint", "UIComponent" } },
	UISizeConstraint = { props = { MaxSize = "Vector2", MinSize = "Vector2" }, isa = { "UIConstraint", "UIComponent" } },
	UITextSizeConstraint = { props = { MaxTextSize = "number", MinTextSize = "number" }, isa = { "UIConstraint", "UIComponent" } },
}

local function defaultsFor(class)
	local d = { Name = class }
	local c = CLASSES[class]
	if c.props.Size then
		d.Size = UDim2.fromOffset(100, 100)
		d.Position = UDim2.new()
		d.AnchorPoint = Vector2.new(0, 0)
		d.BackgroundColor3 = Color3.fromRGB(163, 162, 165)
		d.BackgroundTransparency = 0
		d.BorderSizePixel = 1
		d.Visible = true
		d.ZIndex = 1
		d.LayoutOrder = 0
		d.Rotation = 0
		d.ClipsDescendants = false
		d.Active = false
	end
	if c.props.Text then
		d.Size = UDim2.fromOffset(200, 50)
		d.Text = if class == "TextButton" then "Button" elseif class == "TextBox" then "" else "Label"
		d.TextSize = 14
		d.Font = Enum.Font.Legacy
		d.TextColor3 = Color3.fromRGB(27, 42, 53)
		d.TextTransparency = 0
		d.TextWrapped = false
		d.TextScaled = false
		d.TextXAlignment = Enum.TextXAlignment.Center
		d.TextYAlignment = Enum.TextYAlignment.Center
		d.RichText = false
	end
	if class == "TextBox" then
		d.PlaceholderText = ""
	end
	if c.props.Image then
		d.Image = ""
		d.ImageColor3 = Color3.new(1, 1, 1)
		d.ImageTransparency = 0
	end
	if class == "ScrollingFrame" then
		d.CanvasSize = UDim2.new(0, 0, 2, 0)
		d.ScrollBarThickness = 12
		d.ScrollingDirection = Enum.ScrollingDirection.XY
		d.ClipsDescendants = true
	end
	if class == "UICorner" then
		d.CornerRadius = UDim.new(0, 8)
	elseif class == "UIStroke" then
		d.Color = Color3.new(0, 0, 0)
		d.Thickness = 1
		d.Transparency = 0
		d.Enabled = true
		d.ApplyStrokeMode = Enum.ApplyStrokeMode.Contextual
	elseif class == "UIGradient" then
		d.Color = ColorSequence.new(Color3.new(1, 1, 1))
		d.Transparency = NumberSequence.new(0)
		d.Rotation = 0
		d.Offset = Vector2.new(0, 0)
		d.Enabled = true
	elseif class == "UIPadding" then
		d.PaddingLeft, d.PaddingRight, d.PaddingTop, d.PaddingBottom = UDim.new(), UDim.new(), UDim.new(), UDim.new()
	elseif class == "UIScale" then
		d.Scale = 1
	elseif class == "UIListLayout" then
		d.FillDirection = Enum.FillDirection.Vertical
		d.Padding = UDim.new()
		d.SortOrder = Enum.SortOrder.LayoutOrder
		d.HorizontalAlignment = Enum.HorizontalAlignment.Left
		d.VerticalAlignment = Enum.VerticalAlignment.Top
	elseif class == "UIGridLayout" then
		d.CellSize = UDim2.fromOffset(100, 100)
		d.CellPadding = UDim2.fromOffset(5, 5)
		d.FillDirection = Enum.FillDirection.Horizontal
		d.FillDirectionMaxCells = 0
		d.SortOrder = Enum.SortOrder.LayoutOrder
		d.HorizontalAlignment = Enum.HorizontalAlignment.Left
		d.VerticalAlignment = Enum.VerticalAlignment.Top
	end
	return d
end

------------------------------------------------------------------------------
-- Instance
------------------------------------------------------------------------------

local Instance = {}
local InstanceMT = { __type = "Instance" }
local methods = {}
local creationCounter = 0

function methods:IsA(name)
	if name == "Instance" or name == self.ClassName then
		return true
	end
	return table.find(CLASSES[self.ClassName].isa, name) ~= nil
end
function methods:GetChildren()
	return table.clone(rawget(self, "_children"))
end
function methods:GetDescendants()
	local out = {}
	local function walk(n)
		for _, c in rawget(n, "_children") do
			table.insert(out, c)
			walk(c)
		end
	end
	walk(self)
	return out
end
function methods:FindFirstChild(name, recursive)
	for _, c in rawget(self, "_children") do
		if c.Name == name then
			return c
		end
	end
	if recursive then
		for _, c in rawget(self, "_children") do
			local hit = c:FindFirstChild(name, true)
			if hit then
				return hit
			end
		end
	end
	return nil
end
methods.WaitForChild = methods.FindFirstChild
function methods:FindFirstChildOfClass(class)
	for _, c in rawget(self, "_children") do
		if c.ClassName == class then
			return c
		end
	end
	return nil
end
function methods:FindFirstChildWhichIsA(class)
	for _, c in rawget(self, "_children") do
		if c:IsA(class) then
			return c
		end
	end
	return nil
end
function methods:IsDescendantOf(other)
	local p = rawget(self, "_parent")
	while p do
		if p == other then
			return true
		end
		p = rawget(p, "_parent")
	end
	return false
end
function methods:SetAttribute(k, v)
	rawget(self, "_attrs")[k] = v
end
function methods:GetAttribute(k)
	return rawget(self, "_attrs")[k]
end
function methods:GetAttributes()
	return table.clone(rawget(self, "_attrs"))
end
function methods:GetPropertyChangedSignal(_prop)
	return Signal.new()
end
function methods:ClearAllChildren()
	for _, c in self:GetChildren() do
		c:Destroy()
	end
end
function methods:Destroy()
	self.Parent = nil
	for _, c in self:GetChildren() do
		c:Destroy()
	end
end
function methods:GetFullName()
	local parts = {}
	local n = self
	while n do
		table.insert(parts, 1, n.Name)
		n = rawget(n, "_parent")
	end
	return table.concat(parts, "/")
end

InstanceMT.__index = function(self, k)
	if k == "Parent" then
		return rawget(self, "_parent")
	elseif k == "ClassName" then
		return rawget(self, "_class")
	end
	local m = methods[k]
	if m then
		return m
	end
	local props = rawget(self, "_props")
	local v = props[k]
	if v ~= nil then
		return v
	end
	local d = rawget(self, "_defaults")[k]
	if d ~= nil then
		return d
	end
	if EVENTS[k] then
		local sig = Signal.new()
		props[k] = sig
		return sig
	end
	local child = methods.FindFirstChild(self, k)
	if child then
		return child
	end
	if CLASSES[rawget(self, "_class")].props[k] then
		return nil
	end
	error(`{k} is not a valid member of {rawget(self, "_class")} "{props.Name or rawget(self, "_class")}"`, 2)
end

InstanceMT.__newindex = function(self, k, v)
	if k == "Parent" then
		local old = rawget(self, "_parent")
		if old then
			local list = rawget(old, "_children")
			local i = table.find(list, self)
			if i then
				table.remove(list, i)
			end
		end
		if v ~= nil then
			assert(typeTag(v) == "Instance", "Parent must be an Instance")
			table.insert(rawget(v, "_children"), self)
		end
		rawset(self, "_parent", v)
		return
	end
	local class = rawget(self, "_class")
	if k ~= "Name" then
		local expected = CLASSES[class].props[k]
		if expected == nil then
			error(`{k} is not a valid member of {class}`, 2)
		end
		if expected ~= "any" and typeTag(v) ~= expected then
			error(`Bad value for {class}.{k}: expected {expected}, got {typeTag(v)}`, 2)
		end
	elseif type(v) ~= "string" then
		error("Name must be a string", 2)
	end
	rawget(self, "_props")[k] = v
end
InstanceMT.__tostring = function(self)
	return self.Name
end

function Instance.new(class, parent)
	if not CLASSES[class] then
		error(`Instance.new: unsupported class "{class}" in offline shim`, 2)
	end
	creationCounter += 1
	local inst = setmetatable({
		_class = class,
		_props = {},
		_defaults = defaultsFor(class),
		_children = {},
		_parent = nil,
		_attrs = {},
		_created = creationCounter,
	}, InstanceMT)
	if parent then
		inst.Parent = parent
	end
	return inst
end

------------------------------------------------------------------------------
-- Services
------------------------------------------------------------------------------

local tweenLog = {}
Shim.tweenLog = tweenLog
local TweenService = {
	Create = function(_, inst, info, goals)
		table.insert(tweenLog, { instance = inst, info = info, goals = goals })
		return {
			Play = function() end,
			Pause = function() end,
			Cancel = function() end,
			Completed = Signal.new(),
		}
	end,
}
local services = {
	TweenService = TweenService,
	Players = { LocalPlayer = nil, PlayerAdded = Signal.new() },
	UserInputService = { TouchEnabled = false, KeyboardEnabled = true, GamepadEnabled = false },
	RunService = { Heartbeat = Signal.new(), RenderStepped = Signal.new(), IsStudio = function() return false end },
	GuiService = {},
}
local game = {
	GetService = function(_, name)
		local s = services[name]
		if not s then
			error(`offline shim has no service {name}`)
		end
		return s
	end,
}

------------------------------------------------------------------------------
-- Module loader: virtual `script` objects backed by files on disk
------------------------------------------------------------------------------

local fs = require("@lune/fs")
local luau = require("@lune/luau")

local env -- filled below
local moduleCache = {}
-- Module sources are read up front by Shim.mount: Lune's fs calls yield, and
-- yielding inside the `script.Parent.X` metamethods is not allowed.
local sources: { [string]: string } = {}
local dirs: { [string]: boolean } = {}

--- Preload every .luau file under `root` so templates can require each other.
function Shim.mount(root)
	local function walk(dir)
		dirs[dir] = true
		for _, name in fs.readDir(dir) do
			local full = dir .. "/" .. name
			if fs.isDir(full) then
				walk(full)
			elseif string.sub(name, -5) == ".luau" then
				sources[full] = fs.readFile(full)
			end
		end
	end
	walk(root)
end

local NodeMT = {}
local function node(path, name, parentPath)
	return setmetatable({ __path = path, __name = name, __parentPath = parentPath }, NodeMT)
end
local function parentOf(path)
	return string.match(path, "^(.*)/[^/]+$") or ""
end
local function baseName(path)
	return string.match(path, "([^/]+)$") or path
end
NodeMT.__index = function(self, k)
	local path = rawget(self, "__path")
	if k == "Parent" then
		local pp = parentOf(path)
		return node(pp, baseName(pp))
	elseif k == "Name" then
		return rawget(self, "__name")
	end
	local childPath = path .. "/" .. k
	if sources[childPath .. ".luau"] or dirs[childPath] then
		return node(childPath, k)
	end
	error(`{k} is not a valid member of {path}`, 2)
end
NodeMT.__tostring = function(self)
	return rawget(self, "__path")
end

local function loadModule(nodeObj)
	local path = rawget(nodeObj, "__path")
	if moduleCache[path] ~= nil then
		return moduleCache[path]
	end
	local file = path .. ".luau"
	local source = sources[file]
	if not source then
		error(`require: no module at {file} (call Shim.mount on its root first)`)
	end
	-- injectGlobals fills only missing keys, so shim globals must live on the table itself
	local modEnv = table.clone(env)
	modEnv.script = nodeObj
	local fn = luau.load(source, { debugName = file, environment = modEnv, injectGlobals = true })
	local result = fn()
	moduleCache[path] = result
	return result
end

env = {
	Instance = Instance,
	UDim = UDim,
	UDim2 = UDim2,
	Vector2 = Vector2,
	Color3 = Color3,
	ColorSequence = ColorSequence,
	ColorSequenceKeypoint = ColorSequenceKeypoint,
	NumberSequence = NumberSequence,
	NumberSequenceKeypoint = NumberSequenceKeypoint,
	TweenInfo = TweenInfo,
	Random = RandomT,
	Enum = Enum,
	game = game,
	typeof = function(v)
		local t = typeTag(v)
		return t
	end,
	require = function(target)
		if getmetatable(target) == NodeMT then
			return loadModule(target)
		end
		error("offline shim require() only accepts script-relative module paths")
	end,
	task = {
		spawn = function(fn, ...)
			fn(...)
		end,
		defer = function(fn, ...)
			fn(...)
		end,
		delay = function() end,
		wait = function()
			return 0
		end,
	},
	warn = function(...)
		print("[warn]", ...)
	end,
}

--- Load the module at `<root>/<relPath>.luau` with the Roblox globals injected.
function Shim.requireAt(root, relPath)
	return loadModule(node(root .. "/" .. relPath, baseName(relPath)))
end

function Shim.resetCache()
	table.clear(moduleCache)
end

Shim.env = env
Shim.Instance = Instance
Shim.UDim = UDim
Shim.UDim2 = UDim2
Shim.Vector2 = Vector2
Shim.Color3 = Color3
Shim.Enum = Enum
Shim.CLASSES = CLASSES

return Shim
