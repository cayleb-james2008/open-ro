-- A question before something that cannot be undone. Only the first button does it, everything else goes back.
-- local ask = Confirm(core, { title = "Sell Fluffy?", text = "You get 500 coins. Fluffy will not come back.", yes = "Sell", no = "Keep",
--     icon = "coin", done = function() core.ask("sellPet", "Fluffy") end })
-- ask.open() ask.close()
return function(core, options)
	local ui = core.ui
	local menu = ui.menu({ title = options.title or "Are you sure?", size = "small", button = false })
	if options.icon then
		ui.icon(ui.row(menu.body, { align = "center" }), { icon = options.icon, pixels = 64 })
	end
	ui.text(menu.body, { text = options.text or "This cannot be undone.", align = "center" })
	local line = ui.row(menu.body, { gap = 10 })
	local half = UDim2.new(0.5, -5, 0, 52)
	-- Going back is on the left and is the calm one, so nobody loses something by tapping too fast.
	ui.button(line, { name = "No", text = options.no or "Go back", color = "plain", size = half, press = menu.close })
	ui.button(line, {
		name = "Yes",
		text = options.yes or "Yes",
		color = options.color or "bad",
		size = half,
		press = function()
			menu.close()
			if options.done then
				options.done()
			end
		end,
	})
	return { open = menu.open, close = menu.close }
end
