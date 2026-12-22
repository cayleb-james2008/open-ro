-- What there is to do: how far the player is, and what they get for it.
-- local quests = QuestList(core, {
--     quests = { { icon = "coin", title = "Pick up 10 coins", now = 7, goal = 10, reward = "1 gem" } },
--     claim = function(quest) core.ask("questReward", quest.title) end })
-- quests.open() quests.close() quests.set(list) -- give it the new list whenever something changed
local RIGHT = 128 -- pixels for the button or the reward

return function(core, options)
	local ui = core.ui
	local menu = ui.menu({ title = options.title or "Quests", icon = "check", button = options.button })
	local rows = {}

	local function add(quest, order)
		local done = quest.now >= quest.goal
		local box = ui.panel(menu.body, { order = order, padding = 10 })
		local line = ui.row(box, { gap = 12 })
		ui.icon(line, { icon = quest.icon or "star", pixels = 42 })
		local words = ui.column(line, { gap = 5, size = UDim2.new(1, -42 - RIGHT - 24, 0, 0) })
		words.AutomaticSize = Enum.AutomaticSize.Y
		ui.text(words, { text = quest.title })
		ui.bar(words, {
			value = quest.now,
			max = quest.goal,
			text = `{ui.short(math.min(quest.now, quest.goal))} / {ui.short(quest.goal)}`,
			color = if done then "good" else "gold",
			size = UDim2.new(1, 0, 0, 24),
		})
		if quest.claimed then
			ui.icon(
				ui.column(line, { size = UDim2.fromOffset(RIGHT, 40), align = "center" }),
				{ icon = "check", color = "good", pixels = 36 }
			)
		elseif done then
			ui.button(line, {
				name = "PickUp",
				text = quest.reward,
				icon = "gift",
				color = "good",
				size = UDim2.fromOffset(RIGHT, 48),
				press = function()
					options.claim(quest)
				end,
			})
		else
			local prize = ui.column(line, { gap = 0, size = UDim2.fromOffset(RIGHT, 40), align = "center" })
			ui.text(prize, { look = "small", color = "soft", text = "You get" })
			ui.text(prize, { look = "small", text = quest.reward })
		end
		table.insert(rows, box)
	end

	local quests = { open = menu.open, close = menu.close }
	-- What can be picked up comes first, what is over last.
	function quests.set(list)
		for _, box in rows do
			box:Destroy()
		end
		rows = {}
		for index, quest in list do
			local place = if quest.claimed then 200 elseif quest.now >= quest.goal then 0 else 100
			add(quest, place + index)
		end
	end
	quests.set(options.quests or {})
	return quests
end
