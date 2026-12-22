-- The end of a round: the best three on their steps, the player's own place, and what they earned.
-- local results = RoundResults(core, { players = { { name = "Mia", score = 42 }, { name = "Leo", score = 35 } }, -- the best first
--     place = 4, rewards = { { icon = "coin", text = "+120" } }, again = function() core.ask("ready") end })
-- results.open() results.close() results.set(options) -- the same table with new content
local STEPS = {
	{ place = 2, high = 44, color = Color3.fromRGB(190, 204, 226) },
	{ place = 1, high = 62, color = "gold" },
	{ place = 3, high = 32, color = Color3.fromRGB(226, 150, 96) },
}

return function(core, options)
	local ui = core.ui
	local menu = ui.menu({ title = options.title or "Round over", icon = "trophy", button = false })
	local parts = {}

	local function build()
		for _, part in parts do
			part:Destroy()
		end
		local stage = ui.row(menu.body, { order = 1, gap = 10, align = "center" })
		stage:FindFirstChildOfClass("UIListLayout").VerticalAlignment = Enum.VerticalAlignment.Bottom
		for _, step in STEPS do
			local player = options.players[step.place]
			if player then
				local column = ui.column(
					stage,
					{ name = `Step{step.place}`, gap = 3, align = "center", size = UDim2.fromScale(0.31, 0) }
				)
				column.AutomaticSize = Enum.AutomaticSize.Y
				ui.icon(column, {
					icon = if step.place == 1 then "trophy" else "person",
					pixels = if step.place == 1 then 44 else 32,
				})
				ui.text(column, { text = player.name, lines = 1 })
				ui.text(column, { look = "small", color = "soft", text = ui.short(player.score) })
				local block = ui.panel(
					column,
					{ color = step.color, padding = 4, align = "center", size = UDim2.new(1, 0, 0, step.high) }
				)
				ui.text(block, { look = "title", text = tostring(step.place) })
			end
		end
		local card = ui.panel(menu.body, { order = 2, padding = 10 })
		local line = ui.row(card, { gap = 12 })
		local mine = ui.column(line, { gap = 4, size = UDim2.new(1, if options.again then -160 else 0, 0, 0) })
		mine.AutomaticSize = Enum.AutomaticSize.Y
		ui.text(mine, { text = if options.place == 1 then "You won!" else `You are number {options.place}` })
		local earned = ui.row(mine, { gap = 8 })
		for _, reward in options.rewards or {} do
			ui.icon(earned, { icon = reward.icon, pixels = 26 })
			ui.text(earned, { text = reward.text })
		end
		if options.again then
			local press = function()
				menu.close()
				options.again()
			end
			ui.button(
				line,
				{ name = "Again", text = "Play again", color = "good", size = UDim2.fromOffset(148, 48), press = press }
			)
		end
		parts = { stage, card }
	end
	build()

	return {
		open = menu.open,
		close = menu.close,
		set = function(new)
			options = new
			build()
		end,
	}
end
