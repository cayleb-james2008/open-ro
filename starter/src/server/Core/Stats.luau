-- The numbers you see later on Roblox's own pages: how far new players get, and what is earned and spent.
-- Only counts real players, never a test in Studio.
local AnalyticsService = game:GetService("AnalyticsService")
local RunService = game:GetService("RunService")

local GameConfig = require(game:GetService("ReplicatedStorage").Shared.GameConfig)

local STEPS, CURRENCIES = GameConfig.steps or {}, GameConfig.currencies or {}
local TOGETHER = 60 -- seconds of small amounts that are sent as one. Roblox takes only a few messages a minute

local Stats = {}
local complained = {}

local function send(method, ...)
	if RunService:IsStudio() then
		return
	end
	local ran, problem = pcall(AnalyticsService[method], AnalyticsService, ...)
	if not ran and not complained[method] then
		complained[method] = true
		warn(`{method} did not work: {problem}`)
	end
end

local function sendFlow(session, name, flow)
	local kinds = Enum.AnalyticsEconomyFlowType
	local kind = if flow.change < 0 then kinds.Sink else kinds.Source
	local balance = math.max(0, flow.balance or session.save[name] or 0)
	send("LogEconomyEvent", session.player, kind, name, math.abs(flow.change), balance, flow.why, flow.item)
end

-- Sends what was added up so far. Also when a player leaves.
function Stats.flush(session)
	local flows = session.flows or {}
	session.flows = nil
	for _, flow in flows do
		sendFlow(session, flow.name, flow)
	end
end

-- Money that came in (above 0) or went out (below 0).
local function money(session, name, more)
	local change = tonumber(more.change or more.value) or 0
	if change == 0 then
		return
	end
	if not session.flows then
		session.flows = {}
		task.delay(TOGETHER, Stats.flush, session)
	end
	local why = more.why or if change < 0 then "Shop" else "Gameplay"
	local key = `{name} {change < 0} {why} {more.item}`
	local flow = session.flows[key] or { name = name, change = 0, why = why, item = more.item }
	session.flows[key] = flow
	flow.change, flow.balance = flow.change + change, more.balance
end

-- A name from GameConfig.steps counts once for each player, ever.
-- A name from GameConfig.currencies wants { change = 25, why = "Gameplay", item = "red hat" }. Only change is needed.
-- Any other name is counted: with a number, with a word, or with { value, item }.
function Stats.log(name, session, data)
	local more = if type(data) == "table"
		then data
		elseif type(data) == "string" then { item = data }
		else { value = data }
	local step = table.find(STEPS, name)
	if step then
		if not session.kept.steps[name] then
			session.kept.steps[name] = true
			send("LogOnboardingFunnelStepEvent", session.player, step, name)
		end
	elseif table.find(CURRENCIES, name) then
		money(session, name, more)
	else
		local fields = if more.item then { [Enum.AnalyticsCustomFieldKeys.CustomField01.Name] = more.item } else nil
		send("LogCustomEvent", session.player, name, more.value or 1, fields)
	end
end

-- The game says what was earned and spent. The game's own money is counted by itself.
function Stats.listen(core)
	for event, sign in { earned = 1, spent = -1 } do
		core.on(event, function(session, what, amount, why)
			if table.find(CURRENCIES, what) then
				money(session, what, { change = sign * amount, why = why })
			end
		end)
	end
	core.on("left", Stats.flush)
end

return Stats
