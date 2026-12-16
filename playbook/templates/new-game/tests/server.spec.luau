-- Boots the real Main.server.luau. Only the Roblox services around it are stand-ins.
local roblox = require("@lune/roblox")
local Check = require("./harness/check")
local load = require("./harness/loader")
local check = Check.check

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

local function boot(records, storeFails)
	local world = { now = 0, saved = records, writes = 0, warnings = {}, players = {}, held = {} }
	local waiting = {}
	local tokens = 0
	local shared = moduleFolder("shared", { "Config", "Orchard", "Weather" })
	shared.Name = "Shared"
	local server = moduleFolder("server", { "OrchardService", "ProfileStore", "WorldBuilder" })
	local replicated = instance("ReplicatedStorage")
	shared.Parent = replicated
	local players = {
		PlayerAdded = signal(),
		PlayerRemoving = signal(),
		GetPlayers = function()
			return table.clone(world.players)
		end,
	}
	local dataStore = {
		UpdateAsync = function(_, key, transform)
			if storeFails == true then
				error("Studio access to API services is not allowed")
			end
			-- `slow` holds the call before it reads, like a delayed request.
			if world.slow then
				table.insert(world.held, coroutine.running())
				coroutine.yield()
			end
			local old = world.saved[key]
			local new = transform(if type(old) == "table" then table.clone(old) else old)
			if new ~= nil then
				world.writes += 1
				world.saved[key] = new
			end
			return new
		end,
	}
	local services = {
		Players = players,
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

local records = {}
local world = boot(records, false)
local ada = world.join(1)
local bo = world.join(2)
check("welcome state sent", world.last(ada).event == "welcome")
check("saving available", world.last(ada).saving == true)
check("each player gets a plot", world.plot(1) ~= nil and world.plot(2) ~= nil)

local trunk = world.plot(1):FindFirstChild("Trunk1")
world.use(ada, trunk)
check("unripe pick rejected", world.last(ada).event == "growing")
world.advance(10)
check("ripe prompt enabled", trunk:FindFirstChild("ProximityPrompt").Enabled == true)

local sentToBo = #world.state.sent
trunk:FindFirstChild("ProximityPrompt").Triggered:Fire(bo)
check("another player cannot pick your tree", #world.state.sent == sentToBo)

ada.root.Position = roblox.Vector3.new(0, 500, 0)
trunk:FindFirstChild("ProximityPrompt").Triggered:Fire(ada)
check("far pick rejected", world.last(ada).event == "too_far")

world.use(ada, trunk)
check("pick fills the basket", world.last(ada).fruit == 1)
local stand = world.workspace:FindFirstChild("Hub"):FindFirstChild("FruitStand")
ada.root.Position = roblox.Vector3.new(0, 500, 0)
stand:FindFirstChild("ProximityPrompt").Triggered:Fire(ada)
check("far sale rejected", world.last(ada).event == "too_far" and world.last(ada).coins == 0)
world.use(ada, stand)
check("sale pays", world.last(ada).event == "sold" and world.last(ada).coins == 3)

world.send(ada, "giveCoins", 1e9)
check("unknown action rejected", world.last(ada).event == "unknown_action")
world.send(ada, "buyTree", "fig")
check("unaffordable tree rejected", world.last(ada).event == "not_enough_coins")
for _ = 1, 4 do
	world.advance(10)
	world.use(ada, trunk)
	world.use(ada, stand)
end
world.send(ada, "buyTree", "apple")
check("buying plants a tree", world.last(ada).event == "bought" and world.last(ada).trees == 2)
local quiet = #world.state.sent
world.request.OnServerEvent:Fire(ada, "buyTree", "apple")
check("request spam ignored", #world.state.sent == quiet)

local coins = world.last(ada).coins
world.leave(ada)
check("leaving saves", records["1"] ~= nil and records["1"].coins == coins)
check("leaving removes the plot", world.plot(1) == nil)
local cy = world.join(3)
check("freed plot is reused", world.plot(1) ~= nil and world.last(cy).trees == 1)
world.close()
check("shutdown saves everyone", records["2"] ~= nil and records["3"] ~= nil)

local returning = boot(records, false)
local again = returning.join(1)
check("progress returns", returning.last(again).trees == 2)

local offline = boot({}, true)
local dee = offline.join(9)
check("outage is shown to the player", offline.last(dee).saving == false)
offline.advance(10)
local offlineShutdown = offline.close()
check("shutdown does not hang without API access", coroutine.status(offlineShutdown) == "dead")
offline.leave(dee)
check("outage never overwrites a save", offline.writes == 0)

local corrupt = boot({ ["5"] = { coins = "lots" } }, false)
local eve = corrupt.join(5)
corrupt.leave(eve)
check("bad record is left alone", corrupt.writes == 0 and corrupt.saved["5"].coins == "lots")

local unpublished = boot({}, "unpublished")
local fay = unpublished.join(7)
check("unpublished place still plays, unsaved", unpublished.last(fay).saving == false)
unpublished.leave(fay)
check("unpublished place writes nothing", unpublished.writes == 0)

-- Plant a second tree so there is progress that an older save could destroy.
local function progress(server, player)
	local own = server.plot(1):FindFirstChild("Trunk1")
	local seller = server.workspace:FindFirstChild("Hub"):FindFirstChild("FruitStand")
	for _ = 1, 5 do
		server.advance(10)
		server.use(player, own)
		server.use(player, seller)
	end
	server.send(player, "buyTree", "apple")
end

-- The player reaches server B before server A has written their last save.
local shared = {}
local serverA, serverB = boot(shared, false), boot(shared, false)
local hal = serverA.join(4)
progress(serverA, hal)
serverA.slow = true
serverA.leave(hal)
local halB = serverB.join(4)
check("a locked profile is not loaded early", serverB.last(halB) == nil)
serverA.release()
serverB.advance(2)
check("the new server gets the newest progress", serverB.last(halB).trees == 2)
check("and may save it", serverB.last(halB).saving == true)

-- The same, rejoining the same server.
local racing = boot({}, false)
local gil = racing.join(4)
progress(racing, gil)
racing.slow = true
racing.leave(gil)
racing.slow = false
local rejoined = racing.join(4)
racing.release()
racing.advance(2)
check("same-server rejoin keeps progress", racing.last(rejoined).trees == 2)

-- A server that stops responding loses its lock; its late save must not land.
local contested = {}
local stale, fresh = boot(contested, false), boot(contested, false)
local ivy = stale.join(6)
local ivyFresh = fresh.join(6)
for _ = 1, 5 do
	fresh.advance(2)
end
check("waiting for a lock is bounded", fresh.last(ivyFresh).saving == false)
fresh.leave(ivyFresh)
check("a visit without the lock writes nothing", fresh.writes == 0)
fresh.now = 1000
local ivyLater = fresh.join(6)
check("an expired lock is taken over", fresh.last(ivyLater).saving == true)
progress(fresh, ivyLater)
-- The stale server wakes and autosaves while the new one still holds the lock.
local holder = contested["6"].lock.id
stale.advance(120)
check("a stale autosave cannot take the lock back", contested["6"].lock.id == holder)
check("a stale autosave writes nothing", stale.writes == 1)
fresh.leave(ivyLater)
stale.leave(ivy)
check("an older save cannot replace newer progress", #contested["6"].trees == 2)

-- Shutdown waits for every write, including a leave already in progress.
local busy = {}
local closing = boot(busy, false)
local jo = closing.join(1)
local kim = closing.join(2)
closing.slow = true
closing.leave(jo)
local shutdown = closing.close()
check("shutdown waits for pending saves", coroutine.status(shutdown) == "suspended")
closing.release()
closing.advance(1)
check("shutdown finishes once saved", coroutine.status(shutdown) == "dead")
check("both profiles saved and unlocked", busy["1"].lock == nil and busy["2"].lock == nil)
check("saved data is complete", busy["1"].trees ~= nil and busy["2"].trees ~= nil)
local writes = closing.writes
closing.send(kim, "buyTree", "apple")
closing.leave(kim)
check("nothing is written after the final save", closing.writes == writes)

local joining = {}
local late = boot(joining, false)
late.slow = true
late.join(8)
local lateShutdown = late.close()
check("shutdown waits for a load in progress", coroutine.status(lateShutdown) == "suspended")
late.release()
late.advance(1)
check("a lock taken during shutdown is given back", joining["8"].lock == nil)

local hung = boot({}, false)
hung.join(1)
hung.slow = true
local hungShutdown = hung.close()
for _ = 1, 30 do
	hung.advance(1)
end
check("shutdown gives up on a hung write", coroutine.status(hungShutdown) == "dead")

Check.done("server")
