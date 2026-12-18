-- WikiGuidePage — in-game wiki / codex / drop odds.
-- Layouts: LayoutCatalog WIKI (L1..L5). Refs 23..29.
--   L1_TreeNavMasterDetail  Snipe For Packs: tree nav, entry list, odds/article detail
--   L2_DetailLeftNavRight   Untitled Anime Card Game: wide detail left, nav tree right
--   L3_TopSearchArticleGrid global search over 3-col topic card grid
--   L4_TabsOddsMatrix       section tabs, highlight stat cards, full odds matrix
--   L5_CompactSplitAccordion accordion nav left, wide codex article right
-- callbacks: onClose, onSelectSection(s), onSelectTopic(t), onSearch(text)
local Kit = require(script.Parent.Parent.TemplateKit)

local DEFAULTS = {
	title = "Game Guide",
	activeSection = "Summon Odds",
	sections = {
		{ text = "Tier List", count = "12" },
		{ text = "Summon Odds", count = "5" },
		{ text = "Evolutions", count = "18" },
		{ text = "Traits", count = "14" },
		{ text = "Stat Ranks", count = "8" },
		{ text = "Elements", count = "6" },
	},
	topics = {
		{ name = "Standard Banner", sub = "Mythic pity at 200", rarity = "Mythic", art = "star", badge = "0.5%" },
		{ name = "Event Banner", sub = "2x Featured rate-up", rarity = "Secret", art = "trophy", badge = "0.1%" },
		{ name = "Trait Crystals", sub = "14 rollable passives", rarity = "Legendary", art = "gem", badge = "0.2%" },
		{ name = "Stat Potentials", sub = "Rank C up to SSS", rarity = "Epic", art = "scroll", badge = "3.0%" },
		{ name = "Evolution Recipes", sub = "Materials & relics", rarity = "Rare", art = "potion", badge = "18" },
		{ name = "Vault Drops", sub = "Boss cavern keys", rarity = "Uncommon", art = "key", badge = "6" },
	},
	highlights = {
		{ label = "SSS Damage", value = "+25%", sub = "0.4% roll chance", art = "star", rarity = "Secret" },
		{ label = "SSS Speed", value = "-15% SPA", sub = "0.4% roll chance", art = "potion", rarity = "Mythic" },
		{ label = "SSS Range", value = "+20%", sub = "0.4% roll chance", art = "key", rarity = "Legendary" },
	},
	odds = {
		{ label = "Secret", rarity = "Secret", chance = 0.05, pct = "0.1%" },
		{ label = "Mythic", rarity = "Mythic", chance = 0.14, pct = "0.5%" },
		{ label = "Legendary", rarity = "Legendary", chance = 0.28, pct = "4.0%" },
		{ label = "Epic", rarity = "Epic", chance = 0.55, pct = "22.4%" },
		{ label = "Rare", rarity = "Rare", chance = 0.85, pct = "73.0%" },
	},
	about = "Every pull advances pity. Guaranteed Mythic at 200 rolls; pity carries across banners.",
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

function fill.nav(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	if w > h then
		local names = {}
		for i, s in d.sections do
			names[i] = s.text
		end
		Kit.tabs(zone, theme, { 0, 0, w, h }, names, d.activeSection, { onSelect = cb.onSelectSection, textSize = 14 })
	else
		local p = Kit.panel(zone, theme, { 0, 0, w, h }, { name = "WikiNav" })
		Kit.section(p, theme, "Sections", { 12, 8, w - 24, 28 })
		Kit.searchBox(p, theme, { 10, 42, w - 20, 38 }, "Filter guide...", cb.onSearch)
		local rowH = math.min(48, math.floor((h - 98 - (#d.sections - 1) * 6) / #d.sections))
		Kit.tabs(p, theme, { 10, 90, w - 20, #d.sections * (rowH + 6) - 6 }, d.sections, d.activeSection, {
			vertical = true,
			rowH = rowH,
			textSize = 14,
			onSelect = cb.onSelectSection,
		})
	end
end

function fill.search(zone, ctx)
	local theme, cb = ctx.theme, ctx.cb
	Kit.searchBox(zone, theme, { 0, 0, ctx.w - 150, ctx.h }, "Search wiki articles, odds, traits...", cb.onSearch)
	Kit.button(zone, theme, "Reset", theme.buttons.secondary, { ctx.w - 138, 0, 138, ctx.h }, call(cb, "onSearch", ""), { textSize = 16, name = "Reset" })
end

function fill.list(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	local well = Kit.panel(zone, theme, { 0, 0, w, h }, { fill = "inset", name = "TopicList" })
	if w >= 600 then
		-- L3: 3-col article card grid
		Kit.grid(well, theme, { 0, 0, w, h }, {
			minW = 280,
			cellH = 142,
			gap = 12,
			count = #d.topics,
			build = function(cell, i, cw, ch)
				local t = d.topics[i]
				local col = Kit.rarity(theme, t.rarity)
				local card = Kit.panel(cell, theme, { 0, 0, cw, ch }, { accent = col, name = "TopicCard" })
				Kit.itemTile(card, theme, { art = t.art, rarity = t.rarity }, { 12, 12, 68, 68 }, { showName = false })
				Kit.label(card, theme, t.name, { 90, 14, cw - 102, 26 }, { size = 18 })
				Kit.label(card, theme, t.sub, { 90, 42, cw - 102, 34 }, { size = 13, font = "medium", color = theme.textMuted, wrap = true })
				Kit.pill(card, theme, t.badge, col, { 12, ch - 36, 78, 24 }, { size = 13 })
				Kit.button(card, theme, "Read", theme.buttons.accent, { cw - 110, ch - 42, 98, 32 }, call(cb, "onSelectTopic", t), { textSize = 14, name = "Read" })
			end,
		})
	else
		-- L1: middle column topic rows
		Kit.list(well, theme, { 0, 0, w, h }, {
			itemH = 74,
			gap = 8,
			count = #d.topics,
			build = function(cell, i, cw, ch)
				local t = d.topics[i]
				local col = Kit.rarity(theme, t.rarity)
				local row = Kit.panel(cell, theme, { 0, 0, cw, ch }, { accent = if i == 1 then col else nil, glow = i == 1, name = "TopicRow" })
				Kit.itemTile(row, theme, { art = t.art, rarity = t.rarity }, { 8, 8, ch - 16, ch - 16 }, { showName = false })
				local x = ch + 2
				Kit.label(row, theme, t.name, { x, 10, cw - x - 64, 22 }, { size = 15 })
				Kit.label(row, theme, t.sub, { x, 34, cw - x - 64, 28 }, { size = 12, font = "medium", color = theme.textMuted, wrap = true })
				Kit.pill(row, theme, t.badge, col, { cw - 58, math.floor((ch - 24) / 2), 50, 24 }, { size = 12 })
				local hit = Kit.make("TextButton", { Name = "Open", Size = UDim2.fromScale(1, 1), BackgroundTransparency = 1, Text = "", ZIndex = 10, Parent = row })
				Kit.bindMotion(hit)
				hit.Activated:Connect(call(cb, "onSelectTopic", t))
			end,
		})
	end
end

function fill.hero(zone, ctx)
	local theme, d = ctx.theme, ctx.data
	local w, h = ctx.w, ctx.h
	local gap = 12
	local cw = math.floor((w - gap * 2) / 3)
	for i, hl in d.highlights do
		local col = Kit.rarity(theme, hl.rarity)
		local p = Kit.panel(zone, theme, { (i - 1) * (cw + gap), 0, cw, h }, { accent = col, glow = true, name = "Highlight" .. i })
		Kit.itemTile(p, theme, { art = hl.art, rarity = hl.rarity }, { 12, math.floor((h - 76) / 2), 76, 76 }, { showName = false })
		Kit.label(p, theme, hl.label, { 98, 16, cw - 110, 26 }, { size = 19, color = col })
		Kit.label(p, theme, hl.value, { 98, 44, cw - 110, 30 }, { size = 24 })
		Kit.label(p, theme, hl.sub, { 98, 78, cw - 110, 22 }, { size = 13, color = theme.textMuted })
	end
end

function fill.detail(zone, ctx)
	local theme, d = ctx.theme, ctx.data
	local w, h = ctx.w, ctx.h
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { accent = Kit.accent(theme, "index"), name = "ArticleDetail" })
	Kit.section(p, theme, "Odds per Summon", { 14, 10, w - 28, 28 })
	local y = 46
	local barH = if h >= 420 then 44 else 38
	for i, o in d.odds do
		local col = Kit.rarity(theme, o.rarity)
		Kit.label(p, theme, o.label, { 14, y, 120, 20 }, { size = 15, color = col, name = "OddsName" .. i })
		Kit.label(p, theme, o.pct, { w - 104, y, 90, 20 }, { size = 15, x = "Right", name = "OddsPct" .. i })
		Kit.progress(p, theme, { 14, y + 22, w - 28, 14 }, o.chance, col, nil, { name = "OddsBar" .. i })
		y += barH
	end
	if h - y >= 84 then
		local foot = Kit.panel(p, theme, { 14, h - 76, w - 28, 64 }, { fill = "inset", name = "AboutBox" })
		Kit.label(foot, theme, "About", { 12, 6, w - 52, 20 }, { size = 14, color = Kit.tok(theme, "currency") })
		Kit.label(foot, theme, d.about, { 12, 26, w - 52, 34 }, { size = 12, font = "medium", color = theme.textMuted, wrap = true })
	end
end

return Kit.definePage({
	key = "WikiGuidePage",
	title = "Game Guide",
	accent = "index",
	defaults = DEFAULTS,
	fill = fill,
})
