--!nonstrict
-- Short messages wait for each other, and a big moment does not hide them.
local World = require("./World")
local check = require("./check")("messages")

local function open(device, calm)
	local core, server
	local world = World.new({
		config = { messages = { notEnough = "You need more coins." } },
		rules = {
			newSave = function()
				return {}
			end,
			start = function(given)
				server = given
			end,
		},
		screens = {
			start = function(given)
				core = given
			end,
		},
	})
	local person = world.join(1001, { device = device or "computer", calm = calm })
	world.step(1)
	return world, person, core.ui, server
end

local function count(person)
	return #string.split(person.words("Messages"), " | ") - if person.words("Messages") == "" then 1 else 0
end

do -- one after another
	local world, person, ui = open()
	for index = 1, 6 do
		ui.toast(`Message {index}`)
	end
	world.step(0.1)
	check.same(count(person), 3, "three messages at once, the others wait")
	check.reads(person, "Message 1", "the first comes first")
	check.that(person.await("Message 6"), "the last one comes too")
	world.step(12)
	check.same(count(person), 0, "then they are gone")
	local world2, second, small = open("phone")
	for index = 1, 6 do
		small.toast(`Message {index}`)
	end
	world2.step(0.1)
	check.same(count(second), 2, "a phone shows two")
	check.quiet(world, "messages")
end

do -- the same again and again
	local world, person, ui = open()
	for _ = 1, 50 do
		ui.toast("Not enough coins.")
	end
	world.step(0.1)
	check.same(count(person), 1, "the same words again do not pile up")
	world.step(8)
	check.same(count(person), 0, "and do not stay for ever")
	check.quiet(world, "the same message")
end

do -- a big moment
	local world, person, ui = open()
	ui.toast("You got a pet")
	ui.banner("You win!", "Three in a row")
	ui.toast("Later")
	world.step(1)
	check.reads(person, "You win!", "a banner shows its title")
	check.reads(person, "Three in a row", "a banner shows its words")
	check.reads(person, "You got a pet", "a message that was there stays")
	check.that(not string.find(person.words(), "Later", 1, true), "a new message waits for the banner to go")
	check.screen(person, "a banner and a message")
	ui.banner("Again!")
	world.step(0.5)
	check.that(not string.find(person.words(), "You win!", 1, true), "a second banner takes the place of the first")
	world.step(3)
	check.that(not string.find(person.words(), "Again!", 1, true), "a banner goes by itself")
	check.reads(person, "Later", "then the message comes")
	world.step(8)
	check.same(person.words("Messages"), "", "nothing stays")
	check.quiet(world, "a banner")
end

for _, device in { "phone", "small" } do -- a banner is never under the chat
	local world, person, ui = open(device)
	ui.banner("Night comes")
	world.step(1)
	check.screen(person, "a short banner on a " .. device)
	ui.banner("The night comes back again", "Hide behind the walls until it is light")
	world.step(1)
	check.screen(person, "a long banner on a " .. device)
end

do -- from the server
	local world, person, _, server = open("phone")
	local session = world.session(person)
	server.tell(session, "toast", "notEnough")
	server.tell(session, "toast", { text = "youFoundAKey", color = "gold", icon = "star" })
	world.step(0.2)
	check.reads(person, "You need more coins.", "a word from GameConfig.messages becomes its sentence")
	check.reads(person, "You found a key", "a word nobody explained can still be read")
	server.tell(session, "banner", { title = "Level 5!", text = "A new place is open.", color = "good" })
	world.step(0.2)
	check.reads(person, "A new place is open.", "the server can show a banner")
	server.tell(session, "somethingElse", 5)
	world.step(0.2)
	check.quiet(world, "messages from the server")
end

return check.finish()
