-- RebirthPage — prestige / rebirth milestones, keep-vs-reset breakdown, and confirm.
-- Layouts: LayoutCatalog REBIRTH (L1..L5).
--   L1_ChecklistConfirm   Snipe For Packs: emblem + confirm left, checklist + gains right
--   L2_LadderRight        Untitled Anime Card Game: gains + checklist left, rebirth ladder right
--   L3_CenterEmblem       checklist / center emblem + confirm / gains
--   L4_TopLadderStrip     horizontal rebirth ladder over gains + checklist
--   L5_KeepResetCompare   Keep / Reset / Gain 3-column split + bottom confirm bar
-- callbacks: onClose, onRebirth, onSelectTier(t)
local Kit = require(script.Parent.Parent.TemplateKit)

local DEFAULTS = {
	title = "Rebirth",
	tier = 3,
	nextTier = 4,
	ready = true,
	reqs = {
		{ label = "Coins", have = 120000, need = 100000, text = "120K / 100K", done = true, art = "coin" },
		{ label = "Zone Bosses", have = 5, need = 5, text = "5 / 5", done = true, art = "boss" },
		{ label = "Mythic Unit", have = 1, need = 1, text = "1 / 1", done = true, art = "unit" },
	},
	keep = { "All Units & Cards", "Game Passes", "Gems & Keys", "Index Progress" },
	reset = { "Zone Progress", "Current Coins", "Wave Streak", "Basic Upgrades" },
	gain = { "+50% All Coins", "+25% Rare Luck", "+1 Team Slot", "Rebirth IV Crest" },
	ladder = {
		{ tier = "I", bonus = "+25% Coins", done = true, rarity = "Rare" },
		{ tier = "II", bonus = "+15% Luck", done = true, rarity = "Epic" },
		{ tier = "III", bonus = "+1 Slot", done = true, rarity = "Legendary" },
		{ tier = "IV", bonus = "+50% Coins", current = true, rarity = "Mythic" },
		{ tier = "V", bonus = "2x Gems", rarity = "Secret" },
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
	local accent = Kit.accent(theme, "rebirth")
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { accent = accent, glow = true, name = "RebirthEmblem" })
	Kit.pill(p, theme, `Current Tier {d.tier}`, theme.insetBg, { math.floor((w - 150) / 2), 10, 150, 24 }, { size = 13 })
	local compact = h < 320
	local art = if compact then 82 else math.min(w - 60, 170)
	local artY = if compact then 40 else 54
	Kit.art(p, theme, "trophy", { math.floor((w - art) / 2), artY, art, art }, accent, { name = "Crest" })
	Kit.label(p, theme, `Rebirth {d.nextTier}`, { 12, artY + art + 6, w - 24, 28 }, { size = if compact then 22 else 28, x = "Center", color = accent })
	if not compact then
		Kit.label(p, theme, "Permanent multiplier boost", { 12, artY + art + 42, w - 24, 22 }, { size = 14, color = theme.textMuted, x = "Center" })
	end
	if ctx.variant == "withConfirm" then
		local bh = if compact then 44 else 52
		Kit.button(p, theme, if d.ready then "Rebirth Now" else "Locked", if d.ready then theme.buttons.primary else theme.buttons.secondary, { 14, h - bh - 12, w - 28, bh }, call(cb, "onRebirth"), { textSize = if compact then 18 else 20, name = "Rebirth" })
	end
end

function fill.reqs(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { name = "Requirements" })
	Kit.section(p, theme, "Requirements", { 14, 8, w - 28, 26 })
	local withBtn = ctx.variant == "withConfirm"
	if h < 210 and w >= 480 then
		-- L2 compact horizontal requirements + confirm button
		local gap = 8
		local n = #d.reqs
		local cw = math.floor((w - 24 - (n - 1) * gap) / n)
		local ch = h - (if withBtn then 96 else 44)
		for i, r in d.reqs do
			local col = if r.done then Kit.tok(theme, "positive") else Kit.accent(theme, "rebirth")
			local card = Kit.panel(p, theme, { 12 + (i - 1) * (cw + gap), 38, cw, ch }, { fill = "inset", accent = col, name = "Req" .. i })
			Kit.art(card, theme, r.art, { 8, 8, 26, 26 }, col)
			Kit.label(card, theme, r.label, { 40, 8, cw - 48, 22 }, { size = 14 })
			Kit.label(card, theme, r.text, { 8, 36, cw - 16, 18 }, { size = 13, color = col })
			Kit.progress(card, theme, { 8, ch - 20, cw - 16, 12 }, r.have / r.need, col)
		end
	else
		local btnRoom = if withBtn then 64 else 12
		local rowH = math.min(54, math.floor((h - 46 - btnRoom - (#d.reqs - 1) * 8) / #d.reqs))
		for i, r in d.reqs do
			local y = 44 + (i - 1) * (rowH + 8)
			local col = if r.done then Kit.tok(theme, "positive") else Kit.accent(theme, "rebirth")
			local row = Kit.panel(p, theme, { 12, y, w - 24, rowH }, { fill = "inset", accent = col, name = "Req" .. i })
			local rw = w - 24
			local icon = math.min(rowH - 12, 30)
			Kit.art(row, theme, r.art, { 8, math.floor((rowH - icon) / 2), icon, icon }, col)
			Kit.label(row, theme, r.label, { icon + 16, 4, rw - icon - 120, 20 }, { size = 14 })
			Kit.label(row, theme, r.text, { rw - 110, 4, 98, 20 }, { size = 13, x = "Right", color = col })
			Kit.progress(row, theme, { icon + 16, rowH - 18, rw - icon - 28, 12 }, r.have / r.need, col)
		end
	end
	if withBtn then
		Kit.button(p, theme, if d.ready then "Rebirth Now" else "Locked", if d.ready then theme.buttons.primary else theme.buttons.secondary, { 12, h - 52, w - 24, 42 }, call(cb, "onRebirth"), { textSize = 18, name = "Rebirth" })
	end
end

local function bulletColumn(parent: Instance, theme: any, title: string, items: { string }, color: Color3, r: { number })
	local col = Kit.panel(parent, theme, r, { fill = "inset", accent = color, name = title })
	Kit.section(col, theme, title, { 10, 8, r[3] - 20, 26 }, { color = color })
	local rowH = math.min(44, math.floor((r[4] - 46) / #items))
	for i, line in items do
		Kit.label(col, theme, "• " .. line, { 12, 40 + (i - 1) * rowH, r[3] - 24, rowH }, { size = 14, wrap = true })
	end
end

function fill.gains(zone, ctx)
	local theme, d = ctx.theme, ctx.data
	local w, h = ctx.w, ctx.h
	if ctx.variant == "keep" then
		bulletColumn(zone, theme, "You Keep", d.keep, Kit.tok(theme, "positive"), { 0, 0, w, h })
	elseif ctx.variant == "reset" then
		bulletColumn(zone, theme, "Resets", d.reset, Kit.tok(theme, "negative"), { 0, 0, w, h })
	elseif ctx.variant == "gain" then
		bulletColumn(zone, theme, "You Gain", d.gain, Kit.tok(theme, "currency"), { 0, 0, w, h })
	elseif w >= 520 then
		local gap = 10
		local cw = math.floor((w - gap * 2) / 3)
		bulletColumn(zone, theme, "Keep", d.keep, Kit.tok(theme, "positive"), { 0, 0, cw, h })
		bulletColumn(zone, theme, "Reset", d.reset, Kit.tok(theme, "negative"), { cw + gap, 0, cw, h })
		bulletColumn(zone, theme, "Gain", d.gain, Kit.tok(theme, "currency"), { (cw + gap) * 2, 0, cw, h })
	else
		bulletColumn(zone, theme, "Rewards", d.gain, Kit.tok(theme, "currency"), { 0, 0, w, h })
	end
end

function fill.ladder(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { name = "RebirthLadder" })
	Kit.section(p, theme, "Rebirth Ladder", { 12, 8, w - 24, 26 })
	local horiz = w > h
	local n = #d.ladder
	if horiz then
		local gap = 10
		local cw = math.floor((w - 24 - (n - 1) * gap) / n)
		for i, t in d.ladder do
			local col = Kit.rarity(theme, t.rarity)
			local card = Kit.panel(p, theme, { 12 + (i - 1) * (cw + gap), 40, cw, h - 50 }, { fill = "inset", accent = col, glow = t.current, name = "Tier" .. i })
			Kit.label(card, theme, "Tier " .. t.tier, { 8, 8, cw - 16, 24 }, { size = 18, x = "Center", color = col })
			Kit.label(card, theme, t.bonus, { 8, 34, cw - 16, 22 }, { size = 14, x = "Center" })
			Kit.pill(card, theme, if t.done then "Done" elseif t.current then "Next" else "Locked", if t.done then Kit.tok(theme, "positive") elseif t.current then theme.buttons.cta else theme.buttons.secondary, { math.floor((cw - 76) / 2), h - 82, 76, 22 }, { size = 12 })
		end
	else
		local rowH = math.floor((h - 46 - (n - 1) * 8) / n)
		for i, t in d.ladder do
			local col = Kit.rarity(theme, t.rarity)
			local row = Kit.panel(p, theme, { 12, 40 + (i - 1) * (rowH + 8), w - 24, rowH }, { fill = "inset", accent = col, glow = t.current, name = "Tier" .. i })
			local rw = w - 24
			Kit.art(row, theme, "trophy", { 10, math.floor((rowH - 42) / 2), 42, 42 }, col)
			Kit.label(row, theme, "Rebirth " .. t.tier, { 62, 10, rw - 150, 24 }, { size = 17, color = col })
			Kit.label(row, theme, t.bonus, { 62, 36, rw - 150, 22 }, { size = 14, color = theme.textMuted })
			Kit.pill(row, theme, if t.done then "Done" elseif t.current then "Next" else "Locked", if t.done then Kit.tok(theme, "positive") elseif t.current then theme.buttons.cta else theme.buttons.secondary, { rw - 82, math.floor((rowH - 26) / 2), 72, 26 }, { size = 12 })
			local hit = Kit.make("TextButton", { Name = "PickTier", Size = UDim2.fromScale(1, 1), BackgroundTransparency = 1, Text = "", ZIndex = 10, Parent = row })
			Kit.bindMotion(hit)
			hit.Activated:Connect(call(cb, "onSelectTier", t))
		end
	end
end

function fill.confirm(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { accent = Kit.accent(theme, "rebirth"), name = "ConfirmBar" })
	Kit.label(p, theme, `Ready for Rebirth {d.nextTier} — all 3 requirements met`, { 16, 12, w - 280, 28 }, { size = 18 })
	Kit.progress(p, theme, { 16, h - 38, w - 280, 22 }, 1, Kit.tok(theme, "positive"), "3 / 3 Ready", { textSize = 13 })
	Kit.button(p, theme, "Rebirth Now", theme.buttons.primary, { w - 240, math.floor((h - 56) / 2), 224, 56 }, call(cb, "onRebirth"), { textSize = 22, name = "Rebirth" })
end

return Kit.definePage({
	key = "RebirthPage",
	title = "Rebirth",
	accent = "rebirth",
	defaults = DEFAULTS,
	fill = fill,
})
