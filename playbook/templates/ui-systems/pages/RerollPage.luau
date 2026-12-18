-- RerollPage — trait reroll & stat rank reroll with contextual crystal deals.
-- Layouts: LayoutCatalog REROLL (L1..L5). Refs 12, 14.
--   L1_DealRailStageIndex   Snipe For Packs: crystal deals / crystal->unit stage / trait index
--   L2_StageLeftStatsRight  Untitled Anime Card Game: unit stage left, stat grade bars + reroll right
--   L3_TopUnitBottomIndex   wide crystal->unit stage over searchable trait card grid
--   L4_CompareStoredActive  unit left, Stored vs Active trait cards + swap/reroll bar
--   L5_StatsRankBoard       wide stat potential board left, unit stage + deals right
-- callbacks: onClose, onReroll, onSwapTrait, onSelectUnit, onToggleLock(stat), onBuyDeal(d)
local Kit = require(script.Parent.Parent.TemplateKit)

local DEFAULTS = {
	title = "Trait Reroll",
	crystals = "309/1",
	unit = { name = "Ember Drake", rarity = "Mythic", art = "unit" },
	activeTrait = { name = "Paladin", rarity = "Mythic", pct = "0.2%", desc = "+125% Damage · +10% Range" },
	storedTrait = { name = "Jackpot", rarity = "Legendary", pct = "0.3%", desc = "+40% Coins · -25% Cost" },
	deals = {
		{ tag = "Best Deal!", amount = "+50 Shards", bonus = "65% MORE!", price = "R$ 399", art = "crystal" },
		{ tag = "Most Bought!", amount = "+100 Shards", bonus = "86% MORE!", price = "R$ 699", art = "crystal" },
		{ tag = "Best Value!", amount = "+200 Shards", bonus = "148% MORE!", price = "R$ 999", art = "chest" },
	},
	traits = {
		{ name = "Miracle", rarity = "Secret", pct = "0.1%", desc = "+300% Damage" },
		{ name = "Paladin", rarity = "Mythic", pct = "0.2%", desc = "+125% DMG · +10% RNG" },
		{ name = "Jackpot", rarity = "Legendary", pct = "0.3%", desc = "+40% Coins" },
		{ name = "Demon", rarity = "Epic", pct = "0.8%", desc = "+50% Damage" },
		{ name = "Swift", rarity = "Rare", pct = "4.0%", desc = "-15% Cooldown" },
	},
	stats = {
		{ label = "Damage", grade = "SS", value = "+21.4%", frac = 0.86, rarity = "Mythic", locked = true, icon = "star" },
		{ label = "Speed", grade = "S+", value = "-11.2%", frac = 0.74, rarity = "Legendary", locked = false, icon = "potion" },
		{ label = "Range", grade = "S", value = "+14.0%", frac = 0.68, rarity = "Epic", locked = false, icon = "key" },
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

function fill.deals(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local count = if ctx.h >= 340 then 3 else 1
	local slot = math.floor(ctx.h / count)
	for i = 1, count do
		local deal = d.deals[i]
		Kit.dealCard(zone, theme, deal, { 0, (i - 1) * slot + 14, ctx.w, slot - 18 }, call(cb, "onBuyDeal", deal))
	end
end

function fill.stage(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	local accent = Kit.accent(theme, "evolve")
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { accent = accent, glow = true, clip = true, name = "RerollStage" })
	local withReroll = ctx.variant == "withReroll"

	if w >= 720 and h <= 280 then
		-- L3 wide top stage (964 x 250)
		Kit.itemTile(p, theme, { name = "Crystals", art = "crystal", rarity = "Rare", countText = d.crystals }, { 26, 46, 150, 156 }, { name = "CrystalSlot" })
		Kit.label(p, theme, ">>", { 188, 100, 40, 48 }, { size = 28, x = "Center", color = Kit.tok(theme, "currency") })
		local col = Kit.rarity(theme, d.unit.rarity)
		local uBox = Kit.panel(p, theme, { 240, 26, 190, 198 }, { fill = "inset", accent = col, glow = true, name = "UnitSlot" })
		Kit.viewport(uBox, theme, d.unit.art, { 10, 10, 170, 146 }, col, { mount = cb.mountViewport, payload = d.unit })
		Kit.label(uBox, theme, d.unit.name, { 8, 162, 174, 26 }, { size = 16, x = "Center" })
		Kit.label(p, theme, "Active: " .. d.activeTrait.name, { 456, 36, 260, 28 }, { size = 22, color = Kit.rarity(theme, d.activeTrait.rarity) })
		Kit.label(p, theme, d.activeTrait.desc, { 456, 70, 260, 24 }, { size = 14, color = theme.textMuted })
		Kit.label(p, theme, "Stored: " .. d.storedTrait.name, { 456, 108, 260, 24 }, { size = 16, color = Kit.rarity(theme, d.storedTrait.rarity) })
		Kit.button(p, theme, "Swap", theme.buttons.accent, { 456, 150, 140, 46 }, call(cb, "onSwapTrait"), { textSize = 18, name = "Swap" })
		Kit.button(p, theme, "Reroll", theme.buttons.primary, { w - 210, math.floor((h - 62) / 2), 186, 62 }, call(cb, "onReroll"), { icon = "crystal", textSize = 22, name = "Reroll" })
	elseif w >= 420 then
		-- L1 (470x516) & L2 (520x516)
		Kit.pill(p, theme, "Active: " .. d.activeTrait.name, Kit.rarity(theme, d.activeTrait.rarity), { 14, 14, 190, 30 }, { size = 15 })
		Kit.button(p, theme, "Swap", theme.buttons.accent, { w - 114, 12, 100, 34 }, call(cb, "onSwapTrait"), { textSize = 15, name = "Swap" })
		local box = math.min(180, math.floor((w - 86) / 2))
		local cy = if withReroll then 116 else 136
		Kit.itemTile(p, theme, { name = "Trait Crystals", art = "crystal", rarity = "Rare", countText = d.crystals }, { 18, cy, box, box }, { name = "CrystalSlot" })
		Kit.label(p, theme, ">>", { 18 + box + 6, cy + math.floor((box - 40) / 2), w - 36 - box * 2 - 12, 40 }, { size = 28, x = "Center", color = Kit.tok(theme, "currency") })
		local col = Kit.rarity(theme, d.unit.rarity)
		local uBox = Kit.panel(p, theme, { w - box - 18, cy, box, box }, { fill = "inset", accent = col, glow = true, name = "UnitSlot" })
		Kit.viewport(uBox, theme, d.unit.art, { 8, 8, box - 16, box - 42 }, col, { mount = cb.mountViewport, payload = d.unit })
		Kit.label(uBox, theme, d.unit.name, { 6, box - 30, box - 12, 24 }, { size = 15, x = "Center" })
		Kit.label(p, theme, d.activeTrait.desc, { 16, cy + box + 16, w - 32, 26 }, { size = 15, color = theme.textMuted, x = "Center" })
		if withReroll then
			Kit.button(p, theme, "Reroll", theme.buttons.accent, { math.floor((w - 210) / 2), h - 68, 210, 54 }, call(cb, "onReroll"), { icon = "crystal", textSize = 22, name = "Reroll" })
		else
			Kit.button(p, theme, "Change Unit", theme.buttons.secondary, { math.floor((w - 200) / 2), h - 64, 200, 48 }, call(cb, "onSelectUnit"), { textSize = 17, name = "ChangeUnit" })
		end
	else
		-- compact L4 (300x516) / L5 (352x320)
		local col = Kit.rarity(theme, d.unit.rarity)
		Kit.label(p, theme, d.unit.name, { 12, 10, w - 24, 26 }, { size = 20, x = "Center" })
		local vpH = h - (if withReroll then 116 else 104)
		Kit.viewport(p, theme, d.unit.art, { 14, 42, w - 28, vpH }, col, { mount = cb.mountViewport, payload = d.unit })
		if withReroll then
			Kit.button(p, theme, "Reroll", theme.buttons.accent, { 14, h - 60, w - 28, 48 }, call(cb, "onReroll"), { icon = "crystal", textSize = 20, name = "Reroll" })
		else
			Kit.button(p, theme, "Change Unit", theme.buttons.secondary, { 14, h - 56, w - 28, 44 }, call(cb, "onSelectUnit"), { textSize = 16, name = "ChangeUnit" })
		end
	end
end

function fill.traits(zone, ctx)
	local theme, d = ctx.theme, ctx.data
	local w, h = ctx.w, ctx.h
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { name = "TraitIndex" })
	Kit.section(p, theme, "Trait Index", { 12, 8, w - 24, 26 })
	if w >= 600 then
		-- L3 bottom grid
		Kit.grid(p, theme, { 4, 38, w - 8, h - 42 }, {
			minW = 175,
			cellH = 96,
			gap = 8,
			count = #d.traits,
			build = function(cell, i, cw, ch)
				local t = d.traits[i]
				local col = Kit.rarity(theme, t.rarity)
				local card = Kit.panel(cell, theme, { 0, 0, cw, ch }, { fill = "inset", accent = col })
				Kit.label(card, theme, t.name, { 10, 8, cw - 68, 24 }, { size = 16, color = col })
				Kit.pill(card, theme, t.pct, col, { cw - 58, 8, 50, 22 }, { size = 12 })
				Kit.label(card, theme, t.desc, { 10, 38, cw - 20, 44 }, { size = 12, font = "medium", color = theme.textMuted, wrap = true })
			end,
		})
	else
		Kit.list(p, theme, { 4, 38, w - 8, h - 42 }, {
			itemH = 82,
			gap = 8,
			count = #d.traits,
			build = function(cell, i, cw, ch)
				local t = d.traits[i]
				local col = Kit.rarity(theme, t.rarity)
				local row = Kit.panel(cell, theme, { 0, 0, cw, ch }, { fill = "inset", accent = col })
				Kit.label(row, theme, t.name, { 10, 8, cw - 68, 24 }, { size = 16, color = col })
				Kit.pill(row, theme, t.pct, col, { cw - 58, 8, 50, 22 }, { size = 12 })
				Kit.label(row, theme, t.desc, { 10, 36, cw - 20, 38 }, { size = 12, font = "medium", color = theme.textMuted, wrap = true })
			end,
		})
	end
end

function fill.stats(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { name = "StatRanks" })
	Kit.section(p, theme, "Stat Potentials", { 14, 10, w - 28, 26 })
	local rowH = math.min(96, math.floor((h - 56 - (#d.stats - 1) * 10) / #d.stats))
	for i, s in d.stats do
		local col = Kit.rarity(theme, s.rarity)
		local y = 46 + (i - 1) * (rowH + 10)
		local card = Kit.panel(p, theme, { 12, y, w - 24, rowH }, { fill = "inset", accent = col, name = "Stat" .. i })
		local cw = w - 24
		Kit.pill(card, theme, s.grade, col, { 10, math.floor((rowH - 42) / 2), 48, 42 }, { size = 18 })
		Kit.label(card, theme, s.label, { 68, 10, cw - 178, 24 }, { size = 17 })
		Kit.label(card, theme, s.value, { cw - 168, 10, 86, 24 }, { size = 16, color = col, x = "Right" })
		Kit.progress(card, theme, { 68, rowH - 30, cw - 156, 18 }, s.frac, col)
		Kit.button(card, theme, if s.locked then "Lock" else "Free", if s.locked then theme.buttons.cta else theme.buttons.secondary, { cw - 80, math.floor((rowH - 38) / 2), 70, 38 }, call(cb, "onToggleLock", s), { textSize = 14, name = "Lock" .. i })
	end
end

function fill.traitCard(zone, ctx)
	local theme, d = ctx.theme, ctx.data
	local stored = ctx.variant == "stored"
	local t = if stored then d.storedTrait else d.activeTrait
	local col = Kit.rarity(theme, t.rarity)
	local w, h = ctx.w, ctx.h
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { accent = col, glow = not stored, name = if stored then "StoredTrait" else "ActiveTrait" })
	Kit.pill(p, theme, if stored then "STORED" else "ACTIVE", if stored then theme.buttons.secondary else Kit.tok(theme, "positive"), { 14, 14, 104, 26 }, { size = 13 })
	Kit.pill(p, theme, t.pct, col, { w - 74, 14, 60, 26 }, { size = 13 })
	Kit.art(p, theme, "crystal", { math.floor((w - 130) / 2), 62, 130, 130 }, col)
	Kit.label(p, theme, t.name, { 14, 210, w - 28, 34 }, { size = 28, x = "Center", color = col })
	Kit.label(p, theme, t.rarity, { 14, 246, w - 28, 22 }, { size = 15, x = "Center", color = theme.textMuted })
	Kit.label(p, theme, t.desc, { 18, 282, w - 36, 70 }, { size = 16, x = "Center", wrap = true })
end

function fill.actions(zone, ctx)
	local theme, cb = ctx.theme, ctx.cb
	local w, h = ctx.w, ctx.h
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { name = "RerollActions" })
	local gap = 12
	local bw = math.floor((w - 28 - gap) / 2)
	local bh = math.min(58, h - 24)
	local y = math.floor((h - bh) / 2)
	Kit.button(p, theme, "Swap Trait", theme.buttons.secondary, { 14, y, bw, bh }, call(cb, "onSwapTrait"), { textSize = 18, name = "Swap" })
	Kit.button(p, theme, "Reroll", theme.buttons.primary, { 14 + bw + gap, y, bw, bh }, call(cb, "onReroll"), { icon = "crystal", textSize = 20, name = "Reroll" })
end

return Kit.definePage({
	key = "RerollPage",
	title = "Trait Reroll",
	accent = "evolve",
	defaults = DEFAULTS,
	fill = fill,
})
