--!nonstrict
-- One player's own device: their screen, what they press, what they hear, and the game's client running on it.
local roblox = require("@lune/roblox")

local Common = require("./Common")
local Globals = require("./Globals")
local Layout = require("./Layout")
local Objects = require("./Objects")
local Project = require("./Project")
local Screen = require("./Screen")
local Wire = require("./Wire")
local Enum, Vector2 = roblox.Enum, roblox.Vector2

-- width, height; safe: what the rounded corners and the camera take (left, right, bottom); bar: Roblox's own strip;
-- strip: how much of it Roblox's own buttons take (measured in Studio, on a phone and a computer); chat: how large
-- the chat window is.
local DEVICES = {
	phone = { 844, 390, touch = true, safe = { 47, 47, 21 }, bar = 58, strip = 168, chat = { 270, 128 } },
	small = { 667, 375, touch = true, safe = { 0, 0, 0 }, bar = 58, strip = 168, chat = { 230, 122 } },
	tablet = { 1180, 820, touch = true, safe = { 0, 0, 0 }, bar = 58, strip = 168, chat = { 356, 206 } },
	laptop = { 1366, 768, safe = { 0, 0, 0 }, bar = 58, strip = 168, chat = { 356, 206 } },
	computer = { 1920, 1080, safe = { 0, 0, 0 }, bar = 58, strip = 168, chat = { 356, 206 } },
	tv = { 1920, 1080, gamepad = true, safe = { 0, 0, 0 }, bar = 87, strip = 252, chat = { 356, 206 } },
}

local Device = { names = DEVICES }

local function services(world, person)
	local objects, game, device = person.objects, person.game, person.device
	local methods, put, task = objects.methods, objects.put, world.clock.task

	local input = game:GetService("UserInputService")
	put(
		input,
		"PreferredInput",
		Enum.PreferredInput[if device.touch then "Touch" elseif device.gamepad then "Gamepad" else "KeyboardAndMouse"]
	)
	put(input, "TouchEnabled", device.touch == true)
	methods.UserInputService = {
		GetImageForKeyCode = function(_, code)
			return `rbxasset://textures/ui/Controls/{code.Name}.png`
		end,
	}

	local gui = game:GetService("GuiService")
	put(
		gui,
		"ViewportDisplaySize",
		Enum.DisplaySize[if device.bar > 58 then "Large" elseif device[2] < 500 then "Small" else "Medium"]
	)
	put(gui, "ReducedMotionEnabled", person.options.calm == true)
	methods.GuiService = {
		Select = function(self, object)
			for _, inside in object:GetDescendants() do
				if inside:IsA("GuiButton") and person.visible(inside) and inside.Interactable then
					self.SelectedObject = inside
					return
				end
			end
		end,
	}

	local actions = {}
	methods.ContextActionService = {
		BindActionAtPriority = function(_, name, run, _, priority, ...)
			table.insert(actions, 1, { name = name, run = run, priority = priority, keys = { ... } })
			table.sort(actions, function(a, b)
				return a.priority > b.priority
			end)
		end,
		UnbindAction = function(_, name)
			for index = #actions, 1, -1 do
				if actions[index].name == name then
					table.remove(actions, index)
				end
			end
		end,
	}
	-- Presses a key or a button of a controller. Returns the name of the action that took it.
	function person.key(code)
		for _, action in table.clone(actions) do
			if table.find(action.keys, code) then
				local result = action.run(action.name, Enum.UserInputState.Begin, { KeyCode = code })
				if result ~= Enum.ContextActionResult.Pass then
					world.clock.flush()
					return action.name
				end
			end
		end
		return nil
	end

	methods.MarketplaceService = {
		GetProductInfoAsync = function(_, number)
			task.wait(world.cloud.slow)
			assert(not world.cloud.marketDown, "HTTP 503 (Service Unavailable)")
			return assert(world.cloud.items[number], `there is no item {number}`)
		end,
		PromptGamePassPurchase = function(_, _, number)
			table.insert(person.prompted, number)
		end,
		PromptProductPurchase = function(_, _, number)
			table.insert(person.prompted, number)
		end,
	}

	methods.AudioPlayer = {
		Play = function(self)
			assert(self.Asset ~= "", `{self.Name} has nothing to play`)
			put(self, "IsPlaying", true) -- playing, or planning to when it has loaded
			if person.deaf then
				return -- it never loads, so it never ends
			end
			table.insert(person.heard, self.Name)
			put(self, "IsReady", true)
			if not self.Looping then
				task.delay(0.4, function()
					put(self, "IsPlaying", false)
					objects.fire(self, "Ended")
				end)
			end
		end,
		Stop = function(self)
			put(self, "IsPlaying", false)
		end,
	}
	methods.ParticleEmitter = {
		-- Roblox often shows nothing when the emitter was put into the world only a moment ago. It does not say so, but
		-- here it is a mistake. devforum.roblox.com/t/34752, and still so in 2025.
		Emit = function(self, count)
			assert(
				count % 1 == 0 and self:IsDescendantOf(game),
				"Emit needs a whole number, and an emitter in the world"
			)
			local since, above = 0, self
			while above ~= game do
				since, above = math.max(since, objects.data(above).since), above.Parent
			end
			assert(
				world.clock.now - since > 0.09,
				"this emitter is too new to be seen. Make it early, and use it again"
			)
			table.insert(person.bursts, count)
		end,
	}
end

-- Where a screen layer is: its left, top, width and height. As in Roblox, 0, 0 is the corner below Roblox's own strip
-- and right of what the rounded corners take. So the strip has places above 0.
local function area(device)
	return function(screen, get)
		local width, height, safe, bar = device[1], device[2], device.safe, device.bar
		local free, high = width - safe[1] - safe[2], height - safe[3]
		if screen.ClassName == "BillboardGui" then
			local size = get(screen, "Size") -- a share is counted in studs, here 50 pixels each
			return 0, 0, size.X.Scale * 50 + size.X.Offset, size.Y.Scale * 50 + size.Y.Offset
		elseif screen.ClassName == "SurfaceGui" then
			return 0, 0, 800, 600
		end
		local kind = get(screen, "ScreenInsets").Name
		if kind == "None" then
			return -safe[1], -bar, width, height
		elseif kind == "TopbarSafeInsets" then
			return device.strip, -bar, free - device.strip, bar
		elseif kind == "DeviceSafeInsets" then
			return 0, -bar, free, high
		end
		return 0, 0, free, high - bar
	end
end

function Device.open(world, player, options)
	local objects = Objects(world.clock)
	local game = objects.new("DataModel", nil, true)
	local known = assert(DEVICES[options.device or "phone"], `there is no device called {options.device}`)
	local person = {
		id = player.UserId,
		name = `{player.Name} on a {options.device or "phone"}`,
		player = player,
		options = options,
		device = table.clone(known),
		objects = objects,
		game = game,
		clock = world.clock,
		began = world.began,
		warnings = world.warnings,
		closing = {},
		heard = {}, -- names of the sounds that were played
		deaf = false, -- true: no sound can be loaded
		bursts = {}, -- how many bits each burst in the world had
		prompted = {}, -- numbers of what Roblox was asked to sell
	}
	Common(person, false, world.studio)
	Wire.client(world, person)
	person.sync()

	local workspace, me = game:GetService("Workspace"), person.twin(player)
	objects.put(game:GetService("Players"), "LocalPlayer", me)
	local camera = objects.new("Camera", workspace, true)
	objects.put(camera, "ViewportSize", Vector2.new(person.device[1], person.device[2]))
	objects.put(workspace, "CurrentCamera", camera)
	person.gui, person.camera = objects.new("PlayerGui", me, true), camera
	local chat = game:GetService("TextChatService"):FindFirstChildOfClass("ChatWindowConfiguration")
	if chat then
		objects.put(chat, "AbsolutePosition", Vector2.new(8, 4))
		objects.put(chat, "AbsoluteSize", Vector2.new(table.unpack(person.device.chat)))
		person.chat = chat
	end

	person.layout = Layout(objects, area(person.device))
	Screen(person)
	services(world, person)

	local scripts = objects.new("PlayerScripts", me, true)
	local client = Project.plant(objects, "src/client", "Client", scripts)
	local load = Project.loader(objects, Globals.make(person), world.instead(scripts:GetFullName()))
	person.load = function(path)
		local at = client
		for _, name in string.split(path, ".") do
			at = at:FindFirstChild(name)
		end
		return load(at)
	end
	-- The window of the game gets another size, as on a computer.
	function person.resize(width, height)
		person.device[1], person.device[2] = width, height
		objects.put(camera, "ViewportSize", Vector2.new(width, height))
		for _, layer in person.gui:GetChildren() do
			objects.touched[layer] = true
		end
		world.step(0.2)
	end
	-- Sends a request as the game does. A cheater can do the same with anything they like.
	function person.ask(name, ...)
		person.load("Core.Link").ask(name, ...)
	end
	function person.view()
		return person.load("Core.Link").view
	end
	world.clock.task.delay(0.2, function()
		for _, script in client:GetDescendants() do
			if script:IsA("LocalScript") then
				world.clock.task.spawn(load, script)
			end
		end
	end)
	return person
end

return Device
