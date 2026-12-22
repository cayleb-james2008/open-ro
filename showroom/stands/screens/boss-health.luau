-- The name and the health of a boss, at the top of the screen for as long as the fight lasts.
-- local boss = BossHealth(core, { name = "Slime King", health = 5000, max = 5000 })
-- boss.open() boss.set(4200) boss.close() -- it closes by itself a moment after the health is 0
return function(core, options)
	local ui = core.ui
	local health, max = options.health or options.max or 100, options.max or 100
	local box = ui.column(ui.place("top"), { name = "Boss", visible = false, gap = 4, align = "center" })
	local name = ui.row(box, { gap = 8, align = "center" })
	ui.icon(name, { icon = options.icon or "bolt", color = options.color or "bad", pixels = 30 })
	ui.text(name, { look = "title", text = options.name or "Boss" })
	local bar, set =
		ui.bar(box, { value = health, max = max, color = options.color or "bad", size = UDim2.new(1, 0, 0, 32) })

	local boss = {}
	function boss.set(value)
		local hurt = value < health
		health = math.clamp(value, 0, max)
		set(health, max, `{ui.short(health)} / {ui.short(max)}`)
		if hurt then
			core.effects.pop(bar)
		end
		if health == 0 then
			task.delay(1.2, function()
				if health == 0 then
					boss.close()
				end
			end)
		end
	end
	function boss.open()
		box.Visible = true
		boss.set(health)
	end
	function boss.close()
		box.Visible = false
	end
	return boss
end
