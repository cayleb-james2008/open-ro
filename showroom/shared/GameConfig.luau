-- The showroom's own names and numbers. `./ro showroom copy 405` reads the numbers of sounds and music from here.
return {
	name = "Open-Ro Showroom",

	theme = "bubble",
	look = "sunny", -- the light everywhere except in front of a mood stand
	music = "calm", -- what plays everywhere except in front of a music stand

	shop = {},
	steps = {},
	currencies = {},
	messages = {},

	-- Stands 401 to 416. A stand called sound-pop plays `pop`.
	sounds = {
		pop = 15675055424,
		big = 15675043410,
		glow = 17208327798,
		pickup = 17208319162,
		coins = 9113849651,
		hit = 9117969687,
		swing = 9120972321,
		explosion = 9114086455,
		splash = 9120585252,
		door = 9120839581,
		chest = 9120873380,
		magic = 9116395089,
		laser = 9116235387,
		boing = 9113864076,
		cheer = 9120974378,
		bell = 9126073001,
	},

	-- Stands 451 to 463. A stand called song-eight-bit plays `eightBit`.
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
