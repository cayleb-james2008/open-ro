-- Seven days of gifts. The ones from before have a check, today's shines, and the others wait.
-- local gift = DailyGift(core, { day = 3, ready = true, -- ready: today's has not been picked up yet
--     gifts = { { icon = "coin", text = "100" }, { icon = "gem", text = "5" } }, -- seven of them
--     claim = function(day) core.ask("dailyGift") end })
-- gift.open() gift.close() gift.set(4, false) -- another day, and whether something is waiting
return function(core, options)
	local ui = core.ui
	local menu = ui.menu({
		title = options.title or "Daily gift",
		icon = "gift",
		color = options.color,
		button = options.button,
	})
	local day, ready = options.day or 1, options.ready ~= false
	local card, week = nil, nil

	local function build()
		if card then
			card:Destroy()
			week:Destroy()
		end
		local today = options.gifts[day]
		card = ui.card(menu.body, {
			order = 1,
			icon = today.icon,
			color = "gold",
			title = `Day {day}: {today.text}`,
			text = if ready then "Your gift is here!" else "See you tomorrow for the next one.",
			button = {
				text = if ready then "Pick up" else "Done",
				color = "good",
				disabled = not ready,
				press = function()
					ready = false
					options.claim(day)
					build()
				end,
			},
		})
		-- On a phone all days are in one line, elsewhere there is room for large ones.
		local small = core.device() == "phone"
		week = ui.grid(
			menu.body,
			{ order = 2, cell = if small then Vector2.new(66, 104) else Vector2.new(120, 122), gap = 8 }
		)
		for index, gift in options.gifts do
			local past = index < day or index == day and not ready
			local now = index == day and ready
			local box = ui.panel(
				week,
				{ order = index, padding = 6, color = if now then "gold" elseif past then "plain" else "panel" }
			)
			ui.text(box, { look = "small", text = `Day {index}` })
			ui.icon(box, {
				icon = if past then "check" else gift.icon,
				color = if past then "good" else nil,
				pixels = if small then 36 else 48,
			})
			ui.text(box, { look = "small", text = gift.text })
			if now then
				core.effects.pop(box)
			end
		end
	end
	build()

	return {
		open = menu.open,
		close = menu.close,
		set = function(newDay, isReady)
			day, ready = newDay, isReady
			build()
		end,
	}
end
