-- Boots the real Main.server.luau. Only the Roblox services around it are stand-ins.
local roblox = require("@lune/roblox")
local load = require("./loader")

local function signal()
	local handlers = {}
	return {
		Connect = function(_, handler)
			table.insert(handlers, handler)
		end,
		-- Each handler gets its own thread, as in Roblox, so it may yield.
		Fire = function(_, ...)
			for _, handler in handlers do
				coroutine.wrap(handler)(...)
			end
		end,
	}
end

local function instance(class)
	local data = { ClassName = class, Name = class, children = {} }
	local proxy = {}
	function data.FindFirstChild(_, name)
		for _, child in data.children do
			if child.Name == name then
				return child
			end
		end
		return nil
	end
	data.WaitForChild = data.FindFirstChild
	function data.Destroy()
		proxy.Parent = nil
		data.destroyed = true
	end
	if class == "ProximityPrompt" then
		data.Triggered = signal()
	elseif class == "RemoteEvent" then
		data.sent = {}
		data.OnServerEvent = signal()
		function data.FireClient(_, player, payload)
			table.insert(data.sent, { player = player, payload = payload })
		end
	end
	return setmetatable(proxy, {
		__index = function(_, key)
			if data[key] ~= nil then
				return data[key]
			end
			return data.FindFirstChild(nil, key)
		end,
		__newindex = function(_, key, value)
			if key == "Parent" then
				local old = data.Parent
				if old then
					table.remove(old.children, table.find(old.children, proxy))
				end
				if value then
					table.insert(value.children, proxy)
				end
			end
			data[key] = value
		end,
	})
end

local function moduleFolder(folder, names)
	local parent = instance("Folder")
	for _, name in names do
		local module = instance("ModuleScript")
		module.Name, module.path, module.Parent = name, `src/{folder}/{name}.luau`, parent
	end
	return parent
end

-- A DataStore keeps its own copy of what was written, never the server's live tables.
local function copy(value)
	if type(value) ~= "table" then
		return value
	end
	local result = {}
	for key, item in value do
		result[key] = copy(item)
	end
	return result
end

-- `setup` may change the config before the server reads it, and the stand-ins through `world`.
local function boot(records, storeFails, setup)
	local world = { now = 0, saved = records, writes = 0, warnings = {}, players = {}, held = {} }
	-- `failing` store calls error before succeeding again. `passes[id]` is what Roblox answers.
	world.failing, world.passes, world.passChecks = 0, {}, 0
	world.studio, world.events = false, {}
	local waiting = {}
	local tokens = 0
	local shared = moduleFolder("shared", { "Config", "Orchard", "Weather" })
	shared.Name = "Shared"
	local server = moduleFolder(
		"server",
		{ "Analytics", "OrchardService", "PassCheck", "ProfileStore", "WorldBuilder" }
	)
	local replicated = instance("ReplicatedStorage")
	shared.Parent = replicated
	local players = {
		PlayerAdded = signal(),
		PlayerRemoving = signal(),
		GetPlayers = function()
			return table.clone(world.players)
		end,
		GetPlayerByUserId = function(_, userId)
			for _, player in world.players do
				if player.UserId == userId then
					return player
				end
			end
			return nil
		end,
	}
	local marketplace = {
		PromptGamePassPurchaseFinished = signal(),
		GetPassOwnershipAsync = function(_, _, passId)
			world.passChecks += 1
			local pass = world.passes[passId] or {}
			assert(not pass.down, "marketplace is down")
			return { Owned = pass.owned == true, Active = pass.owned == true or pass.trial == true }
		end,
		UserOwnsGamePassAsync = function(_, _, passId)
			local pass = world.passes[passId] or {}
			assert(not pass.down, "marketplace is down")
			return pass.owned == true or pass.trial == true
		end,
	}
	world.marketplace = marketplace
	local analytics = setmetatable({}, {
		__index = function(_, method)
			return function(_, ...)
				assert(not world.analyticsDown, "analytics is down")
				table.insert(world.events, { method, ... })
			end
		end,
	})
	local dataStore = {
		UpdateAsync = function(_, key, transform)
			if storeFails == true then
				error("Studio access to API services is not allowed")
			end
			if world.failing > 0 then
				world.failing -= 1
				error("502: API Services rejected request")
			end
			-- `slow` holds the call before it reads, like a delayed request.
			if world.slow then
				table.insert(world.held, coroutine.running())
				coroutine.yield()
			end
			local new = transform(copy(world.saved[key]))
			if new ~= nil then
				world.writes += 1
				world.saved[key] = copy(new)
			end
			return new
		end,
	}
	local services = {
		Players = players,
		MarketplaceService = marketplace,
		AnalyticsService = analytics,
		RunService = {
			IsStudio = function()
				return world.studio
			end,
		},
		HttpService = {
			GenerateGUID = function()
				tokens += 1
				return `{world}-{tokens}`
			end,
		},
		ReplicatedStorage = replicated,
		Workspace = instance("Workspace"),
		Lighting = instance("Lighting"),
		DataStoreService = {
			GetDataStore = function()
				if storeFails == "unpublished" then
					error("place is not published")
				end
				return dataStore
			end,
		},
	}
	local closers = {}
	local loaded = {}
	local environment
	environment = {
		script = { Parent = server },
		game = {
			GetService = function(_, name)
				return services[name]
			end,
			BindToClose = function(_, callback)
				table.insert(closers, callback)
			end,
		},
		Instance = { new = instance },
		Vector3 = roblox.Vector3,
		Color3 = roblox.Color3,
		Enum = roblox.Enum,
		Random = {
			new = function()
				return {
					NextNumber = function()
						return 0.5
					end,
				}
			end,
		},
		os = {
			clock = function()
				return world.now
			end,
			time = function()
				return world.now
			end,
		},
		warn = function(message)
			table.insert(world.warnings, message)
		end,
		task = {
			spawn = function(callback, ...)
				local thread = coroutine.create(callback)
				assert(coroutine.resume(thread, ...))
				return thread
			end,
			wait = function(seconds)
				table.insert(waiting, {
					thread = coroutine.running(),
					since = world.now,
					due = world.now + seconds,
				})
				return coroutine.yield()
			end,
		},
		require = function(module)
			loaded[module.path] = loaded[module.path] or load(module.path, environment)
			return loaded[module.path]
		end,
	}
	local config = load("src/shared/Config.luau", environment)
	loaded["src/shared/Config.luau"] = config
	world.config = config
	if setup then
		setup(config, world)
	end
	load("src/server/Main.server.luau", environment)

	local remotes = replicated:FindFirstChild("Remotes")
	world.request = remotes:FindFirstChild("Request")
	world.state = remotes:FindFirstChild("State")
	world.workspace = services.Workspace

	function world.join(userId)
		local character = instance("Model")
		local root = instance("Part")
		root.Name, root.Position, root.Parent = "HumanoidRootPart", roblox.Vector3.zero, character
		local player = { UserId = userId, Character = character, root = root }
		table.insert(world.players, player)
		players.PlayerAdded:Fire(player)
		return player
	end
	function world.leave(player)
		players.PlayerRemoving:Fire(player)
		table.remove(world.players, table.find(world.players, player))
	end
	function world.close()
		local threads = {}
		for _, callback in closers do
			local thread = coroutine.create(callback)
			assert(coroutine.resume(thread))
			table.insert(threads, thread)
		end
		return threads[1]
	end
	-- Let held store calls finish.
	function world.release()
		world.slow = false
		local held = world.held
		world.held = {}
		for _, thread in held do
			assert(coroutine.resume(thread))
		end
	end
	function world.advance(seconds)
		world.now += seconds
		local due = {}
		for index = #waiting, 1, -1 do
			if waiting[index].due <= world.now then
				table.insert(due, table.remove(waiting, index))
			end
		end
		for _, timer in due do
			assert(coroutine.resume(timer.thread, world.now - timer.since))
		end
	end
	function world.last(player)
		for index = #world.state.sent, 1, -1 do
			if world.state.sent[index].player == player then
				return world.state.sent[index].payload
			end
		end
		return nil
	end
	function world.send(player, ...)
		world.now += 1
		world.request.OnServerEvent:Fire(player, ...)
	end
	-- Roblox calls ProcessReceipt in its own thread. The result reads nil while it yields.
	function world.receipt(userId, purchaseId, productId)
		local result = {}
		coroutine.wrap(function()
			result.decision = marketplace.ProcessReceipt({
				PlayerId = userId,
				PurchaseId = purchaseId,
				ProductId = productId,
			})
		end)()
		return result
	end
	function world.plot(index)
		return world.workspace:FindFirstChild(`Plot{index}`)
	end
	-- Stand next to a part, then use its prompt, as the engine would report it.
	function world.use(player, part)
		player.root.Position = part.Position
		part:FindFirstChild("ProximityPrompt").Triggered:Fire(player)
	end
	return world
end

return boot
