-- EvolvePage (Craft / Evolve) — 5 layouts (LayoutCatalog CRAFT). Refs 01, 04, 12, 25.
--   L1_TriStageRibbon      Snipe For Packs: your unit / before>>after / evolves into + requirements strip
--   L2_RecipeTreeSplit     Untitled Anime Card Game: result + ingredients left, evolution list right
--   L3_RadialCatalystAltar materials / catalyst ring altar / fuse odds
--   L4_DualDeckCompare     two big before/after cards over stat diff + requirements
--   L5_WorkshopBlueprint   category toolbar, blueprint grid, workbench, crafting queue
-- callbacks: onClose, onPickUnit, onPassives, onConfirm, onCancel, onSelectRecipe(r),
--            onAddCatalyst(i), onFuse, onAddBooster, onCategory(name), onSearch(text),
--            onSelectBlueprint(b), onCraft, onClaim(job), mountViewport(viewport, kind, payload)
local Kit = require(script.Parent.Parent.TemplateKit)

local DEFAULTS = {
	title = "Evolve",
	ready = false,
	unit = { name = "Ember Drake", form = "Hatchling", rarity = "Mythic", level = "Lv 60" },
	evolved = { name = "Ember Drake", form = "Inferno", rarity = "Secret", level = "Lv 60" },
	stats = {
		{ label = "DMG", before = "3.95K", after = "5.27K", delta = "+33%", icon = "star" },
		{ label = "RNG", before = "25.3", after = "25.7", delta = "+1%", icon = "key" },
		{ label = "SPA", before = "3.69", after = "3.65", delta = "+1%", icon = "potion" },
		{ label = "DPS", before = "1.07K", after = "1.44K", delta = "+35%", icon = "gem" },
	},
	note = "Keeps level, XP and traits. Every stat goes up one rank.",
	materials = {
		{ name = "Spellbook", art = "scroll", rarity = "Mythic", have = 0, need = 1 },
		{ name = "Dark Gem", art = "crystal", rarity = "Epic", have = 0, need = 50 },
		{ name = "Core", art = "item", rarity = "Legendary", have = 0, need = 1 },
		{ name = "Rainbow", art = "star", rarity = "Mythic", have = 6, need = 10 },
		{ name = "Blue Star", art = "star", rarity = "Rare", have = 8, need = 25 },
		{ name = "Green Star", art = "star", rarity = "Uncommon", have = 7, need = 25 },
	},
	missing = "Need 1 more Spellbook",
	recipes = {
		{ name = "Ember Drake", into = "Inferno", rarity = "Mythic", progress = "0/6" },
		{ name = "Frost Fox", into = "Blizzard", rarity = "Legendary", progress = "Ready", ready = true },
		{ name = "Stone Golem", into = "Titan", rarity = "Epic", progress = "3/5" },
		{ name = "Storm Hawk", into = "Tempest", rarity = "Legendary", progress = "2/6" },
		{ name = "Moss Turtle", into = "Ancient", rarity = "Rare", progress = "4/4", ready = true },
		{ name = "Void Cat", into = "Eclipse", rarity = "Mythic", progress = "1/6" },
		{ name = "Sand Wyrm", into = "Dune King", rarity = "Epic", progress = "0/5" },
	},
	odds = {
		success = "72%",
		outcomes = {
			{ rarity = "Secret", chance = 0.05, text = "5%" },
			{ rarity = "Mythic", chance = 0.25, text = "25%" },
			{ rarity = "Legendary", chance = 0.7, text = "70%" },
		},
	},
	categories = { "Weapons", "Armor", "Tools", "Charms" },
	activeCategory = "Weapons",
	blueprints = {
		{ name = "Frost Blade", art = "key", rarity = "Legendary", countText = "3/4" },
		{ name = "Ember Helm", art = "trophy", rarity = "Epic", countText = "4/4" },
		{ name = "Storm Bow", art = "star", rarity = "Mythic", countText = "1/5" },
		{ name = "Iron Pick", art = "item", rarity = "Rare", countText = "2/2" },
		{ name = "Lucky Charm", art = "gem", rarity = "Epic", countText = "0/3" },
		{ name = "Void Tome", art = "scroll", rarity = "Secret", countText = "1/6" },
	},
	queue = {
		{ name = "Frost Blade", art = "key", rarity = "Legendary", time = "02:14", frac = 0.62 },
		{ name = "Ember Helm", art = "trophy", rarity = "Epic", time = "Ready!", frac = 1, ready = true },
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

local function matTile(m: any): any
	return {
		name = m.name,
		art = m.art,
		rarity = m.rarity,
		countText = `{m.have}/{m.need}`,
		short = m.have < m.need,
	}
end

local function readyCount(mats: { any }): number
	local n = 0
	for _, m in mats do
		if m.have >= m.need then
			n += 1
		end
	end
	return n
end

local fill = {}

function fill.unitSlot(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local after = ctx.variant == "after"
	local unit = if after then d.evolved else d.unit
	local col = Kit.rarity(theme, unit.rarity)
	local w, h = ctx.w, ctx.h
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { accent = if after then col else nil, glow = after, clip = true, name = if after then "EvolvesInto" else "YourUnit" })
	Kit.section(p, theme, if after then "Evolves Into" else "Your Unit", { 12, 8, w - 100, 28 })
	Kit.pill(p, theme, unit.level, theme.insetBg, { w - 82, 10, 70, 24 }, { size = 13, name = "Level" })
	local vpH = h - 40 - 100
	Kit.viewport(p, theme, if after then "boss" else "unit", { 10, 40, w - 20, vpH }, col, { name = "UnitViewport", mount = cb.mountViewport, payload = unit, seed = if after then 2 else 1 })
	Kit.label(p, theme, `{unit.name} [{unit.form}]`, { 10, h - 96, w - 20, 26 }, { size = 18, x = "Center", name = "UnitName" })
	Kit.label(p, theme, unit.rarity, { 10, h - 70, w - 20, 18 }, { size = 14, color = col, x = "Center", name = "Rarity" })
	if after then
		Kit.button(p, theme, "Passives (2)", theme.buttons.cta, { 12, h - 48, w - 24, 38 }, call(cb, "onPassives"), { name = "Passives" })
	else
		Kit.button(p, theme, "Change Unit", theme.buttons.secondary, { 12, h - 48, w - 24, 38 }, call(cb, "onPickUnit"), { name = "ChangeUnit" })
	end
end

function fill.diff(zone, ctx)
	local theme, d = ctx.theme, ctx.data
	local w, h = ctx.w, ctx.h
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { fill = "inset", name = "StatDiff" })
	local half = math.floor((w - 24 - 26) / 2)
	Kit.label(p, theme, "BEFORE", { 12, 8, half, 22 }, { size = 14, color = theme.textMuted, x = "Center" })
	Kit.label(p, theme, ">>", { 12 + half, 8, 26, 22 }, { size = 16, color = Color3.fromRGB(255, 190, 60), x = "Center" })
	Kit.label(p, theme, "AFTER", { 12 + half + 26, 8, half, 22 }, { size = 14, color = Kit.tok(theme, "positive"), x = "Center" })
	local top, noteH = 38, 32
	local n = #d.stats
	local rowH = math.min(52, math.floor((h - top - noteH - 8 - (n - 1) * 8) / n))
	for i, st in d.stats do
		Kit.statRow(p, theme, { 12, top + (i - 1) * (rowH + 8), w - 24, rowH }, st)
	end
	Kit.label(p, theme, d.note, { 12, h - noteH - 4, w - 24, noteH }, { size = 12, font = "medium", color = theme.textMuted, x = "Center", wrap = true, name = "Note" })
end

function fill.reqs(zone, ctx)
	local theme, d = ctx.theme, ctx.data
	local w, h = ctx.w, ctx.h
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { name = "Requirements" })
	Kit.section(p, theme, if ctx.zone.key == "ingredients" then "Ingredients" else "Requirements", { 12, 6, w - 120, 28 })
	Kit.label(p, theme, `{readyCount(d.materials)}/{#d.materials} ready`, { w - 112, 6, 100, 28 }, { size = 14, x = "Right", color = theme.textMuted, name = "ReadyCount" })
	local tile = h - 46
	Kit.list(p, theme, { 6, 36, w - 12, h - 40 }, {
		horizontal = true,
		itemW = tile,
		gap = 8,
		count = #d.materials,
		build = function(cell, i, cw, ch)
			Kit.itemTile(cell, theme, matTile(d.materials[i]), { 0, 0, cw, ch })
		end,
	})
end

function fill.actions(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	local primaryText = if d.ready then "Confirm" else "Missing Items"
	local primaryColor = if d.ready then theme.buttons.primary else theme.buttons.secondary
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { fill = "inset", name = "ActionBox" })
	if h >= 120 then
		local gap = 14
		local bw = math.floor((w - 24 - gap) / 2)
		Kit.button(p, theme, primaryText, primaryColor, { 12, 16, bw, 56 }, call(cb, "onConfirm"), { name = "Confirm" })
		Kit.button(p, theme, "Cancel", theme.buttons.secondary, { 12 + bw + gap, 16, bw, 56 }, call(cb, "onCancel"), { name = "Cancel" })
		if not d.ready then
			Kit.label(p, theme, d.missing, { 12, 86, w - 24, 24 }, { size = 14, color = Kit.tok(theme, "negative"), x = "Center", name = "MissingNote" })
		end
	elseif w >= 500 then
		local bw, gap = 164, 14
		if not d.ready then
			Kit.label(p, theme, d.missing, { 14, 0, w - bw * 2 - gap - 40, h }, { size = 15, color = Kit.tok(theme, "negative"), name = "MissingNote" })
		end
		Kit.button(p, theme, primaryText, primaryColor, { w - bw * 2 - gap - 12, math.floor((h - 50) / 2), bw, 50 }, call(cb, "onConfirm"), { name = "Confirm" })
		Kit.button(p, theme, "Cancel", theme.buttons.secondary, { w - bw - 12, math.floor((h - 50) / 2), bw, 50 }, call(cb, "onCancel"), { name = "Cancel" })
	else
		local gap = 12
		local bw = math.floor((w - 20 - gap) / 2)
		Kit.button(p, theme, primaryText, primaryColor, { 10, 8, bw, h - 16 }, call(cb, "onConfirm"), { name = "Confirm" })
		Kit.button(p, theme, "Cancel", theme.buttons.secondary, { 10 + bw + gap, 8, bw, h - 16 }, call(cb, "onCancel"), { name = "Cancel" })
	end
end

function fill.result(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	local unit = d.evolved
	local col = Kit.rarity(theme, unit.rarity)
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { accent = col, glow = true, clip = true, name = "Result" })
	local vpW = 220
	Kit.viewport(p, theme, "unit", { 8, 8, vpW, h - 16 }, col, { name = "UnitViewport", mount = cb.mountViewport, payload = unit })
	local x = vpW + 20
	local tw = w - x - 12
	Kit.label(p, theme, `{unit.name} [{unit.form}]`, { x, 10, tw, 30 }, { size = 22, name = "UnitName" })
	Kit.label(p, theme, `{d.unit.rarity} >> {unit.rarity}`, { x, 40, tw, 20 }, { size = 14, color = col, name = "Rarity" })
	local top = 70
	local rowH = math.floor((h - top - 12 - 3 * 6) / 4)
	for i, st in d.stats do
		Kit.statRow(p, theme, { x, top + (i - 1) * (rowH + 6), tw, rowH }, st)
	end
end

function fill.recipes(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { name = "Recipes" })
	Kit.section(p, theme, "Evolutions", { 12, 8, w - 24, 28 })
	Kit.searchBox(p, theme, { 10, 42, w - 20, 38 }, "Search units...", cb.onSearch)
	Kit.list(p, theme, { 4, 88, w - 8, h - 92 }, {
		itemH = 66,
		gap = 8,
		count = #d.recipes,
		build = function(cell, i, cw, ch)
			local r = d.recipes[i]
			local col = Kit.rarity(theme, r.rarity)
			local row = Kit.panel(cell, theme, { 0, 0, cw, ch }, { accent = if i == 1 then col else nil, glow = i == 1, name = "RecipeRow" })
			Kit.itemTile(row, theme, { art = "unit", rarity = r.rarity }, { 6, 6, ch - 12, ch - 12 }, { showName = false })
			local x = ch + 2
			Kit.label(row, theme, r.name, { x, 8, cw - x - 92, 24 }, { size = 16, name = "Name" })
			Kit.label(row, theme, ">> " .. r.into, { x, 32, cw - x - 92, 20 }, { size = 13, color = col, name = "Into" })
			Kit.pill(row, theme, r.progress, if r.ready then Kit.tok(theme, "positive") else theme.insetBg, { cw - 84, math.floor((ch - 26) / 2), 74, 26 }, { size = 13, name = "Progress" })
			local hit = Kit.make("TextButton", {
				Name = "Select",
				Size = UDim2.fromScale(1, 1),
				BackgroundTransparency = 1,
				Text = "",
				ZIndex = 9,
				Parent = row,
			})
			Kit.bindMotion(hit)
			hit.Activated:Connect(call(cb, "onSelectRecipe", r))
		end,
	})
end

function fill.inventory(zone, ctx)
	local theme, d = ctx.theme, ctx.data
	local w, h = ctx.w, ctx.h
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { name = "Materials" })
	Kit.section(p, theme, "Materials", { 12, 8, w - 24, 28 })
	Kit.grid(p, theme, { 2, 40, w - 4, h - 44 }, {
		minW = 78,
		aspect = 1.12,
		gap = 8,
		count = #d.materials * 2,
		build = function(cell, i, cw, ch)
			local m = d.materials[(i - 1) % #d.materials + 1]
			Kit.itemTile(cell, theme, { name = m.name, art = m.art, rarity = m.rarity, count = m.have + 3 }, { 0, 0, cw, ch })
		end,
	})
end

function fill.altar(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	local accent = Kit.accent(theme, "evolve")
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { accent = accent, glow = true, clip = true, name = "CatalystAltar" })
	Kit.label(p, theme, "Catalyst Altar", { 12, 8, w - 24, 28 }, { size = 20, x = "Center", name = "AltarTitle" })
	local cx, cy, r = math.floor(w / 2), 230, 158
	for i, ring in { { r * 2 + 8, 0.35, 3 }, { r * 2 - 96, 0.55, 2 } } do
		Kit.make("Frame", {
			Name = "Ring" .. i,
			Position = UDim2.fromOffset(cx - ring[1] / 2, cy - ring[1] / 2),
			Size = UDim2.fromOffset(ring[1], ring[1]),
			BackgroundColor3 = accent,
			BackgroundTransparency = 0.9,
			ZIndex = 5,
			Parent = p,
		}, { Kit.round(), Kit.stroke(accent, ring[3], ring[2], true) })
	end
	local core = 150
	local unit = d.evolved
	Kit.viewport(p, theme, "unit", { cx - core / 2, cy - core / 2, core, core }, Kit.rarity(theme, unit.rarity), { name = "ResultViewport", mount = cb.mountViewport, payload = unit })
	local slot = 72
	for i = 1, 6 do
		local a = math.rad(-90 + (i - 1) * 60)
		local m = d.materials[i]
		local sx = math.floor(cx + math.cos(a) * r - slot / 2)
		local sy = math.floor(cy + math.sin(a) * r - slot / 2)
		Kit.itemTile(p, theme, matTile(m), { sx, sy, slot, slot }, { showName = false, name = "Catalyst" .. i })
	end
	Kit.label(p, theme, `{unit.name} [{unit.form}]`, { 12, h - 112, w - 24, 26 }, { size = 18, x = "Center", name = "ResultName" })
	Kit.button(p, theme, "Fuse", theme.buttons.cta, { cx - 110, h - 74, 220, 58 }, call(cb, "onFuse"), { textSize = 24, name = "Fuse" })
end

function fill.odds(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { name = "FuseOdds" })
	Kit.section(p, theme, "Fuse Odds", { 12, 8, w - 24, 28 })
	Kit.label(p, theme, d.odds.success, { 12, 44, w - 24, 52 }, { size = 44, color = Kit.tok(theme, "positive"), x = "Center", name = "Success" })
	Kit.label(p, theme, "Success chance", { 12, 96, w - 24, 20 }, { size = 13, color = theme.textMuted, x = "Center" })
	local y = 130
	for i, o in d.odds.outcomes do
		local col = Kit.rarity(theme, o.rarity)
		Kit.label(p, theme, o.rarity, { 12, y, w - 70, 20 }, { size = 14, color = col, name = "Outcome" .. i })
		Kit.label(p, theme, o.text, { w - 62, y, 50, 20 }, { size = 14, x = "Right" })
		Kit.progress(p, theme, { 12, y + 22, w - 24, 12 }, o.chance, col, nil, { name = "OddsBar" .. i })
		y += 50
	end
	Kit.section(p, theme, "Boosters", { 12, y + 6, w - 24, 26 })
	Kit.itemTile(p, theme, { art = "potion", rarity = "Epic", count = 2 }, { 12, y + 40, 76, 76 }, { showName = false, name = "BoosterA" })
	Kit.itemTile(p, theme, { art = "star", rarity = "Legendary", count = 1 }, { w - 88, y + 40, 76, 76 }, { showName = false, name = "BoosterB" })
	Kit.button(p, theme, "Add Booster", theme.buttons.accent, { 12, h - 52, w - 24, 42 }, call(cb, "onAddBooster"), { textSize = 16, name = "AddBooster" })
end

function fill.toolbar(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	Kit.tabs(zone, theme, { 0, 0, 560, ctx.h }, d.categories, d.activeCategory, { onSelect = cb.onCategory })
	Kit.searchBox(zone, theme, { 572, 0, ctx.w - 572, ctx.h }, "Search blueprints...", cb.onSearch)
end

function fill.blueprints(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local well = Kit.panel(zone, theme, { 0, 0, ctx.w, ctx.h }, { fill = "inset", name = "BlueprintWell" })
	Kit.grid(well, theme, { 0, 0, ctx.w, ctx.h }, {
		minW = 120,
		aspect = 1.1,
		gap = 10,
		build = function(cell, i, cw, ch)
			local b = d.blueprints[(i - 1) % #d.blueprints + 1]
			Kit.itemTile(cell, theme, b, { 0, 0, cw, ch }, { selected = i == 1 })
			local hit = Kit.make("TextButton", { Name = "Select", Size = UDim2.fromScale(1, 1), BackgroundTransparency = 1, Text = "", ZIndex = 11, Parent = cell })
			Kit.bindMotion(hit)
			hit.Activated:Connect(call(cb, "onSelectBlueprint", b))
		end,
	})
end

function fill.bench(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	local bp = d.blueprints[1]
	local col = Kit.rarity(theme, bp.rarity)
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { accent = col, glow = true, name = "Workbench" })
	Kit.section(p, theme, "Workbench", { 12, 8, w - 24, 28 })
	Kit.label(p, theme, bp.name, { 12, 38, w - 24, 26 }, { size = 20, name = "BlueprintName" })
	local slot = 70
	for i = 1, 3 do
		Kit.itemTile(p, theme, matTile(d.materials[i + 3]), { 12 + (i - 1) * (slot + 8), 76, slot, slot }, { showName = false, name = "Part" .. i })
	end
	Kit.label(p, theme, ">>", { 12 + 3 * (slot + 8), 76, 34, slot }, { size = 22, x = "Center", color = Color3.fromRGB(255, 190, 60) })
	local resX = 12 + 3 * (slot + 8) + 40
	local res = math.min(w - resX - 12, 110)
	Kit.itemTile(p, theme, { art = bp.art, rarity = bp.rarity }, { resX, 66, res, res }, { showName = false, name = "ResultPreview" })
	Kit.label(p, theme, "Craft time 2m 30s", { 12, 186, w - 24, 20 }, { size = 14, color = theme.textMuted, name = "CraftTime" })
	Kit.button(p, theme, "Craft", theme.buttons.cta, { 12, h - 64, w - 24, 52 }, call(cb, "onCraft"), { textSize = 22, name = "Craft" })
end

function fill.queue(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { name = "CraftQueue" })
	Kit.section(p, theme, "Crafting Queue", { 12, 6, w - 24, 26 })
	local rowH = math.floor((h - 40 - 8) / 2)
	for i, job in d.queue do
		local y = 36 + (i - 1) * (rowH + 6)
		Kit.itemTile(p, theme, { art = job.art, rarity = job.rarity }, { 12, y, rowH, rowH }, { showName = false })
		local x = 12 + rowH + 10
		Kit.label(p, theme, job.name, { x, y, 160, 20 }, { size = 14 })
		if job.ready then
			Kit.button(p, theme, "Claim", theme.buttons.primary, { w - 100, y + 2, 88, rowH - 4 }, call(cb, "onClaim", job), { textSize = 15, name = "Claim" })
			Kit.label(p, theme, job.time, { x, y + 20, 120, rowH - 20 }, { size = 13, color = Kit.tok(theme, "positive") })
		else
			Kit.progress(p, theme, { x, y + 24, w - x - 12, rowH - 26 }, job.frac, Kit.accent(theme, "evolve"), job.time, { textSize = 12 })
		end
	end
end

return Kit.definePage({
	key = "EvolvePage",
	title = "Evolve",
	accent = "evolve",
	defaults = DEFAULTS,
	fill = fill,
})
