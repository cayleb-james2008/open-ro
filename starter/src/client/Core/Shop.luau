-- The shop: what GameConfig.shop lists, as soon as it has a number in ProductIds and Roblox says it can be bought.
-- The price always comes from Roblox, because it is not the same for everybody. Until then its button stays hidden.
local MarketplaceService = game:GetService("MarketplaceService")
local Players = game:GetService("Players")
local ReplicatedStorage = game:GetService("ReplicatedStorage")

local GameConfig = require(ReplicatedStorage.Shared.GameConfig)
local Link = require(script.Parent.Link)
local ProductIds = require(ReplicatedStorage.Shared.ProductIds)
local Ui = require(script.Parent.Ui)

local AGAIN = { 2, 10, 30, 60 } -- seconds before asking again when Roblox did not answer
local PASS, PRODUCT = Enum.InfoType.GamePass, Enum.InfoType.Product

local offers = {}
local menu

local function refresh()
	local own, any = Link.own, false
	for _, offer in offers do
		local mine = own ~= nil and offer.kind == PASS and own.passes[offer.key] == true
		-- Things decided by luck are hidden from players who may not buy them, and while we do not know yet.
		local open = own ~= nil and own.canSave and offer.price ~= nil and not (offer.random and own.noLuck ~= false)
		offer.card.Visible = mine or open
		offer.set({ button = { text = if mine then "Yours" else `{offer.price} Robux`, disabled = mine } })
		any = any or mine or open
	end
	menu.button.Visible = any
	if not any then
		menu.close()
	end
end

-- Asks Roblox for the name and the price.
local function look(offer)
	for turn = 1, #AGAIN + 1 do
		local ran, info = pcall(function()
			return MarketplaceService:GetProductInfoAsync(offer.id, offer.kind)
		end)
		if ran then
			offer.price = if offer.kind == PASS and info.IsForSale == false then nil else info.PriceInRobux
			offer.set({ title = offer.title or info.Name, text = offer.text or info.Description })
			return refresh()
		end
		task.wait(AGAIN[turn])
	end
end

local function add(body, entry)
	local pass = ProductIds.passes[entry.key]
	local offer = table.clone(entry)
	offer.id, offer.kind = pass or ProductIds.products[entry.key], if pass then PASS else PRODUCT
	if not offer.id then
		return
	end
	offer.card, offer.set = Ui.card(body, {
		name = entry.key,
		icon = entry.icon or "gift",
		title = entry.title,
		text = entry.text,
		color = entry.color,
		visible = false,
		button = {
			name = "Buy",
			color = "good",
			press = function()
				if pass then
					MarketplaceService:PromptGamePassPurchase(Players.LocalPlayer, offer.id)
				else
					MarketplaceService:PromptProductPurchase(Players.LocalPlayer, offer.id)
				end
			end,
		},
	})
	table.insert(offers, offer)
	task.spawn(look, offer)
end

return function()
	menu = Ui.menu({ title = "Shop", icon = "bag", size = "medium", order = 900 })
	menu.setButton({ color = "good" })
	menu.button.Visible = false
	for _, entry in GameConfig.shop or {} do
		add(menu.body, entry)
	end
	Link.onOwn(refresh)
	return menu
end
