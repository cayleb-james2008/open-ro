-- Every number, name and item in the game. Change the game here first.
return {
	name = "__GAME_NAME__",

	theme = "bubble", -- how menus look: bubble, jungle, space, spooky or blocks
	look = "sunny", -- the light: sunny, sunset, night, spooky, candy, underwater, winter or space. false = as in Studio
	music = "calm", -- what plays when somebody comes in, by its name in `songs`. false = nothing

	-- What the shop shows, in this order: { key = "coinPack", title = "500 coins", text = "...", icon = "coin" }.
	-- `key` is its name in src/server/Game. Without a number in ProductIds it stays hidden.
	shop = {},

	-- What a new player does first, in order, and the game's own money. For core.log.
	steps = {},
	currencies = {},

	-- What a player reads for a reason from the server: { notEnough = "You need more coins." }
	messages = {},

	-- For core.sounds.play("coins"). A number from the Creator Store, or { id = 9113849651, volume = 0.5, speed = 1.2 }.
	-- These are free for every game and only load when they are used. Find more: ./ro find sound wooden door
	-- Buttons, menus and messages have their sounds already. To change one, put its name here: click, tap, hover,
	-- open, close, count, good, bad, buy, equip, notice, big, glow, pop, delete or send.
	sounds = {
		coins = 9113849651,
		cash = 9113728042,
		hit = 9117969687,
		swing = 9120972321,
		explosion = 9114086455,
		splash = 9120585252,
		door = 9120839581,
		chest = 9120873380,
		magic = 9116395089,
		dig = 9114083746,
		mine = 9118628772,
		build = 9114756916,
		eat = 9113138343,
		drink = 9114171960,
		arrow = 9113162463,
		laser = 9116235387,
		boing = 9113864076,
		cheer = 9120974378,
		beep = 9117060347,
		bell = 9126073001,
	},

	-- For core.sounds.music("battle"). Free for every game too. Find more: ./ro find music calm
	songs = {
		happy = 1843404009,
		calm = 9046862941,
		adventure = 1841593944,
		spooky = 1847313950,
		battle = 1837301451,
		racing = 1845092006,
		space = 1842597135,
		pirate = 1837275525,
		winter = 1838091800,
		kids = 1835924107,
		cute = 1835969914,
		chill = 9043887091,
		eightBit = 9048378262,
	},
}
