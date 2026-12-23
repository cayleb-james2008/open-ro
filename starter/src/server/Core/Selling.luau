-- Things bought with Robux. A product is given once for each payment, and a payment only counts once it is saved.
-- A pass is looked up at Roblox again and again: a free trial ends, and a purchase can be refunded.
local MarketplaceService = game:GetService("MarketplaceService")
local Players = game:GetService("Players")
local PolicyService = game:GetService("PolicyService")

local ProductIds = require(game:GetService("ReplicatedStorage").Shared.ProductIds)
local Saves = require(script.Parent.Saves)
local Screens = require(script.Parent.Screens)
local Sessions = require(script.Parent.Sessions)
local safely = require(script.Parent.safely)

local LOOK_AGAIN = 60 -- seconds
local GIVEN = Enum.ProductPurchaseDecision.PurchaseGranted
local NOT_YET = Enum.ProductPurchaseDecision.NotProcessedYet

local Selling = {}
local working = {} -- payments being handled right now
local core, rules

local function copy(value)
	if type(value) ~= "table" then
		return value
	end
	local twin = {}
	for key, inner in value do
		twin[key] = copy(inner)
	end
	return twin
end

-- true or false, or nil when Roblox did not answer. A free trial counts while it lasts.
local function has(player, number)
	local ran, answer = pcall(function()
		return MarketplaceService:GetPassOwnershipAsync(player, number)
	end)
	if ran and type(answer) == "table" then
		return answer.Active == true
	end
	ran, answer = pcall(function()
		return MarketplaceService:UserOwnsGamePassAsync(player.UserId, number)
	end)
	return if ran then answer == true else nil
end

local function thank(session)
	Screens.tell(session, "toast", { text = "thanks", color = "good", icon = "heart", sound = "buy" })
end

-- One after another: Roblox does not like many questions at once.
local function lookUp(session)
	for key, number in ProductIds.passes do
		local owned = has(session.player, number)
		if session.closed then
			return
		elseif owned ~= nil and owned ~= (session.passes[key] == true) then
			session.passes[key] = owned or nil
			if session.ready then
				core.fire("pass", session, key, owned)
				Screens.changed(session)
				if owned then
					thank(session)
				end
			end
		end
	end
end

-- Runs while the save loads, so both are usually known when they start to play.
local function arriving(session)
	-- Some players may not buy things decided by luck. When Roblox does not answer, assume that.
	local ran, policy = pcall(function()
		return PolicyService:GetPolicyInfoForPlayerAsync(session.player)
	end)
	session.noLuck = not ran or policy.ArePaidRandomItemsRestricted ~= false
	lookUp(session)
	Screens.changed(session)
end

local function give(session, purchase, key)
	local before = copy(session.save)
	if not safely(`product {key}`, rules.products[key], session) then
		session.save = before
		return false
	end
	Saves.addReceipt(session, purchase)
	core.fire("bought", session, key)
	Screens.changed(session)
	thank(session)
	return true
end

local function process(receipt)
	local key
	for name, number in ProductIds.products do
		if number == receipt.ProductId then
			key = name
		end
	end
	if not (key and rules.products and rules.products[key]) then
		warn(
			`Somebody paid for {key or receipt.ProductId}, but products in src/server/Game does not say what they get.`
		)
		return NOT_YET
	end
	local player = Players:GetPlayerByUserId(receipt.PlayerId)
	local session = player and Sessions.await(player)
	if not session or not session.canSave then
		return NOT_YET
	end
	if not session.kept.receipts[receipt.PurchaseId] and not give(session, receipt.PurchaseId, key) then
		return NOT_YET
	end
	-- Roblox asks again only when they come back or buy more, so keep trying as long as they are here.
	while not Sessions.write(session) do
		if session.closed then
			while session.closed ~= "done" do
				task.wait()
			end
			return if session.saved then GIVEN else NOT_YET
		elseif not session.canSave then
			return NOT_YET
		end
		task.wait(5)
	end
	return GIVEN
end

local function checkNames()
	for key in ProductIds.products do
		if not (rules.products and rules.products[key]) then
			warn(`{key} is for sale, but products in src/server/Game does not say what a player gets for it.`)
		end
	end
	for key in ProductIds.passes do
		if not table.find(rules.passes or {}, key) then
			warn(`{key} is for sale, but passes in src/server/Game does not name it. Does the game use it?`)
		end
	end
end

function Selling.start(givenCore, givenRules)
	core, rules = givenCore, givenRules
	Sessions.arriving = arriving
	checkNames()
	MarketplaceService.ProcessReceipt = function(receipt)
		if working[receipt.PurchaseId] then
			return NOT_YET
		end
		working[receipt.PurchaseId] = true
		local ran, decision = safely("a purchase", process, receipt)
		working[receipt.PurchaseId] = nil
		return if ran then decision else NOT_YET
	end
	-- A cheater can fake this event, so it is only a reason to ask Roblox.
	MarketplaceService.PromptGamePassPurchaseFinished:Connect(function(player)
		for _, seconds in { 0, 2, 5, 10 } do
			task.wait(seconds)
			local session = Sessions.get(player)
			if session then
				lookUp(session)
			end
		end
	end)
	task.spawn(function()
		while true do
			task.wait(LOOK_AGAIN)
			Sessions.each(function(session)
				task.spawn(lookUp, session)
			end)
		end
	end)
end

return Selling
