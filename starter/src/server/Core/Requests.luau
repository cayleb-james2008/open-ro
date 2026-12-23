-- Everything a client may ask for. Checks each request before the game sees it.
-- Unknown, broken or too many requests are dropped without an answer: only a cheater sends those.
local Defaults = require(game:GetService("ReplicatedStorage").Shared.Core.Defaults)
local Screens = require(script.Parent.Screens)
local Sessions = require(script.Parent.Sessions)
local safely = require(script.Parent.safely)

local PER_SECOND, AT_ONCE = 20, 40 -- requests of all kinds together, for one player
local LONGEST = 200 -- letters in a text

local function finite(value)
	return type(value) == "number" and value == value and math.abs(value) < 1e15
end

local CHECKS = {
	number = finite,
	integer = function(value)
		return finite(value) and value % 1 == 0
	end,
	string = function(value)
		return type(value) == "string" and #value <= LONGEST and utf8.len(value) ~= nil
	end,
	boolean = function(value)
		return type(value) == "boolean"
	end,
	Vector3 = function(value)
		return typeof(value) == "Vector3" and finite(value.X) and finite(value.Y) and finite(value.Z)
	end,
	Instance = function(value)
		return typeof(value) == "Instance"
	end,
}

local Requests = {}
local known = {}

-- `args` lists what comes with it: string, number, integer, boolean, Vector3 or Instance. "string?" may be left out.
function Requests.add(name, request)
	assert(not known[name], `two parts of the game both ask for "{name}"`)
	assert(type(request.run) == "function", `request {name} has no run function`)
	local checks = {}
	for index, kind in request.args or {} do
		local check = CHECKS[string.gsub(kind, "%?$", "")]
		assert(check, `request {name}: "{kind}" is not a kind of value. Tables are not allowed: send plain values`)
		checks[index] = { check = check, optional = string.sub(kind, -1) == "?" }
	end
	known[name] = { run = request.run, every = request.every or 0.1, checks = checks }
end

local function allowed(session)
	local now = os.clock()
	local left = math.min(AT_ONCE, (session.askLeft or AT_ONCE) + (now - (session.askedAt or now)) * PER_SECOND)
	session.askedAt = now
	session.askLeft = math.max(0, left - 1)
	return left >= 1
end

local function fits(checks, count, given)
	if count > #checks then
		return false
	end
	for index, rule in checks do
		local value = given[index]
		if not (value == nil and rule.optional or rule.check(value)) then
			return false
		end
	end
	return true
end

local function receive(player, name, ...)
	local session = Sessions.get(player)
	if not session or not allowed(session) then
		return
	end
	local request = if type(name) == "string" then known[name] else nil
	if not request or not fits(request.checks, select("#", ...), { ... }) then
		return
	end
	session.asked = session.asked or {}
	local last = session.asked[name]
	if last and (last == "running" or os.clock() - last < request.every) then
		return
	end
	session.asked[name] = "running"
	local ran, ok, reason = safely(`request {name}`, request.run, session, ...)
	session.asked[name] = os.clock()
	if not ran then
		ok, reason = false, "error"
	end
	if reason then
		Screens.tell(session, "@answer", { ok = ok and true or false, reason = reason })
	end
end

-- What the settings menu changes: a volume from 0 to 1, or a switch.
local function setting(kind)
	return {
		args = { "string", kind },
		every = 0,
		run = function(session, name, value)
			if type(Defaults.settings[name]) == kind then
				session.kept.settings[name] = if kind == "number" then math.clamp(value, 0, 1) else value
			end
			return true
		end,
	}
end

function Requests.start(rules)
	for name, request in rules.requests or {} do
		Requests.add(name, request)
	end
	Requests.add("@volume", setting("number"))
	Requests.add("@switch", setting("boolean"))
	Screens.ask.OnServerEvent:Connect(receive)
end

return Requests
