-- Robux purchases and analytics, through the real Main.server.luau.
local roblox = require("@lune/roblox")
local Check = require("./harness/check")
local boot = require("./harness/server")
local check = Check.check

local GRANTED = roblox.Enum.ProductPurchaseDecision.PurchaseGranted
local RETRY = roblox.Enum.ProductPurchaseDecision.NotProcessedYet
local PRODUCT, PASS = 100, 200

local function sell(config)
	config.products.coins.id = PRODUCT
	config.passes.bigBasket.id = PASS
end

-- Developer products --------------------------------------------------------------------
local records = {}
local world = boot(records, false, sell)
local ada = world.join(1)
local COINS = world.config.products.coins.coins

world.slow = true
local first = world.receipt(1, "r1", PRODUCT)
check("nothing is granted to Roblox before the save lands", first.decision == nil)
world.release()
check("a saved purchase is granted", first.decision == GRANTED)
check("the coins are in that save", records["1"].coins == COINS)
check("and so is its receipt", table.find(records["1"].receipts, "r1") ~= nil)
check("the player sees the coins", world.last(ada).coins == COINS)

check("a repeated receipt is granted", world.receipt(1, "r1", PRODUCT).decision == GRANTED)
check("but pays only once", records["1"].coins == COINS)
check("unknown products wait", world.receipt(1, "r2", 999).decision == RETRY)
check("absent players wait", world.receipt(2, "r3", PRODUCT).decision == RETRY)

world.failing = math.huge
local failed = world.receipt(1, "r4", PRODUCT)
world.advance(2)
world.advance(4)
check("a purchase that cannot be saved is not granted", failed.decision == RETRY)
check("and the old save is intact", records["1"].coins == COINS)
world.failing = 0
check("the retry is granted", world.receipt(1, "r4", PRODUCT).decision == GRANTED)
check("and pays exactly once", records["1"].coins == 2 * COINS)

world.leave(ada)
local later = boot(records, false, sell)
later.join(1)
check("another server knows the receipt", later.receipt(1, "r1", PRODUCT).decision == GRANTED)
check("and does not pay again", records["1"].coins == 2 * COINS)

local early = boot({}, false, sell)
early.slow = true
early.join(1)
local pending = early.receipt(1, "r5", PRODUCT)
early.release()
early.advance(1)
check("a receipt that arrives during loading is granted", pending.decision == GRANTED)

local offline = boot({}, "unpublished", sell)
local bo = offline.join(1)
check("an unsaved visit sells nothing", offline.receipt(1, "r6", PRODUCT).decision == RETRY)
offline.send(bo, "sync")
check("and hands out nothing", offline.last(bo).coins == 0)

-- Game passes ---------------------------------------------------------------------------
local BASE = world.config.basketBase
local BONUS = world.config.passes.bigBasket.capacity

local function visit(saved, pass, change)
	local server = boot(saved, false, function(config, fake)
		sell(config)
		fake.passes[PASS] = pass
		if change then
			change(fake)
		end
	end)
	return server, server.join(1)
end

local trialSave, trial = {}, { trial = true }
local trying, cy = visit(trialSave, trial)
check("a free trial opens the perk", trying.last(cy).capacity == BASE + BONUS)
trial.trial = false
trying.advance(trying.config.passRecheckSeconds)
check("and it closes when the trial ends", trying.last(cy).capacity == BASE)
trial.trial = true
trying.advance(trying.config.passRecheckSeconds)
trying.leave(cy)
check("a trial is never saved as a purchase", trialSave["1"].passes.bigBasket == nil)

local ownedSave = {}
local owning, dee = visit(ownedSave, { owned = true })
owning.leave(dee)
check("a purchase is saved", ownedSave["1"].passes.bigBasket == true)
local outage, deeAgain = visit(ownedSave, { down = true })
check("a saved purchase survives a Roblox outage", outage.last(deeAgain).capacity == BASE + BONUS)

local oldSave = {}
local old, eve = visit(oldSave, { trial = true }, function(fake)
	fake.marketplace.GetPassOwnershipAsync = nil
end)
check("without the new method the perk still opens", old.last(eve).capacity == BASE + BONUS)
old.leave(eve)
check("but nothing is saved as bought", oldSave["1"].passes.bigBasket == nil)

local bought = {}
local shop, fay = visit({}, bought)
shop.advance(5)
shop.marketplace.PromptGamePassPurchaseFinished:Fire(fay, PASS, true)
check("the purchase signal alone gives nothing", shop.last(fay).capacity == BASE)
shop.advance(5)
bought.owned = true
shop.marketplace.PromptGamePassPurchaseFinished:Fire(fay, PASS, true)
check("a real purchase opens at once", shop.last(fay).capacity == BASE + BONUS)
local checks = shop.passChecks
for _ = 1, 20 do
	shop.marketplace.PromptGamePassPurchaseFinished:Fire(fay, PASS, true)
end
check("signal spam asks Roblox once a second", shop.passChecks == checks)

local plain = boot({}, false)
plain.join(1)
check("no pass is asked about until it has an id", plain.passChecks == 0)

-- Analytics -----------------------------------------------------------------------------
local function play(server, player)
	local tree = server.plot(1):FindFirstChild("Trunk1")
	local stand = server.workspace:FindFirstChild("Hub"):FindFirstChild("FruitStand")
	for _ = 1, 5 do
		server.advance(10)
		server.use(player, tree)
		server.use(player, stand)
	end
	server.send(player, "buyTree", "apple")
end

local function logged(server, method)
	local found = {}
	for _, event in server.events do
		if event[1] == method then
			table.insert(found, event)
		end
	end
	return found
end

local liveSave = {}
local live = boot(liveSave, false, sell)
local gil = live.join(1)
play(live, gil)
local steps = logged(live, "LogOnboardingFunnelStepEvent")
check("four first-visit steps", #steps == 4, #steps)
for index, event in steps do
	check(`step {index} is in order`, event[2] == gil and event[3] == index)
end
local economy = logged(live, "LogEconomyEvent")
local sale, purchase = economy[1], economy[#economy]
check(
	"a sale is a coin source",
	sale[3] == roblox.Enum.AnalyticsEconomyFlowType.Source
		and sale[5] == 3
		and sale[6] == 3
		and sale[7] == "Gameplay"
)
check(
	"a tree is a coin sink",
	purchase[3] == roblox.Enum.AnalyticsEconomyFlowType.Sink
		and purchase[5] == live.config.trees.apple.cost
		and purchase[7] == "Shop"
		and purchase[8] == "apple"
)
live.receipt(1, "r7", PRODUCT)
economy = logged(live, "LogEconomyEvent")
check("a product is logged as IAP", economy[#economy][7] == "IAP" and economy[#economy][5] == COINS)
live.leave(gil)

local returning = boot(liveSave, false)
returning.join(1)
check("the funnel is not repeated", #logged(returning, "LogOnboardingFunnelStepEvent") == 0)

local studio = boot({}, false, function(_, server)
	server.studio = true
end)
play(studio, studio.join(1))
check("Studio logs nothing", #studio.events == 0)

local broken = boot({}, false, function(_, server)
	server.analyticsDown = true
end)
local hal = broken.join(1)
play(broken, hal)
check("analytics failures do not reach the player", broken.last(hal).event == "bought")

Check.done("store")
