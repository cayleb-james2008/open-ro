-- What the core brings along: a new player's settings, the sounds of buttons and menus, and what it says.
-- To change a sound or a sentence, put the same name in GameConfig.sounds or GameConfig.messages.
return {
	settings = { music = 0.5, effects = 0.8, calm = false },

	sounds = {
		click = { id = 15675059323, volume = 0.5 },
		tap = { id = 15675032796, volume = 0.4 }, -- small things: a switch, a step
		hover = { id = 17208339919, volume = 0.2 },
		open = { id = 15675024286, volume = 0.5 },
		close = { id = 17208186900, volume = 0.5 },
		count = { id = 15675032796, volume = 0.12, speed = 1.7 }, -- a number that counts up
		good = { id = 17208319162, volume = 0.6 },
		bad = { id = 17208353912, volume = 0.5 },
		buy = { id = 17208380755, volume = 0.6 },
		equip = { id = 17208323435, volume = 0.6 },
		notice = { id = 17208361335, volume = 0.45 },
		big = { id = 15675043410, volume = 0.6 },
		glow = { id = 17208327798, volume = 0.5 },
		pop = { id = 15675055424, volume = 0.5 },
		delete = { id = 15675075163, volume = 0.5 },
		send = { id = 17208399163, volume = 0.5 },
	},

	messages = {
		error = "That did not work. Please try again.",
		saveBusy = "Your progress is still being saved somewhere else. One moment...",
		saveFailed = "Your progress could not be loaded, so this visit is not saved. Please join again in a few minutes.",
		saveUnreadable = "Your progress could not be read. It is safe, but this visit is not saved.",
		saveTaken = "You are playing somewhere else now, so this visit is no longer saved.",
		saveStudio = "Playing in Studio: progress is not saved.",
		thanks = "Thank you! It is yours now.",
	},
}
