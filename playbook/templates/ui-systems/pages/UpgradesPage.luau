-- UpgradesPage — stat upgrades + live Roblox Avatar trainer.
-- Layouts: LayoutCatalog UPGRADES (L1..L5). Ref 22 trainer + stat upgrade meters.
--   L1_RowsTrainerRight  Snipe For Packs: upgrade rows left, live avatar trainer right
--   L2_TrainerLeftCards  Untitled Anime Card Game: trainer left, tabbed upgrade cards right
--   L3_SkillTreeLanes    boost summary strip over 3 vertical skill lanes
--   L4_TopTrainerStrip   horizontal trainer banner over upgrade card grid
--   L5_CompactStatBoard  power summary left, upgrade rows + buy-amount bar right
-- callbacks: onClose, onUpgrade(u), onCategory(c), onSwitchNpc, onBuyAmount(m),
--            onBuyBest, onReset, mountViewport(viewport, kind, payload)
local Kit = require(script.Parent.Parent.TemplateKit)

local DEFAULTS = {
	title = "Upgrades",
	categories = { "Power", "Luck", "Economy", "Utility" },
	activeCategory = "Power",
	buyMult = "x1",
	trainer = { name = "Coach Kai", line = "PUSH YOUR LIMITS!", owned = "48,200", rightLabel = "Total Boost", restock = "+42% Power", restockFrac = 0.68 },
	upgrades = {
		{ name = "Big Hits", desc = "+10% base damage", level = 6, max = 10, bonus = "+60%", cost = "2,400", art = "star", rarity = "Legendary", lane = 1 },
		{ name = "Fast Hits", desc = "+5% attack speed", level = 4, max = 10, bonus = "+20%", cost = "1,800", art = "potion", rarity = "Epic", lane = 1 },
		{ name = "Super Luck", desc = "+15% rare odds", level = 3, max = 10, bonus = "+45%", cost = "3,500", art = "gem", rarity = "Mythic", lane = 2 },
		{ name = "Double Drop", desc = "Extra drop chance", level = 2, max = 5, bonus = "+20%", cost = "5,000", art = "chest", rarity = "Legendary", lane = 2 },
		{ name = "2x Coins", desc = "More coins per clear", level = 5, max = 10, bonus = "+50%", cost = "1,200", art = "coin", rarity = "Rare", lane = 3 },
		{ name = "Bag Space", desc = "+10 unit slots", level = 7, max = 10, bonus = "+70", cost = "900", art = "key", rarity = "Uncommon", lane = 3 },
	},
	kpis = {
		{ label = "Damage", value = "+60%", art = "star", rarity = "Legendary" },
		{ label = "Speed", value = "+20%", art = "potion", rarity = "Epic" },
		{ label = "Luck", value = "+45%", art = "gem", rarity = "Mythic" },
		{ label = "Coins", value = "+50%", art = "coin", rarity = "Rare" },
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

function fill.trainer(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	if w > h * 2 then
		-- L2 wide bottom trainer bar (964 x 134)
		local accent = Kit.accent(theme, "upgrades")
		local p = Kit.panel(zone, theme, { 0, 0, w, h }, { accent = accent, glow = true, clip = true, name = "TrainerBanner" })
		local av = h - 16
		Kit.viewport(p, theme, "avatar", { 12, 8, av, av }, accent, { name = "TrainerViewport", mount = cb.mountViewport, payload = d.trainer })
		local x = av + 24
		Kit.label(p, theme, d.trainer.name, { x, 10, 180, 28 }, { size = 22, name = "TrainerName" })
		Kit.speech(p, theme, d.trainer.line, { x, 42, 220, 44 })
		Kit.progress(p, theme, { x, h - 32, 340, 20 }, d.trainer.restockFrac, accent, `Total Boost · {d.trainer.restock}`, { textSize = 12 })
		Kit.wallet(p, theme, { w - 370, 12, 354, 40 }, { { art = "coin", value = d.trainer.owned }, { art = "star", value = "27/55 Lv" } })
		Kit.button(p, theme, "Switch Trainer", theme.buttons.cta, { w - 374, h - 54, 170, 42 }, call(cb, "onSwitchNpc"), { textSize = 15, name = "Switch" })
		Kit.button(p, theme, "Buy Best", theme.buttons.primary, { w - 190, h - 54, 174, 42 }, call(cb, "onBuyBest"), { textSize = 16, name = "BuyBest" })
	else
		Kit.npcStage(zone, theme, { 0, 0, w, h }, d.trainer, cb)
	end
end

function fill.tabs(zone, ctx)
	Kit.tabs(zone, ctx.theme, { 0, 0, ctx.w, ctx.h }, ctx.data.categories, ctx.data.activeCategory, { onSelect = ctx.cb.onCategory })
end

function fill.rows(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	local accent = Kit.accent(theme, "upgrades")

	if ctx.variant == "hex" then
		-- L3: connected honeycomb hexagon skill tree linking Power, Luck & Economy branches
		local colP = Kit.rarity(theme, "Legendary")
		local colL = Kit.rarity(theme, "Mythic")
		local colE = Kit.rarity(theme, "Rare")
		local nodes = {
			{ id = "core", q = 0, r = 0, name = "Core", art = "skill_crown_mastery", state = "unlocked", rank = "MAX", color = accent, keystone = true },
			{ id = "p1", q = -1, r = 0, name = "Big Hits", art = "skill_sword_strike", state = "unlocked", rank = "6/10", color = colP, selected = true },
			{ id = "p2", q = -2, r = 0, name = "Fast Hits", art = "skill_boots_haste", state = "available", rank = "4/10", color = colP },
			{ id = "p3", q = -2, r = 1, name = "Double Ult", art = "skill_vortex_ult", state = "locked", rank = "0/1", color = colP },
			{ id = "l1", q = 0, r = -1, name = "Super Luck", art = "skill_clover_luck", state = "unlocked", rank = "3/10", color = colL },
			{ id = "l2", q = 1, r = -1, name = "Double Drop", art = "skill_chest_loot", state = "available", rank = "2/5", color = colL },
			{ id = "l3", q = 2, r = -1, name = "Focus", art = "skill_crystal_focus", state = "locked", rank = "0/1", color = colL },
			{ id = "e1", q = 1, r = 0, name = "2x Coins", art = "skill_magnet_coins", state = "unlocked", rank = "5/10", color = colE },
			{ id = "e2", q = 2, r = 0, name = "Vitality", art = "skill_heart_vitality", state = "available", rank = "7/10", color = colE },
			{ id = "e3", q = 1, r = 1, name = "Aegis", art = "skill_shield_aegis", state = "locked", rank = "0/3", color = colE },
		}
		local edges = {
			{ "core", "p1" }, { "p1", "p2" }, { "p2", "p3" },
			{ "core", "l1" }, { "l1", "l2" }, { "l2", "l3" },
			{ "core", "e1" }, { "e1", "e2" }, { "e1", "e3" },
			{ "l2", "e1" },
		}
		Kit.hexSkillTree(zone, theme, { 0, 0, w, h }, {
			nodes = nodes,
			edges = edges,
			orientation = "pointy",
			maxRadius = 52,
			onSelect = cb.onUpgrade,
		})
		return
	end

	if ctx.variant == "cards" then
		-- L2: grid of upgrade cards filling vertical space cleanly
		local well = Kit.panel(zone, theme, { 0, 0, w, h }, { fill = "inset", name = "UpgradeGridWell" })
		local cellH = math.max(138, math.floor((h - 24 - 12) / 2))
		Kit.grid(well, theme, { 0, 0, w, h }, {
			minW = if w >= 800 then 280 else 270,
			cellH = cellH,
			gap = 12,
			count = #d.upgrades,
			build = function(cell, i, cw, ch)
				local u = d.upgrades[i]
				local col = Kit.rarity(theme, u.rarity)
				local card = Kit.panel(cell, theme, { 0, 0, cw, ch }, { accent = col, name = "UpgradeCard" })
				Kit.itemTile(card, theme, { art = u.art, rarity = u.rarity }, { 12, 10, 56, 56 }, { showName = false })
				Kit.label(card, theme, u.name, { 78, 10, cw - 148, 24 }, { size = 17, name = "Name" })
				Kit.pill(card, theme, u.bonus, Kit.tok(theme, "positive"), { cw - 68, 10, 56, 22 }, { size = 12, name = "Bonus" })
				Kit.label(card, theme, u.desc, { 78, 36, cw - 90, 20 }, { size = 12, font = "medium", color = theme.textMuted })
				Kit.progress(card, theme, { 12, ch - 68, cw - 24, 16 }, u.level / u.max, col, `Lv {u.level}/{u.max}`, { textSize = 12 })
				Kit.button(card, theme, u.cost, theme.buttons.primary, { 12, ch - 46, cw - 24, 36 }, call(cb, "onUpgrade", u), { icon = "coin", textSize = 15, name = "Buy" })
			end,
		})
		return
	end

	-- L1 / L4 / L5: vertical upgrade rows with clean 10px rhythm & button inset
	local well = Kit.panel(zone, theme, { 0, 0, w, h }, { fill = "inset", name = "UpgradeListWell" })
	local visRows = if h >= 480 then 6 elseif h >= 380 then 5 else 4
	local itemH = math.max(70, math.floor((h - 20 - (visRows - 1) * 10) / visRows))
	Kit.list(well, theme, { 0, 0, w, h }, {
		itemH = itemH,
		gap = 10,
		count = #d.upgrades,
		build = function(cell, i, cw, ch)
			local u = d.upgrades[i]
			local col = Kit.rarity(theme, u.rarity)
			local row = Kit.panel(cell, theme, { 0, 0, cw, ch }, { accent = col, name = "UpgradeRow" })
			Kit.itemTile(row, theme, { art = u.art, rarity = u.rarity }, { 10, 8, ch - 16, ch - 16 }, { showName = false })
			local x = ch + 6
			local btnW = 138
			local midW = cw - x - btnW - 22
			Kit.label(row, theme, `{u.name}  ({u.bonus})`, { x, 8, midW, 22 }, { size = 17, name = "Name" })
			Kit.label(row, theme, u.desc, { x, 30, midW, 16 }, { size = 12, font = "medium", color = theme.textMuted })
			Kit.progress(row, theme, { x, ch - 22, midW, 14 }, u.level / u.max, accent, `Lv {u.level}/{u.max}`, { textSize = 12 })
			local bh = math.min(44, ch - 16)
			Kit.button(row, theme, u.cost, theme.buttons.primary, { cw - btnW - 12, math.floor((ch - bh) / 2), btnW, bh }, call(cb, "onUpgrade", u), { icon = "coin", textSize = 16, name = "Buy" })
		end,
	})
end

function fill.summary(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	local accent = Kit.accent(theme, "upgrades")
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { accent = accent, name = "BoostSummary" })
	if w > h * 2 then
		local n = #d.kpis
		local gap = 10
		local cw = math.floor((w - 24 - (n - 1) * gap) / n)
		for i, k in d.kpis do
			local col = Kit.rarity(theme, k.rarity)
			local box = Kit.panel(p, theme, { 12 + (i - 1) * (cw + gap), 12, cw, h - 24 }, { fill = "inset", accent = col, name = "Kpi" .. i })
			Kit.art(box, theme, k.art, { 10, 10, h - 44, h - 44 }, col)
			Kit.label(box, theme, k.label, { h - 24, 10, cw - h + 14, 20 }, { size = 13, color = theme.textMuted })
			Kit.label(box, theme, k.value, { h - 24, 30, cw - h + 14, 26 }, { size = 20, color = col })
		end
	else
		Kit.section(p, theme, "Total Boosts", { 12, 10, w - 24, 28 })
		Kit.art(p, theme, "trophy", { math.floor((w - 110) / 2), 48, 110, 110 }, accent, { name = "MasteryIcon" })
		Kit.label(p, theme, d.trainer.restock, { 12, 166, w - 24, 30 }, { size = 24, color = Kit.tok(theme, "positive"), x = "Center" })
		local y = 206
		for i, k in d.kpis do
			Kit.statRow(p, theme, { 12, y + (i - 1) * 44, w - 24, 38 }, { label = k.label, value = k.value, icon = k.art, color = Kit.rarity(theme, k.rarity) })
		end
		Kit.button(p, theme, "Reset Tree", theme.buttons.secondary, { 12, h - 54, w - 24, 44 }, call(cb, "onReset"), { textSize = 16, name = "Reset" })
	end
end

function fill.buybar(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { fill = "inset", name = "BuyBar" })
	Kit.label(p, theme, "Buy Amount", { 14, 0, 108, h }, { size = 15, color = theme.textMuted })
	local mults = { "x1", "x5", "x10", "MAX" }
	Kit.tabs(p, theme, { 126, math.floor((h - 44) / 2), 340, 44 }, mults, d.buyMult, { onSelect = cb.onBuyAmount, textSize = 15 })
	Kit.button(p, theme, "Buy Best", theme.buttons.cta, { w - 204, math.floor((h - 52) / 2), 192, 52 }, call(cb, "onBuyBest"), { textSize = 18, name = "BuyBest" })
end

return Kit.definePage({
	key = "UpgradesPage",
	title = "Upgrades",
	accent = "upgrades",
	defaults = DEFAULTS,
	fill = fill,
})
