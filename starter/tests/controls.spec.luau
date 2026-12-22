--!nonstrict
-- Menus, buttons, switches and numbers do what they should, with a finger, a mouse and a controller.
local roblox = require("@lune/roblox")
local Stage = require("./Stage")
local check = require("./check")("controls")

local Enum = roblox.Enum
local open, full = Stage.open, Stage.full

do -- opening and closing
	local opened = 0
	local world, person, ui = open("phone")
	local pets = ui.menu({
		title = "Pets",
		icon = "heart",
		opened = function()
			opened += 1
		end,
	})
	local map = ui.menu({ title = "Map", button = false })
	world.step(0.1)
	check.same(person.find("Hud.Buttons.Map"), nil, "button = false makes no button")
	person.press("Hud.Buttons.Pets")
	check.that(pets.isOpen() and person.visible("Menus.Pets"), "its button opens a menu")
	map.open()
	world.step(0.5)
	check.that(map.isOpen() and not pets.isOpen() and not person.visible("Menus.Pets"), "one menu is open at a time")
	person.press("Menus.Map.Close")
	check.that(not map.isOpen() and not person.visible("Menus.Map"), "the X closes it")
	pets.open()
	world.step(0.5)
	person.tap(60, 200)
	check.that(not pets.isOpen(), "a tap next to it closes it")
	pets.open()
	world.step(0.5)
	person.tap(422, 200)
	check.that(pets.isOpen(), "a tap inside it does not")
	check.same(opened, 3, "`opened` runs every time")
	check.quiet(world, "opening and closing")
end

do -- with a controller
	local world, person, ui = open("tv", { build = full })
	local service = person.game:GetService("GuiService")
	check.that(person.visible("Hud.Buttons.Hint"), "a controller sees which button leads up there")
	check.same(person.key(Enum.KeyCode.DPadUp), "GoToButtons", "up on the cross goes to the buttons")
	check.that(
		service.SelectedObject and service.SelectedObject:IsDescendantOf(person.find("Hud.Buttons")),
		"a button is chosen"
	)
	check.same(person.key(Enum.KeyCode.ButtonB), nil, "B stays free for the game while no menu is open")
	ui.settings.open()
	world.step(0.5)
	check.that(
		service.SelectedObject:IsDescendantOf(person.find("Menus.Settings")),
		"an open menu has the choice inside it"
	)
	check.same(person.key(Enum.KeyCode.ButtonB), "CloseMenu", "B closes the menu")
	check.that(not ui.settings.isOpen() and service.SelectedObject == nil, "after closing, the player can walk again")
	check.quiet(world, "with a controller")
end

do -- buttons, switches and numbers
	local pressed, switched, stepped = 0, nil, nil
	local world, person, ui = open("phone")
	local menu = ui.menu({ title = "Things" })
	local button, set = ui.button(menu.body, {
		text = "Buy, 50 coins",
		press = function()
			pressed += 1
		end,
	})
	ui.toggle(menu.body, {
		text = "Lights",
		change = function(on)
			switched = on
		end,
	})
	ui.stepper(menu.body, {
		text = "Speed",
		value = 0.5,
		change = function(value)
			stepped = value
		end,
	})
	menu.open()
	world.step(0.5)
	check.same(button.Name, "Buy50coins", "a button is called after its words")
	person.press("Menus.Things.Buy50coins")
	person.objects.fire(button, "Activated")
	world.step(0.05)
	check.same(pressed, 1, "a double tap counts once")
	world.step(1)
	set({ text = "Sold out", disabled = true })
	person.objects.fire(button, "Activated")
	world.step(1)
	check.same(pressed, 1, "a button that is switched off does nothing")
	check.reads(person, "Sold out", "a button can get other words")
	person.press("Menus.Things.Lights.Switch")
	check.same(switched, true, "a switch goes on")
	person.press("Menus.Things.Lights.Switch")
	check.same(switched, false, "a switch goes off")
	person.press("Menus.Things.Speed.More")
	check.same(stepped, 0.6, "plus is one step more")
	for _ = 1, 8 do
		person.press("Menus.Things.Speed.Less")
		world.step(0.2)
		if not person.find("Menus.Things.Speed.Less").Interactable then
			break
		end
	end
	check.same(stepped, 0, "minus goes down to nothing and stops there")
	check.quiet(world, "buttons, switches and numbers")
end

do -- counters
	local world, person, ui = open("phone")
	local box, set = ui.counter({ icon = "coin", value = 100 })
	set(5000)
	local before, most = 100, 0
	for _ = 1, 60 do
		world.step(1 / 30)
		local now = tonumber((string.gsub(box:FindFirstChild("Value", true).Text, ",", "")))
		check.that(now >= before, "a counter only goes up on its way up")
		before, most = now, math.max(most, now)
	end
	check.same(most, 5000, "a counter arrives at the right number and never shows more")
	set(20)
	world.step(2)
	check.same(box:FindFirstChild("Value", true).Text, "20", "it also counts down")

	for index = 1, 3 do
		ui.counter({ icon = "star", name = `More{index}`, value = 999999 })
		ui.hudButton({ text = `Button {index}`, icon = "gift" })
	end
	world.step(1)
	check.that(person.find("Hud.Numbers.coin").AbsolutePosition.Y >= 0, "numbers without room in the strip go below it")
	check.screen(person, "many numbers and buttons")
end

return check.finish()
