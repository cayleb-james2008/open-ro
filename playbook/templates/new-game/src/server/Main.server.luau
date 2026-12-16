local Players = game:GetService("Players")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local DataStoreService = game:GetService("DataStoreService")
local HttpService = game:GetService("HttpService")
local Lighting = game:GetService("Lighting")
local Workspace = game:GetService("Workspace")

local Shared = ReplicatedStorage:WaitForChild("Shared")
local Config = require(Shared.Config)
local Orchard = require(Shared.Orchard)
local Weather = require(Shared.Weather)
local OrchardService = require(script.Parent.OrchardService)
local ProfileStore = require(script.Parent.ProfileStore)
local WorldBuilder = require(script.Parent.WorldBuilder)

-- GetDataStore throws in an unpublished place; the game then runs without saving.
local hasStore, dataStore = pcall(function()
	return DataStoreService:GetDataStore(Config.saveStore)
end)
local store =
	ProfileStore.new(if hasStore then dataStore else nil, Orchard, Config, os.time, task.wait)
local random = Random.new()
local service = OrchardService.new(Orchard, Config, store, function()
	return random:NextNumber()
end, function()
	return HttpService:GenerateGUID(false)
end, task)

local remotes = Instance.new("Folder")
remotes.Name = "Remotes"
local requestRemote = Instance.new("RemoteEvent")
requestRemote.Name = "Request"
requestRemote.Parent = remotes
local stateRemote = Instance.new("RemoteEvent")
stateRemote.Name = "State"
stateRemote.Parent = remotes
remotes.Parent = ReplicatedStorage

local hub = WorldBuilder.buildHub(Workspace, Config.reach)
local plots = {}
local raining = false

local function distanceTo(player, position)
	local character = player.Character
	local root = character and character:FindFirstChild("HumanoidRootPart")
	return if root then (root.Position - position).Magnitude else math.huge
end

local function push(player, event)
	local session = service:get(player.UserId)
	if not session then
		return
	end
	local profile = session.profile
	local view = plots[player.UserId]
	if view then
		for slot, parts in view.slots do
			local tree = profile.trees[slot]
			WorldBuilder.showTree(
				parts,
				tree and Config.trees[tree.kind],
				Orchard.ripeness(profile, Config, slot)
			)
		end
	end
	stateRemote:FireClient(player, {
		coins = profile.coins,
		fruit = profile.fruit,
		capacity = Orchard.capacity(profile, Config),
		trees = #profile.trees,
		basketCost = Config.basketCosts[profile.basketLevel + 1],
		raining = raining,
		saving = session.canSave,
		event = event,
	})
end

local function onPlayerAdded(player)
	local session = service:join(player.UserId)
	if not session then
		return
	end
	local view = WorldBuilder.buildPlot(Workspace, session.plot, Config.maxSlots, Config.reach)
	plots[player.UserId] = view
	for slot, parts in view.slots do
		parts.prompt.Triggered:Connect(function(who)
			if who ~= player then
				return
			end
			local _, reason =
				service:harvest(player.UserId, slot, distanceTo(player, parts.position))
			push(player, reason)
		end)
	end
	push(player, "welcome")
end

hub.sellPrompt.Triggered:Connect(function(player)
	local _, reason = service:sell(player.UserId, distanceTo(player, hub.stand.Position))
	push(player, reason)
end)

requestRemote.OnServerEvent:Connect(function(player, action, argument)
	local _, reason = service:request(player.UserId, os.clock(), action, argument)
	if reason ~= "too_fast" then
		push(player, reason)
	end
end)

Players.PlayerAdded:Connect(onPlayerAdded)
Players.PlayerRemoving:Connect(function(player)
	local view = plots[player.UserId]
	plots[player.UserId] = nil
	if view then
		view.model:Destroy()
	end
	service:leave(player.UserId)
end)
for _, player in Players:GetPlayers() do
	task.spawn(onPlayerAdded, player)
end

game:BindToClose(function()
	service:close()
end)

task.spawn(function()
	local elapsed, sinceSave = 0, 0
	while true do
		local seconds = task.wait(Config.tickSeconds)
		elapsed += seconds
		sinceSave += seconds
		raining = Weather.isRaining(elapsed, Config.weather)
		Lighting.Brightness = if raining then 1.2 else 2
		Lighting.ClockTime = if raining then 16.5 else 13
		service:tick(seconds, raining)
		for _, player in Players:GetPlayers() do
			push(player)
		end
		if sinceSave >= Config.autosaveSeconds then
			sinceSave = 0
			for userId in service.sessions do
				task.spawn(service.save, service, userId)
			end
		end
	end
end)
