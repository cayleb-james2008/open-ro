-- IndexPage — collection index with rarity completion, 2D/3D inspect toggle, and Index XP.
-- Layouts: LayoutCatalog INDEX (L1..L5). Refs 11, 24, 28, 29.
--   L1_RaritySidebarGrid  Snipe For Packs: rarity sidebar, search + grid, bottom Index XP bar
--   L2_GridRightInspector Untitled Anime Card Game: grid left, 2D/3D detail + XP right
--   L3_TopTabsCompletion  rarity tabs, full-width completion banner, wide grid
--   L4_SpotlightShelf     wide featured spotlight over rarity sidebar + grid
--   L5_ThreeColumnCodex   rarity rail, grid + XP, right detail inspector
-- callbacks: onClose, onSelectRarity(r), onSearch(text), onFilters, onSelectEntry(e),
--            onToggleViewMode, onClaimAll, mountViewport(viewport, kind, payload)
local Kit = require(script.Parent.Parent.TemplateKit)

local DEFAULTS = {
	title = "Unit Index",
	activeRarity = "All",
	viewMode = "3D Model",
	foundCount = 41,
	totalCount = 266,
	level = 16,
	xpText = "1,123 / 4,930 XP",
	xpFrac = 0.24,
	nextReward = "Lv 17 · 1,200 Gems",
	rarities = {
		{ text = "All", count = "41/266" },
		{ text = "Rare", count = "12/17" },
		{ text = "Epic", count = "9/13" },
		{ text = "Legendary", count = "14/24" },
		{ text = "Mythic", count = "6/121" },
		{ text = "Secret", count = "0/45" },
	},
	entries = {
		{ name = "Ember Drake", rarity = "Mythic", art = "unit", found = true, drop = "0.5%", stats = "DMG 5.2K · RNG 26" },
		{ name = "Frost Fox", rarity = "Legendary", art = "creature", found = true, drop = "2.1%", stats = "DMG 3.1K · RNG 22" },
		{ name = "Stone Golem", rarity = "Epic", art = "unit", found = true, drop = "8.0%", stats = "DMG 1.8K · RNG 15" },
		{ name = "???", rarity = "Secret", art = "boss", found = false, drop = "0.05%", stats = "Undiscovered" },
		{ name = "Storm Hawk", rarity = "Rare", art = "creature", found = true, drop = "18%", stats = "DMG 960 · RNG 30" },
		{ name = "???", rarity = "Mythic", art = "unit", found = false, drop = "0.4%", stats = "Undiscovered" },
		{ name = "Moss Turtle", rarity = "Uncommon", art = "creature", found = true, drop = "32%", stats = "DMG 310 · RNG 12" },
		{ name = "Sand Wyrm", rarity = "Epic", art = "creature", found = true, drop = "9.5%", stats = "DMG 1.6K · RNG 18" },
	},
	selectedIndex = 1,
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

function fill.rarities(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	if w > h then
		Kit.tabs(zone, theme, { 0, 0, w, h }, d.rarities, d.activeRarity, { onSelect = cb.onSelectRarity, textSize = 14 })
	else
		local p = Kit.panel(zone, theme, { 0, 0, w, h }, { name = "RarityRail" })
		local rowH = math.min(46, math.floor((h - 20 - (#d.rarities - 1) * 6) / #d.rarities))
		Kit.tabs(p, theme, { 8, 10, w - 16, #d.rarities * (rowH + 6) - 6 }, d.rarities, d.activeRarity, {
			vertical = true,
			rowH = rowH,
			textSize = 14,
			onSelect = cb.onSelectRarity,
		})
	end
end

function fill.toolbar(zone, ctx)
	local theme, cb = ctx.theme, ctx.cb
	local w, h = ctx.w, ctx.h
	local btnW = 124
	Kit.searchBox(zone, theme, { 0, 0, w - btnW - 10, h }, "Search index...", cb.onSearch)
	Kit.button(zone, theme, "Filters", theme.buttons.accent, { w - btnW, 0, btnW, h }, call(cb, "onFilters"), { textSize = 16, name = "Filters" })
end

function fill.grid(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local well = Kit.panel(zone, theme, { 0, 0, ctx.w, ctx.h }, { fill = "inset", name = "IndexWell" })
	local n = #d.entries
	Kit.grid(well, theme, { 0, 0, ctx.w, ctx.h }, {
		minW = if ctx.w >= 700 then 104 else 92,
		aspect = 1.12,
		gap = 8,
		build = function(cell, i, cw, ch)
			local e = d.entries[(i - 1) % n + 1]
			Kit.itemTile(cell, theme, {
				name = e.name,
				rarity = e.rarity,
				art = e.art,
				locked = not e.found,
			}, { 0, 0, cw, ch }, { selected = i == d.selectedIndex })
			local hit = Kit.make("TextButton", { Name = "Select", Size = UDim2.fromScale(1, 1), BackgroundTransparency = 1, Text = "", ZIndex = 11, Parent = cell })
			Kit.bindMotion(hit)
			hit.Activated:Connect(call(cb, "onSelectEntry", e))
		end,
	})
end

function fill.detail(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local e = d.entries[d.selectedIndex or 1]
	local col = Kit.rarity(theme, e.rarity)
	local w, h = ctx.w, ctx.h
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { accent = col, glow = true, clip = true, name = "InspectDetail" })
	if w > h * 1.8 then
		-- L4 wide spotlight banner
		local vpW = 176
		Kit.viewport(p, theme, e.art, { 12, 10, vpW, h - 20 }, col, { name = "InspectViewport", mount = cb.mountViewport, payload = e })
		local x = vpW + 26
		local midW = w - x - 240
		Kit.label(p, theme, e.name, { x, 14, midW, 32 }, { size = 24, name = "EntryName" })
		Kit.pill(p, theme, e.rarity, col, { x, 50, 110, 24 }, { size = 13, name = "Rarity" })
		Kit.label(p, theme, e.stats .. "  ·  Drop " .. e.drop, { x, 84, midW, 24 }, { size = 14, color = theme.textMuted, name = "Stats" })
		Kit.progress(p, theme, { x, h - 54, midW, 22 }, d.xpFrac, Kit.accent(theme, "index"), `Index Lv {d.level} · {d.xpText}`, { textSize = 12 })
		Kit.button(p, theme, "2D / 3D View", theme.buttons.cta, { w - 220, 26, 204, 46 }, call(cb, "onToggleViewMode"), { textSize = 16, name = "ToggleView" })
		Kit.button(p, theme, "Claim All", theme.buttons.primary, { w - 220, h - 66, 204, 48 }, call(cb, "onClaimAll"), { textSize = 18, name = "ClaimAll" })
	else
		-- tall right inspector (L2, L5)
		Kit.label(p, theme, e.name, { 12, 10, w - 24, 28 }, { size = 20, name = "EntryName" })
		Kit.pill(p, theme, e.rarity, col, { 12, 42, 104, 22 }, { size = 12, name = "Rarity" })
		Kit.label(p, theme, "Drop " .. e.drop, { 122, 42, w - 134, 22 }, { size = 13, color = theme.textMuted, x = "Right", name = "Drop" })
		local vpH = math.min(200, h - 180)
		Kit.viewport(p, theme, e.art, { 14, 72, w - 28, vpH }, col, { name = "InspectViewport", mount = cb.mountViewport, payload = e })
		local y = 72 + vpH + 10
		Kit.label(p, theme, e.stats, { 12, y, w - 24, 24 }, { size = 14, x = "Center", color = theme.textMuted, name = "Stats" })
		Kit.button(p, theme, "2D Card / 3D Model", theme.buttons.cta, { 12, h - 54, w - 24, 44 }, call(cb, "onToggleViewMode"), { textSize = 15, name = "ToggleView" })
	end
end

function fill.footer(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { fill = "inset", name = "IndexProgress" })
	if w >= 480 then
		local btnW = 140
		local countW = if w >= 720 then 166 else 120
		Kit.label(p, theme, `{d.foundCount}/{d.totalCount} Found`, { 12, 0, countW, h }, { size = 16, color = Kit.tok(theme, "positive"), name = "Count" })
		local barX = countW + 18
		local barW = w - barX - btnW - 24
		Kit.label(p, theme, `Level {d.level}  ·  {d.nextReward}`, { barX, 6, barW, 20 }, { size = 13, color = theme.textMuted, name = "LevelInfo" })
		Kit.progress(p, theme, { barX, h - 28, barW, 18 }, d.xpFrac, Kit.accent(theme, "index"), d.xpText, { textSize = 12, name = "XpBar" })
		Kit.button(p, theme, "Claim All", theme.buttons.primary, { w - btnW - 10, math.floor((h - 42) / 2), btnW, 42 }, call(cb, "onClaimAll"), { textSize = 16, name = "ClaimAll" })
	else
		-- compact L2 footer (312 x 100)
		Kit.label(p, theme, `Lv {d.level}  ·  {d.foundCount}/{d.totalCount}`, { 12, 8, w - 24, 20 }, { size = 14, name = "LevelInfo" })
		Kit.progress(p, theme, { 12, 32, w - 24, 18 }, d.xpFrac, Kit.accent(theme, "index"), d.xpText, { textSize = 12, name = "XpBar" })
		Kit.button(p, theme, "Claim All", theme.buttons.primary, { 12, h - 44, w - 24, 36 }, call(cb, "onClaimAll"), { textSize = 15, name = "ClaimAll" })
	end
end

return Kit.definePage({
	key = "IndexPage",
	title = "Unit Index",
	accent = "index",
	defaults = DEFAULTS,
	fill = fill,
})
