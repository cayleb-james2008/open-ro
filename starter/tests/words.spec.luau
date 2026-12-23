--!nonstrict
-- Numbers and reasons, the way a player reads them.
local World = require("./World")
local check = require("./check")("words")

local world = World.new({
	config = { messages = { notEnough = "You need more coins." } },
	rules = {
		newSave = function()
			return {}
		end,
	},
})
local person = world.join(1001)
world.step(1)

local short = person.load("Core.Ui.short")
for number, text in
	{
		[0] = "0",
		[0.9] = "0",
		[7] = "7",
		[999] = "999",
		[1000] = "1,000",
		[1250] = "1,250",
		[9999.9] = "9,999",
		[10000] = "10K",
		[12345] = "12.3K",
		[99999] = "99.9K",
		[999999] = "999K",
		[1e6] = "1M",
		[1250000] = "1.25M",
		[1999999] = "1.99M",
		[1e9] = "1B",
		[2.5e12] = "2.5T",
		[1e15] = "1Qa",
		[-0.5] = "0",
		[-1250] = "-1,250",
		[-2e6] = "-2M",
	}
do
	check.same(short(number), text, `{number}`)
end
check.same(short(0 / 0), "?", "something divided by nothing is no mistake on the screen")
check.same(short(math.huge), "?", "without end")
for power = 0, 33 do
	check.that(#short(1.234567 * 10 ^ power) <= 6, `10 ^ {power} stays short: {short(1.234567 * 10 ^ power)}`)
end

local say = person.load("Core.say")
for reason, text in
	{
		notEnough = "You need more coins.", -- the game's own words
		error = "That did not work. Please try again.", -- the core's
		inventoryFull = "Inventory full", -- a word nobody explained
		youFoundAKey = "You found a key",
		sold = "Sold",
		["Come back tomorrow"] = "Come back tomorrow", -- a sentence already
		["Wow!"] = "Wow!",
	}
do
	check.same(say(reason), text, reason)
end
check.same(say(5), "5", "a number")

local nameOf = person.load("Core.Ui.Make").nameOf
check.same(nameOf("Buy, 50 coins", "Button"), "Buy50coins", "a button is called after its words")
check.same(nameOf("...", "Button"), "Button", "words without a letter")
check.same(nameOf(nil, "Button"), "Button", "no words")
check.quiet(world, "words")

return check.finish()
