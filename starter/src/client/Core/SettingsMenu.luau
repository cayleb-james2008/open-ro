-- The settings menu every game has: music, effects and less movement.
local Settings = require(script.Parent.Settings)
local Ui = require(script.Parent.Ui)

return function()
	local menu = Ui.menu({ title = "Settings", icon = "gear", size = "small", order = 1000 })
	menu.setButton({ color = "plain" })
	local function change(name)
		return function(value)
			Settings.set(name, value)
		end
	end
	local now = Settings.now
	local _, music = Ui.stepper(menu.body, { text = "Music", value = now.music, change = change("music") })
	local _, effects = Ui.stepper(menu.body, { text = "Sounds", value = now.effects, change = change("effects") })
	local _, calm = Ui.toggle(menu.body, { text = "Less movement", on = now.calm, change = change("calm") })
	Settings.watch(function(fresh)
		music(fresh.music)
		effects(fresh.effects)
		calm(fresh.calm)
	end)
	return menu
end
