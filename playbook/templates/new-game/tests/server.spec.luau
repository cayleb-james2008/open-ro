local roblox = require("@lune/roblox")
local Check = require("./harness/check")
local boot = require("./harness/server")
local check = Check.check

local records = {}
local world = boot(records, false)
local ada = world.join(1)
local bo = world.join(2)
check("welcome state sent", world.last(ada).event == "welcome")
check("saving available", world.last(ada).saving == true)
check("each player gets a plot", world.plot(1) ~= nil and world.plot(2) ~= nil)

local trunk = world.plot(1):FindFirstChild("Trunk1")
world.use(ada, trunk)
check("unripe pick rejected", world.last(ada).event == "growing")
world.advance(10)
check("ripe prompt enabled", trunk:FindFirstChild("ProximityPrompt").Enabled == true)

local sentToBo = #world.state.sent
trunk:FindFirstChild("ProximityPrompt").Triggered:Fire(bo)
check("another player cannot pick your tree", #world.state.sent == sentToBo)

ada.root.Position = roblox.Vector3.new(0, 500, 0)
trunk:FindFirstChild("ProximityPrompt").Triggered:Fire(ada)
check("far pick rejected", world.last(ada).event == "too_far")

world.use(ada, trunk)
check("pick fills the basket", world.last(ada).fruit == 1)
local stand = world.workspace:FindFirstChild("Hub"):FindFirstChild("FruitStand")
ada.root.Position = roblox.Vector3.new(0, 500, 0)
stand:FindFirstChild("ProximityPrompt").Triggered:Fire(ada)
check("far sale rejected", world.last(ada).event == "too_far" and world.last(ada).coins == 0)
world.use(ada, stand)
check("sale pays", world.last(ada).event == "sold" and world.last(ada).coins == 3)

world.send(ada, "giveCoins", "1000000000")
check("unknown action rejected", world.last(ada).event == "unknown_action")
world.send(ada, "buyTree", "fig")
check("unaffordable tree rejected", world.last(ada).event == "not_enough_coins")
for _ = 1, 4 do
	world.advance(10)
	world.use(ada, trunk)
	world.use(ada, stand)
end
world.send(ada, "buyTree", "apple")
check("buying plants a tree", world.last(ada).event == "bought" and world.last(ada).trees == 2)
local quiet = #world.state.sent
world.request.OnServerEvent:Fire(ada, "buyTree", "apple")
check("request spam ignored", #world.state.sent == quiet)

local coins = world.last(ada).coins
world.leave(ada)
check("leaving saves", records["1"] ~= nil and records["1"].coins == coins)
check("leaving removes the plot", world.plot(1) == nil)
local cy = world.join(3)
check("freed plot is reused", world.plot(1) ~= nil and world.last(cy).trees == 1)
world.close()
check("shutdown saves everyone", records["2"] ~= nil and records["3"] ~= nil)

local returning = boot(records, false)
local again = returning.join(1)
check("progress returns", returning.last(again).trees == 2)

local offline = boot({}, true)
local dee = offline.join(9)
offline.advance(2)
offline.advance(2)
check("outage is shown to the player", offline.last(dee).saving == false)
offline.advance(10)
local offlineShutdown = offline.close()
check("shutdown does not hang without API access", coroutine.status(offlineShutdown) == "dead")
offline.leave(dee)
check("outage never overwrites a save", offline.writes == 0)

local corrupt = boot({ ["5"] = { coins = "lots" } }, false)
local eve = corrupt.join(5)
corrupt.leave(eve)
check("bad record is left alone", corrupt.writes == 0 and corrupt.saved["5"].coins == "lots")

local unpublished = boot({}, "unpublished")
local fay = unpublished.join(7)
check("unpublished place still plays, unsaved", unpublished.last(fay).saving == false)
unpublished.leave(fay)
check("unpublished place writes nothing", unpublished.writes == 0)

-- Plant a second tree so there is progress that an older save could destroy.
local function progress(server, player)
	local own = server.plot(1):FindFirstChild("Trunk1")
	local seller = server.workspace:FindFirstChild("Hub"):FindFirstChild("FruitStand")
	for _ = 1, 5 do
		server.advance(10)
		server.use(player, own)
		server.use(player, seller)
	end
	server.send(player, "buyTree", "apple")
end

-- The player reaches server B before server A has written their last save.
local shared = {}
local serverA, serverB = boot(shared, false), boot(shared, false)
local hal = serverA.join(4)
progress(serverA, hal)
serverA.slow = true
serverA.leave(hal)
local halB = serverB.join(4)
check("a locked profile is not loaded early", serverB.last(halB) == nil)
serverA.release()
serverB.advance(2)
check("the new server gets the newest progress", serverB.last(halB).trees == 2)
check("and may save it", serverB.last(halB).saving == true)

-- The same, rejoining the same server.
local racing = boot({}, false)
local gil = racing.join(4)
progress(racing, gil)
racing.slow = true
racing.leave(gil)
racing.slow = false
local rejoined = racing.join(4)
racing.release()
racing.advance(2)
check("same-server rejoin keeps progress", racing.last(rejoined).trees == 2)

-- A server that stops responding loses its lock; its late save must not land.
local contested = {}
local stale, fresh = boot(contested, false), boot(contested, false)
local ivy = stale.join(6)
local ivyFresh = fresh.join(6)
for _ = 1, 5 do
	fresh.advance(2)
end
check("waiting for a lock is bounded", fresh.last(ivyFresh).saving == false)
fresh.leave(ivyFresh)
check("a visit without the lock writes nothing", fresh.writes == 0)
fresh.now = 1000
local ivyLater = fresh.join(6)
check("an expired lock is taken over", fresh.last(ivyLater).saving == true)
progress(fresh, ivyLater)
-- The stale server wakes and autosaves while the new one still holds the lock.
local holder = contested["6"].lock.id
stale.advance(120)
check("a stale autosave cannot take the lock back", contested["6"].lock.id == holder)
check("a stale autosave writes nothing", stale.writes == 1)
fresh.leave(ivyLater)
stale.leave(ivy)
check("an older save cannot replace newer progress", #contested["6"].trees == 2)

-- Shutdown waits for every write, including a leave already in progress.
local busy = {}
local closing = boot(busy, false)
local jo = closing.join(1)
local kim = closing.join(2)
closing.slow = true
closing.leave(jo)
local shutdown = closing.close()
check("shutdown waits for pending saves", coroutine.status(shutdown) == "suspended")
closing.release()
closing.advance(1)
check("shutdown finishes once saved", coroutine.status(shutdown) == "dead")
check("both profiles saved and unlocked", busy["1"].lock == nil and busy["2"].lock == nil)
check("saved data is complete", busy["1"].trees ~= nil and busy["2"].trees ~= nil)
local writes = closing.writes
closing.send(kim, "buyTree", "apple")
closing.leave(kim)
check("nothing is written after the final save", closing.writes == writes)

local joining = {}
local late = boot(joining, false)
late.slow = true
late.join(8)
local lateShutdown = late.close()
check("shutdown waits for a load in progress", coroutine.status(lateShutdown) == "suspended")
late.release()
late.advance(1)
check("a lock taken during shutdown is given back", joining["8"].lock == nil)

local hung = boot({}, false)
hung.join(1)
hung.slow = true
local hungShutdown = hung.close()
for _ = 1, 30 do
	hung.advance(1)
end
check("shutdown gives up on a hung write", coroutine.status(hungShutdown) == "dead")

-- Remote arguments are whatever a client sends.
local hostile = boot({}, false)
local mal = hostile.join(1)
for name, request in
	{
		["a number argument"] = { "buyTree", 5 },
		["a table argument"] = { "buyTree", { "apple" } },
		["a huge argument"] = { "buyTree", string.rep("a", 100000) },
		["a table action"] = { {} },
		["no action"] = {},
	}
do
	hostile.send(mal, table.unpack(request))
	check(`{name} is refused`, hostile.last(mal).event == "bad_request")
end

-- A store that fails briefly costs nothing.
local flaky = boot({}, false, function(_, server)
	server.failing = 2
end)
local nia = flaky.join(1)
flaky.advance(2)
flaky.advance(2)
check("a failed load is retried", flaky.last(nia) ~= nil and flaky.last(nia).saving == true)
progress(flaky, nia)
flaky.failing = 2
flaky.leave(nia)
flaky.advance(2)
flaky.advance(4)
check("a failed save is retried", #flaky.saved["1"].trees == 2 and flaky.saved["1"].lock == nil)

local down = boot({}, false)
local oz = down.join(1)
progress(down, oz)
down.leave(oz)
local kept = #down.saved["1"].trees
local ozAgain = down.join(1)
down.failing = 100
down.leave(ozAgain)
down.advance(2)
down.advance(4)
down.advance(60)
check("retries stop", down.failing == 97, down.failing)
check("a save that never lands leaves the old one", #down.saved["1"].trees == kept)

local rough = boot({}, false)
rough.join(1)
rough.failing = 1
local roughShutdown = rough.close()
rough.advance(2)
rough.advance(1)
check("shutdown retries a failed save", rough.saved["1"].lock == nil)
check("and then finishes", coroutine.status(roughShutdown) == "dead")

Check.done("server")
