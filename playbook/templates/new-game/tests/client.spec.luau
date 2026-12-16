-- Boots the real Main.client.luau. Every property is also written to a Lune Roblox
-- instance, so a misspelled property or wrong value type fails here.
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
		Fire = function(_, ...)
			for _, handler in handlers do
				handler(...)
			end
		end,
	}
end

local created = {}
local reals = {}

local function instance(class)
	local real = roblox.Instance.new(class)
	local data = { ClassName = class, Activated = signal() }
	local proxy = setmetatable({}, {
		__index = data,
		__newindex = function(_, key, value)
			real[key] = reals[value] or value
			data[key] = value
		end,
	})
	reals[proxy] = real
	table.insert(created, proxy)
	return proxy
end

local function find(name)
	for _, item in created do
		if item.Name == name then
			return item
		end
	end
	return nil
end

local requests = {}
local requestRemote = {
	FireServer = function(_, ...)
		table.insert(requests, { ... })
	end,
}
local stateRemote = { OnClientEvent = signal() }

local function folder(children)
	children.WaitForChild = function(_, name)
		return children[name]
	end
	return children
end

local remotes = folder({ Request = requestRemote, State = stateRemote })
local shared = folder({})
for _, name in { "Config", "PickPose", "SoundIds" } do
	shared[name] = { path = `src/shared/{name}.luau` }
end
local replicated = folder({ Shared = shared, Remotes = remotes })
local playerGui = instance("Folder")
local services = {
	ReplicatedStorage = replicated,
	Players = {
		LocalPlayer = {
			WaitForChild = function()
				return playerGui
			end,
		},
	},
	RunService = { Stepped = signal() },
	SoundService = instance("Folder"),
}

local environment
environment = {
	game = {
		GetService = function(_, name)
			return services[name]
		end,
	},
	script = {
		Parent = { SoundManager = { path = "src/client/SoundManager.luau" } },
		GetAttribute = function()
			return nil
		end,
	},
	Instance = { new = instance },
	Color3 = roblox.Color3,
	UDim = roblox.UDim,
	UDim2 = roblox.UDim2,
	Vector2 = roblox.Vector2,
	CFrame = roblox.CFrame,
	Enum = roblox.Enum,
	require = function(module)
		return load(module.path, environment)
	end,
}
load("src/client/Main.client.luau", environment)

check("asks for state on start", requests[1][1] == "sync")
find("pear").Activated:Fire()
check("tree button asks to buy that tree", requests[2][1] == "buyTree" and requests[2][2] == "pear")
find("basket").Activated:Fire()
check("basket button asks to upgrade", requests[3][1] == "upgradeBasket")

local state = { coins = 7, fruit = 2, capacity = 10, basketCost = 40, raining = true }
state.saving, state.event = false, "welcome"
stateRemote.OnClientEvent:Fire(state)
check("status shows coins and basket", string.find(find("Status").Text, "7 coins") ~= nil)
check("status shows rain", string.find(find("Status").Text, "Rain") ~= nil)
check("unsaved visit is announced", string.find(find("Hint").Text, "not be kept") ~= nil)
state.saving, state.event, state.basketCost = true, "basket_full", nil
stateRemote.OnClientEvent:Fire(state)
check("full basket says what to do", string.find(find("Hint").Text, "Sell") ~= nil)
check("maxed basket is labelled", find("basket").Text == "Basket\nMax")
find("Mute").Activated:Fire()
check("sound button mutes", find("Mute").Text == "Muted")
services.RunService.Stepped:Fire()

Check.done("client")
