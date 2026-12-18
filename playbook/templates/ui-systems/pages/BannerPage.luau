-- BannerPage — summon banner with featured 3D trio, secret target, pity bars & contextual deals.
-- Layouts: LayoutCatalog BANNER (L1..L5). Ref 13.
--   L1_DealRailsCenterStage  Snipe For Packs: luck deals / featured trio + summon / gem packs
--   L2_ShowcaseLeftOddsRight Untitled Anime Card Game: stage left, odds + summon right
--   L3_TopTabsWideStage      banner tabs, wide stage, bottom pity + summon bar
--   L4_VerticalBannerTabs    banner list rail + wide stage + bottom summon bar
--   L5_PityTrackHero         pity track across top, stage + luck deals below
-- callbacks: onClose, onSummon1, onSummon10, onBuyDeal(d), onSelectBanner(b),
--            mountViewport(viewport, kind, payload)
local Kit = require(script.Parent.Parent.TemplateKit)

local DEFAULTS = {
	title = "Summon Banner",
	activeBanner = "Standard",
	banners = { "Standard", "Winter Event", "Mythic Vault", "Secret Drop" },
	featured = {
		{ name = "Ember Drake", rarity = "Mythic", art = "unit", seed = 1 },
		{ name = "Void Cat", rarity = "Secret", art = "boss", seed = 2 },
		{ name = "Frost Fox", rarity = "Legendary", art = "creature", seed = 3 },
	},
	pityMythic = { label = "Mythic Pity", have = 112, max = 200 },
	pitySecret = { label = "Secret Pity", have = 42, max = 500 },
	luckDeals = {
		{ tag = "2x Luck!", amount = "Super Luck", bonus = "30 Minutes", price = "R$ 149", art = "potion" },
		{ tag = "Hot Deal!", amount = "10 Tickets", bonus = "+2 FREE", price = "R$ 249", art = "ticket" },
		{ tag = "Best Value!", amount = "30 Tickets", bonus = "+10 FREE", price = "R$ 599", art = "chest" },
	},
	gemPacks = {
		{ amount = "+1,500 Gems", bonus = "", price = "R$ 99", art = "gem" },
		{ tag = "Most Bought!", amount = "+5,000 Gems", bonus = "40% MORE!", price = "R$ 299", art = "currency" },
		{ tag = "Best Value!", amount = "+15,000 Gems", bonus = "90% MORE!", price = "R$ 799", art = "chest" },
	},
	odds = {
		{ label = "Secret", rarity = "Secret", frac = 0.05, pct = "0.1%" },
		{ label = "Mythic", rarity = "Mythic", frac = 0.14, pct = "0.5%" },
		{ label = "Legendary", rarity = "Legendary", frac = 0.30, pct = "4.0%" },
		{ label = "Epic", rarity = "Epic", frac = 0.60, pct = "25.4%" },
		{ label = "Rare", rarity = "Rare", frac = 0.88, pct = "70.0%" },
	},
}

local function call(cb: any, name: string, ...: any)
	local args = table.pack(...)
	return function()
		local fn = cb[name]
		if fn then
			fn(table.unpack(args, 1, args.n))
		end
	end
end

local function dealRail(zone: Frame, ctx: any, list: { any })
	local theme, cb = ctx.theme, ctx.cb
	local n = #list
	local slot = math.floor(ctx.h / n)
	for i, deal in list do
		Kit.dealCard(zone, theme, deal, { 0, (i - 1) * slot + 14, ctx.w, slot - 18 }, call(cb, "onBuyDeal", deal))
	end
end

local fill = {}

function fill.luck(zone, ctx)
	dealRail(zone, ctx, ctx.data.luckDeals)
end

function fill.packs(zone, ctx)
	dealRail(zone, ctx, ctx.data.gemPacks)
end

function fill.tabs(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	if ctx.h > ctx.w then
		local p = Kit.panel(zone, theme, { 0, 0, ctx.w, ctx.h }, { name = "BannerTabs" })
		Kit.section(p, theme, "Banners", { 12, 10, ctx.w - 24, 26 })
		Kit.tabs(p, theme, { 10, 44, ctx.w - 20, #d.banners * 56 }, d.banners, d.activeBanner, { vertical = true, rowH = 50, textSize = 15, onSelect = cb.onSelectBanner })
	else
		Kit.tabs(zone, theme, { 0, 0, ctx.w, ctx.h }, d.banners, d.activeBanner, { onSelect = cb.onSelectBanner, textSize = 15 })
	end
end

function fill.stage(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	local accent = Kit.accent(theme, "shop")
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { accent = accent, glow = true, clip = true, name = "BannerStage" })
	Kit.section(p, theme, "Featured Trio  ·  " .. d.activeBanner, { 14, 10, w - 160, 26 })
	Kit.pill(p, theme, "Restock 48m", theme.insetBg, { w - 134, 10, 120, 26 }, { size = 13 })

	local withSummon = ctx.variant == "withSummon"
	local footH = if withSummon then 118 else 62
	local cardsTop = 44
	local cardsH = h - cardsTop - footH - 12
	local gap = 12
	local cw = math.floor((w - 28 - gap * 2) / 3)
	for i, f in d.featured do
		local col = Kit.rarity(theme, f.rarity)
		local card = Kit.panel(p, theme, { 14 + (i - 1) * (cw + gap), cardsTop, cw, cardsH }, { fill = "inset", accent = col, glow = i == 2, clip = true, name = "Featured" .. i })
		Kit.pill(card, theme, f.rarity, col, { 8, 8, math.min(cw - 16, 98), 22 }, { size = 12 })
		local vpH = math.max(80, cardsH - 68)
		Kit.viewport(card, theme, f.art, { 8, 34, cw - 16, vpH }, col, { name = "FeaturedVP" .. i, mount = cb.mountViewport, payload = f, seed = f.seed })
		Kit.label(card, theme, f.name, { 6, cardsH - 30, cw - 12, 24 }, { size = 15, x = "Center" })
	end

	local py = h - footH
	local barW = math.floor((w - 40) / 2)
	Kit.progress(p, theme, { 14, py, barW, 20 }, d.pityMythic.have / d.pityMythic.max, Kit.rarity(theme, "Mythic"), `{d.pityMythic.label} {d.pityMythic.have}/{d.pityMythic.max}`, { textSize = 12 })
	Kit.progress(p, theme, { 26 + barW, py, barW, 20 }, d.pitySecret.have / d.pitySecret.max, Kit.rarity(theme, "Secret"), `{d.pitySecret.label} {d.pitySecret.have}/{d.pitySecret.max}`, { textSize = 12 })

	if withSummon then
		local bw = math.min(200, math.floor((w - 42) / 2))
		local x0 = math.floor((w - bw * 2 - 14) / 2)
		Kit.button(p, theme, "Summon x1", theme.buttons.primary, { x0, h - 66, bw, 52 }, call(cb, "onSummon1"), { icon = "gem", textSize = 18, name = "Summon1" })
		Kit.button(p, theme, "Summon x10", theme.buttons.cta, { x0 + bw + 14, h - 66, bw, 52 }, call(cb, "onSummon10"), { icon = "gem", textSize = 18, name = "Summon10" })
	else
		Kit.label(p, theme, "Secret Target: Void Cat (2x Rate)", { 14, h - 32, w - 28, 22 }, { size = 14, color = Kit.rarity(theme, "Secret"), x = "Center" })
	end
end

function fill.odds(zone, ctx)
	local theme, d = ctx.theme, ctx.data
	local w, h = ctx.w, ctx.h
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { name = "BannerOdds" })
	Kit.section(p, theme, "Drop Rates", { 12, 10, w - 24, 26 })
	local rowH = math.floor((h - 54) / #d.odds)
	for i, o in d.odds do
		local col = Kit.rarity(theme, o.rarity)
		local y = 44 + (i - 1) * rowH
		Kit.label(p, theme, o.label, { 12, y, 120, 20 }, { size = 15, color = col })
		Kit.label(p, theme, o.pct, { w - 92, y, 80, 20 }, { size = 15, x = "Right" })
		Kit.progress(p, theme, { 12, y + 22, w - 24, 14 }, o.frac, col)
	end
end

function fill.pity(zone, ctx)
	local theme, d = ctx.theme, ctx.data
	local w, h = ctx.w, ctx.h
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { fill = "inset", name = "PityTrack" })
	if w >= 720 then
		local half = math.floor((w - 36) / 2)
		Kit.label(p, theme, `{d.pityMythic.label}: {d.pityMythic.have}/{d.pityMythic.max}`, { 14, 10, half, 22 }, { size = 15, color = Kit.rarity(theme, "Mythic") })
		Kit.progress(p, theme, { 14, 38, half, 26 }, d.pityMythic.have / d.pityMythic.max, Kit.rarity(theme, "Mythic"), "56% to Mythic", { textSize = 13, segments = 5 })
		Kit.label(p, theme, `{d.pitySecret.label}: {d.pitySecret.have}/{d.pitySecret.max}`, { 24 + half, 10, half, 22 }, { size = 15, color = Kit.rarity(theme, "Secret") })
		Kit.progress(p, theme, { 24 + half, 38, half, 26 }, d.pitySecret.have / d.pitySecret.max, Kit.rarity(theme, "Secret"), "8% to Secret", { textSize = 13, segments = 5 })
	else
		Kit.label(p, theme, "Banner Pity Progress", { 14, 8, w - 28, 22 }, { size = 15 })
		Kit.progress(p, theme, { 14, 36, w - 28, 26 }, d.pityMythic.have / d.pityMythic.max, Kit.rarity(theme, "Mythic"), `{d.pityMythic.label} {d.pityMythic.have}/{d.pityMythic.max}`, { textSize = 13 })
		Kit.progress(p, theme, { 14, 70, w - 28, 26 }, d.pitySecret.have / d.pitySecret.max, Kit.rarity(theme, "Secret"), `{d.pitySecret.label} {d.pitySecret.have}/{d.pitySecret.max}`, { textSize = 13 })
	end
end

function fill.summon(zone, ctx)
	local theme, cb = ctx.theme, ctx.cb
	local w, h = ctx.w, ctx.h
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { name = "SummonBar" })
	local gap = 12
	local bw = math.floor((w - 28 - gap) / 2)
	local bh = math.min(60, h - 24)
	local y = math.floor((h - bh) / 2)
	Kit.button(p, theme, "Summon x1", theme.buttons.primary, { 14, y, bw, bh }, call(cb, "onSummon1"), { icon = "gem", textSize = 18, name = "Summon1" })
	Kit.button(p, theme, "Summon x10", theme.buttons.cta, { 14 + bw + gap, y, bw, bh }, call(cb, "onSummon10"), { icon = "gem", textSize = 18, name = "Summon10" })
end

return Kit.definePage({
	key = "BannerPage",
	title = "Summon Banner",
	accent = "shop",
	defaults = DEFAULTS,
	fill = fill,
})
