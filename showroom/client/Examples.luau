-- What the menus show in the showroom. In a game all of this comes from the player's own save.
local ReplicatedStorage = game:GetService("ReplicatedStorage")

local Layout = require(ReplicatedStorage.Shared.Layout)

local Examples = {
	screens = {}, -- the menus that were made already
	STAYS = { ["first-steps"] = true }, -- it leads away from its stand, so it does not close behind somebody
	demos = {}, -- what happens by itself after a menu was opened: function(screen, still)
}

function Examples.inventory(core)
	return {
		button = false,
		action = "Use",
		items = {
			{ name = "Golden Fish", icon = "star", color = "gold", text = "Brings luck to everybody near you." },
			{ name = "Healing Drink", icon = "heart", count = 3, text = "Gives back half of your health." },
			{ name = "Sky Crystal", icon = "gem", count = 12, text = "Three of them open the old gate." },
			{ name = "Thunder Boots", icon = "bolt", text = "Run twice as fast for ten seconds." },
			{ name = "Old Key", icon = "lock", color = "plain", text = "Nobody remembers what it opens." },
			{ name = "Music Box", icon = "music", color = "main", text = "Everybody close to you starts to dance." },
			{ name = "Treasure Map", icon = "map", text = "An X near the big tree." },
			{ name = "Coins", icon = "coin", count = 2450, text = "For the market." },
			{ name = "Birthday Gift", icon = "gift", count = 2, text = "Shake it. What could be in there?" },
		},
		use = function(item)
			core.ui.toast(`You used: {item.name}`, { icon = item.icon, color = "good" })
		end,
	}
end

Examples["daily-gift"] = function(core)
	return {
		button = false,
		day = 4,
		gifts = {
			{ icon = "coin", text = "100" },
			{ icon = "coin", text = "200" },
			{ icon = "gem", text = "5" },
			{ icon = "gift", text = "Surprise" },
			{ icon = "coin", text = "500" },
			{ icon = "heart", text = "Pet food" },
			{ icon = "star", text = "Star pet" },
		},
		claim = function()
			core.ui.toast("A surprise for you!", { icon = "gift", color = "good" })
		end,
	}
end

Examples["quest-list"] = function(core)
	local list = {
		{ icon = "coin", title = "Pick up 50 coins", now = 50, goal = 50, reward = "2 gems" },
		{ icon = "heart", title = "Feed your pet", now = 1, goal = 3, reward = "80 coins" },
		{ icon = "map", title = "Visit all five islands", now = 2, goal = 5, reward = "Sky Key" },
		{ icon = "clock", title = "Play for ten minutes", now = 7, goal = 10, reward = "40 coins" },
	}
	return {
		button = false,
		quests = list,
		claim = function(quest)
			quest.claimed = true
			Examples.screens["quest-list"].set(list)
			core.ui.toast(`You got {quest.reward}`, { icon = "gift", color = "good" })
		end,
	}
end

Examples["speech-box"] = function()
	return {
		name = "Old Fisher",
		color = "sky",
		talk = {
			{
				say = "Ahoy! The big fish is back in the bay. Will you help me catch it?",
				answers = { { text = "Yes!", go = 2 }, { text = "Not now", go = 3 } },
			},
			{ say = "Wonderful! Take my old rod. It is by the boat.", answers = { { text = "Thank you!" } } },
			{ say = "Then I will wait here. I have waited for thirty years.", answers = { { text = "See you!" } } },
		},
	}
end

Examples["round-results"] = function(core)
	return {
		players = { { name = "Mia", score = 42 }, { name = "Leo", score = 35 }, { name = "You", score = 31 } },
		place = 3,
		rewards = { { icon = "coin", text = "+120" }, { icon = "star", text = "+1" } },
		again = function()
			core.ui.toast("The next round starts soon.", { icon = "clock" })
		end,
	}
end

Examples["top-list"] = function()
	return {
		button = false,
		title = "Most coins",
		rows = {
			{ name = "Mia", score = 1250000 },
			{ name = "Leo", score = 986000 },
			{ name = "Noor", score = 742500 },
			{ name = "Finn", score = 511000 },
			{ name = "Ada", score = 498200 },
			{ name = "Sam", score = 120400 },
			{ name = "Yuki", score = 98000 },
		},
		you = { place = 57, score = 24500 },
	}
end

function Examples.confirm(core)
	return {
		title = "Sell Fluffy?",
		text = "You get 500 coins. Fluffy will not come back.",
		icon = "coin",
		yes = "Sell",
		no = "Keep",
		done = function()
			core.ui.toast("Sold for 500 coins", { icon = "coin", color = "good" })
		end,
	}
end

Examples["first-steps"] = function(core)
	return {
		text = "Go to the middle of this island",
		place = Layout.middle(Layout.areas.screen).Position,
		near = 6,
		done = function()
			core.ui.toast("Well done!", { color = "good" })
		end,
	}
end

Examples["boss-health"] = function()
	return { name = "Slime King", health = 3400, max = 5000 }
end

Examples.demos["boss-health"] = function(boss, still)
	local health = 5000
	boss.set(health)
	while health > 0 do
		task.wait(0.8)
		if not still() then
			return
		end
		health -= 640
		boss.set(health)
	end
end

Examples["new-item"] = function()
	return {
		name = "Golden Fish",
		rarity = "Legendary",
		icon = "star",
		color = "gold",
		text = "Brings luck to everybody near you.",
	}
end

return Examples
