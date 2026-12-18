-- MerchantShopPage — 5 layouts (LayoutCatalog SHOP). Refs 05, 06, 07, 21, 22.
--   L1_ClassicNpcRight       Snipe For Packs: search + tabs, 3-col cards, live NPC, deal rail
--   L2_HeroShowcaseLeft      Untitled Anime Card Game: hero bundle left, card grid + wallet right
--   L3_SplitMarketDrawer     category drawer, grid, item inspector
--   L4_FeaturedCarouselShelf featured bundle over pass + currency shelves
--   L5_BoutiqueCounter       deals / NPC / wallet over a counter of items
-- callbacks: onClose, onBuy(item), onCategory(name), onSwitchNpc, onBuyDeal(deal),
--            onBuyFeatured(bundle), mountViewport(viewport, kind, payload)
local Kit = require(script.Parent.Parent.TemplateKit)

local function pick(list: { any }, i: number): any
	return list[(i - 1) % #list + 1]
end

local DEFAULTS = {
	title = "Shop",
	categories = { "All", "Boosts", "Packs", "Passes" },
	activeCategory = "All",
	items = {
		{ name = "Ember Crystal", rarity = "Epic", art = "gem", stock = "10/10 left", desc = "Fuses into rarer evolutions.", price = "600" },
		{ name = "Luck Potion", rarity = "Rare", art = "potion", stock = "8/8 left", desc = "2x luck for 15 minutes.", price = "450" },
		{ name = "Frost Key", rarity = "Legendary", art = "key", stock = "3/3 left", desc = "Opens the frozen vault.", price = "2,500" },
		{ name = "Star Shard", rarity = "Mythic", art = "star", stock = "1/1 left", desc = "Rerolls one trait.", price = "9,900" },
		{ name = "Lore Scroll", rarity = "Uncommon", art = "scroll", stock = "20/20 left", desc = "Unlocks a codex page.", price = "120" },
		{ name = "Mystery Pack", rarity = "Epic", art = "pack", stock = "5/5 left", desc = "Three random cards.", price = "1,200" },
	},
	npc = { name = "Jay", line = "NAH, I'D WIN.", owned = "21,142", restock = "00:40:36", restockFrac = 0.72 },
	deals = {
		{ amount = "+1,100 Gold", bonus = "", price = "R$ 90", art = "goldbar" },
		{ tag = "Best Deal!", amount = "+5,500 Gold", bonus = "25% MORE!", price = "R$ 360", art = "goldbar" },
		{ tag = "Most Bought!", amount = "+11,000 Gold", bonus = "45% MORE!", price = "R$ 630", art = "coin" },
		{ tag = "Best Value!", amount = "+25,000 Gold", bonus = "125% MORE!", price = "R$ 900", art = "chest" },
	},
	featured = {
		name = "Starter Hero Bundle",
		rarity = "Legendary",
		desc = "A legendary hero, gems and keys to jump-start your run.",
		price = "R$ 249",
		timer = "Ends in 2d 4h",
		redeems = "2/2 left",
		rewards = {
			{ art = "gem", count = "5000", rarity = "Rare" },
			{ art = "key", count = "10", rarity = "Legendary" },
			{ art = "potion", count = "4", rarity = "Epic" },
			{ art = "star", count = "1", rarity = "Mythic" },
			{ art = "pack", count = "3", rarity = "Epic" },
			{ art = "coin", count = "25K", rarity = "Uncommon" },
		},
	},
	passes = {
		{ name = "2x Luck", price = "R$ 199", art = "star", rarity = "Legendary", tag = "Most Bought!" },
		{ name = "VIP", price = "R$ 499", art = "trophy", rarity = "Mythic" },
		{ name = "Auto Open", price = "R$ 149", art = "pack", rarity = "Epic" },
		{ name = "+20 Slots", price = "R$ 99", art = "chest", rarity = "Rare" },
		{ name = "Fast Hatch", price = "R$ 129", art = "potion", rarity = "Epic" },
		{ name = "2x Coins", price = "R$ 249", art = "coin", rarity = "Legendary", tag = "Best Value!" },
	},
	currency = {
		{ name = "1,200 Gems", price = "R$ 99", art = "gem", rarity = "Rare" },
		{ name = "3,000 Gems", price = "R$ 229", art = "gem", rarity = "Epic", tag = "Most Bought!" },
		{ name = "7,500 Gems", price = "R$ 499", art = "currency", rarity = "Legendary" },
		{ name = "20,000 Gems", price = "R$ 999", art = "chest", rarity = "Mythic", tag = "Best Value!" },
		{ name = "50 Keys", price = "R$ 149", art = "key", rarity = "Epic" },
		{ name = "10 Tickets", price = "R$ 79", art = "ticket", rarity = "Rare" },
	},
	wallet = {
		{ art = "goldbar", value = "21,142" },
		{ art = "gem", value = "5,747" },
		{ art = "ticket", value = "309" },
	},
}

local function buyItem(cb: any, item: any)
	return function()
		if cb.onBuy then
			cb.onBuy(item)
		end
	end
end

--- Compact product card for shelves: art left, name + price right, optional tag pill.
local function shelfCard(parent: Instance, theme: any, p: any, r: { number }, onBuy: () -> ())
	local col = Kit.rarity(theme, p.rarity)
	local card = Kit.panel(parent, theme, r, { accent = col, name = "ShelfCard" })
	local w, h = r[3], r[4]
	local art = h - 16
	Kit.art(card, theme, p.art, { 8, 8, art, art }, col, { name = "Icon" })
	local tx = art + 16
	local tw = w - tx - 10
	if p.tag then
		Kit.pill(card, theme, p.tag, Kit.tok(theme, "negative"), { tx, 8, math.min(tw, 104), 20 }, { size = 12, name = "Tag" })
	end
	Kit.label(card, theme, p.name, { tx, if p.tag then 30 else 12, tw, 22 }, { size = 16, name = "Name" })
	Kit.button(card, theme, p.price, theme.buttons.primary, { tx, h - 42, math.min(tw, 120), 34 }, onBuy, { textSize = 15, name = "Buy" })
	return card
end

local function walletWide(zone: Frame, ctx: any)
	local theme, d = ctx.theme, ctx.data
	local w, h = ctx.w, ctx.h
	local bar = Kit.panel(zone, theme, { 0, 0, w, h }, { fill = "inset", name = "WalletBar" })
	local restockW = 220
	Kit.wallet(bar, theme, { 8, 8, w - restockW - 24, h - 16 }, d.wallet)
	Kit.label(bar, theme, "Restock in", { w - restockW, 4, 110, h - 8 }, { size = 14, color = theme.textMuted, x = "Right" })
	Kit.label(bar, theme, d.npc.restock, { w - restockW + 116, 4, restockW - 126, h - 8 }, { size = 18, color = Kit.tok(theme, "negative"), name = "Restock" })
end

local function walletTall(zone: Frame, ctx: any)
	local theme, d = ctx.theme, ctx.data
	local w, h = ctx.w, ctx.h
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { name = "WalletPanel" })
	Kit.section(p, theme, "Your Wallet", { 12, 8, w - 24, 28 })
	local rowH = 40
	for i, e in d.wallet do
		Kit.wallet(p, theme, { 12, 42 + (i - 1) * (rowH + 8), w - 24, rowH }, { e })
	end
	local y = 42 + #d.wallet * (rowH + 8) + 6
	Kit.label(p, theme, "Restock in", { 12, y, w - 24, 20 }, { size = 14, color = theme.textMuted })
	Kit.label(p, theme, d.npc.restock, { 12, y + 20, w - 24, 30 }, { size = 22, color = Kit.tok(theme, "negative"), name = "Restock" })
	Kit.progress(p, theme, { 12, h - 26, w - 24, 14 }, d.npc.restockFrac, Kit.tok(theme, "currency"), nil, { name = "RestockBar" })
end

local function dealStack(zone: Frame, ctx: any, count: number)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local slot = math.floor(ctx.h / count)
	for i = 1, count do
		local deal = pick(d.deals, i + (4 - count))
		Kit.dealCard(zone, theme, deal, { 0, (i - 1) * slot + 14, ctx.w, slot - 18 }, function()
			if cb.onBuyDeal then
				cb.onBuyDeal(deal)
			end
		end)
	end
end

return Kit.definePage({
	key = "MerchantShopPage",
	title = "Shop",
	accent = "shop",
	defaults = DEFAULTS,
	fill = {
		search = function(zone, ctx)
			Kit.searchBox(zone, ctx.theme, { 0, 0, ctx.w, ctx.h }, "Search items...", ctx.cb.onSearch)
		end,

		tabs = function(zone, ctx)
			Kit.tabs(zone, ctx.theme, { 0, 0, ctx.w, ctx.h }, ctx.data.categories, ctx.data.activeCategory, { onSelect = ctx.cb.onCategory })
		end,

		grid = function(zone, ctx)
			local theme, items, cb = ctx.theme, ctx.data.items, ctx.cb
			local well = Kit.panel(zone, theme, { 0, 0, ctx.w, ctx.h }, { fill = "inset", name = "GridWell" })
			Kit.grid(well, theme, { 0, 0, ctx.w, ctx.h }, {
				minW = 140,
				aspect = 1.3,
				gap = 10,
				build = function(cell, i, cw, ch)
					local item = pick(items, i)
					Kit.shopCard(cell, theme, item, { 0, 0, cw, ch }, buyItem(cb, item))
				end,
			})
		end,

		npc = function(zone, ctx)
			Kit.npcStage(zone, ctx.theme, { 0, 0, ctx.w, ctx.h }, ctx.data.npc, ctx.cb)
		end,

		deals = function(zone, ctx)
			dealStack(zone, ctx, if ctx.h >= 420 then 4 else 3)
		end,

		showcase = function(zone, ctx)
			local theme, f, cb = ctx.theme, ctx.data.featured, ctx.cb
			local w, h = ctx.w, ctx.h
			local col = Kit.rarity(theme, f.rarity)
			local p = Kit.panel(zone, theme, { 0, 0, w, h }, { accent = col, glow = true, clip = true, name = "HeroShowcase" })
			Kit.pill(p, theme, f.timer, theme.insetBg, { 12, 12, 140, 26 }, { size = 13, name = "Timer" })
			Kit.pill(p, theme, f.redeems, Kit.tok(theme, "positive"), { w - 102, 12, 90, 26 }, { size = 13, name = "Redeems" })
			local vpH = math.floor(h * 0.44)
			Kit.viewport(p, theme, "unit", { 10, 44, w - 20, vpH }, col, { name = "HeroViewport", mount = cb.mountViewport, payload = f })
			local y = 44 + vpH + 4
			Kit.label(p, theme, f.name, { 12, y, w - 24, 30 }, { size = 22, x = "Center", name = "BundleName" })
			Kit.label(p, theme, f.rarity, { 12, y + 30, w - 24, 20 }, { size = 15, color = col, x = "Center", name = "Rarity" })
			local n = 4
			local tw = math.floor((w - 24 - (n - 1) * 8) / n)
			for i = 1, n do
				local rw = f.rewards[i]
				Kit.itemTile(p, theme, { art = rw.art, rarity = rw.rarity, count = rw.count }, { 12 + (i - 1) * (tw + 8), y + 58, tw, tw }, { showName = false, name = "Reward" .. i })
			end
			Kit.button(p, theme, f.price, theme.buttons.cta, { 12, h - 60, w - 24, 50 }, function()
				if cb.onBuyFeatured then
					cb.onBuyFeatured(f)
				end
			end, { textSize = 22, name = "BuyBundle" })
		end,

		wallet = function(zone, ctx)
			if ctx.h > ctx.w then
				walletTall(zone, ctx)
			else
				walletWide(zone, ctx)
			end
		end,

		drawer = function(zone, ctx)
			local theme, d = ctx.theme, ctx.data
			local w, h = ctx.w, ctx.h
			local p = Kit.panel(zone, theme, { 0, 0, w, h }, { name = "CategoryDrawer" })
			Kit.section(p, theme, "Categories", { 12, 8, w - 24, 28 })
			local items = {}
			local counts = { "24", "6", "9", "5", "4", "8" }
			local names = { "All", "Boosts", "Packs", "Passes", "Keys", "Potions" }
			for i, n in names do
				items[i] = { text = n, count = counts[i] }
			end
			Kit.tabs(p, theme, { 10, 42, w - 20, 6 * 46 + 5 * 6 }, items, d.activeCategory, { vertical = true, rowH = 46, onSelect = ctx.cb.onCategory })
			Kit.wallet(p, theme, { 10, h - 50, w - 20, 40 }, { d.wallet[1] })
		end,

		detail = function(zone, ctx)
			local theme, cb = ctx.theme, ctx.cb
			local item = ctx.data.items[3]
			local w, h = ctx.w, ctx.h
			local col = Kit.rarity(theme, item.rarity)
			local p = Kit.panel(zone, theme, { 0, 0, w, h }, { accent = col, name = "Inspector" })
			Kit.label(p, theme, item.name, { 12, 10, w - 24, 28 }, { size = 20, name = "ItemName" })
			Kit.label(p, theme, item.rarity, { 12, 38, w - 24, 18 }, { size = 14, color = col, name = "Rarity" })
			local art = math.min(w - 40, 170)
			Kit.itemTile(p, theme, { art = item.art, rarity = item.rarity }, { math.floor((w - art) / 2), 64, art, art }, { showName = false, name = "Preview" })
			local y = 64 + art + 10
			Kit.label(p, theme, item.desc, { 12, y, w - 24, 36 }, { size = 13, font = "medium", color = theme.textMuted, wrap = true, name = "Desc" })
			y += 42
			Kit.pill(p, theme, item.stock, theme.insetBg, { 12, y, 110, 24 }, { size = 13, name = "Stock" })
			-- quantity stepper
			local stepY = h - 104
			Kit.button(p, theme, "-", theme.buttons.secondary, { 12, stepY, 44, 40 }, cb.onQuantityDown, { name = "QtyDown" })
			Kit.label(p, theme, "x1", { 60, stepY, w - 120, 40 }, { size = 20, x = "Center", name = "Qty" })
			Kit.button(p, theme, "+", theme.buttons.secondary, { w - 56, stepY, 44, 40 }, cb.onQuantityUp, { name = "QtyUp" })
			Kit.button(p, theme, item.price, theme.buttons.primary, { 12, h - 56, w - 24, 46 }, buyItem(cb, item), { icon = "goldbar", name = "Buy" })
		end,

		featured = function(zone, ctx)
			local theme, f, cb = ctx.theme, ctx.data.featured, ctx.cb
			local w, h = ctx.w, ctx.h
			local col = Kit.rarity(theme, f.rarity)
			local p = Kit.panel(zone, theme, { 0, 0, w, h }, { accent = col, glow = true, clip = true, name = "FeaturedBundle" })
			Kit.viewport(p, theme, "unit", { 10, 8, 230, h - 16 }, col, { name = "HeroViewport", mount = cb.mountViewport, payload = f })
			local x = 252
			local midW = w - x - 250
			Kit.label(p, theme, f.name, { x, 12, midW, 32 }, { size = 26, name = "BundleName" })
			Kit.label(p, theme, f.desc, { x, 46, midW, 36 }, { size = 13, font = "medium", color = theme.textMuted, wrap = true, name = "Desc" })
			local n = #f.rewards
			local tw = math.min(84, math.floor((midW - (n - 1) * 8) / n))
			for i, rw in f.rewards do
				Kit.itemTile(p, theme, { art = rw.art, rarity = rw.rarity, count = rw.count }, { x + (i - 1) * (tw + 8), h - tw - 30, tw, tw }, { showName = false, name = "Reward" .. i })
			end
			-- carousel dots
			for i = 1, 4 do
				Kit.make("Frame", {
					Name = "Dot" .. i,
					Position = UDim2.fromOffset(x + (i - 1) * 18, h - 16),
					Size = UDim2.fromOffset(10, 10),
					BackgroundColor3 = if i == 1 then Color3.new(1, 1, 1) else theme.strokeHairline,
					ZIndex = 7,
					Parent = p,
				}, { Kit.round() })
			end
			local rx = w - 236
			Kit.pill(p, theme, "2X VALUE", Kit.tok(theme, "negative"), { rx + 20, 16, 180, 34 }, { size = 18, name = "ValueTag" })
			Kit.pill(p, theme, f.timer, theme.insetBg, { rx + 20, 60, 180, 26 }, { size = 13, name = "Timer" })
			Kit.button(p, theme, f.price, theme.buttons.cta, { rx, h - 74, 220, 58 }, function()
				if cb.onBuyFeatured then
					cb.onBuyFeatured(f)
				end
			end, { textSize = 24, name = "BuyBundle" })
		end,

		shelf = function(zone, ctx)
			local theme, d, cb = ctx.theme, ctx.data, ctx.cb
			local list = if ctx.variant == "currency" then d.currency else d.passes
			local title = if ctx.variant == "currency" then "Gem Bundles" else "Game Passes"
			Kit.section(zone, theme, title, { 4, 0, 300, 26 })
			Kit.list(zone, theme, { 0, 30, ctx.w, ctx.h - 30 }, {
				horizontal = true,
				itemW = 250,
				gap = 10,
				count = #list,
				build = function(cell, i, cw, ch)
					local p = list[i]
					shelfCard(cell, theme, p, { 0, 0, cw, ch }, function()
						if cb.onBuy then
							cb.onBuy(p)
						end
					end)
				end,
			})
		end,

		counter = function(zone, ctx)
			local theme, items, cb = ctx.theme, ctx.data.items, ctx.cb
			local counter = Kit.panel(zone, theme, { 0, 0, ctx.w, ctx.h }, { fill = "inset", name = "Counter" })
			Kit.make("Frame", {
				Name = "CounterEdge",
				Size = UDim2.new(1, 0, 0, 6),
				BackgroundColor3 = Kit.tok(theme, "currency"),
				BackgroundTransparency = 0.2,
				ZIndex = 5,
				Parent = counter,
			}, { Kit.corner(3) })
			local n = 6
			local gap = 10
			local cw = math.floor((ctx.w - 20 - (n - 1) * gap) / n)
			for i = 1, n do
				local item = pick(items, i)
				Kit.shopCard(counter, theme, item, { 10 + (i - 1) * (cw + gap), 14, cw, ctx.h - 24 }, buyItem(cb, item))
			end
		end,
	},
})
