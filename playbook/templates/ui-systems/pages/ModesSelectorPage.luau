-- ModesSelectorPage — World / Story acts, Endless Tower plaque, and timed Challenges selector.
-- Layouts: LayoutCatalog MODES (L1..L5). Refs 16, 17, 18.
--   L1_ActsBossRight  Snipe For Packs: acts + drops left, 3D boss + Begin right, world carousel below
--   L2_BossLeftStages Untitled Anime Card Game: 3D boss + Begin left, acts + drops right
--   L3_TowerPlaque    season rewards left, oversized floor plaque + Begin right
--   L4_ScheduleCards  challenge cards across top, rewards + boss + timed schedule below
--   L5_WorldMapNodes  world rail left, node path map + bottom begin bar right
-- callbacks: onClose, onSelectAct(a), onSelectWorld(w), onDifficulty(d), onBegin,
--            mountViewport(viewport, kind, payload)
local Kit = require(script.Parent.Parent.TemplateKit)

local DEFAULTS = {
	title = "Stages",
	difficulty = "Normal",
	floor = "FLOOR 42",
	boss = { name = "Frost Sovereign", title = "Act 6 Boss", rarity = "Secret", art = "boss" },
	acts = {
		{ num = "1", name = "Gate", stars = "3★", cleared = true },
		{ num = "2", name = "Bridge", stars = "3★", cleared = true },
		{ num = "3", name = "Courtyard", stars = "2★", cleared = true },
		{ num = "4", name = "Sanctum", stars = "1★", cleared = true },
		{ num = "5", name = "Spire", stars = "0★", current = true },
		{ num = "6", name = "Throne", stars = "Boss" },
	},
	drops = {
		{ name = "Gems", art = "gem", rarity = "Rare", count = 250 },
		{ name = "Frost Key", art = "key", rarity = "Legendary", count = 2 },
		{ name = "Star", art = "star", rarity = "Mythic", count = 1 },
		{ name = "Scroll", art = "scroll", rarity = "Epic", count = 4 },
	},
	worlds = {
		{ num = "06", name = "Frost Citadel", rarity = "Rare" },
		{ num = "07", name = "Ember Forge", rarity = "Epic" },
		{ num = "08", name = "Sky Ruins", rarity = "Legendary" },
		{ num = "09", name = "Void Spire", rarity = "Mythic" },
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

function fill.acts(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	local accent = Kit.accent(theme, "index")
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { name = "ActsPanel" })
	Kit.section(p, theme, if ctx.variant == "cards" then "Active Challenges" else "Story Acts", { 12, 8, 220, 26 })
	Kit.tabs(p, theme, { w - 234, 8, 222, 32 }, { "Normal", "Nightmare" }, d.difficulty, { onSelect = cb.onDifficulty, textSize = 13 })

	if ctx.variant == "map" then
		-- L5: winding path nodes across the map
		Kit.make("Frame", {
			Name = "PathLine",
			Position = UDim2.fromOffset(50, math.floor(h * 0.54)),
			Size = UDim2.fromOffset(w - 100, 6),
			BackgroundColor3 = accent,
			BackgroundTransparency = 0.35,
			ZIndex = 5,
			Parent = p,
		}, { Kit.round() })
		local n = #d.acts
		local nw = 96
		local step = math.floor((w - 48 - nw) / (n - 1))
		for i, a in d.acts do
			local x = 24 + (i - 1) * step
			local y = math.floor(h * (if i % 2 == 1 then 0.34 else 0.54))
			local col = if a.current then theme.buttons.cta elseif a.cleared then Kit.tok(theme, "positive") else theme.strokeHairline
			local node = Kit.panel(p, theme, { x, y, nw, 84 }, { fill = "inset", accent = col, glow = a.current, name = "Node" .. i })
			Kit.label(node, theme, "Act " .. a.num, { 6, 8, nw - 12, 24 }, { size = 17, x = "Center", color = col })
			Kit.label(node, theme, a.name, { 6, 32, nw - 12, 18 }, { size = 12, x = "Center", color = theme.textMuted })
			Kit.pill(node, theme, a.stars, theme.insetBg, { 12, 54, nw - 24, 22 }, { size = 12 })
			local hit = Kit.make("TextButton", { Name = "PickAct", Size = UDim2.fromScale(1, 1), BackgroundTransparency = 1, Text = "", ZIndex = 10, Parent = node })
			Kit.bindMotion(hit)
			hit.Activated:Connect(call(cb, "onSelectAct", a))
		end
		return
	end

	-- horizontal act / challenge cards (L1: 600x170, L2: 572x250, L4: 964x200)
	local n = #d.acts
	local gap = 8
	local cw = math.floor((w - 24 - (n - 1) * gap) / n)
	local ch = h - 58
	for i, a in d.acts do
		local col = if a.current then theme.buttons.cta elseif a.cleared then Kit.tok(theme, "positive") else theme.strokeHairline
		local card = Kit.panel(p, theme, { 12 + (i - 1) * (cw + gap), 46, cw, ch }, { fill = "inset", accent = col, glow = a.current, name = "Act" .. i })
		Kit.label(card, theme, "Act " .. a.num, { 4, 8, cw - 8, 24 }, { size = 17, x = "Center", color = col })
		Kit.label(card, theme, a.name, { 4, 34, cw - 8, 20 }, { size = 12, x = "Center", color = theme.textMuted })
		Kit.pill(card, theme, a.stars, theme.insetBg, { 8, ch - 30, cw - 16, 22 }, { size = 12 })
		local hit = Kit.make("TextButton", { Name = "PickAct", Size = UDim2.fromScale(1, 1), BackgroundTransparency = 1, Text = "", ZIndex = 10, Parent = card })
		Kit.bindMotion(hit)
		hit.Activated:Connect(call(cb, "onSelectAct", a))
	end
end

function fill.rewards(zone, ctx)
	local theme, d = ctx.theme, ctx.data
	local w, h = ctx.w, ctx.h
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { name = "DropsPanel" })
	Kit.section(p, theme, "Drops (First Clear)", { 12, 8, w - 24, 26 })
	if h >= 320 then
		-- L3 tall season rewards (420 x 516)
		Kit.grid(p, theme, { 6, 40, w - 12, h - 120 }, {
			minW = 110,
			aspect = 1.05,
			gap = 10,
			count = #d.drops * 2,
			build = function(cell, i, cw, ch)
				Kit.itemTile(cell, theme, d.drops[(i - 1) % #d.drops + 1], { 0, 0, cw, ch })
			end,
		})
		Kit.label(p, theme, "Modifiers: +25% Boss HP · 2x Drops", { 12, h - 42, w - 24, 28 }, { size = 14, color = Kit.tok(theme, "currency"), x = "Center" })
	else
		local n = #d.drops
		local gap = 10
		local tile = math.min(h - 48, math.floor((w - 24 - (n - 1) * gap) / n))
		for i, dr in d.drops do
			Kit.itemTile(p, theme, dr, { 12 + (i - 1) * (tile + gap), 40, tile, tile }, { showName = tile >= 86, name = "Drop" .. i })
		end
	end
end

function fill.boss(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	local col = Kit.rarity(theme, d.boss.rarity)
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { accent = col, glow = true, clip = true, name = "BossShowcase" })
	local withBegin = ctx.variant == "withBegin"
	if w > h * 2.5 then
		-- L2 wide top boss encounter banner (964 x 196)
		Kit.viewport(p, theme, d.boss.art, { 14, 10, 180, h - 20 }, col, { mount = cb.mountViewport, payload = d.boss })
		Kit.pill(p, theme, d.boss.title, col, { 210, 18, 130, 26 }, { size = 13 })
		Kit.label(p, theme, d.boss.name, { 210, 50, 420, 34 }, { size = 28 })
		Kit.label(p, theme, d.boss.rarity .. " Encounter · Modifiers: +25% Boss HP · 2x Drops", { 210, 92, 460, 26 }, { size = 14, color = theme.textMuted })
		Kit.tabs(p, theme, { 210, h - 56, 260, 42 }, { "Normal", "Nightmare" }, d.difficulty, { onSelect = cb.onDifficulty, textSize = 14 })
		Kit.button(p, theme, "Begin", theme.buttons.primary, { w - 230, math.floor((h - 64) / 2), 210, 64 }, call(cb, "onBegin"), { textSize = 24, name = "Begin" })
		return
	end
	Kit.pill(p, theme, if withBegin then d.boss.title else d.floor, col, { 12, 12, 130, 26 }, { size = 14 })
	local btnRoom = if withBegin then 68 else 14
	local vpH = math.max(96, h - 46 - 56 - btnRoom)
	Kit.viewport(p, theme, d.boss.art, { 12, 44, w - 24, vpH }, col, { mount = cb.mountViewport, payload = d.boss })
	local y = 44 + vpH + 4
	Kit.label(p, theme, d.boss.name, { 12, y, w - 24, 28 }, { size = 22, x = "Center" })
	Kit.label(p, theme, d.boss.rarity .. " Boss", { 12, y + 26, w - 24, 18 }, { size = 13, color = col, x = "Center" })
	if withBegin then
		Kit.button(p, theme, "Begin", theme.buttons.primary, { 14, h - 58, w - 28, 48 }, call(cb, "onBegin"), { textSize = 20, name = "Begin" })
	end
end

function fill.worlds(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { fill = "inset", name = "WorldCarousel" })
	Kit.section(p, theme, "Worlds", { 12, 8, w - 24, 24 })
	if h > w then
		-- L5 vertical world rail (180 x 516)
		local rowH = math.floor((h - 46 - (#d.worlds - 1) * 8) / #d.worlds)
		for i, wd in d.worlds do
			local col = Kit.rarity(theme, wd.rarity)
			local card = Kit.panel(p, theme, { 10, 40 + (i - 1) * (rowH + 8), w - 20, rowH }, { accent = col, glow = i == 1 })
			Kit.label(card, theme, wd.num, { 8, 8, w - 36, 26 }, { size = 22, color = col })
			Kit.label(card, theme, wd.name, { 8, 36, w - 36, 40 }, { size = 14, wrap = true })
			local hit = Kit.make("TextButton", { Name = "World" .. i, Size = UDim2.fromScale(1, 1), BackgroundTransparency = 1, Text = "", ZIndex = 10, Parent = card })
			Kit.bindMotion(hit)
			hit.Activated:Connect(call(cb, "onSelectWorld", wd))
		end
	else
		local n = #d.worlds
		local gap = 10
		local cw = math.floor((w - 24 - (n - 1) * gap) / n)
		local ch = h - 46
		for i, wd in d.worlds do
			local col = Kit.rarity(theme, wd.rarity)
			local card = Kit.panel(p, theme, { 12 + (i - 1) * (cw + gap), 38, cw, ch }, { accent = col, glow = i == 1 })
			Kit.label(card, theme, wd.num, { 10, 8, 44, 28 }, { size = 22, color = col })
			Kit.label(card, theme, wd.name, { 10, 40, cw - 20, 24 }, { size = 15 })
			Kit.pill(card, theme, wd.rarity, col, { cw - 86, 10, 76, 22 }, { size = 12 })
			local hit = Kit.make("TextButton", { Name = "World" .. i, Size = UDim2.fromScale(1, 1), BackgroundTransparency = 1, Text = "", ZIndex = 10, Parent = card })
			Kit.bindMotion(hit)
			hit.Activated:Connect(call(cb, "onSelectWorld", wd))
		end
	end
end

function fill.begin(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { name = "BeginBar" })
	Kit.tabs(p, theme, { 14, math.floor((h - 46) / 2), 230, 46 }, { "Normal", "Hardcore" }, d.difficulty, { onSelect = cb.onDifficulty, textSize = 15 })
	Kit.button(p, theme, "Begin", theme.buttons.primary, { w - 220, math.floor((h - 58) / 2), 206, 58 }, call(cb, "onBegin"), { textSize = 24, name = "Begin" })
end

return Kit.definePage({
	key = "ModesSelectorPage",
	title = "Stages",
	accent = "index",
	defaults = DEFAULTS,
	fill = fill,
})
