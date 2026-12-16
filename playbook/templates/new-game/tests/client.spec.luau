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
-- One pass with a price, one product whose price cannot be read, one not on sale.
local Config = require("../src/shared/Config")
Config.passes.bigBasket.id = 200
Config.products.coins.id = 100
Config.products.later = { id = 0, label = "Later", coins = 1 }
local prompts = {}
local marketplace = {
	GetProductInfoAsync = function(_, id)
		assert(id == 200, "price service is down")
		return { IsForSale = true, PriceInRobux = 49 }
	end,
	PromptGamePassPurchase = function(_, _, id)
		table.insert(prompts, id)
	end,
}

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
	MarketplaceService = marketplace,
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
	task = {
		spawn = function(callback, ...)
			callback(...)
		end,
	},
	Color3 = roblox.Color3,
	UDim = roblox.UDim,
	UDim2 = roblox.UDim2,
	Vector2 = roblox.Vector2,
	CFrame = roblox.CFrame,
	Enum = roblox.Enum,
	require = function(module)
		if module.path == "src/shared/Config.luau" then
			return Config
		end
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

local offered = find("bigBasket")
check("the price is the one Roblox gives", offered.Text == "Big Basket\nR$ 49")
offered.Activated:Fire()
check("the pass button asks to buy it", prompts[1] == 200)
check("no price, no button", find("coins") == nil and find("later") == nil)

-- A phone held sideways: 844x390, less the 58px Roblox top bar.
local WIDTH, HEIGHT = 844, 332
local function rect(item)
	local position, size = item.Position, item.Size
	local width = size.X.Scale * WIDTH + size.X.Offset
	local height = size.Y.Scale * HEIGHT + size.Y.Offset
	for _, child in created do
		if child.ClassName == "UISizeConstraint" and child.Parent == item then
			local least = child.MinSize or roblox.Vector2.zero
			width = math.max(least.X, math.min(width, child.MaxSize.X))
			height = math.max(least.Y, math.min(height, child.MaxSize.Y))
		end
	end
	local anchor = item.AnchorPoint or roblox.Vector2.zero
	local x = position.X.Scale * WIDTH + position.X.Offset - anchor.X * width
	local y = position.Y.Scale * HEIGHT + position.Y.Offset - anchor.Y * height
	return { x = x, y = y, right = x + width, bottom = y + height }
end
local function overlaps(a, b)
	return a.x < b.right and b.x < a.right and a.y < b.bottom and b.y < a.bottom
end

-- Roblox's own thumbstick and jump button on a screen this size, in the same coordinates.
local controls = {
	Thumbstick = { x = 50, y = 122, right = 170, bottom = 242 },
	Jump = { x = 749, y = 242, right = 819, bottom = 312 },
}
local boxes = {}
for _, name in { "Status", "Mute", "Hint", "Shop", "Store" } do
	local box = rect(find(name))
	check(
		`{name} is on a phone screen`,
		box.x >= 0 and box.y >= 0 and box.right <= WIDTH and box.bottom <= HEIGHT
	)
	for other, taken in boxes do
		check(`{name} stays clear of {other}`, not overlaps(box, taken))
	end
	-- Text may sit over a control; anything tappable may not.
	if name ~= "Status" and name ~= "Hint" then
		for control, taken in controls do
			check(`{name} stays clear of {control}`, not overlaps(box, taken))
		end
	end
	boxes[name] = box
end
local buttons = #Config.treeOrder + 1
local shop = boxes.Shop
check("shop buttons are big enough to tap", (shop.right - shop.x) / buttons - 4 >= 44)
check("shop height fits a finger", shop.bottom - shop.y >= 44)
check("two Robux buttons fit the store", boxes.Store.bottom - boxes.Store.y >= 2 * 44 + 4)

Check.done("client")
