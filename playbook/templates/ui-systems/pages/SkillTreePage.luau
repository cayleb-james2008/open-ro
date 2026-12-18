-- SkillTreePage — Connected Hexagon Skill Tree (5 non-mirrored layouts L1..L5).
-- Owner directive (2026-12-17): honeycomb-connected hexagon nodes with lit/unlit energy bridges.
--   L1_RadialHoneycombInspector  Snipe For Packs: 6-direction radial honeycomb web + right inspector
--   L2_TopBranchesHexBoard       Untitled Anime Card Game: top branch KPIs + wide hex board + bottom action bar
--   L3_LeftTabsHexCanvas         left tree tabs + large connected hex canvas + compact right detail & bonuses
--   L4_DualWingHexKeystone       twin offense/utility hex wings converging on central keystone + bottom drawer
--   L5_TieredHexProgression      left master bonuses & preview + ascending left-to-right hex tier columns
-- callbacks: onClose, onSelectNode(n), onUnlock(n), onResetTree, onSelectTree(name)
local Kit = require(script.Parent.Parent.TemplateKit)

local rgb = Color3.fromRGB
local COL_OFF = rgb(255, 114, 72)
local COL_UTL = rgb(62, 198, 255)
local COL_MST = rgb(255, 196, 56)

local DEFAULTS = {
	title = "Skill Tree",
	points = "14 Skill Pts",
	activeTree = "Core Tree",
	trees = { "Core Tree", "Awakening", "Raid Path", "Luck Tree" },
	branches = {
		{ name = "Offense", have = 5, max = 8, bonus = "+45% DMG", art = "star", color = COL_OFF },
		{ name = "Utility", have = 3, max = 6, bonus = "+25% Speed", art = "potion", color = COL_UTL },
		{ name = "Mastery", have = 2, max = 5, bonus = "+30% Luck", art = "trophy", color = COL_MST },
	},
	selected = {
		id = "off2",
		name = "Big Hits II",
		branch = "Offense Branch",
		rarity = "Legendary",
		art = "skill_sword_strike",
		rank = "2/3",
		desc = "Boosts all base attack hits by +15% per rank.",
		cost = "2 Skill Pts",
		stats = {
			{ label = "Damage", before = "+30%", after = "+45%", delta = "+15%", icon = "skill_sword_strike" },
			{ label = "Crit", before = "+8%", after = "+12%", delta = "+4%", icon = "skill_crit_eye" },
		},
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

local function graphFor(variant: string?): ({ any }, { { string } }, string)
	if variant == "wide" then
		-- L2 wide horizontal connected polygon web (13 nodes, 13 unique skill_* icons)
		return {
			{ id = "root", q = 0, r = 0, name = "Core", art = "skill_crown_mastery", state = "unlocked", rank = "MAX", color = COL_MST, keystone = true },
			{ id = "o1", q = 1, r = -1, name = "Big Hits", art = "skill_sword_strike", state = "unlocked", rank = "3/3", color = COL_OFF },
			{ id = "o2", q = 2, r = -1, name = "Crit Eye", art = "skill_crit_eye", state = "available", rank = "2/3", color = COL_OFF, selected = true },
			{ id = "o3", q = 3, r = -2, name = "Flame Burst", art = "skill_flame_burst", state = "locked", rank = "0/1", color = COL_OFF },
			{ id = "m1", q = 1, r = 0, name = "Vitality", art = "skill_heart_vitality", state = "unlocked", rank = "2/2", color = COL_MST },
			{ id = "m2", q = 2, r = 0, name = "2x Coins", art = "skill_magnet_coins", state = "unlocked", rank = "3/3", color = COL_MST },
			{ id = "m3", q = 3, r = -1, name = "Ult Vortex", art = "skill_vortex_ult", state = "locked", rank = "0/1", color = COL_MST, keystone = true },
			{ id = "u1", q = 0, r = 1, name = "Fast Hits", art = "skill_boots_haste", state = "unlocked", rank = "3/3", color = COL_UTL },
			{ id = "u2", q = 1, r = 1, name = "Super Luck", art = "skill_clover_luck", state = "available", rank = "1/3", color = COL_UTL },
			{ id = "u3", q = 2, r = 1, name = "Loot Pouch", art = "skill_chest_loot", state = "locked", rank = "0/2", color = COL_UTL },
			{ id = "l1", q = -1, r = 0, name = "Focus", art = "skill_crystal_focus", state = "unlocked", rank = "2/2", color = COL_UTL },
			{ id = "l2", q = -2, r = 1, name = "Cooldown", art = "skill_hourglass_cd", state = "available", rank = "0/3", color = COL_UTL },
			{ id = "l3", q = -1, r = 1, name = "Aegis", art = "skill_shield_aegis", state = "unlocked", rank = "1/1", color = COL_OFF },
		}, {
			{ "root", "o1" }, { "o1", "o2" }, { "o2", "o3" },
			{ "root", "m1" }, { "m1", "m2" }, { "m2", "m3" }, { "o2", "m3" },
			{ "root", "u1" }, { "u1", "u2" }, { "u2", "u3" }, { "m2", "u3" },
			{ "root", "l1" }, { "l1", "l2" }, { "l1", "l3" }, { "l3", "u1" },
		}, "flat"
	elseif variant == "dualwing" then
		-- L4 twin wings converging on central Keystone (13 nodes, 13 unique skill_* icons)
		return {
			{ id = "key", q = 0, r = 0, name = "Keystone", art = "skill_crown_mastery", state = "available", rank = "0/1", color = COL_MST, keystone = true, selected = true },
			-- Left Offense Wing
			{ id = "lo1", q = -1, r = 0, name = "Fury", art = "skill_sword_strike", state = "unlocked", rank = "3/3", color = COL_OFF },
			{ id = "lo2", q = -1, r = 1, name = "Flame", art = "skill_flame_burst", state = "unlocked", rank = "2/2", color = COL_OFF },
			{ id = "lo3", q = -2, r = 0, name = "Crit", art = "skill_crit_eye", state = "unlocked", rank = "3/3", color = COL_OFF },
			{ id = "lo4", q = -2, r = 1, name = "Storm", art = "skill_lightning_bolt", state = "unlocked", rank = "2/2", color = COL_OFF },
			{ id = "lo5", q = -3, r = 1, name = "Vortex", art = "skill_vortex_ult", state = "unlocked", rank = "MAX", color = COL_OFF },
			-- Right Utility Wing
			{ id = "ru1", q = 1, r = -1, name = "Haste", art = "skill_boots_haste", state = "unlocked", rank = "3/3", color = COL_UTL },
			{ id = "ru2", q = 1, r = 0, name = "Fortune", art = "skill_magnet_coins", state = "unlocked", rank = "2/2", color = COL_UTL },
			{ id = "ru3", q = 2, r = -1, name = "Luck", art = "skill_clover_luck", state = "unlocked", rank = "2/3", color = COL_UTL },
			{ id = "ru4", q = 2, r = 0, name = "Loot", art = "skill_chest_loot", state = "available", rank = "1/3", color = COL_UTL },
			{ id = "ru5", q = 3, r = -1, name = "Time", art = "skill_hourglass_cd", state = "locked", rank = "0/1", color = COL_UTL },
			-- Top/Bottom Mastery bridges
			{ id = "tm", q = 0, r = -1, name = "Vitality", art = "skill_heart_vitality", state = "locked", rank = "0/2", color = COL_MST },
			{ id = "bm", q = 0, r = 1, name = "Aegis", art = "skill_shield_aegis", state = "locked", rank = "0/2", color = COL_MST },
		}, {
			{ "lo5", "lo3" }, { "lo5", "lo4" }, { "lo3", "lo1" }, { "lo4", "lo2" }, { "lo1", "lo2" },
			{ "lo1", "key" }, { "lo2", "key" },
			{ "key", "ru1" }, { "key", "ru2" }, { "ru1", "ru2" }, { "ru1", "ru3" }, { "ru2", "ru4" }, { "ru3", "ru5" }, { "ru4", "ru5" },
			{ "key", "tm" }, { "key", "bm" },
		}, "flat"
	elseif variant == "tiered" then
		-- L5 ascending left-to-right tiers (9 nodes, 9 unique skill_* icons)
		return {
			{ id = "t1a", q = 0, r = 0, name = "Vitality", art = "skill_heart_vitality", state = "unlocked", rank = "MAX", color = COL_MST },
			{ id = "t1b", q = 0, r = 1, name = "Coins", art = "skill_magnet_coins", state = "unlocked", rank = "3/3", color = COL_UTL },
			{ id = "t2a", q = 1, r = -1, name = "Big Hits", art = "skill_sword_strike", state = "unlocked", rank = "3/3", color = COL_OFF },
			{ id = "t2b", q = 1, r = 0, name = "Focus", art = "skill_crystal_focus", state = "unlocked", rank = "2/2", color = COL_MST },
			{ id = "t2c", q = 1, r = 1, name = "Speed", art = "skill_boots_haste", state = "available", rank = "1/3", color = COL_UTL },
			{ id = "t3a", q = 2, r = -1, name = "Flame Burst", art = "skill_flame_burst", state = "available", rank = "2/3", color = COL_OFF, selected = true },
			{ id = "t3b", q = 2, r = 0, name = "Lucky", art = "skill_clover_luck", state = "locked", rank = "0/3", color = COL_MST },
			{ id = "t3c", q = 2, r = 1, name = "Drops", art = "skill_chest_loot", state = "locked", rank = "0/2", color = COL_UTL },
			{ id = "t4a", q = 3, r = -1, name = "Apex", art = "skill_crown_mastery", state = "locked", rank = "0/1", color = COL_MST, keystone = true },
		}, {
			{ "t1a", "t2a" }, { "t1a", "t2b" }, { "t1b", "t2b" }, { "t1b", "t2c" },
			{ "t2a", "t3a" }, { "t2b", "t3a" }, { "t2b", "t3b" }, { "t2c", "t3b" }, { "t2c", "t3c" },
			{ "t3a", "t4a" }, { "t3b", "t4a" },
		}, "flat"
	elseif variant == "vertical" then
		-- L3 vertical honeycomb tree (9 nodes, 9 unique skill_* icons)
		return {
			{ id = "c0", q = 0, r = 0, name = "Core", art = "skill_crown_mastery", state = "unlocked", rank = "MAX", color = COL_MST, keystone = true },
			{ id = "n1", q = 0, r = -1, name = "Big Hits", art = "skill_sword_strike", state = "unlocked", rank = "3/3", color = COL_OFF },
			{ id = "n2", q = 1, r = -1, name = "Crit", art = "skill_crit_eye", state = "available", rank = "2/3", color = COL_OFF, selected = true },
			{ id = "n3", q = -1, r = 0, name = "Speed", art = "skill_boots_haste", state = "unlocked", rank = "3/3", color = COL_UTL },
			{ id = "n4", q = 1, r = 0, name = "Coins", art = "skill_magnet_coins", state = "unlocked", rank = "2/3", color = COL_MST },
			{ id = "n5", q = -1, r = 1, name = "Luck", art = "skill_clover_luck", state = "available", rank = "1/3", color = COL_UTL },
			{ id = "n6", q = 0, r = 1, name = "Aegis", art = "skill_shield_aegis", state = "locked", rank = "0/2", color = COL_UTL },
			{ id = "n7", q = 1, r = -2, name = "Double Ult", art = "skill_vortex_ult", state = "locked", rank = "0/1", color = COL_OFF },
			{ id = "n8", q = -1, r = 2, name = "Jackpot", art = "skill_chest_loot", state = "locked", rank = "0/1", color = COL_MST },
		}, {
			{ "c0", "n1" }, { "c0", "n2" }, { "c0", "n3" }, { "c0", "n4" }, { "c0", "n5" }, { "c0", "n6" },
			{ "n1", "n7" }, { "n2", "n7" }, { "n5", "n8" }, { "n6", "n8" },
		}, "pointy"
	else
		-- L1 center-radiating 6-direction honeycomb web (13 nodes, 13 unique skill_* icons)
		return {
			{ id = "c", q = 0, r = 0, name = "Core", art = "skill_crown_mastery", state = "unlocked", rank = "MAX", color = COL_MST, keystone = true },
			{ id = "r1", q = 1, r = 0, name = "Big Hits", art = "skill_sword_strike", state = "unlocked", rank = "3/3", color = COL_OFF },
			{ id = "r2", q = 1, r = -1, name = "Crit", art = "skill_crit_eye", state = "unlocked", rank = "2/3", color = COL_OFF },
			{ id = "r3", q = 0, r = -1, name = "Focus", art = "skill_crystal_focus", state = "unlocked", rank = "2/2", color = COL_MST },
			{ id = "r4", q = -1, r = 0, name = "Fast Hits", art = "skill_boots_haste", state = "unlocked", rank = "3/3", color = COL_UTL },
			{ id = "r5", q = -1, r = 1, name = "2x Coins", art = "skill_magnet_coins", state = "available", rank = "1/3", color = COL_UTL },
			{ id = "r6", q = 0, r = 1, name = "Shield", art = "skill_shield_aegis", state = "available", rank = "0/2", color = COL_MST },
			{ id = "o1", q = 2, r = 0, name = "Flame Burst", art = "skill_flame_burst", state = "available", rank = "2/3", color = COL_OFF, selected = true },
			{ id = "o2", q = 2, r = -2, name = "Overdrive", art = "skill_lightning_bolt", state = "locked", rank = "0/1", color = COL_OFF },
			{ id = "o3", q = 0, r = -2, name = "Vitality", art = "skill_heart_vitality", state = "locked", rank = "0/2", color = COL_MST },
			{ id = "o4", q = -2, r = 0, name = "Cooldown", art = "skill_hourglass_cd", state = "locked", rank = "0/3", color = COL_UTL },
			{ id = "o5", q = -2, r = 2, name = "Super Luck", art = "skill_clover_luck", state = "locked", rank = "0/1", color = COL_UTL },
			{ id = "o6", q = 0, r = 2, name = "Treasure", art = "skill_chest_loot", state = "locked", rank = "0/1", color = COL_MST },
		}, {
			{ "c", "r1" }, { "c", "r2" }, { "c", "r3" }, { "c", "r4" }, { "c", "r5" }, { "c", "r6" },
			{ "r1", "r2" }, { "r3", "r4" }, { "r5", "r6" },
			{ "r1", "o1" }, { "r2", "o2" }, { "r3", "o3" }, { "r4", "o4" }, { "r5", "o5" }, { "r6", "o6" },
		}, "pointy"
	end
end

local fill = {}

function fill.canvas(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local nodes, edges, orient = graphFor(ctx.variant)
	local tree = Kit.hexSkillTree(zone, theme, { 0, 0, ctx.w, ctx.h }, {
		nodes = nodes,
		edges = edges,
		orientation = orient,
		maxRadius = if ctx.variant == "wide" or ctx.variant == "dualwing" then 42 else 46,
		onSelect = cb.onSelectNode,
	})
	Kit.pill(tree, theme, d.points, Kit.tok(theme, "currency"), { 12, 10, 126, 26 }, {
		size = 13,
		textColor = theme.strokeDark,
		textStroke = false,
		z = 12,
		name = "PointsBadge",
	})
end

function fill.inspector(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local s = d.selected
	local w, h = ctx.w, ctx.h
	local col = Kit.rarity(theme, s.rarity)
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { accent = col, glow = true, name = "NodeInspector" })

	if w > h * 2.5 then
		-- L4 bottom horizontal inspector drawer (964 x 160)
		local hexD = h - 28
		local socket = Kit.imagePiece(p, theme, "ImageLabel", theme.hexNode or "t1_hex_node", { 14, 14, hexD, hexD }, { Name = "PreviewHex", ZIndex = 6 })
		socket.ScaleType = Enum.ScaleType.Fit
		Kit.art(socket, theme, s.art, { math.floor(hexD * 0.25), math.floor(hexD * 0.25), math.floor(hexD * 0.5), math.floor(hexD * 0.5) }, col, { z = 7 })
		local x = hexD + 28
		local btnColW = 210
		local midW = w - x - btnColW - 28
		Kit.label(p, theme, s.name, { x, 12, midW - 96, 28 }, { size = 22 })
		Kit.pill(p, theme, "Rank " .. s.rank, col, { x + midW - 88, 14, 88, 24 }, { size = 12 })
		Kit.label(p, theme, s.desc, { x, 44, midW, 24 }, { size = 13, font = "medium", color = theme.textMuted })
		local sw = math.floor((midW - 10) / 2)
		Kit.statRow(p, theme, { x, h - 62, sw, 48 }, s.stats[1])
		Kit.statRow(p, theme, { x + sw + 10, h - 62, sw, 48 }, s.stats[2])
		Kit.button(p, theme, "Unlock · " .. s.cost, theme.buttons.primary, { w - btnColW - 14, 22, btnColW, 50 }, call(cb, "onUnlock", s), { textSize = 16, name = "Unlock" })
		Kit.button(p, theme, "Reset Tree", theme.buttons.secondary, { w - btnColW - 14, h - 64, btnColW, 44 }, call(cb, "onResetTree"), { textSize = 15, name = "ResetTree" })
	elseif h < 220 then
		-- L5 compact left inspector (320 x 194)
		Kit.label(p, theme, s.name, { 12, 10, w - 104, 26 }, { size = 19 })
		Kit.pill(p, theme, s.rank, col, { w - 82, 12, 70, 22 }, { size = 12 })
		Kit.label(p, theme, s.desc, { 12, 40, w - 24, 34 }, { size = 12, font = "medium", color = theme.textMuted, wrap = true })
		Kit.statRow(p, theme, { 12, 80, w - 24, 42 }, s.stats[1])
		Kit.button(p, theme, "Unlock · " .. s.cost, theme.buttons.primary, { 12, h - 54, w - 24, 42 }, call(cb, "onUnlock", s), { textSize = 16, name = "Unlock" })
	else
		-- L1 tall inspector (324 x 516) / L3 compact top-right inspector (268 x 330)
		local compact = h < 360
		Kit.label(p, theme, s.name, { 14, 10, w - 28, 26 }, { size = 20, x = "Center" })
		Kit.label(p, theme, s.branch .. " · Rank " .. s.rank, { 14, 36, w - 28, 20 }, { size = 13, color = col, x = "Center" })
		local hexD = if compact then 96 else 132
		local socket = Kit.imagePiece(p, theme, "ImageLabel", theme.hexNode or "t1_hex_node", { math.floor((w - hexD) / 2), 62, hexD, hexD }, { Name = "PreviewHex", ZIndex = 6 })
		socket.ScaleType = Enum.ScaleType.Fit
		Kit.art(socket, theme, s.art, { math.floor(hexD * 0.25), math.floor(hexD * 0.25), math.floor(hexD * 0.5), math.floor(hexD * 0.5) }, col, { z = 7 })
		local y = 62 + hexD + 8
		Kit.label(p, theme, s.desc, { 14, y, w - 28, 36 }, { size = 12, font = "medium", color = theme.textMuted, x = "Center", wrap = true })
		if not compact then
			Kit.statRow(p, theme, { 14, y + 44, w - 28, 46 }, s.stats[1])
			Kit.statRow(p, theme, { 14, y + 98, w - 28, 46 }, s.stats[2])
			Kit.button(p, theme, "Unlock · " .. s.cost, theme.buttons.primary, { 14, h - 114, w - 28, 48 }, call(cb, "onUnlock", s), { textSize = 18, name = "Unlock" })
			Kit.button(p, theme, "Reset Tree", theme.buttons.secondary, { 14, h - 56, w - 28, 44 }, call(cb, "onResetTree"), { textSize = 16, name = "ResetTree" })
		else
			Kit.button(p, theme, "Unlock · " .. s.cost, theme.buttons.primary, { 14, h - 54, w - 28, 42 }, call(cb, "onUnlock", s), { textSize = 15, name = "Unlock" })
		end
	end
end

function fill.branches(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { fill = "inset", name = "BranchSummary" })
	if w > h * 3 then
		-- L2 top horizontal branch strip (964 x 78)
		local n = #d.branches
		local gap = 12
		local cw = math.floor((w - 28 - (n - 1) * gap) / n)
		for i, b in d.branches do
			local card = Kit.panel(p, theme, { 14 + (i - 1) * (cw + gap), 10, cw, h - 20 }, { accent = b.color, name = "Branch" .. i })
			Kit.art(card, theme, b.art, { 10, math.floor((h - 20 - 36) / 2), 36, 36 }, b.color)
			Kit.label(card, theme, `{b.name}  ({b.bonus})`, { 54, 6, cw - 114, 20 }, { size = 14, color = b.color })
			Kit.label(card, theme, `{b.have}/{b.max}`, { cw - 56, 6, 46, 20 }, { size = 13, x = "Right" })
			Kit.progress(card, theme, { 54, h - 42, cw - 66, 14 }, b.have / b.max, b.color)
		end
	else
		-- L3 bottom-right (268 x 174) / L5 top-left (320 x 310)
		Kit.section(p, theme, "Branch Bonuses", { 12, 8, w - 24, 24 })
		local withReset = h >= 260
		local rowRoom = h - 40 - (if withReset then 56 else 10)
		local rowH = math.floor((rowRoom - (#d.branches - 1) * 8) / #d.branches)
		for i, b in d.branches do
			local y = 36 + (i - 1) * (rowH + 8)
			local card = Kit.panel(p, theme, { 10, y, w - 20, rowH }, { accent = b.color, name = "Branch" .. i })
			local cw = w - 20
			Kit.label(card, theme, b.name, { 10, 4, cw - 96, 18 }, { size = 13, color = b.color })
			Kit.label(card, theme, b.bonus, { cw - 92, 4, 82, 18 }, { size = 13, x = "Right" })
			Kit.progress(card, theme, { 10, rowH - 18, cw - 20, 12 }, b.have / b.max, b.color)
		end
		if withReset then
			Kit.button(p, theme, "Reset Tree", theme.buttons.secondary, { 12, h - 52, w - 24, 42 }, call(cb, "onResetTree"), { textSize = 15, name = "ResetTree" })
		end
	end
end

function fill.tabs(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { name = "TreeTabs" })
	Kit.section(p, theme, "Skill Trees", { 12, 10, w - 24, 26 })
	Kit.tabs(p, theme, { 10, 44, w - 20, h - 120 }, d.trees, d.activeTree, { vertical = true, rowH = 52, textSize = 15, onSelect = cb.onSelectTree })
	Kit.button(p, theme, "Reset Tree", theme.buttons.secondary, { 10, h - 56, w - 20, 44 }, call(cb, "onResetTree"), { textSize = 15, name = "ResetTree" })
end

function fill.actions(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local s = d.selected
	local w, h = ctx.w, ctx.h
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { fill = "inset", name = "SkillActionBar" })
	local bh = math.min(48, h - 16)
	local y = math.floor((h - bh) / 2)
	local infoW = w - 372
	if h >= 64 then
		Kit.label(p, theme, `{s.name} ({s.rank})`, { 14, 6, infoW, 20 }, { size = 14, color = theme.textPrimary })
		Kit.label(p, theme, s.desc, { 14, 26, infoW, h - 30 }, { size = 12, color = theme.textSecondary, wrap = true })
	else
		local txt = if infoW < 340 then `{s.name} ({s.rank})` else `{s.name} ({s.rank})  ·  {s.desc}`
		Kit.label(p, theme, txt, { 14, 4, infoW, h - 8 }, { size = 13, color = theme.textPrimary, wrap = true })
	end
	Kit.button(p, theme, "Reset", theme.buttons.secondary, { w - 344, y, 124, bh }, call(cb, "onResetTree"), { textSize = 16, name = "ResetTree" })
	Kit.button(p, theme, "Unlock · " .. s.cost, theme.buttons.primary, { w - 206, y, 194, bh }, call(cb, "onUnlock", s), { textSize = 16, name = "Unlock" })
end

return Kit.definePage({
	key = "SkillTreePage",
	title = "Skill Tree",
	accent = "upgrades",
	defaults = DEFAULTS,
	fill = fill,
})
