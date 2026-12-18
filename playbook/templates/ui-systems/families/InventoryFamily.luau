--[[ Inventory family — shared fillers for SellPage, UnitsBinderPage and ItemsPage.

     All three use LayoutCatalog INVENTORY (L1..L5); a page passes a `mode` that
     supplies its words, entries and actions:

       mode = {
         key, title, accent,
         defaults = { entries = { {name, rarity, art, count?, level?, value?, new?, badge?} },
                      capacity = "24/120", selectedIndex = 1, ... },
         stats(entry) -> { {label, value, icon} },     -- inspector rows
         note(entry) -> string?,                       -- inspector footnote
         primary  = { text, callback, color = "primary" },
         secondary= { text, callback, color = "secondary" },
         danger   = { text, callback },
         toolbar  = { {text, callback, color} },       -- buttons beside search
         dock     = { title, sub, action = {text, callback} },
         bar      = { summary(data) -> string, chips = {..}, action = {text, callback} },
         compareTitles = { current = "Equipped", selected = "Selected" },
         tileBadge(entry) -> string?                   -- small pill on grid tiles
       } ]]

local Kit = require(script.Parent.Parent.TemplateKit)

local Family = {}

local function call(cb: any, name: string?, ...: any)
	local args = table.pack(...)
	return function()
		local fn = name and cb[name]
		if fn then
			fn(table.unpack(args, 1, args.n))
		end
	end
end

local function colorOf(theme: any, key: string?): Color3
	return theme.buttons[key or "primary"] or theme.buttons.primary
end

local function selected(d: any): any
	return d.entries[d.selectedIndex or 1]
end

local function tileFor(mode: any, e: any): any
	return {
		name = e.name,
		rarity = e.rarity,
		art = e.art,
		count = e.count,
		new = e.new,
		badge = if mode.tileBadge then mode.tileBadge(e) else nil,
		badgeColor = e.badgeColor,
		locked = e.locked,
	}
end

function Family.define(mode: any)
	local fill = {}

	function fill.detail(zone, ctx)
		local theme, d, cb = ctx.theme, ctx.data, ctx.cb
		local e = selected(d)
		local w, h = ctx.w, ctx.h
		local col = Kit.rarity(theme, e.rarity)
		local p = Kit.panel(zone, theme, { 0, 0, w, h }, { accent = col, glow = true, name = "Inspector" })
		if w > h * 2.2 then
			-- L2 wide top hero spotlight banner (964 x 196)
			local art = h - 24
			Kit.itemTile(p, theme, { art = e.art, rarity = e.rarity }, { 12, 12, art, art }, { showName = false, name = "Preview" })
			local x = art + 26
			local btnColW = 216
			local midW = w - x - btnColW - 28
			Kit.label(p, theme, e.name, { x, 12, midW - 110, 30 }, { size = 24, name = "EntryName" })
			Kit.pill(p, theme, e.rarity, col, { x + midW - 102, 14, 102, 26 }, { size = 13, name = "Rarity" })
			local stats = mode.stats(e)
			local gap = 8
			local sw = math.floor((midW - (#stats - 1) * gap) / #stats)
			for i, st in stats do
				Kit.statRow(p, theme, { x + (i - 1) * (sw + gap), 54, sw, 52 }, st)
			end
			local note = mode.note and mode.note(e)
			if note then
				Kit.label(p, theme, note, { x, h - 42, midW, 28 }, { size = 13, font = "medium", color = theme.textMuted, name = "Note" })
			end
			local bx = w - btnColW - 14
			local bh, bgap = 46, 12
			local by0 = math.floor((h - (bh * 3 + bgap * 2)) / 2)
			Kit.button(p, theme, mode.primary.text, colorOf(theme, mode.primary.color), { bx, by0, btnColW, bh }, call(cb, mode.primary.callback, e), { textSize = 18, name = "Primary" })
			Kit.button(p, theme, mode.secondary.text, colorOf(theme, mode.secondary.color), { bx, by0 + bh + bgap, btnColW, bh }, call(cb, mode.secondary.callback, e), { textSize = 16, name = "Secondary" })
			Kit.button(p, theme, mode.danger.text, theme.buttons.danger, { bx, by0 + (bh + bgap) * 2, btnColW, bh }, call(cb, mode.danger.callback, e), { textSize = 17, name = "Danger" })
			return
		end
		Kit.label(p, theme, e.name, { 12, 10, w - 24, 28 }, { size = 20, name = "EntryName" })
		Kit.label(p, theme, e.rarity .. (if e.level then "  ·  " .. e.level else ""), { 12, 38, w - 24, 20 }, { size = 14, color = col, name = "Rarity" })
		local art = math.min(w - 24, math.floor(h * 0.36))
		Kit.itemTile(p, theme, { art = e.art, rarity = e.rarity }, { math.floor((w - art) / 2), 64, art, art }, { showName = false, name = "Preview" })
		local y = 64 + art + 10
		local stats = mode.stats(e)
		local rowH, gap = 34, 6
		local room = h - 60 - y
		local note = mode.note and mode.note(e)
		local noteH = if note and room >= rowH * 2 + 40 then 34 else 0
		local fit = math.min(#stats, math.floor((room - noteH + gap) / (rowH + gap)))
		for i = 1, fit do
			Kit.statRow(p, theme, { 12, y + (i - 1) * (rowH + gap), w - 24, rowH }, stats[i])
		end
		if noteH > 0 then
			Kit.label(p, theme, note, { 12, y + fit * (rowH + gap), w - 24, noteH }, { size = 12, font = "medium", color = theme.textMuted, wrap = true, name = "Note" })
		end
		local bw = math.floor((w - 24 - 12) / 2)
		Kit.button(p, theme, mode.primary.text, colorOf(theme, mode.primary.color), { 12, h - 56, bw, 44 }, call(cb, mode.primary.callback, e), { name = "Primary" })
		Kit.button(p, theme, mode.danger.text, theme.buttons.danger, { 24 + bw, h - 56, bw, 44 }, call(cb, mode.danger.callback, e), { name = "Danger" })
	end

	function fill.toolbar(zone, ctx)
		local theme, d, cb = ctx.theme, ctx.data, ctx.cb
		local w, h = ctx.w, ctx.h
		if h > w then
			-- L2 vertical filter & search control rail (220 x 308)
			local p = Kit.panel(zone, theme, { 0, 0, w, h }, { name = "FilterRail" })
			Kit.section(p, theme, "Controls", { 12, 8, w - 24, 26 })
			Kit.searchBox(p, theme, { 10, 40, w - 20, 40 }, "Search...", cb.onSearch)
			local y = 90
			for i, t in mode.toolbar do
				Kit.button(p, theme, t.text, colorOf(theme, t.color), { 10, y, w - 20, 42 }, call(cb, t.callback), { textSize = 15, name = "Tool" .. i })
				y += 54
			end
			local full = d.capacityFull == true
			Kit.pill(p, theme, d.capacity, if full then theme.buttons.danger else theme.insetBg, { 10, h - 46, w - 20, 36 }, { size = 15, strokeColor = if full then theme.buttons.danger else theme.strokeHairline, name = "Capacity" })
			return
		end
		local capW = 104
		local bw, gap = 116, 10
		local n = math.min(#mode.toolbar, math.max(0, math.floor((w - capW - 180 - gap) / (bw + gap))))
		local searchW = w - capW - gap - n * (bw + gap)
		Kit.searchBox(zone, theme, { 0, 0, searchW, h }, "Search " .. string.lower(mode.title) .. "...", cb.onSearch)
		for i = 1, n do
			local t = mode.toolbar[i]
			Kit.button(zone, theme, t.text, colorOf(theme, t.color), { searchW + gap + (i - 1) * (bw + gap), 0, bw, h }, call(cb, t.callback), { textSize = 15, name = "Tool" .. i })
		end
		local full = d.capacityFull == true
		Kit.pill(zone, theme, d.capacity, if full then theme.buttons.danger else theme.insetBg, { w - capW, 2, capW, h - 4 }, { size = 15, strokeColor = if full then theme.buttons.danger else theme.strokeHairline, name = "Capacity" })
	end

	function fill.grid(zone, ctx)
		local theme, d, cb = ctx.theme, ctx.data, ctx.cb
		local well = Kit.panel(zone, theme, { 0, 0, ctx.w, ctx.h }, { fill = "inset", name = "GridWell" })
		local n = #d.entries
		Kit.grid(well, theme, { 0, 0, ctx.w, ctx.h }, {
			minW = if ctx.w >= 900 then 100 else 104,
			aspect = 1.06,
			gap = 10,
			build = function(cell, i, cw, ch)
				local e = d.entries[(i - 1) % n + 1]
				Kit.itemTile(cell, theme, tileFor(mode, e), { 0, 0, cw, ch }, { selected = i == (d.selectedIndex or 1) })
				local hit = Kit.make("TextButton", { Name = "Select", Size = UDim2.fromScale(1, 1), BackgroundTransparency = 1, Text = "", ZIndex = 11, Parent = cell })
				Kit.bindMotion(hit)
				hit.Activated:Connect(call(cb, "onSelect", e))
			end,
		})
	end

	function fill.dock(zone, ctx)
		local theme, d, cb = ctx.theme, ctx.data, ctx.cb
		local w, h = ctx.w, ctx.h
		local dock = mode.dock
		local p = Kit.panel(zone, theme, { 0, 0, w, h }, { accent = Kit.accent(theme, mode.accent), name = "Dock" })
		Kit.section(p, theme, dock.title, { 14, 10, 196, 28 })
		Kit.label(p, theme, dock.sub, { 14, 42, 196, 56 }, { size = 12, font = "medium", color = theme.textMuted, wrap = true, name = "DockSub" })
		local actionW = 186
		local x0 = 216
		local gap = 8
		local slots = 6
		local avail = w - actionW - 14 - x0 - 12
		local slot = math.min(h - 24, math.floor((avail - gap * (slots - 1)) / slots))
		local sy = math.floor((h - slot) / 2)
		for i = 1, slots do
			local e = d.entries[i]
			local x = x0 + (i - 1) * (slot + gap)
			if i <= (d.dockFilled or 4) then
				Kit.itemTile(p, theme, tileFor(mode, e), { x, sy, slot, slot }, { showName = false, name = "DockSlot" .. i })
			else
				local empty = Kit.panel(p, theme, { x, sy, slot, slot }, { fill = "inset", name = "DockSlot" .. i })
				Kit.label(empty, theme, "+", { 0, 0, slot, slot }, { size = 28, x = "Center", color = theme.textMuted })
			end
		end
		Kit.button(p, theme, dock.action.text, theme.buttons.primary, { w - actionW - 14, math.floor((h - 52) / 2), actionW, 52 }, call(cb, dock.action.callback), { textSize = 16, name = "DockAction" })
	end

	function fill.bar(zone, ctx)
		local theme, d, cb = ctx.theme, ctx.data, ctx.cb
		local w, h = ctx.w, ctx.h
		local bar = mode.bar
		local p = Kit.panel(zone, theme, { 0, 0, w, h }, { accent = Kit.accent(theme, mode.accent), name = "BulkBar" })
		Kit.label(p, theme, bar.summary(d), { 16, 0, 270, h }, { size = 18, wrap = true, name = "Summary" })
		local chips = bar.chips
		local cw, gap = 102, 10
		for i, chip in chips do
			local on = i <= 2
			Kit.button(p, theme, chip, if on then Kit.rarity(theme, chip) else theme.buttons.secondary, { 290 + (i - 1) * (cw + gap), math.floor((h - 40) / 2), cw, 40 }, call(cb, "onToggleRarity", chip), { textSize = 14, name = "Chip" .. i })
		end
		local ax = 290 + #chips * (cw + gap) + 6
		Kit.button(p, theme, bar.action.text, colorOf(theme, bar.action.color), { ax, math.floor((h - 56) / 2), w - ax - 14, 56 }, call(cb, bar.action.callback), { textSize = 20, name = "BulkAction" })
	end

	function fill.compare(zone, ctx)
		local theme, d = ctx.theme, ctx.data
		local w, h = ctx.w, ctx.h
		local isCurrent = ctx.variant == "current"
		local e = if isCurrent then d.entries[d.equippedIndex or 2] else selected(d)
		local col = Kit.rarity(theme, e.rarity)
		local p = Kit.panel(zone, theme, { 0, 0, w, h }, { accent = col, glow = not isCurrent, name = if isCurrent then "CompareCurrent" else "CompareSelected" })
		local titles = mode.compareTitles
		Kit.pill(p, theme, if isCurrent then titles.current else titles.selected, if isCurrent then theme.buttons.secondary else theme.buttons.cta, { 12, 10, 120, 26 }, { size = 13, name = "Role" })
		local art = math.min(w - 40, 150)
		Kit.itemTile(p, theme, { art = e.art, rarity = e.rarity }, { math.floor((w - art) / 2), 46, art, art }, { showName = false, name = "Preview" })
		local y = 46 + art + 8
		Kit.label(p, theme, e.name, { 10, y, w - 20, 24 }, { size = 17, x = "Center", name = "EntryName" })
		Kit.label(p, theme, e.rarity, { 10, y + 24, w - 20, 18 }, { size = 13, color = col, x = "Center", name = "Rarity" })
		y += 48
		local stats = mode.stats(e)
		local rowH = 32
		local fit = math.min(#stats, math.floor((h - y - 8 + 6) / (rowH + 6)))
		for i = 1, fit do
			Kit.statRow(p, theme, { 10, y + (i - 1) * (rowH + 6), w - 20, rowH }, stats[i])
		end
	end

	function fill.actions(zone, ctx)
		local theme, d, cb = ctx.theme, ctx.data, ctx.cb
		local e = selected(d)
		local w, h = ctx.w, ctx.h
		local list = { mode.primary, mode.secondary, mode.danger }
		local gap = 12
		local bw = math.floor((w - gap * 2) / 3)
		for i, a in list do
			local color = if a == mode.danger then theme.buttons.danger else colorOf(theme, a.color)
			Kit.button(zone, theme, a.text, color, { (i - 1) * (bw + gap), 8, bw, h - 16 }, call(cb, a.callback, e), { textSize = 18, name = "Action" .. i })
		end
	end

	return Kit.definePage({
		key = mode.key,
		title = mode.title,
		accent = mode.accent,
		defaults = mode.defaults,
		fill = fill,
	})
end

return Family
