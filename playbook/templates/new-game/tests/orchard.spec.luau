local Check = require("./harness/check")
local Config = require("../src/shared/Config")
local Orchard = require("../src/shared/Orchard")
local PickPose = require("../src/shared/PickPose")
local Weather = require("../src/shared/Weather")
local check = Check.check

local profile = Orchard.newProfile(Config)
check("starts with one tree", #profile.trees == 1 and profile.coins == 0)
local ok, reason = Orchard.harvest(profile, Config, 1, 0.5)
check("unripe fruit stays", not ok and reason == "growing")
Orchard.grow(profile, Config, Config.trees.apple.growSeconds / 2, true)
check("rain doubles growth", Orchard.ripeness(profile, Config, 1) == 1)
ok, reason = Orchard.harvest(profile, Config, 1, 0.5)
check("ripe fruit is picked", ok and reason == "picked" and profile.fruit == 1)
check("picking restarts growth", Orchard.ripeness(profile, Config, 1) == 0)
ok, reason = Orchard.harvest(profile, Config, 4, 0.5)
check("empty slot gives nothing", not ok and reason == "empty")

Orchard.grow(profile, Config, 100, false)
ok, reason = Orchard.harvest(profile, Config, 1, 0)
check("golden roll", ok and reason == "golden")
check(
	"golden value",
	profile.fruitValue == Config.trees.apple.value * (1 + Config.goldenMultiplier)
)
local _, _, gained = Orchard.sell(profile)
check("selling pays the basket value", gained == profile.coins and profile.fruit == 0)
ok = Orchard.sell(profile)
check("empty basket cannot sell", not ok)

profile.fruit = Orchard.capacity(profile, Config)
Orchard.grow(profile, Config, 100, false)
ok, reason = Orchard.harvest(profile, Config, 1, 0.5)
check("full basket blocks picking", not ok and reason == "basket_full")

profile.coins = 0
ok, reason = Orchard.buyTree(profile, Config, "apple")
check("cannot buy without coins", not ok and reason == "not_enough_coins")
ok, reason = Orchard.buyTree(profile, Config, { "apple" })
check("garbage tree kind rejected", not ok and reason == "unknown_tree")
profile.coins = 100000
while #profile.trees < Config.maxSlots do
	Orchard.buyTree(profile, Config, "apple")
end
ok, reason = Orchard.buyTree(profile, Config, "apple")
check("no same-value replacement", not ok and reason == "orchard_full")
ok = Orchard.buyTree(profile, Config, "fig")
check(
	"better tree replaces the cheapest",
	ok and profile.trees[1].kind == "fig" and #profile.trees == Config.maxSlots
)

local before = Orchard.capacity(profile, Config)
ok = Orchard.upgradeBasket(profile, Config)
check("basket upgrade adds room", ok and Orchard.capacity(profile, Config) > before)

profile.trees[2].growth = Config.trees.apple.growSeconds / 2
local restored = Orchard.restore(profile, Config)
check("save round trip", restored ~= nil and restored.coins == profile.coins)
check("restore keeps trees", restored ~= nil and restored.trees[1].kind == "fig")
check(
	"restore keeps tree growth",
	restored ~= nil
		and restored.trees[2].growth == Config.trees.apple.growSeconds / 2
		and Orchard.ripeness(restored, Config, 2) == 0.5
)
for name, bad in
	{
		negative = { coins = -1, basketLevel = 0, fruit = 0, fruitValue = 0, trees = { {} } },
		nan = { coins = 0 / 0, basketLevel = 0, fruit = 0, fruitValue = 0, trees = { {} } },
		unknown = {
			coins = 0,
			basketLevel = 0,
			fruit = 0,
			fruitValue = 0,
			trees = { { kind = "rock" } },
		},
		text = "coins",
		negativeGrowth = {
			coins = 0,
			basketLevel = 0,
			fruit = 0,
			fruitValue = 0,
			trees = { { kind = "apple", growth = -1 } },
		},
		nanGrowth = {
			coins = 0,
			basketLevel = 0,
			fruit = 0,
			fruitValue = 0,
			trees = { { kind = "apple", growth = 0 / 0 } },
		},
		infiniteGrowth = {
			coins = 0,
			basketLevel = 0,
			fruit = 0,
			fruitValue = 0,
			trees = { { kind = "apple", growth = math.huge } },
		},
		textGrowth = {
			coins = 0,
			basketLevel = 0,
			fruit = 0,
			fruitValue = 0,
			trees = { { kind = "apple", growth = "ripe" } },
		},
		overgrown = {
			coins = 0,
			basketLevel = 0,
			fruit = 0,
			fruitValue = 0,
			trees = { { kind = "apple", growth = Config.trees.apple.growSeconds + 1 } },
		},
	}
do
	check(`restore rejects {name} data`, Orchard.restore(bad, Config) == nil)
end
local noGrowth =
	{ coins = 0, basketLevel = 0, fruit = 0, fruitValue = 0, trees = { { kind = "apple" } } }
local olderTrees = Orchard.restore(noGrowth, Config)
check(
	"trees saved before growth start at zero",
	olderTrees ~= nil and olderTrees.trees[1].growth == 0
)

local fresh = Orchard.newProfile(Config)
check(
	"a pass in use adds room",
	Orchard.capacity(fresh, Config, { bigBasket = true })
		== Config.basketBase + Config.passes.bigBasket.capacity
)
for index = 1, Config.receiptHistory + 5 do
	Orchard.grant(fresh, Config, `id{index}`, Config.products.coins)
end
check(
	"receipt history is bounded and keeps the newest",
	#fresh.receipts == Config.receiptHistory
		and fresh.receipts[#fresh.receipts] == `id{Config.receiptHistory + 5}`
)
fresh.passes.bigBasket, fresh.step = true, 3
local kept = Orchard.restore(fresh, Config)
check(
	"restore keeps receipts, passes and funnel step",
	kept ~= nil and #kept.receipts == #fresh.receipts and kept.passes.bigBasket and kept.step == 3
)
fresh.receipts, fresh.passes, fresh.step = nil, nil, nil
local older = Orchard.restore(fresh, Config)
check("an older save still loads", older ~= nil and #older.receipts == 0 and older.step == 0)
fresh.receipts = "r1"
check("restore rejects damaged receipts", Orchard.restore(fresh, Config) == nil)

check("server starts clear", not Weather.isRaining(0, Config.weather))
check("rain ends each period", Weather.isRaining(Config.weather.period - 1, Config.weather))
check("sky clears again", not Weather.isRaining(Config.weather.period, Config.weather))

check("pick reach starts at rest", PickPose.angle(0) == 0)
check("pick reach peaks midway", PickPose.angle(PickPose.duration / 2) == PickPose.peak)
check("pick reach ends at rest", PickPose.angle(PickPose.duration) == 0)

local function node(children, fields)
	fields.FindFirstChild = function(_, name)
		return children[name]
	end
	return fields
end
local roblox = require("@lune/roblox")
local shoulder = node({}, { Transform = roblox.CFrame.identity })
local r15 = node({ RightUpperArm = node({ RightShoulder = shoulder }, {}) }, {})
PickPose.apply(r15, PickPose.duration / 2, roblox.CFrame.Angles)
local lift = shoulder.Transform:ToEulerAnglesXYZ()
check("reach turns the R15 right shoulder Motor6D", math.abs(lift - PickPose.peak) < 1e-3)
PickPose.apply(node({}, {}), PickPose.duration / 2, roblox.CFrame.Angles)
PickPose.apply(nil, PickPose.duration / 2, roblox.CFrame.Angles)
check("other rigs and missing characters are ignored", true)

Check.done("orchard")
