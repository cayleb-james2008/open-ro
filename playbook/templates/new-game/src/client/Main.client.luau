local Players = game:GetService("Players")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local RunService = game:GetService("RunService")
local MarketplaceService = game:GetService("MarketplaceService")

local Shared = ReplicatedStorage:WaitForChild("Shared")
local Config = require(Shared.Config)
local PickPose = require(Shared.PickPose)
local SoundIds = require(Shared.SoundIds)
local SoundManager = require(script.Parent.SoundManager)

local remotes = ReplicatedStorage:WaitForChild("Remotes")
local requestRemote = remotes:WaitForChild("Request")
local stateRemote = remotes:WaitForChild("State")
local player = Players.LocalPlayer

SoundManager.load(SoundIds)

local gui = Instance.new("ScreenGui")
gui.Name = "OrchardHud"
gui.ResetOnSpawn = false

local function corner(parent)
	local round = Instance.new("UICorner")
	round.CornerRadius = UDim.new(0, 10)
	round.Parent = parent
end

local function text(class, name, parent)
	local item = Instance.new(class)
	item.Name = name
	item.BackgroundColor3 = Color3.fromRGB(32, 45, 62)
	item.TextColor3 = Color3.fromRGB(245, 248, 250)
	item.Font = Enum.Font.GothamBold
	item.TextScaled = true
	item.TextWrapped = true
	local limit = Instance.new("UITextSizeConstraint")
	limit.MinTextSize = 10
	limit.MaxTextSize = 18
	limit.Parent = item
	local padding = Instance.new("UIPadding")
	padding.PaddingLeft = UDim.new(0, 4)
	padding.PaddingRight = UDim.new(0, 4)
	padding.Parent = item
	corner(item)
	item.Parent = parent
	return item
end

-- Sits below the Roblox top bar; the mute button keeps the right edge clear.
local status = text("TextLabel", "Status", gui)
status.Position = UDim2.fromOffset(8, 52)
status.Size = UDim2.new(1, -88, 0, 44)
local statusLimit = Instance.new("UISizeConstraint")
statusLimit.MaxSize = Vector2.new(460, 44)
statusLimit.Parent = status

local mute = text("TextButton", "Mute", gui)
mute.AnchorPoint = Vector2.new(1, 0)
mute.Position = UDim2.new(1, -8, 0, 52)
mute.Size = UDim2.fromOffset(64, 44)
mute.Text = "Sound"
mute.Activated:Connect(function()
	mute.Text = if SoundManager.toggleMute() then "Muted" else "Sound"
end)

local hint = text("TextLabel", "Hint", gui)
hint.AnchorPoint = Vector2.new(0.5, 0)
hint.Position = UDim2.new(0.5, 0, 0, 102)
hint.Size = UDim2.new(0.8, 0, 0, 34)
hint.Text = "Cross to your orchard and pick ripe fruit"

local shop = Instance.new("Frame")
shop.Name = "Shop"
shop.BackgroundTransparency = 1
shop.AnchorPoint = Vector2.new(0.5, 1)
-- Raised above the phone thumbstick and jump button.
shop.Position = UDim2.new(0.5, 0, 1, -8)
shop.Size = UDim2.new(0.56, 0, 0, 52)
local shopLimit = Instance.new("UISizeConstraint")
shopLimit.MinSize = Vector2.new(280, 52)
shopLimit.MaxSize = Vector2.new(520, 52)
shopLimit.Parent = shop
local row = Instance.new("UIListLayout")
row.FillDirection = Enum.FillDirection.Horizontal
row.HorizontalAlignment = Enum.HorizontalAlignment.Center
row.Padding = UDim.new(0, 4)
row.SortOrder = Enum.SortOrder.LayoutOrder
row.Parent = shop
shop.Parent = gui

local buttonCount = #Config.treeOrder + 1
local function shopButton(name, order)
	local button = text("TextButton", name, shop)
	button.LayoutOrder = order
	button.Size = UDim2.new(1 / buttonCount, -4, 1, 0)
	return button
end

for order, kind in Config.treeOrder do
	local spec = Config.trees[kind]
	local button = shopButton(kind, order)
	button.Text = `{spec.label}\n{spec.cost}`
	button.Activated:Connect(function()
		requestRemote:FireServer("buyTree", kind)
	end)
end
local basket = shopButton("basket", buttonCount)
basket.Text = "Basket"
basket.Activated:Connect(function()
	requestRemote:FireServer("upgradeBasket")
end)

-- Robux items sit under the Sound button, clear of the jump button. Room for two.
local store = Instance.new("Frame")
store.Name = "Store"
store.BackgroundTransparency = 1
store.AnchorPoint = Vector2.new(1, 0)
store.Position = UDim2.new(1, -8, 0, 140)
store.Size = UDim2.fromOffset(96, 92)
local column = Instance.new("UIListLayout")
column.Padding = UDim.new(0, 4)
column.Parent = store
store.Parent = gui

-- The price always comes from Roblox. Without one, nothing is offered.
local function offer(items, infoType, prompt)
	for key, item in items do
		if item.id <= 0 then
			continue
		end
		task.spawn(function()
			local ok, info = pcall(function()
				return MarketplaceService:GetProductInfoAsync(item.id, infoType)
			end)
			if not (ok and info.IsForSale and info.PriceInRobux) then
				return
			end
			local button = text("TextButton", key, store)
			button.Size = UDim2.new(1, 0, 0, 44)
			button.Text = `{item.label}\nR$ {info.PriceInRobux}`
			button.Activated:Connect(function()
				prompt(item.id)
			end)
		end)
	end
end
offer(Config.passes, Enum.InfoType.GamePass, function(id)
	MarketplaceService:PromptGamePassPurchase(player, id)
end)
offer(Config.products, Enum.InfoType.Product, function(id)
	MarketplaceService:PromptProductPurchase(player, id)
end)

gui.Parent = player:WaitForChild("PlayerGui")

local MESSAGES = {
	picked = "Picked! Sell it at the fruit stand",
	golden = "Golden fruit! Worth extra",
	sold = "Sold!",
	bought = "New tree planted",
	upgraded = "Bigger basket",
	basket_full = "Basket full. Sell at the fruit stand",
	not_enough_coins = "Not enough coins yet",
	orchard_full = "Orchard full. Buy a better tree to replace one",
	max_level = "Basket is at its biggest",
	nothing_to_sell = "Pick some fruit first",
	purchased = "Thank you! Coins added",
}
local SOUNDS = { picked = "pick", golden = "pick", sold = "sell", bought = "buy", upgraded = "buy" }

local pickedAt = -math.huge
stateRemote.OnClientEvent:Connect(function(state)
	local weather = if state.raining then " | Rain: 2x growth" else ""
	status.Text = `{state.coins} coins | Basket {state.fruit}/{state.capacity}{weather}`
	basket.Text = if state.basketCost then `Basket\n{state.basketCost}` else "Basket\nMax"
	SoundManager.setRain(state.raining)
	if state.event == "welcome" and not state.saving then
		hint.Text = "Saving is unavailable. This visit will not be kept"
	elseif state.event and MESSAGES[state.event] then
		hint.Text = MESSAGES[state.event]
		if SOUNDS[state.event] then
			SoundManager.play(SOUNDS[state.event])
		end
		if state.event == "picked" or state.event == "golden" then
			pickedAt = os.clock()
		end
	end
end)

-- Stepped runs after the Animator, so the reach sits on top of the walk or idle pose.
RunService.Stepped:Connect(function()
	PickPose.apply(player.Character, os.clock() - pickedAt, CFrame.Angles)
end)

requestRemote:FireServer("sync")

-- Set the LAYOUT_AUDIT attribute on this script to print clipped or off-screen HUD text.
if script:GetAttribute("LAYOUT_AUDIT") then
	task.delay(3, function()
		local screen = gui.AbsoluteSize
		local problems = 0
		for _, item in gui:GetDescendants() do
			if item:IsA("TextLabel") or item:IsA("TextButton") then
				local corner2 = item.AbsolutePosition + item.AbsoluteSize
				local inside = item.AbsolutePosition.X >= 0
					and corner2.X <= screen.X
					and corner2.Y <= screen.Y
				if not item.TextFits or not inside then
					problems += 1
					warn(`LAYOUT_AUDIT {item.Name}: fits={item.TextFits} inside={inside}`)
				end
			end
		end
		print(`LAYOUT_AUDIT {screen.X}x{screen.Y}: {problems} problem(s)`)
	end)
end
