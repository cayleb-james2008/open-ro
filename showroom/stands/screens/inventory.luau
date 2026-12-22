-- Everything a player owns. Tap a thing to read what it is and to do something with it.
-- local bag = Inventory(core, {
--     items = { { name = "Red Hat", icon = "star", count = 2, text = "Makes you run faster.", color = "gold" } },
--     action = "Wear", use = function(item) core.ask("wear", item.name) end })
-- bag.open() bag.close() bag.set(items) -- give it the new list whenever something changed
local CELL = Vector2.new(84, 84) -- pixels on a phone

return function(core, options)
	local ui = core.ui
	local items, chosen, card, tiles = options.items or {}, nil, nil, {}
	local menu = ui.menu({ title = options.title or "Backpack", icon = "bag", size = "large", button = options.button })
	local empty = ui.text(
		menu.body,
		{ order = 1, align = "center", text = options.empty or "Nothing here yet. Go and find something!" }
	)
	local grid = ui.grid(menu.body, { order = 3, cell = CELL, gap = 9 })

	-- The card at the top belongs to the thing that was tapped last.
	local function choose(item)
		chosen = item
		if card then
			card:Destroy()
		end
		card = item
			and ui.card(menu.body, {
				order = 2,
				icon = item.icon,
				color = item.color,
				title = item.name,
				text = item.text or "",
				button = options.use and {
					text = options.action or "Use",
					color = "good",
					press = function()
						options.use(item)
					end,
				},
			})
		for other, tile in tiles do
			tile.set({ color = if other == item then "gold" else "plain" })
		end
	end

	local bag = { open = menu.open, close = menu.close }
	function bag.set(list)
		local before = chosen and chosen.name
		items, tiles, chosen = list, {}, nil
		for _, old in grid:GetChildren() do
			if old:IsA("GuiObject") then
				old:Destroy()
			end
		end
		for index, item in items do
			local tile, set = ui.button(grid, {
				name = item.name,
				icon = item.icon,
				iconColor = item.color,
				color = "plain",
				size = UDim2.fromScale(1, 1),
				order = index,
				high = 80,
				sound = "tap",
				press = function()
					choose(item)
				end,
			})
			if (item.count or 1) > 1 then
				-- How many of them, in the lower corner.
				local words = `x{ui.short(item.count)}`
				local corner = {
					color = "pill",
					padding = 3,
					size = UDim2.fromOffset(16 + 10 * #words, 24),
					anchor = Vector2.one,
					position = UDim2.new(1, 3, 1, 1),
				}
				ui.text(ui.panel(tile, corner), { look = "small", align = "center", text = words })
			end
			tiles[item] = { set = set }
			if item.name == before then
				chosen = item
			end
		end
		empty.Visible = #items == 0
		choose(chosen or items[1])
	end
	bag.set(items)
	return bag
end
