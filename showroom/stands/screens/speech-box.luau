-- Somebody speaks, letter by letter, and the player picks an answer.
-- local talk = SpeechBox(core, { name = "Old Fisher", icon = "person", color = "sky", talk = {
--     { say = "Do you want a boat?", answers = { { text = "Yes!", go = 2 }, { text = "Not now" } } }, -- go: what comes next
--     { say = "Then bring me 10 fish." } }, answered = function(step, answer) end })
-- talk.open() talk.close()
local GuiService = game:GetService("GuiService")
local UserInputService = game:GetService("UserInputService")

local FAST = 45 -- letters a second

return function(core, options)
	local ui = core.ui
	local box = ui.panel(ui.place("bottom"), { name = "Talk", visible = false, padding = 12 })
	local line = ui.row(box, { gap = 12 })
	ui.icon(line, { icon = options.icon or "person", color = options.color or "sky", pixels = 54 })
	local words = ui.column(line, { gap = 2, size = UDim2.new(1, -66, 0, 0) })
	words.AutomaticSize = Enum.AutomaticSize.Y
	ui.text(words, { look = "title", text = options.name })
	local says = ui.text(words, { name = "Says", text = "" })
	local answers = nil
	local turn = 0 -- counts up, so an older sentence stops when a new one begins

	local talk = {}
	local function say(step)
		local part = options.talk[step]
		turn += 1
		local mine = turn
		if answers then
			answers:Destroy()
		end
		says.Text, says.MaxVisibleGraphemes = part.say, 0
		answers = ui.row(box, { gap = 8, align = "right", visible = false })
		for index, answer in part.answers or { { text = options.bye or "Bye!" } } do
			ui.button(answers, {
				text = answer.text,
				color = if index == 1 then "good" else "plain",
				press = function()
					if options.answered then
						options.answered(step, index)
					end
					if answer.go then
						say(answer.go)
					else
						talk.close()
					end
				end,
			})
		end
		task.spawn(function()
			local count, began = utf8.len(part.say) or #part.say, os.clock()
			while mine == turn and says.MaxVisibleGraphemes < count do
				task.wait()
				says.MaxVisibleGraphemes = math.min(count, math.ceil((os.clock() - began) * FAST))
			end
			if mine == turn then
				answers.Visible = true
				if UserInputService.PreferredInput == Enum.PreferredInput.Gamepad then
					GuiService:Select(answers)
				end
			end
		end)
	end
	function talk.open()
		box.Visible = true
		say(1)
	end
	function talk.close()
		turn += 1
		box.Visible = false
	end
	return talk
end
