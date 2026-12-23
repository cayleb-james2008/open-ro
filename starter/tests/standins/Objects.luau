--!nonstrict
-- Stand-in Roblox objects. Every name and value is checked against Roblox's own class list, which Lune carries,
-- so a misspelled property, a wrong type or something a script may not change fails here.
local roblox = require("@lune/roblox")

local database = roblox.getReflectionDatabase()
local classes = {}

-- Events the game uses. Lune's list has no events, so each was looked up in Roblox's documentation.
local EVENTS = {
	Instance = "AncestryChanged ChildAdded ChildRemoved Destroying",
	BasePart = "Touched TouchEnded",
	Humanoid = "Died HealthChanged",
	Player = "CharacterAdded CharacterRemoving",
	Players = "PlayerAdded PlayerRemoving",
	RunService = "Heartbeat RenderStepped PreRender PreSimulation PostSimulation",
	GuiObject = "InputBegan InputEnded MouseEnter MouseLeave SelectionGained SelectionLost",
	GuiButton = "Activated MouseButton1Down MouseButton1Up",
	RemoteEvent = "OnServerEvent OnClientEvent",
	MarketplaceService = "PromptGamePassPurchaseFinished PromptProductPurchaseFinished",
	UserInputService = "InputBegan InputEnded",
	AudioPlayer = "Ended",
	ProximityPrompt = "Triggered",
	ClickDetector = "MouseClick",
	TweenBase = "Completed",
}
local NEWER = { Player = { Presence = "Enum.PlayerPresence" } } -- newer than Lune's list
-- What new objects have, where Lune's list does not say it. Also from Roblox's documentation.
local ZERO = roblox.Vector2.zero
local DEFAULTS = {
	AudioPlayer = { IsPlaying = false, IsReady = false },
	LayerCollector = { ZIndexBehavior = "Global" },
	GuiBase2d = { AbsolutePosition = ZERO, AbsoluteSize = ZERO },
	GuiObject = { AutomaticSize = "None", GuiState = "Idle", SizeConstraint = "RelativeXY" },
	TextLabel = { TextBounds = ZERO, TextFits = true },
	TextButton = { TextBounds = ZERO, TextFits = true },
	ScrollingFrame = { AbsoluteCanvasSize = ZERO, AbsoluteWindowSize = ZERO },
	UIGridStyleLayout = {
		AbsoluteContentSize = ZERO,
		FillDirection = "Horizontal",
		HorizontalAlignment = "Left",
		SortOrder = "Name",
		VerticalAlignment = "Top",
	},
}
-- Changes that move nothing on the screen.
local STILL = {}
for key in
	string.gmatch(
		"BackgroundColor3 BackgroundTransparency TextColor3 TextTransparency Rotation Color Transparency "
			.. "Thickness Enabled GuiState ImageColor3 Image CornerRadius Offset BlurRadius Active Interactable",
		"%w+"
	)
do
	STILL[key] = true
end
-- Messages wait until somebody listens to them, as in a real game.
local KEPT = { OnClientEvent = true, OnServerEvent = true }
local PLAIN = { Bool = "boolean", String = "string", ContentId = "string", Float32 = "number", Float64 = "number" }

local function classOf(name)
	if classes[name] then
		return classes[name]
	end
	local info = assert(database:GetClass(name), `"{name}" is not a Roblox class`)
	local above = info.Superclass and classOf(info.Superclass)
	local class =
		{ name = name, above = above, kinds = {}, readOnly = {}, defaults = {}, events = {}, is = { [name] = true } }
	class.locked = table.find(info.Tags, "NotCreatable") ~= nil
	for _, field in if above then { "kinds", "readOnly", "defaults", "events", "is" } else {} do
		for key, value in above[field] do
			class[field][key] = value
		end
	end
	for key, property in info.Properties do
		class.kinds[key] = property.Datatype
		class.readOnly[key] = property.Scriptability == "None" or property.Scriptability == "Read" or nil
	end
	for key, kind in NEWER[name] or {} do
		class.kinds[key], class.readOnly[key] = kind, true
	end
	for key, value in info.DefaultProperties do
		class.defaults[key] = value
	end
	for key, value in DEFAULTS[name] or {} do
		local enum = string.match(class.kinds[key], "^Enum%.(.+)")
		class.defaults[key] = if enum then roblox.Enum[enum][value] else value
	end
	for event in string.gmatch(EVENTS[name] or "", "%a[%w]*") do
		class.events[event] = true
	end
	classes[name] = class
	return class
end

return function(clock)
	-- methods, getters and setters are filled by the other stand-ins: methods.Players.GetPlayers = function...
	-- touched: what may have moved something on the screen since the last look.
	local Objects = { methods = {}, getters = {}, setters = {}, version = 0, touched = {} }
	local datas = setmetatable({}, { __mode = "k" })

	local function look(tables, class, key)
		while class do
			local found = tables[class.name]
			if found and found[key] then
				return found[key]
			end
			class = class.above
		end
		return nil
	end
	function Objects.is(value)
		return datas[value] ~= nil
	end
	function Objects.data(object)
		return datas[object]
	end

	local function fits(kind, value)
		if kind == "Int32" or kind == "Int64" then
			return type(value) == "number" and value % 1 == 0
		elseif PLAIN[kind] then
			return type(value) == PLAIN[kind] and value == value
		elseif kind == "Ref" then
			return value == nil or Objects.is(value)
		elseif string.sub(kind, 1, 5) == "Enum." then
			return typeof(value) == "EnumItem" and string.sub(tostring(value), 1, #kind + 1) == `{kind}.`
		end
		return typeof(value) == kind
	end

	function Objects.signal(object, name)
		local signals = datas[object].signals
		signals[name] = signals[name] or clock.signal(KEPT[name])
		return signals[name]
	end
	function Objects.fire(object, event, ...)
		local signal = datas[object].signals[event] or KEPT[event] and Objects.signal(object, event)
		if signal then
			signal.fire(...)
		end
	end
	-- Stores a value without asking whether a script may do that.
	function Objects.put(object, key, value)
		local data = datas[object]
		if data.values[key] ~= value then
			data.values[key] = value
			Objects.version += 1
			if not STILL[key] then
				Objects.touched[object] = true
			end
			Objects.fire(object, `changed {key}`)
		end
	end

	local function move(object, parent)
		local data = datas[object]
		assert(not (data.destroyed and parent), `the Parent of {data.values.Name} is locked, because it was destroyed`)
		assert(parent == nil or Objects.is(parent), "Parent must be an Instance or nil")
		if data.parent == parent then
			return
		end
		Objects.version += 1
		Objects.touched[object], Objects.touched[data.parent or object] = true, true
		if data.parent then
			local siblings = datas[data.parent].children
			table.remove(siblings, table.find(siblings, object))
			Objects.fire(data.parent, "ChildRemoved", object)
		end
		data.parent, data.since = parent, clock.now
		if parent then
			table.insert(datas[parent].children, object)
			Objects.fire(parent, "ChildAdded", object)
		end
		if Objects.moved then
			Objects.moved(object)
		end
		Objects.fire(object, "AncestryChanged", object, parent)
	end

	local Meta = {
		__index = function(self, key)
			local data = datas[self]
			local class = data.class
			local method = look(Objects.methods, class, key)
			if method then
				return method
			elseif class.events[key] then
				return Objects.signal(self, key)
			elseif key == "Parent" then
				return data.parent
			elseif key == "ClassName" then
				return class.name
			end
			local getter = look(Objects.getters, class, key)
			if getter then
				return getter(self, data)
			elseif class.kinds[key] then
				local value = data.values[key]
				value = if value == nil then class.defaults[key] else value
				if value == nil and class.kinds[key] ~= "Ref" then
					error(
						`the tests do not know what {class.name}.{key} is at first. Add it to DEFAULTS in Objects.luau`,
						2
					)
				end
				return value
			end
			for _, child in data.children do
				if datas[child].values.Name == key then
					return child
				end
			end
			error(`{key} is not a member of {class.name} "{data.values.Name}"`, 2)
		end,
		__newindex = function(self, key, value)
			local data = datas[self]
			if key == "Parent" then
				return move(self, value)
			end
			local kind = data.class.kinds[key]
			local setter = look(Objects.setters, data.class, key)
			if not setter then
				if not kind then
					error(`{key} is not a member of {data.class.name} "{data.values.Name}"`, 2)
				elseif data.class.readOnly[key] then
					error(`{data.class.name}.{key} cannot be changed by a script`, 2)
				elseif not fits(kind, value) then
					error(`{data.class.name}.{key} must be {kind}, not {typeof(value)} {tostring(value)}`, 2)
				end
				return Objects.put(self, key, value)
			end
			return setter(self, value, data)
		end,
		__tostring = function(self)
			return datas[self].values.Name
		end,
	}

	-- `anyway` makes what scripts may not make: services, players and the like.
	function Objects.new(name, parent, anyway)
		local class = classOf(name)
		if class.locked and not anyway then
			error(`a script cannot make a {name}`, 2)
		end
		local object = setmetatable({}, Meta)
		datas[object] =
			{ class = class, values = { Name = name }, children = {}, attributes = {}, tags = {}, signals = {} }
		if parent then
			move(object, parent)
		end
		return object
	end
	Objects.move = move
	require("./Family")(Objects, clock)
	return Objects
end
