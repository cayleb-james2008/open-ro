-- Roblox analytics. Live servers only, and a failed call never reaches the player.
local Analytics = {}
Analytics.__index = Analytics

-- The first-visit funnel, in order. Rename or reorder only before launch.
local ONBOARDING = { "Joined", "Picked fruit", "Sold fruit", "Planted a tree" }

function Analytics.new(service, live)
	return setmetatable({ service = service, live = live }, Analytics)
end

function Analytics:send(method, ...)
	if not self.live then
		return
	end
	local ok, failure = pcall(function(...)
		self.service[method](self.service, ...)
	end, ...)
	if not ok then
		warn(`analytics {method} failed: {failure}`)
	end
end

-- `profile.step` is saved, so each step is logged once per player, not once per visit.
function Analytics:onboard(player, profile, step)
	if self.live and profile.step < step then
		profile.step = step
		self:send("LogOnboardingFunnelStepEvent", player, step, ONBOARDING[step])
	end
end

-- `change` is the signed coin difference; `transaction` is "Gameplay", "Shop" or "IAP".
function Analytics:economy(player, change, balance, transaction, sku)
	if change == 0 then
		return
	end
	local flow = if change > 0
		then Enum.AnalyticsEconomyFlowType.Source
		else Enum.AnalyticsEconomyFlowType.Sink
	self:send("LogEconomyEvent", player, flow, "Coins", math.abs(change), balance, transaction, sku)
end

return Analytics
