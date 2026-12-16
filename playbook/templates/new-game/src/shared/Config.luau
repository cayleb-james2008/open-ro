-- Every tunable number and name lives here. Rules in Orchard.luau read it as an argument.
return {
	saveStore = "__GAME_SLUG__-profiles-v1",
	tickSeconds = 0.5,
	maxSlots = 6,
	startingTree = "apple",
	goldenChance = 0.05,
	goldenMultiplier = 5,
	basketBase = 10,
	basketStep = 5,
	basketCosts = { 40, 120, 300, 700 },
	reach = 16,
	requestCooldown = 0.2,
	autosaveSeconds = 120,
	-- A crashed server's lock expires after this; keep it above a few autosaves.
	lockSeconds = 360,
	lockAttempts = 6,
	lockRetrySeconds = 2,
	-- Roblox allows 30s for BindToClose.
	closeSeconds = 25,
	-- Tries for one DataStore read or write before giving up.
	storeAttempts = 3,
	-- Purchase ids kept in each save, so a repeated receipt is never granted twice.
	receiptHistory = 100,
	-- A free trial can end without any event, so pass access is asked again this often.
	passRecheckSeconds = 60,
	-- Ids come from Creator Hub. 0 means not for sale yet, and the HUD hides it.
	-- Prices are never written here; the client reads them from Roblox.
	products = {
		coins = { id = 0, label = "Coin Sack", coins = 250 },
	},
	passes = {
		bigBasket = { id = 0, label = "Big Basket", capacity = 10 },
	},
	weather = { period = 90, rainSeconds = 30, rainGrowth = 2 },
	treeOrder = { "apple", "pear", "fig" },
	trees = {
		apple = {
			label = "Cloud Apple",
			cost = 15,
			growSeconds = 8,
			value = 3,
			color = { 235, 92, 92 },
		},
		pear = {
			label = "Sky Pear",
			cost = 75,
			growSeconds = 14,
			value = 9,
			color = { 160, 205, 70 },
		},
		fig = {
			label = "Moon Fig",
			cost = 260,
			growSeconds = 24,
			value = 28,
			color = { 140, 95, 200 },
		},
	},
}
