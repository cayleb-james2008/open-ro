-- QuestsPage — master-detail quests, daily board, and milestone chest track.
-- Layouts: LayoutCatalog QUESTS (L1..L5). Ref 09.
--   L1_TabsMasterDetail   Snipe For Packs: search + Claim All, 6 tabs, list left, detail right
--   L2_DetailLeftListRight Untitled Anime Card Game: detail left, tabs + list right
--   L3_VerticalTabsRail   vertical category rail + wide inline-claim quest rows
--   L4_DailyBoardCards    search + 3-col daily quest cards + bottom streak track
--   L5_MilestoneTrack     top milestone chest track + tabs + wide quest rows
-- callbacks: onClose, onCategory(c), onSearch(text), onSelectQuest(q), onClaim(q),
--            onClaimAll, onClaimChest(c)
local Kit = require(script.Parent.Parent.TemplateKit)

local DEFAULTS = {
	title = "Quests",
	activeCategory = "Daily",
	categories = { "Story", "Daily", "Weekly", "Infinity", "Event", "Units" },
	quests = {
		{ name = "Island Clear I", cat = "Daily", desc = "Reach wave 15 in Infinite mode.", have = 12, need = 15, timer = "23h 44m", reward = { art = "gem", count = 150, rarity = "Rare" }, ready = false },
		{ name = "Pack Hunter", cat = "Daily", desc = "Open 10 packs from any zone.", have = 10, need = 10, timer = "23h 44m", reward = { art = "ticket", count = 5, rarity = "Epic" }, ready = true },
		{ name = "Boss Slayer", cat = "Daily", desc = "Defeat 3 zone bosses.", have = 2, need = 3, timer = "23h 44m", reward = { art = "key", count = 2, rarity = "Legendary" }, ready = false },
		{ name = "Evolution Trial", cat = "Weekly", desc = "Evolve any unit once.", have = 1, need = 1, timer = "5d 12h", reward = { art = "star", count = 3, rarity = "Mythic" }, ready = true },
		{ name = "Coin Collector", cat = "Daily", desc = "Earn 25,000 coins.", have = 18000, need = 25000, timer = "23h 44m", reward = { art = "coin", count = 5000, rarity = "Uncommon" }, ready = false },
		{ name = "Raid Champion", cat = "Event", desc = "Complete 2 winter raids.", have = 1, need = 2, timer = "2d 08h", reward = { art = "chest", count = 1, rarity = "Secret" }, ready = false },
	},
	selectedIndex = 1,
	streakPts = 65,
	streakMax = 100,
	chests = {
		{ pts = "20", rarity = "Uncommon", claimed = true },
		{ pts = "40", rarity = "Rare", claimed = true },
		{ pts = "60", rarity = "Epic", ready = true },
		{ pts = "80", rarity = "Legendary" },
		{ pts = "100", rarity = "Mythic" },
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

function fill.search(zone, ctx)
	local theme, cb = ctx.theme, ctx.cb
	local btnW = 156
	Kit.searchBox(zone, theme, { 0, 0, ctx.w - btnW - 12, ctx.h }, "Search quests...", cb.onSearch)
	Kit.button(zone, theme, "Claim All", theme.buttons.primary, { ctx.w - btnW, 0, btnW, ctx.h }, call(cb, "onClaimAll"), { textSize = 16, name = "ClaimAll" })
end

function fill.tabs(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	if h > w then
		local p = Kit.panel(zone, theme, { 0, 0, w, h }, { name = "TabRail" })
		Kit.tabs(p, theme, { 8, 10, w - 16, h - 76 }, d.categories, d.activeCategory, { vertical = true, rowH = 52, textSize = 15, onSelect = cb.onCategory })
		Kit.button(p, theme, "Claim All", theme.buttons.primary, { 8, h - 54, w - 16, 44 }, call(cb, "onClaimAll"), { textSize = 15, name = "ClaimAll" })
	else
		local list = if w < 640 then { d.categories[1], d.categories[2], d.categories[3], d.categories[4], d.categories[5] } else d.categories
		Kit.tabs(zone, theme, { 0, 0, w, h }, list, d.activeCategory, { onSelect = cb.onCategory, textSize = 14 })
	end
end

function fill.list(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	local accent = Kit.accent(theme, "quests")
	local well = Kit.panel(zone, theme, { 0, 0, w, h }, { fill = "inset", name = "QuestWell" })

	if ctx.variant == "cards" then
		Kit.grid(well, theme, { 0, 0, w, h }, {
			minW = 280,
			cellH = 152,
			gap = 10,
			count = #d.quests,
			build = function(cell, i, cw, ch)
				local q = d.quests[i]
				local col = if q.ready then Kit.tok(theme, "positive") else Kit.rarity(theme, q.reward.rarity)
				local card = Kit.panel(cell, theme, { 0, 0, cw, ch }, { accent = col, glow = q.ready, name = "QuestCard" })
				Kit.itemTile(card, theme, q.reward, { 10, 10, 62, 62 }, { showName = false })
				Kit.label(card, theme, q.name, { 82, 10, cw - 92, 24 }, { size = 16 })
				Kit.label(card, theme, q.desc, { 82, 34, cw - 92, 34 }, { size = 12, font = "medium", color = theme.textMuted, wrap = true })
				Kit.progress(card, theme, { 10, 80, cw - 20, 16 }, q.have / q.need, col, `{q.have}/{q.need}`, { textSize = 12 })
				Kit.button(card, theme, if q.ready then "Claim" else "In Progress", if q.ready then theme.buttons.primary else theme.buttons.secondary, { 10, ch - 46, cw - 20, 36 }, call(cb, "onClaim", q), { textSize = 15, name = "Claim" })
			end,
		})
		return
	end

	local wide = ctx.variant == "wide"
	Kit.list(well, theme, { 0, 0, w, h }, {
		itemH = 78,
		gap = 8,
		count = #d.quests,
		build = function(cell, i, cw, ch)
			local q = d.quests[i]
			local sel = i == d.selectedIndex and not wide
			local col = if q.ready then Kit.tok(theme, "positive") elseif sel then accent else nil
			local row = Kit.panel(cell, theme, { 0, 0, cw, ch }, { accent = col, glow = sel or q.ready, name = "QuestRow" })
			Kit.itemTile(row, theme, q.reward, { 8, 8, ch - 16, ch - 16 }, { showName = false })
			local x = ch + 4
			local rightW = if wide then 136 else 86
			local midW = cw - x - rightW - 14
			Kit.label(row, theme, q.name, { x, 8, midW, 24 }, { size = 16 })
			Kit.label(row, theme, q.desc, { x, 31, midW, 18 }, { size = 12, font = "medium", color = theme.textMuted })
			Kit.progress(row, theme, { x, ch - 24, midW, 14 }, q.have / q.need, col or accent, `{q.have}/{q.need}`, { textSize = 12 })
			if wide then
				Kit.button(row, theme, if q.ready then "Claim" else "Go", if q.ready then theme.buttons.primary else theme.buttons.secondary, { cw - rightW - 10, math.floor((ch - 44) / 2), rightW, 44 }, call(cb, "onClaim", q), { textSize = 16, name = "Claim" })
			else
				Kit.pill(row, theme, `{q.have}/{q.need}`, theme.insetBg, { cw - rightW - 8, math.floor((ch - 26) / 2), rightW, 26 }, { size = 13 })
				local hit = Kit.make("TextButton", { Name = "Select", Size = UDim2.fromScale(1, 1), BackgroundTransparency = 1, Text = "", ZIndex = 10, Parent = row })
				Kit.bindMotion(hit)
				hit.Activated:Connect(call(cb, "onSelectQuest", q))
			end
		end,
	})
end

function fill.detail(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local q = d.quests[d.selectedIndex or 1]
	local w, h = ctx.w, ctx.h
	local accent = Kit.accent(theme, "quests")
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { accent = accent, glow = true, name = "QuestDetail" })
	if w > h * 2.2 then
		-- L2 wide top pinned quest spotlight (964 x 200)
		Kit.pill(p, theme, q.cat .. " Quest", accent, { 16, 14, 126, 26 }, { size = 13 })
		Kit.label(p, theme, q.timer, { 152, 14, 120, 26 }, { size = 13, color = theme.textMuted })
		Kit.label(p, theme, q.name, { 16, 46, 430, 32 }, { size = 24 })
		Kit.label(p, theme, q.desc, { 16, 82, 430, 26 }, { size = 14, font = "medium", color = theme.textMuted })
		Kit.progress(p, theme, { 16, h - 46, 430, 24 }, q.have / q.need, accent, `{q.have} / {q.need}`, { textSize = 13 })
		Kit.section(p, theme, "Rewards", { 468, 12, 180, 26 })
		Kit.itemTile(p, theme, q.reward, { 468, 46, 112, 112 }, { showName = false, name = "Reward1" })
		Kit.itemTile(p, theme, { art = "coin", count = 500, rarity = "Uncommon" }, { 592, 46, 112, 112 }, { showName = false, name = "Reward2" })
		Kit.button(p, theme, if q.ready then "Claim Reward" else "Track Quest", if q.ready then theme.buttons.primary else theme.buttons.cta, { w - 224, 34, 206, 54 }, call(cb, "onClaim", q), { textSize = 18, name = "Claim" })
		Kit.button(p, theme, "Claim All", theme.buttons.primary, { w - 224, h - 72, 206, 50 }, call(cb, "onClaimAll"), { textSize = 18, name = "ClaimAll" })
		return
	end
	Kit.pill(p, theme, q.cat .. " Quest", accent, { 14, 12, 120, 24 }, { size = 12 })
	Kit.label(p, theme, q.timer, { w - 110, 12, 96, 24 }, { size = 13, color = theme.textMuted, x = "Right" })
	Kit.label(p, theme, q.name, { 14, 42, w - 28, 30 }, { size = 22 })
	local obj = Kit.panel(p, theme, { 14, 80, w - 28, 86 }, { fill = "inset", name = "Objective" })
	Kit.label(obj, theme, q.desc, { 12, 10, w - 52, 24 }, { size = 14, wrap = true })
	Kit.progress(obj, theme, { 12, 46, w - 52, 22 }, q.have / q.need, accent, `{q.have} / {q.need}`, { textSize = 13 })
	local rewBox = Kit.panel(p, theme, { 14, 178, w - 28, h - 248 }, { fill = "inset", name = "Rewards" })
	Kit.section(rewBox, theme, "Rewards", { 12, 8, w - 52, 26 })
	local tile = math.min(82, h - 294)
	Kit.itemTile(rewBox, theme, q.reward, { 12, 40, tile, tile }, { showName = false, name = "Reward1" })
	Kit.itemTile(rewBox, theme, { art = "coin", count = 500, rarity = "Uncommon" }, { 22 + tile, 40, tile, tile }, { showName = false, name = "Reward2" })
	Kit.button(p, theme, if q.ready then "Claim Reward" else "Incomplete", if q.ready then theme.buttons.primary else theme.buttons.secondary, { 14, h - 58, w - 28, 46 }, call(cb, "onClaim", q), { textSize = 18, name = "Claim" })
end

function fill.streak(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	local accent = Kit.accent(theme, "quests")
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { accent = accent, name = "MilestoneTrack" })
	Kit.section(p, theme, `Daily Milestones · {d.streakPts}/{d.streakMax} pts`, { 14, 8, 340, 26 })
	local barY = h - 30
	Kit.progress(p, theme, { 14, barY, w - 28, 18 }, d.streakPts / d.streakMax, accent, `{d.streakPts} / {d.streakMax}`, { textSize = 12, segments = 5 })
	local n = #d.chests
	local slot = math.min(66, barY - 40)
	for i, c in d.chests do
		local cx = math.floor(14 + (w - 28 - slot) * (i / n))
		local col = if c.ready then Kit.tok(theme, "positive") else Kit.rarity(theme, c.rarity)
		Kit.itemTile(p, theme, { art = "chest", rarity = c.rarity, countText = c.pts }, { cx, barY - slot - 6, slot, slot }, { showName = false, selected = c.ready, name = "Chest" .. i })
		local hit = Kit.make("TextButton", { Name = "OpenChest" .. i, Position = UDim2.fromOffset(cx, barY - slot - 6), Size = UDim2.fromOffset(slot, slot), BackgroundTransparency = 1, Text = "", ZIndex = 11, Parent = p })
		Kit.bindMotion(hit)
		hit.Activated:Connect(call(cb, "onClaimChest", c))
	end
end

return Kit.definePage({
	key = "QuestsPage",
	title = "Quests",
	accent = "quests",
	defaults = DEFAULTS,
	fill = fill,
})
