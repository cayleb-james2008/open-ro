-- Pure game rules. No Roblox services, so Lune specs and the economy sim run this exact code.
local Orchard = {}

local function addTree(profile, kind, growth)
	table.insert(profile.trees, { kind = kind, growth = growth or 0 })
end

function Orchard.newProfile(config)
	local profile = { coins = 0, basketLevel = 0, fruit = 0, fruitValue = 0, trees = {} }
	profile.receipts, profile.passes, profile.step = {}, {}, 0
	addTree(profile, config.startingTree)
	return profile
end

-- `passes` is what this visit may use, which during a free trial is more than what is saved.
function Orchard.capacity(profile, config, passes)
	local capacity = config.basketBase + profile.basketLevel * config.basketStep
	for key, pass in config.passes do
		if passes and passes[key] then
			capacity += pass.capacity
		end
	end
	return capacity
end

function Orchard.ripeness(profile, config, slot)
	local tree = profile.trees[slot]
	if not tree then
		return 0
	end
	return math.min(1, tree.growth / config.trees[tree.kind].growSeconds)
end

function Orchard.grow(profile, config, seconds, raining)
	local rate = if raining then config.weather.rainGrowth else 1
	for _, tree in profile.trees do
		local full = config.trees[tree.kind].growSeconds
		tree.growth = math.min(full, tree.growth + seconds * rate)
	end
end

-- `roll` is a number in [0, 1) supplied by the server.
function Orchard.harvest(profile, config, slot, roll, passes)
	local tree = profile.trees[slot]
	if not tree then
		return false, "empty"
	end
	if Orchard.ripeness(profile, config, slot) < 1 then
		return false, "growing"
	end
	if profile.fruit >= Orchard.capacity(profile, config, passes) then
		return false, "basket_full"
	end
	local golden = roll < config.goldenChance
	local value = config.trees[tree.kind].value
	tree.growth = 0
	profile.fruit += 1
	profile.fruitValue += if golden then value * config.goldenMultiplier else value
	return true, if golden then "golden" else "picked"
end

function Orchard.sell(profile)
	if profile.fruit == 0 then
		return false, "nothing_to_sell"
	end
	local gained = profile.fruitValue
	profile.coins += gained
	profile.fruit = 0
	profile.fruitValue = 0
	return true, "sold", gained
end

function Orchard.buyTree(profile, config, kind)
	local spec = type(kind) == "string" and config.trees[kind]
	if not spec then
		return false, "unknown_tree"
	end
	if #profile.trees >= config.maxSlots then
		-- A full orchard replaces its cheapest tree, so better trees stay buyable.
		local worst = 1
		for slot, tree in profile.trees do
			if config.trees[tree.kind].value < config.trees[profile.trees[worst].kind].value then
				worst = slot
			end
		end
		if config.trees[profile.trees[worst].kind].value >= spec.value then
			return false, "orchard_full"
		end
		if profile.coins < spec.cost then
			return false, "not_enough_coins"
		end
		profile.coins -= spec.cost
		profile.trees[worst] = { kind = kind, growth = 0 }
		return true, "bought"
	end
	if profile.coins < spec.cost then
		return false, "not_enough_coins"
	end
	profile.coins -= spec.cost
	addTree(profile, kind)
	return true, "bought"
end

function Orchard.upgradeBasket(profile, config)
	local cost = config.basketCosts[profile.basketLevel + 1]
	if not cost then
		return false, "max_level"
	end
	if profile.coins < cost then
		return false, "not_enough_coins"
	end
	profile.coins -= cost
	profile.basketLevel += 1
	return true, "upgraded"
end

-- Adds a bought product and remembers its receipt in the same profile.
function Orchard.grant(profile, config, purchaseId, product)
	profile.coins += product.coins
	table.insert(profile.receipts, purchaseId)
	while #profile.receipts > config.receiptHistory do
		table.remove(profile.receipts, 1)
	end
end

local function wholeNumber(value, max)
	return type(value) == "number" and value >= 0 and value <= max and value % 1 == 0
end

-- Growth runs from 0 to the tree's full grow time, like Orchard.grow caps it.
local function validGrowth(value, spec)
	return type(value) == "number" and value >= 0 and value <= spec.growSeconds
end

-- Returns a clean copy of saved data, or nil when it cannot be trusted.
function Orchard.restore(saved, config)
	if
		type(saved) ~= "table"
		or not wholeNumber(saved.coins, 1e15)
		or not wholeNumber(saved.basketLevel, #config.basketCosts)
		or not wholeNumber(saved.fruit, 1e6)
		or not wholeNumber(saved.fruitValue, 1e12)
		or type(saved.trees) ~= "table"
		or #saved.trees < 1
		or #saved.trees > config.maxSlots
		-- Saves made before these fields existed do not have them.
		or (saved.receipts ~= nil and type(saved.receipts) ~= "table")
		or (saved.passes ~= nil and type(saved.passes) ~= "table")
		or (saved.step ~= nil and not wholeNumber(saved.step, 100))
	then
		return nil
	end
	local profile = {
		coins = saved.coins,
		basketLevel = saved.basketLevel,
		fruit = saved.fruit,
		fruitValue = saved.fruitValue,
		trees = {},
		receipts = if saved.receipts then table.clone(saved.receipts) else {},
		passes = if saved.passes then table.clone(saved.passes) else {},
		step = saved.step or 0,
	}
	for _, tree in saved.trees do
		local spec = type(tree) == "table" and config.trees[tree.kind]
		if not spec then
			return nil
		end
		-- Saves made before growth was kept do not have it.
		local growth = tree.growth
		if growth == nil then
			growth = 0
		elseif not validGrowth(growth, spec) then
			return nil
		end
		addTree(profile, tree.kind, growth)
	end
	return profile
end

return Orchard
