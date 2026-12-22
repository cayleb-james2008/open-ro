--!nonstrict
-- What Roblox keeps outside of every server: saves, payments, passes and prices. Two servers can share one cloud.
local roblox = require("@lune/roblox")
local serde = require("@lune/serde")
local Enum = roblox.Enum

local Cloud = {}

function Cloud.new()
	return {
		saves = {}, -- as text, the way they really travel
		writes = 0,
		slow = 0.1, -- seconds for one question
		down = false, -- true: the data store does not answer
		lost = 0, -- so many writes arrive although the server gets an error
		closed = false, -- true: a server may not use the data store at all, as in Studio before it is allowed
		marketDown = false,
		payments = {}, -- { id, player, product, done, asked }
		passes = {}, -- "1001 55" -> true, or "over" for a free trial that has ended
		items = {}, -- number -> { Name, PriceInRobux, IsForSale }
		restricted = {}, -- player -> true: may not buy things decided by luck
		logged = {},
	}
end

-- Stops at anything a data store would refuse or quietly change.
local function savable(value, where)
	local kind = type(value)
	if kind == "table" then
		local count, words, numbers = 0, false, false
		for key, inner in value do
			count += 1
			words, numbers = words or type(key) == "string", numbers or type(key) == "number"
			savable(inner, `{where}.{key}`)
		end
		assert(not (words and numbers), `{where}: names and numbers mixed as keys`)
		assert(not numbers or count == #value, `{where}: a list with gaps`)
	else
		assert(
			kind == "string" or kind == "boolean" or (kind == "number" and value - value == 0),
			`{where}: cannot be saved`
		)
	end
end

-- Everything a server asks the cloud for.
function Cloud.connect(cloud, world, objects)
	local task = world.clock.task

	objects.methods.DataStoreService = {
		GetDataStore = function(_, name)
			assert(not cloud.closed, "You must publish this place to the web to access DataStore.")
			local store = objects.new("DataStore", nil, true)
			store.Name = name
			return store
		end,
	}
	objects.methods.GlobalDataStore = {
		UpdateAsync = function(self, key, change)
			task.wait(cloud.slow)
			assert(not cloud.down, "502: API Services rejected request with error. HTTP 500 (Internal Server Error)")
			local place, fresh = `{self.Name}/{key}`, nil
			-- When two servers write at the same moment Roblox runs the function again, so here it always does.
			for _ = 1, 2 do
				local thread = coroutine.create(change)
				local old = cloud.saves[place]
				local ran, result = coroutine.resume(thread, if old then serde.decode("json", old) else nil, {})
				assert(ran, result)
				assert(coroutine.status(thread) == "dead", "the function given to UpdateAsync may not wait")
				fresh = result
			end
			if fresh == nil then
				return nil
			end
			savable(fresh, "save")
			cloud.saves[place] = serde.encode("json", fresh)
			cloud.writes += 1
			if cloud.lost > 0 then
				cloud.lost -= 1
				error("504: the answer got lost")
			end
			return fresh
		end,
	}

	local function owns(id, pass)
		task.wait(cloud.slow)
		assert(not cloud.marketDown, "HTTP 503 (Service Unavailable)")
		return cloud.passes[`{id} {pass}`]
	end
	objects.methods.MarketplaceService = {
		GetPassOwnershipAsync = function(_, player, pass)
			local state = owns(player.UserId, pass)
			return { Active = state == true }
		end,
		UserOwnsGamePassAsync = function(_, id, pass)
			return owns(id, pass) ~= nil
		end,
	}
	objects.setters.MarketplaceService = {
		ProcessReceipt = function(_, answer)
			world.receipt = answer
		end,
	}
	objects.methods.PolicyService = {
		GetPolicyInfoForPlayerAsync = function(_, player)
			task.wait(cloud.slow)
			assert(not cloud.marketDown, "HTTP 503 (Service Unavailable)")
			return { ArePaidRandomItemsRestricted = cloud.restricted[player.UserId] == true }
		end,
	}
	local function log(name)
		return function(_, player, ...)
			assert(player.Parent, `{name} needs a player who is in the game`)
			table.insert(cloud.logged, { name = name, id = player.UserId, ... })
		end
	end
	objects.methods.AnalyticsService = {
		LogOnboardingFunnelStepEvent = log("step"),
		LogEconomyEvent = log("money"),
		LogCustomEvent = log("custom"),
	}

	-- Roblox tells the server about a payment, and asks again on the next visit until the server said "granted".
	function world.deliver(payment)
		payment.asked = (payment.asked or 0) + 1
		task.spawn(function()
			local decision = world.receipt({
				PlayerId = payment.player,
				ProductId = payment.product,
				PurchaseId = payment.id,
				CurrencySpent = 25,
			})
			payment.done = payment.done or decision == Enum.ProductPurchaseDecision.PurchaseGranted
		end)
	end
	-- Somebody pays for a product.
	function world.pay(person, product)
		local payment = { id = `payment-{#cloud.payments + 1}`, player = person.id, product = product, done = false }
		table.insert(cloud.payments, payment)
		world.deliver(payment)
		return payment
	end
	-- Somebody buys a pass, in the game.
	function world.payPass(person, pass)
		cloud.passes[`{person.id} {pass}`] = true
		objects.fire(
			world.game:GetService("MarketplaceService"),
			"PromptGamePassPurchaseFinished",
			person.player,
			pass,
			true
		)
	end
end

return Cloud
