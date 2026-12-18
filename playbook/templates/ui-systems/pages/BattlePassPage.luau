-- BattlePassPage — season pass with featured hero, XP level bar, and Free/Premium track.
-- Layouts: LayoutCatalog BATTLEPASS (L1..L5). Ref 08.
--   L1_HeroLeftTrackRight  Snipe For Packs: hero left, level bar + Free/Premium track + claim right
--   L2_TrackLeftHeroRight  Untitled Anime Card Game: track left, hero + premium CTA right
--   L3_FullWidthTrackTop   season banner on top, full-width track, bottom action bar
--   L4_VerticalLadder      level badge + actions left, vertical tier ladder right
--   L5_ChapterCards        level strip, chapter milestone cards, bottom premium banner
-- callbacks: onClose, onBuyPremium, onGift, onBuyLevels, onClaimAll, onClaimTier(t),
--            mountViewport(viewport, kind, payload)
local Kit = require(script.Parent.Parent.TemplateKit)

local DEFAULTS = {
	title = "Season Pass",
	season = "Blade Pass · Ends in 17d",
	heroName = "Shadow Swordsman",
	heroRarity = "Secret",
	level = 24,
	maxLevel = 50,
	xpText = "267 / 2,000 EXP",
	xpFrac = 0.28,
	tiers = {
		{ lv = "Lv 24", free = { art = "key", count = 3, rarity = "Legendary" }, prem = { art = "key", count = 9, rarity = "Legendary" }, ready = true },
		{ lv = "Lv 25", free = { art = "star", count = 1, rarity = "Mythic" }, prem = { art = "star", count = 3, rarity = "Mythic" }, current = true },
		{ lv = "Lv 26", free = { art = "potion", count = 3, rarity = "Rare" }, prem = { art = "potion", count = 9, rarity = "Epic" } },
		{ lv = "Lv 27", free = { art = "crystal", count = 2, rarity = "Epic" }, prem = { art = "crystal", count = 6, rarity = "Mythic" } },
		{ lv = "Lv 28", free = { art = "gem", count = 750, rarity = "Rare" }, prem = { art = "gem", count = 2250, rarity = "Legendary" } },
		{ lv = "Lv 29", free = { art = "pack", count = 1, rarity = "Epic" }, prem = { art = "chest", count = 2, rarity = "Secret" } },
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

local fill = {}

function fill.hero(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	local col = Kit.rarity(theme, d.heroRarity)
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { accent = col, glow = true, clip = true, name = "PassHero" })
	local withActions = ctx.variant == "withActions"

	if w > h * 2.5 then
		-- horizontal season banner (L2: 964x136, L5: 964x112)
		local vpW = math.min(180, h + 40)
		Kit.viewport(p, theme, "unit", { 12, 8, vpW, h - 16 }, col, { mount = cb.mountViewport, payload = d })
		Kit.label(p, theme, d.heroName, { vpW + 24, 14, 340, 30 }, { size = 24 })
		Kit.label(p, theme, d.season, { vpW + 24, 46, 340, 22 }, { size = 14, color = theme.textMuted })
		if h >= 120 then
			Kit.pill(p, theme, "Exclusive " .. d.heroRarity, col, { vpW + 24, h - 38, 160, 24 }, { size = 13 })
		end
		Kit.button(p, theme, "Unlock Premium", theme.buttons.cta, { w - 350, math.floor((h - 48) / 2), 184, 48 }, call(cb, "onBuyPremium"), { textSize = 16, name = "BuyPremium" })
		Kit.button(p, theme, if withActions then "Claim All" else "Gift", if withActions then theme.buttons.primary else theme.buttons.accent, { w - 154, math.floor((h - 48) / 2), 140, 48 }, call(cb, if withActions then "onClaimAll" else "onGift"), { textSize = 16, name = "Secondary" })
	elseif w > h * 1.2 then
		-- L3 medium split hero card (460 x 290)
		Kit.viewport(p, theme, "unit", { 12, 12, 196, h - 24 }, col, { mount = cb.mountViewport, payload = d })
		Kit.pill(p, theme, "Exclusive " .. d.heroRarity, col, { 220, 16, 160, 26 }, { size = 13 })
		Kit.label(p, theme, d.heroName, { 220, 50, w - 234, 30 }, { size = 22 })
		Kit.label(p, theme, d.season, { 220, 84, w - 234, 34 }, { size = 13, color = theme.textMuted, wrap = true })
		Kit.button(p, theme, "Unlock Premium", theme.buttons.cta, { 220, h - 112, w - 234, 44 }, call(cb, "onBuyPremium"), { textSize = 16, name = "BuyPremium" })
		Kit.button(p, theme, "Gift Pass", theme.buttons.accent, { 220, h - 58, w - 234, 42 }, call(cb, "onGift"), { textSize = 16, name = "Gift" })
	else
		-- tall hero showcase (L1: 320x516, L2: 312x516)
		Kit.pill(p, theme, d.season, theme.insetBg, { 12, 12, w - 24, 26 }, { size = 13 })
		local btnArea = if withActions then 116 else 68
		local vpH = h - 46 - 70 - btnArea
		Kit.viewport(p, theme, "unit", { 12, 46, w - 24, vpH }, col, { mount = cb.mountViewport, payload = d })
		local y = 46 + vpH + 6
		Kit.label(p, theme, d.heroName, { 12, y, w - 24, 28 }, { size = 21, x = "Center" })
		Kit.label(p, theme, "Exclusive " .. d.heroRarity, { 12, y + 28, w - 24, 20 }, { size = 14, color = col, x = "Center" })
		if withActions then
			Kit.button(p, theme, "Unlock Premium", theme.buttons.cta, { 12, h - 108, w - 24, 44 }, call(cb, "onBuyPremium"), { textSize = 17, name = "BuyPremium" })
			Kit.button(p, theme, "Claim All", theme.buttons.primary, { 12, h - 56, w - 24, 44 }, call(cb, "onClaimAll"), { textSize = 17, name = "ClaimAll" })
		else
			local bw = math.floor((w - 32) / 2)
			Kit.button(p, theme, "Premium", theme.buttons.cta, { 12, h - 58, bw, 46 }, call(cb, "onBuyPremium"), { textSize = 16, name = "BuyPremium" })
			Kit.button(p, theme, "Gift", theme.buttons.accent, { 20 + bw, h - 58, bw, 46 }, call(cb, "onGift"), { textSize = 16, name = "Gift" })
		end
	end
end

function fill.level(zone, ctx)
	local theme, d = ctx.theme, ctx.data
	local w, h = ctx.w, ctx.h
	local accent = Kit.accent(theme, "evolve")
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { fill = "inset", name = "PassLevel" })
	if h >= 140 then
		-- L2 (310x148) / L4 (300x200)
		local compact = h < 170
		if not compact then
			Kit.art(p, theme, "trophy", { math.floor((w - 72) / 2), 14, 72, 72 }, accent)
		end
		Kit.label(p, theme, `Pass Level {d.level}/{d.maxLevel}`, { 12, if compact then 18 else 92, w - 24, 28 }, { size = 20, x = "Center" })
		Kit.progress(p, theme, { 14, if compact then 58 else 132, w - 28, 24 }, d.xpFrac, theme.buttons.cta, d.xpText, { textSize = 12, segments = 5 })
		Kit.label(p, theme, d.season, { 12, h - 34, w - 24, 20 }, { size = 12, color = theme.textMuted, x = "Center" })
	else
		Kit.pill(p, theme, `LV {d.level}`, accent, { 12, math.floor((h - 36) / 2), 78, 36 }, { size = 17 })
		Kit.label(p, theme, `PASS LEVEL  ·  {d.level} / {d.maxLevel}`, { 100, 6, w - 120, 20 }, { size = 13, color = theme.textMuted })
		Kit.progress(p, theme, { 100, h - 30, w - 114, 20 }, d.xpFrac, theme.buttons.cta, d.xpText, { textSize = 12, segments = 5 })
	end
end

function fill.track(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { fill = "inset", name = "PassTrack" })

	if ctx.variant == "vertical" then
		-- L4: vertical Free vs Premium ladder rows
		Kit.list(p, theme, { 4, 4, w - 8, h - 8 }, {
			itemH = 88,
			gap = 8,
			count = #d.tiers,
			build = function(cell, i, cw, ch)
				local t = d.tiers[i]
				local row = Kit.panel(cell, theme, { 0, 0, cw, ch }, { accent = if t.current then Kit.accent(theme, "evolve") else nil, glow = t.current })
				Kit.pill(row, theme, t.lv, theme.insetBg, { 10, math.floor((ch - 32) / 2), 74, 32 }, { size = 14 })
				Kit.itemTile(row, theme, t.free, { 98, 10, 68, 68 }, { showName = false })
				Kit.label(row, theme, "Free", { 176, 12, 80, 22 }, { size = 13, color = theme.textMuted })
				Kit.itemTile(row, theme, t.prem, { 268, 10, 68, 68 }, { showName = false })
				Kit.label(row, theme, "Premium", { 346, 12, 90, 22 }, { size = 13, color = Kit.tok(theme, "currency") })
				Kit.button(row, theme, if t.ready then "Claim" else "Locked", if t.ready then theme.buttons.primary else theme.buttons.secondary, { cw - 122, math.floor((ch - 40) / 2), 110, 40 }, call(cb, "onClaimTier", t), { textSize = 15, name = "Claim" })
			end,
		})
		return
	end

	if ctx.variant == "chapters" then
		-- L5: 3 chapter milestone cards
		local chapters = {
			{ title = "Chapter I · Lv 1-20", sub = "Unlocked · 20/20", frac = 1, reward = d.tiers[1].prem },
			{ title = "Chapter II · Lv 21-35", sub = "Active · 4/15", frac = 0.27, reward = d.tiers[2].prem },
			{ title = "Chapter III · Lv 36-50", sub = "Final Hero Reward", frac = 0, reward = d.tiers[6].prem },
		}
		local gap = 12
		local cw = math.floor((w - 28 - gap * 2) / 3)
		for i, chp in chapters do
			local col = Kit.rarity(theme, chp.reward.rarity)
			local card = Kit.panel(p, theme, { 14 + (i - 1) * (cw + gap), 12, cw, h - 24 }, { accent = col, glow = i == 2 })
			local ch = h - 24
			Kit.label(card, theme, chp.title, { 12, 12, cw - 24, 24 }, { size = 17, color = col })
			Kit.label(card, theme, chp.sub, { 12, 38, cw - 24, 20 }, { size = 13, color = theme.textMuted })
			Kit.itemTile(card, theme, chp.reward, { math.floor((cw - 110) / 2), 70, 110, 110 }, { showName = false })
			Kit.progress(card, theme, { 12, ch - 78, cw - 24, 18 }, chp.frac, col, `{math.round(chp.frac * 100)}%`, { textSize = 12 })
			Kit.button(card, theme, if i == 1 then "Claimed" elseif i == 2 then "View Tiers" else "Locked", if i == 2 then theme.buttons.cta else theme.buttons.secondary, { 12, ch - 50, cw - 24, 38 }, call(cb, "onClaimAll"), { textSize = 15, name = "ChapterBtn" .. i })
		end
		return
	end

	-- L1 / L2 / L3: horizontal Free (top) + Premium (bottom) columns
	local labelW = 86
	Kit.label(p, theme, "FREE", { 8, 50, labelW - 12, 24 }, { size = 15, x = "Center", color = theme.textMuted })
	Kit.label(p, theme, "PREMIUM", { 8, math.floor(h * 0.56), labelW - 12, 24 }, { size = 14, x = "Center", color = Kit.tok(theme, "currency") })
	Kit.list(p, theme, { labelW, 4, w - labelW - 6, h - 8 }, {
		horizontal = true,
		itemW = 122,
		gap = 8,
		count = #d.tiers,
		build = function(cell, i, cw, ch)
			local t = d.tiers[i]
			local col = Kit.panel(cell, theme, { 0, 0, cw, ch }, { accent = if t.current then Kit.accent(theme, "evolve") else nil, glow = t.current, name = "TierCol" .. i })
			Kit.pill(col, theme, t.lv, if t.current then Kit.accent(theme, "evolve") else theme.insetBg, { 8, 6, cw - 16, 22 }, { size = 12 })
			local tile = math.min(cw - 24, math.floor((ch - 78) / 2))
			local tx = math.floor((cw - tile) / 2)
			Kit.itemTile(col, theme, t.free, { tx, 34, tile, tile }, { showName = false })
			Kit.itemTile(col, theme, t.prem, { tx, 34 + tile + 12, tile, tile }, { showName = false })
			if t.ready then
				Kit.button(col, theme, "Claim", theme.buttons.primary, { 8, ch - 30, cw - 16, 24 }, call(cb, "onClaimTier", t), { textSize = 12, name = "Claim" })
			else
				Kit.label(col, theme, if t.current then "Next" else "Locked", { 8, ch - 28, cw - 16, 22 }, { size = 12, x = "Center", color = theme.textMuted })
			end
		end,
	})
end

function fill.actions(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	if h >= 160 and w >= 280 then
		-- L2 (310x168) / L3 (492x178) pass controls card
		local p = Kit.panel(zone, theme, { 0, 0, w, h }, { name = "PassControls" })
		Kit.section(p, theme, "Tier Boost & Rewards", { 12, 10, w - 24, 26 })
		local bw = math.floor((w - 34) / 2)
		Kit.button(p, theme, "+1 Level", theme.buttons.secondary, { 12, 46, bw, 44 }, call(cb, "onBuyLevels"), { textSize = 15, name = "Plus1" })
		Kit.button(p, theme, "+10 Levels", theme.buttons.accent, { 22 + bw, 46, bw, 44 }, call(cb, "onBuyLevels"), { textSize = 15, name = "Plus10" })
		Kit.button(p, theme, "Claim All", theme.buttons.primary, { 12, h - 58, w - 24, 46 }, call(cb, "onClaimAll"), { textSize = 18, name = "ClaimAll" })
	elseif h > w then
		-- L4 left column (300 x 304)
		local p = Kit.panel(zone, theme, { 0, 0, w, h }, { name = "PassActions" })
		Kit.section(p, theme, "Pass Actions", { 12, 10, w - 24, 26 })
		Kit.button(p, theme, "Unlock Premium", theme.buttons.cta, { 12, 50, w - 24, 52 }, call(cb, "onBuyPremium"), { textSize = 18, name = "BuyPremium" })
		Kit.button(p, theme, "+10 Levels", theme.buttons.accent, { 12, 114, w - 24, 48 }, call(cb, "onBuyLevels"), { textSize = 17, name = "BuyLevels" })
		Kit.button(p, theme, "Gift Pass", theme.buttons.secondary, { 12, 174, w - 24, 48 }, call(cb, "onGift"), { textSize = 17, name = "Gift" })
		Kit.button(p, theme, "Claim All", theme.buttons.primary, { 12, h - 62, w - 24, 50 }, call(cb, "onClaimAll"), { textSize = 19, name = "ClaimAll" })
	else
		local p = Kit.panel(zone, theme, { 0, 0, w, h }, { fill = "inset", name = "PassActionsBar" })
		local bh = math.min(46, h - 14)
		local y = math.floor((h - bh) / 2)
		if ctx.variant == "withLevel" then
			Kit.progress(p, theme, { 12, math.floor((h - 22) / 2), w - 420, 22 }, d.xpFrac, theme.buttons.cta, `Lv {d.level}/{d.maxLevel} · {d.xpText}`, { textSize = 12 })
			Kit.button(p, theme, "+10 Levels", theme.buttons.accent, { w - 392, y, 180, bh }, call(cb, "onBuyLevels"), { textSize = 16, name = "BuyLevels" })
			Kit.button(p, theme, "Claim All", theme.buttons.primary, { w - 200, y, 186, bh }, call(cb, "onClaimAll"), { textSize = 18, name = "ClaimAll" })
		else
			Kit.button(p, theme, "+1 Level", theme.buttons.secondary, { 12, y, 136, bh }, call(cb, "onBuyLevels"), { textSize = 16, name = "Plus1" })
			Kit.button(p, theme, "+10 Levels", theme.buttons.accent, { 158, y, 152, bh }, call(cb, "onBuyLevels"), { textSize = 16, name = "Plus10" })
			Kit.button(p, theme, "Claim All", theme.buttons.primary, { w - 210, y, 198, bh }, call(cb, "onClaimAll"), { textSize = 18, name = "ClaimAll" })
		end
	end
end

return Kit.definePage({
	key = "BattlePassPage",
	title = "Season Pass",
	accent = "evolve",
	defaults = DEFAULTS,
	fill = fill,
})
