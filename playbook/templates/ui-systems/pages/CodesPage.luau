-- CodesPage — promo code redemption modal with illustrated rewards & history.
-- Layouts: LayoutCatalog CODES (L1..L5, compact 724x416 body). Ref 19.
--   L1_RibbonRewardsInput  Snipe For Packs: possible rewards strip over input + redeem
--   L2_SideRewardsRail     Untitled Anime Card Game: input + status left, reward rail right
--   L3_HistoryLedger       input strip on top, redeemed code history + rewards below
--   L4_TicketCenter        rewards left, centered ticket input, redeemed history right
--   L5_BannerStrip         promo banner on top, input strip, bottom reward row
-- callbacks: onClose, onRedeem(code)
local Kit = require(script.Parent.Parent.TemplateKit)

local DEFAULTS = {
	title = "Codes",
	code = "",
	status = "Codes are case-insensitive. Join the group for drops!",
	rewards = {
		{ name = "Gems", art = "gem", rarity = "Rare", count = 500 },
		{ name = "Keys", art = "key", rarity = "Legendary", count = 5 },
		{ name = "Potion", art = "potion", rarity = "Epic", count = 2 },
		{ name = "Crystal", art = "crystal", rarity = "Mythic", count = 3 },
	},
	history = {
		{ code = "LAUNCH2026", reward = "500 Gems" },
		{ code = "FREEGEMS", reward = "3 Keys" },
		{ code = "OPENRO", reward = "2x Luck" },
	},
	promo = { headline = "New Update Code Live!", sub = "Check the Discord server every Friday for secret drops." },
}

local fill = {}

function fill.rewards(zone, ctx)
	local theme, d = ctx.theme, ctx.data
	local w, h = ctx.w, ctx.h
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { accent = Kit.accent(theme, "codes"), name = "PossibleRewards" })
	Kit.section(p, theme, "Possible Rewards", { 12, 8, w - 24, 26 })
	if w > h * 1.4 then
		-- horizontal strip (L1: 724x190, L5: 724x132)
		local n = #d.rewards
		local gap = 12
		local maxTile = math.min(h - 46, math.floor((w - 28 - (n - 1) * gap) / n))
		local rowW = n * maxTile + (n - 1) * gap
		local x0 = math.floor((w - rowW) / 2)
		local y0 = 38 + math.floor((h - 44 - maxTile) / 2)
		for i, rw in d.rewards do
			Kit.itemTile(p, theme, rw, { x0 + (i - 1) * (maxTile + gap), y0, maxTile, maxTile }, { showName = maxTile >= 88, name = "Reward" .. i })
		end
	elseif w >= 240 then
		-- 2x2 grid (L2: 252x416, L3: 262x294)
		local gap = 10
		local tile = math.min(math.floor((w - 24 - gap) / 2), math.floor((h - 48 - gap) / 2))
		local gridW = tile * 2 + gap
		local x0 = math.floor((w - gridW) / 2)
		local y0 = 40 + math.floor((h - 48 - (tile * 2 + gap)) / 2)
		for i, rw in d.rewards do
			local col = (i - 1) % 2
			local row = (i - 1) // 2
			Kit.itemTile(p, theme, rw, { x0 + col * (tile + gap), y0 + row * (tile + gap), tile, tile }, { showName = tile >= 90, name = "Reward" .. i })
		end
	else
		-- narrow vertical column (L4: 190x416)
		local gap = 8
		local tile = math.min(w - 28, math.floor((h - 48 - (#d.rewards - 1) * gap) / #d.rewards))
		local x0 = math.floor((w - tile) / 2)
		for i, rw in d.rewards do
			Kit.itemTile(p, theme, rw, { x0, 40 + (i - 1) * (tile + gap), tile, tile }, { showName = tile >= 84, name = "Reward" .. i })
		end
	end
end

function fill.input(zone, ctx)
	local theme, d, cb = ctx.theme, ctx.data, ctx.cb
	local w, h = ctx.w, ctx.h
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { name = "CodeInputPane" })
	if h <= 130 then
		-- compact horizontal strip (L3, L5: 724x110)
		local btnW = 166
		local box = Kit.make("TextBox", {
			Name = "CodeBox",
			Position = UDim2.fromOffset(14, 18),
			Size = UDim2.fromOffset(w - btnW - 38, 48),
			BackgroundColor3 = theme.insetBg,
			Font = theme.font,
			PlaceholderText = "Enter code...",
			PlaceholderColor3 = theme.textMuted,
			Text = d.code or "",
			TextColor3 = theme.textPrimary,
			TextSize = 20,
			TextXAlignment = Enum.TextXAlignment.Left,
			ClearTextOnFocus = false,
			ZIndex = 7,
			Parent = p,
		}, {
			Kit.corner(10),
			Kit.stroke(theme.strokeHairline, 1.8, 0, true),
			Kit.make("UIPadding", { PaddingLeft = UDim.new(0, 14), PaddingRight = UDim.new(0, 14) }),
		})
		Kit.button(p, theme, "Redeem", theme.buttons.primary, { w - btnW - 14, 18, btnW, 48 }, function()
			if cb.onRedeem then
				cb.onRedeem(box.Text)
			end
		end, { textSize = 20, name = "Redeem" })
		Kit.label(p, theme, d.status, { 14, 74, w - 28, 24 }, { size = 12, font = "medium", color = theme.textMuted, name = "Status" })
	else
		-- stacked input + redeem (L1: 724x214, L2: 460x416, L4: 320x416)
		local topY = if h >= 320 then 48 else 16
		if h >= 320 then
			Kit.art(p, theme, "ticket", { math.floor((w - 86) / 2), 18, 86, 86 }, Kit.accent(theme, "codes"), { name = "TicketArt" })
			topY = 114
		end
		Kit.label(p, theme, "Enter a Promo Code", { 16, topY, w - 32, 26 }, { size = 18, x = "Center" })
		local box = Kit.make("TextBox", {
			Name = "CodeBox",
			Position = UDim2.fromOffset(20, topY + 34),
			Size = UDim2.fromOffset(w - 40, 52),
			BackgroundColor3 = theme.insetBg,
			Font = theme.font,
			PlaceholderText = "Enter code...",
			PlaceholderColor3 = theme.textMuted,
			Text = d.code or "",
			TextColor3 = theme.textPrimary,
			TextSize = 20,
			TextXAlignment = Enum.TextXAlignment.Center,
			ClearTextOnFocus = false,
			ZIndex = 7,
			Parent = p,
		}, {
			Kit.corner(10),
			Kit.stroke(Kit.accent(theme, "codes"), 2, 0.25, true),
		})
		Kit.label(p, theme, d.status, { 20, topY + 94, w - 40, 34 }, { size = 12, font = "medium", color = theme.textMuted, x = "Center", wrap = true, name = "Status" })
		local btnW = math.min(220, w - 40)
		Kit.button(p, theme, "Redeem", theme.buttons.primary, { math.floor((w - btnW) / 2), h - 66, btnW, 52 }, function()
			if cb.onRedeem then
				cb.onRedeem(box.Text)
			end
		end, { textSize = 22, name = "Redeem" })
	end
end

function fill.history(zone, ctx)
	local theme, d = ctx.theme, ctx.data
	local w, h = ctx.w, ctx.h
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { name = "CodeHistory" })
	Kit.section(p, theme, "Redeemed", { 12, 8, w - 24, 26 })
	local rowH = if w >= 300 then 58 else 72
	for i, hItem in d.history do
		local y = 42 + (i - 1) * (rowH + 8)
		if y + rowH <= h - 6 then
			local row = Kit.panel(p, theme, { 10, y, w - 20, rowH }, { fill = "inset", name = "History" .. i })
			local rw = w - 20
			if rw >= 260 then
				Kit.label(row, theme, hItem.code, { 12, 6, rw - 104, 24 }, { size = 16 })
				Kit.label(row, theme, hItem.reward, { 12, 30, rw - 104, 20 }, { size = 13, color = theme.textMuted })
				Kit.pill(row, theme, "Used", Kit.tok(theme, "positive"), { rw - 78, math.floor((rowH - 24) / 2), 68, 24 }, { size = 12 })
			else
				Kit.label(row, theme, hItem.code, { 8, 6, rw - 16, 22 }, { size = 14, x = "Center" })
				Kit.label(row, theme, hItem.reward, { 8, 28, rw - 16, 18 }, { size = 12, color = theme.textMuted, x = "Center" })
				Kit.pill(row, theme, "Used", Kit.tok(theme, "positive"), { math.floor((rw - 66) / 2), rowH - 24, 66, 20 }, { size = 12 })
			end
		end
	end
end

function fill.promo(zone, ctx)
	local theme, d = ctx.theme, ctx.data
	local w, h = ctx.w, ctx.h
	local accent = Kit.accent(theme, "codes")
	local p = Kit.panel(zone, theme, { 0, 0, w, h }, { accent = accent, glow = true, name = "PromoBanner" })
	Kit.art(p, theme, "ticket", { 18, math.floor((h - 94) / 2), 94, 94 }, accent, { name = "PromoIcon" })
	Kit.label(p, theme, d.promo.headline, { 128, 24, w - 148, 34 }, { size = 24, color = accent })
	Kit.label(p, theme, d.promo.sub, { 128, 64, w - 148, 42 }, { size = 14, font = "medium", color = theme.textMuted, wrap = true })
	Kit.pill(p, theme, "LIVE EVENT", Kit.tok(theme, "positive"), { 128, h - 38, 112, 24 }, { size = 12 })
end

return Kit.definePage({
	key = "CodesPage",
	title = "Codes",
	accent = "codes",
	defaults = DEFAULTS,
	fill = fill,
})
