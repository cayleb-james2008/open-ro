-- The card at the bottom of the screen: the number of a stand, its name, what it is, and what to tell the AI.
return function(core)
	local ui, shown = core.ui, false
	local place = ui.place("bottom")
	local panel = ui.panel(place, { name = "StandCard", visible = false })
	local line = ui.row(panel, { gap = 14 })
	local number =
		ui.text(line, { name = "Number", look = "huge", text = "0", align = "center", size = UDim2.fromOffset(88, 60) })
	local words = ui.column(line, { gap = 2, size = UDim2.new(1, -102, 0, 0) })
	words.AutomaticSize = Enum.AutomaticSize.Y
	local title = ui.text(words, { name = "Title", look = "title" })
	local what = ui.text(words, { name = "What", look = "small", color = "soft" })
	local tell = ui.text(words, { name = "Tell", look = "small" })

	local card = {}
	function card.show(row, color)
		number.Text, number.TextColor3 = tostring(row.number), color:Lerp(Color3.new(0, 0, 0), 0.18)
		title.Text, what.Text, tell.Text = row.title, row.what, `Do you like it? Tell your AI: {row.number}`
		panel.Visible, shown = true, true
		core.effects.pop(number)
	end
	function card.hide()
		panel.Visible, shown = false, false
	end
	-- Called all the time. Something else at the bottom of the screen, such as somebody who talks, goes first.
	function card.fit()
		local free = true
		for _, other in place:GetChildren() do
			free = free and not (other ~= panel and other:IsA("GuiObject") and other.Visible)
		end
		panel.Visible = shown and free
	end
	return card
end
