-- ProfilePage — player banner, avatar, top & favourite units, lifetime stats & visibility controls.
-- Layouts: LayoutCatalog PROFILE (L1..L5). Ref 20.
--   L1_BannerTopStatsGrid  Snipe For Packs: top banner, units left, stats mid, actions right
--   L2_AvatarCardLeft      Untitled Anime Card Game: tall avatar card left, stats + units right
--   L3_CenteredAvatarPodium stats / centered avatar podium / unit showcase
--   L4_TrophyWall          compact banner, action tabs, wide trophy wall + stats
--   L5_StatsDashboard      KPI tiles row over avatar card + units showcase
-- callbacks: onClose, onTitles, onGifts, onCustomize, onToggleVisibility, onSelectUnit(u)
local Kit = require(script.Parent.Parent.TemplateKit)

local DEFAULTS = {
	title = "Profile",
	playerName = "Chrono_H3X",
	titleTag = "Shadow Monarch",
	status = "Grinding Winter Raid · Top 100",
	level = 64,
	xpFrac = 0.72,
	xpText = "14,400 / 20,000 XP",
	units = {
		{ name = "Ember Drake", rarity = "Secret", art = "boss", level = "Lv 70" },
		{ name = "Frost Fox", rarity = "Mythic", art = "unit", level = "Lv 60" },
		{ name = "Storm Hawk", rarity = "Legendary", art = "creature", level = "Lv 55" },
		{ name = "Stone Golem", rarity = "Epic", art = "unit", level = "Lv 48" },
		{ name = "Void Cat", rarity = "Secret", art = "boss", level = "Lv 65" },
		{ name = "Moss Turtle", rarity = "Rare", art = "creature", level = "Lv 40" },
	},
	stats = {
		{ label = "Wins", value = "1,284", icon = "trophy", rarity = "Legendary" },
		{ label = "Packs Opened", value = "4,920", icon = "pack", rarity = "Mythic" },
		{ label = "Playtime", value = "86h 14m", icon = "star", rarity = "Epic" },
		{ label = "Total Coins", value = "14.2M", icon = "coin", rarity = "Rare" },
	},
	actions = {
		{ text = "Titles", cb = "onTitles", color = "cta" },
		{ text = "Gifts", cb = "onGifts", color = "accent" },
		{ text = "Customise", cb = "onCustomize", color = "secondary" },
		{ text = "Visible", cb = "onToggleVisibility", color = "primary" },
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

function fill.banner(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	local accent = Kit.accent(theme, "profile")
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { accent = accent, glow = true, clip = true, name = "PlayerBanner" })
	local withActions = ctx.variant == "withActions"

	if w > h * 2.5 then
		-- wide header banner (L1: 964x170, L4: 964x120)
		local av = h - 24
		Kit.viewport(p, theme, "avatar", { 12, 12, av, av }, accent, { mount = cb.mountViewport, payload = d })
		local x = av + 26
		Kit.label(p, theme, d.playerName, { x, 12, 320, 32 }, { size = 26 })
		Kit.pill(p, theme, d.titleTag, theme.buttons.cta, { x + 330, 14, 160, 28 }, { size = 14 })
		Kit.label(p, theme, d.status, { x, 48, w - x - 20, 22 }, { size = 14, color = theme.textMuted })
		Kit.progress(p, theme, { x, h - 38, w - x - 20, 22 }, d.xpFrac, accent, `Level {d.level}  ·  {d.xpText}`, { textSize = 13 })
	elseif w > h * 1.5 then
		-- L5 compact split avatar card (460 x 210)
		local av = h - 24
		Kit.viewport(p, theme, "avatar", { 12, 12, av, av }, accent, { mount = cb.mountViewport, payload = d })
		local x = av + 22
		local tw = w - x - 12
		Kit.label(p, theme, d.playerName, { x, 10, tw, 26 }, { size = 20 })
		Kit.pill(p, theme, d.titleTag, theme.buttons.cta, { x, 40, math.min(tw, 150), 22 }, { size = 12 })
		Kit.progress(p, theme, { x, 70, tw, 18 }, d.xpFrac, accent, `Lv {d.level}`, { textSize = 12 })
		if withActions then
			local bw = math.floor((tw - 10) / 2)
			for i, a in d.actions do
				local col = (i - 1) % 2
				local row = (i - 1) // 2
				Kit.button(p, theme, a.text, theme.buttons[a.color] or theme.buttons.secondary, { x + col * (bw + 10), h - 86 + row * 42, bw, 32 }, call(cb, a.cb), { textSize = 13, name = "Act" .. i })
			end
		end
	else
		-- tall avatar card / podium (L2: 320x516, L3: 380x516, L5: 360x354)
		Kit.pill(p, theme, d.titleTag, theme.buttons.cta, { math.floor((w - 170) / 2), 12, 170, 26 }, { size = 13 })
		local btnRoom = if withActions then 104 else 12
		local vpH = math.max(100, h - 46 - 90 - btnRoom)
		Kit.viewport(p, theme, "avatar", { 14, 44, w - 28, vpH }, accent, { mount = cb.mountViewport, payload = d })
		local y = 44 + vpH + 6
		Kit.label(p, theme, d.playerName, { 12, y, w - 24, 28 }, { size = 22, x = "Center" })
		Kit.label(p, theme, d.status, { 12, y + 28, w - 24, 20 }, { size = 12, color = theme.textMuted, x = "Center" })
		Kit.progress(p, theme, { 14, y + 54, w - 28, 20 }, d.xpFrac, accent, `Lv {d.level}`, { textSize = 12 })
		if withActions then
			local bw = math.floor((w - 36) / 2)
			for i, a in d.actions do
				local col = (i - 1) % 2
				local row = (i - 1) // 2
				Kit.button(p, theme, a.text, theme.buttons[a.color] or theme.buttons.secondary, { 12 + col * (bw + 12), h - 96 + row * 46, bw, 36 }, call(cb, a.cb), { textSize = 14, name = "Act" .. i })
			end
		end
	end
end

function fill.units(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { name = "TopUnits" })
	Kit.section(p, theme, "Top & Favourite Units", { 12, 8, w - 24, 26 })
	Kit.grid(p, theme, { 4, 38, w - 8, h - 42 }, {
		minW = if w >= 500 then 148 else 112,
		aspect = 1.05,
		gap = 10,
		count = #d.units,
		build = function(cell, i, cw, ch)
			local u = d.units[i]
			Kit.itemTile(cell, theme, { name = u.name, rarity = u.rarity, art = u.art, badge = u.level }, { 0, 0, cw, ch })
			local hit = Kit.make("TextButton", { Name = "Select", Size = UDim2.fromScale(1, 1), BackgroundTransparency = 1, Text = "", ZIndex = 11, Parent = cell })
			Kit.bindMotion(hit)
			hit.Activated:Connect(call(cb, "onSelectUnit", u))
		end,
	})
end

function fill.stats(zone, ctx)
	local theme, d = ctx.theme, ctx.data
	local w, h = ctx.w, ctx.h
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { name = "LifetimeStats" })
	if w > h * 3 then
		-- L5 top KPI tiles row (964 x 150)
		local n = #d.stats
		local gap = 12
		local cw = math.floor((w - 28 - (n - 1) * gap) / n)
		for i, s in d.stats do
			local col = Kit.rarity(theme, s.rarity)
			local card = Kit.panel(p, theme, { 14 + (i - 1) * (cw + gap), 14, cw, h - 28 }, { fill = "inset", accent = col, name = "Kpi" .. i })
			Kit.art(card, theme, s.icon, { 12, math.floor((h - 28 - 54) / 2), 54, 54 }, col)
			Kit.label(card, theme, s.label, { 76, 22, cw - 86, 22 }, { size = 14, color = theme.textMuted })
			Kit.label(card, theme, s.value, { 76, 48, cw - 86, 32 }, { size = 24, color = col })
		end
	elseif w >= 460 then
		-- L2 (632x250) / L5 (492x210) 2x2 stat grid
		Kit.section(p, theme, "Lifetime Stats", { 12, 8, w - 24, 26 })
		local gap = 10
		local cw = math.floor((w - 24 - gap) / 2)
		local ch = math.floor((h - 46 - gap) / 2)
		for i, s in d.stats do
			local col = Kit.rarity(theme, s.rarity)
			local c = (i - 1) % 2
			local r = (i - 1) // 2
			local card = Kit.panel(p, theme, { 12 + c * (cw + gap), 40 + r * (ch + gap), cw, ch }, { fill = "inset", accent = col })
			Kit.art(card, theme, s.icon, { 12, math.floor((ch - 48) / 2), 48, 48 }, col)
			Kit.label(card, theme, s.label, { 70, 14, cw - 80, 22 }, { size = 14, color = theme.textMuted })
			Kit.label(card, theme, s.value, { 70, 38, cw - 80, 30 }, { size = 22, color = col })
		end
	else
		-- vertical stat rows (L1: 300x334, L3: 280x516, L4: 332x320)
		Kit.section(p, theme, "Lifetime Stats", { 12, 8, w - 24, 26 })
		local rowH = math.min(68, math.floor((h - 48 - (#d.stats - 1) * 8) / #d.stats))
		for i, s in d.stats do
			Kit.statRow(p, theme, { 12, 42 + (i - 1) * (rowH + 8), w - 24, rowH }, { label = s.label, value = s.value, icon = s.icon, color = Kit.rarity(theme, s.rarity) })
		end
	end
end

function fill.actions(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	local n = #d.actions
	local gap = 10
	if w > h then
		local bw = math.floor((w - (n - 1) * gap) / n)
		for i, a in d.actions do
			Kit.button(zone, theme, a.text, theme.buttons[a.color] or theme.buttons.secondary, { (i - 1) * (bw + gap), 0, bw, h }, call(cb, a.cb), { textSize = 16, name = "Act" .. i })
		end
	else
		local bh = math.floor((h - (n - 1) * gap) / n)
		for i, a in d.actions do
			Kit.button(zone, theme, a.text, theme.buttons[a.color] or theme.buttons.secondary, { 0, (i - 1) * (bh + gap), w, bh }, call(cb, a.cb), { textSize = 15, name = "Act" .. i })
		end
	end
end

return Kit.definePage({
	key = "ProfilePage",
	title = "Profile",
	accent = "profile",
	defaults = DEFAULTS,
	fill = fill,
})
