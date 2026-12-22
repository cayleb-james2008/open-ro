-- The best players, and where you are.
-- local top = TopList(core, { title = "Most coins", rows = { { name = "Mia", score = 1250000 }, { name = "Leo", score = 98000 } },
--     you = { place = 57, score = 420 } })
-- top.open() top.close() top.set(rows, you) -- whenever the list is new
local COLORS = { "gold", Color3.fromRGB(190, 204, 226), Color3.fromRGB(226, 150, 96) }

return function(core, options)
	local ui = core.ui
	local menu = ui.menu({ title = options.title or "Top list", icon = "trophy", button = options.button })
	local lines = {}

	local function add(place, name, score, color, order)
		local box = ui.panel(menu.body, { name = `Place{place}`, order = order, padding = 7, color = color })
		local line = ui.row(box, { gap = 10 })
		local badge = ui.panel(
			line,
			{ color = COLORS[place] or "well", padding = 4, align = "center", size = UDim2.fromOffset(56, 34) }
		)
		ui.text(badge, { text = ui.short(place), lines = 1 })
		ui.text(line, { text = name, size = UDim2.new(1, -56 - 90 - 20, 0, 24) })
		ui.text(line, { text = ui.short(score), align = "right", size = UDim2.fromOffset(90, 24) })
		table.insert(lines, box)
	end

	local top = { open = menu.open, close = menu.close }
	function top.set(rows, you)
		for _, box in lines do
			box:Destroy()
		end
		lines = {}
		-- Your own line is first, so nobody has to look for it.
		if you then
			add(you.place, options.name or "You", you.score, "main", 0)
		end
		for place, row in rows do
			add(place, row.name, row.score, nil, place)
		end
	end
	top.set(options.rows or {}, options.you)
	return top
end
