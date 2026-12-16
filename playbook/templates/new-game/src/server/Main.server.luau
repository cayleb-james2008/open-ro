local Players = game:GetService("Players")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local DataStoreService = game:GetService("DataStoreService")
local HttpService = game:GetService("HttpService")
local Lighting = game:GetService("Lighting")
local Workspace = game:GetService("Workspace")
local MarketplaceService = game:GetService("MarketplaceService")
local AnalyticsService = game:GetService("AnalyticsService")
local RunService = game:GetService("RunService")

local Shared = ReplicatedStorage:WaitForChild("Shared")
local Config = require(Shared.Config)
local Orchard = require(Shared.Orchard)
local Weather = require(Shared.Weather)
local Analytics = require(script.Parent.Analytics)
local OrchardService = require(script.Parent.OrchardService)
local PassCheck = require(script.Parent.PassCheck)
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
local analytics = Analytics.new(AnalyticsService, not RunService:IsStudio())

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
local passChecked = {}
local raining = false

local ONBOARDING_STEPS = { welcome = 1, picked = 2, golden = 2, sold = 3, bought = 4 }

local function coinsOf(player)
	local session = service:get(player.UserId)
	return if session then session.profile.coins else 0
end

-- Analytics for one action, given the coins the player had before it.
local function record(player, reason, before, argument)
	local session = service:get(player.UserId)
	if not session or not session.canSave then
		return
	end
	local profile = session.profile
	if ONBOARDING_STEPS[reason] then
		analytics:onboard(player, profile, ONBOARDING_STEPS[reason])
	end
	local change = profile.coins - before
	if reason == "sold" then
		analytics:economy(player, change, profile.coins, "Gameplay", "fruit")
	elseif reason == "bought" then
		analytics:economy(player, change, profile.coins, "Shop", argument)
	elseif reason == "upgraded" then
		analytics:economy(player, change, profile.coins, "Shop", "basket")
	end
end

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
		capacity = Orchard.capacity(profile, Config, session.passes),
		trees = #profile.trees,
		basketCost = Config.basketCosts[profile.basketLevel + 1],
		raining = raining,
		saving = session.canSave,
		event = event,
	})
end

local function checkPasses(player)
	-- The purchase signal can be faked by a client, so it only leads here, at most once a second.
	if os.clock() - (passChecked[player.UserId] or -math.huge) < 1 then
		return
	end
	passChecked[player.UserId] = os.clock()
	for key, pass in Config.passes do
		if pass.id > 0 then
			local active, owned = PassCheck(MarketplaceService, player, pass.id)
			if active ~= nil then
				service:setPass(player.UserId, key, active, owned)
				push(player)
			end
		end
	end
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
			local before = coinsOf(player)
			local _, reason =
				service:harvest(player.UserId, slot, distanceTo(player, parts.position))
			record(player, reason, before)
			push(player, reason)
		end)
	end
	record(player, "welcome", coinsOf(player))
	push(player, "welcome")
	checkPasses(player)
end

hub.sellPrompt.Triggered:Connect(function(player)
	local before = coinsOf(player)
	local _, reason = service:sell(player.UserId, distanceTo(player, hub.stand.Position))
	record(player, reason, before)
	push(player, reason)
end)

requestRemote.OnServerEvent:Connect(function(player, action, argument)
	local before = coinsOf(player)
	local _, reason = service:request(player.UserId, os.clock(), action, argument)
	record(player, reason, before, argument)
	if reason ~= "too_fast" then
		push(player, reason)
	end
end)

MarketplaceService.ProcessReceipt = function(receipt)
	for key, product in Config.products do
		if
			product.id == receipt.ProductId
			and service:receipt(receipt.PlayerId, receipt.PurchaseId, product)
		then
			local player = Players:GetPlayerByUserId(receipt.PlayerId)
			if player then
				analytics:economy(player, product.coins, coinsOf(player), "IAP", key)
				push(player, "purchased")
			end
			return Enum.ProductPurchaseDecision.PurchaseGranted
		end
	end
	return Enum.ProductPurchaseDecision.NotProcessedYet
end

MarketplaceService.PromptGamePassPurchaseFinished:Connect(checkPasses)

Players.PlayerAdded:Connect(onPlayerAdded)
Players.PlayerRemoving:Connect(function(player)
	local view = plots[player.UserId]
	plots[player.UserId] = nil
	passChecked[player.UserId] = nil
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
	local elapsed, sinceSave, sincePasses = 0, 0, 0
	while true do
		local seconds = task.wait(Config.tickSeconds)
		elapsed += seconds
		sinceSave += seconds
		sincePasses += seconds
		raining = Weather.isRaining(elapsed, Config.weather)
		Lighting.Brightness = if raining then 1.2 else 2
		Lighting.ClockTime = if raining then 16.5 else 13
		service:tick(seconds, raining)
		for _, player in Players:GetPlayers() do
			push(player)
		end
		if sincePasses >= Config.passRecheckSeconds then
			sincePasses = 0
			for _, player in Players:GetPlayers() do
				task.spawn(checkPasses, player)
			end
		end
		if sinceSave >= Config.autosaveSeconds then
			sinceSave = 0
			for userId in service.sessions do
				task.spawn(service.save, service, userId)
			end
		end
	end
end)
