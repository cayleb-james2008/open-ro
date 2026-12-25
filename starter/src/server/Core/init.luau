-- What every game needs and no player sees: saving, buying, checking requests and counting.
-- src/server/Game gets this as `core`. README.md lists every call.
local Players = game:GetService("Players")
local ReplicatedStorage = game:GetService("ReplicatedStorage")

local GameConfig = require(ReplicatedStorage.Shared.GameConfig)
local Look = require(ReplicatedStorage.Shared.Core.Look)

local Ground = require(script.Ground)
local Growth = require(script.Growth)
local Requests = require(script.Requests)
local Screens = require(script.Screens)
local Selling = require(script.Selling)
local Sessions = require(script.Sessions)
local Stats = require(script.Stats)
local safely = require(script.safely)

local TICK = 0.1
local STARTING_AT_MOST = 10 -- seconds the world may take to build before the first player gets in
local began = os.clock()
local listeners, parts = {}, {}

local core = {
	random = Random.new(),
	look = Look,
	get = Sessions.get,
	each = Sessions.each,
	changed = Screens.changed,
	tell = Screens.tell,
	tellAll = Screens.tellAll,
	log = Stats.log,
	time = os.time,
	growth = Growth,
}

function core.now()
	return os.clock() - began
end

function core.on(name, listener)
	listeners[name] = listeners[name] or {}
	table.insert(listeners[name], listener)
end

function core.fire(name, ...)
	for _, listener in listeners[name] or {} do
		task.spawn(listener, ...)
	end
end

function core.near(session, place, reach)
	local character = session.player.Character
	local humanoid = character and character:FindFirstChildOfClass("Humanoid")
	local root = character and character:FindFirstChild("HumanoidRootPart")
	if not root or not humanoid or humanoid.Health <= 0 then
		return false
	end
	local spot = if typeof(place) == "Instance" then place:GetPivot().Position else place
	return (root.Position - spot).Magnitude <= reach
end

-- A part of the game brings its own requests, its own corner of the view and its own clock.
function core.use(name, part)
	assert(not parts[name], `{name} was started twice`)
	parts[name] = part
	for request, detail in part.requests or {} do
		Requests.add(request, detail)
	end
end

-- Runs the game's `start`. While it is still building, nobody gets a body, so nobody falls through the world.
local function build(rules)
	local done = false
	task.spawn(function()
		safely("start", rules.start, core)
		done = true
	end)
	if done then
		return
	end
	local spawning = Players.CharacterAutoLoads
	Players.CharacterAutoLoads = false
	local limit = os.clock() + STARTING_AT_MOST
	while not done and os.clock() < limit do
		task.wait()
	end
	if not done then
		warn(
			"start in src/server/Game is still busy after 10 seconds, so the game goes on without it. Put loops in task.spawn."
		)
	end
	return spawning
end

local function letIn(spawning)
	if spawning then
		Players.CharacterAutoLoads = true
		for _, player in Players:GetPlayers() do
			if not player.Character then
				task.spawn(pcall, player.LoadCharacterAsync, player)
			end
		end
	end
end

local function start(rules)
	assert(type(rules) == "table" and type(rules.newSave) == "function", "src/server/Game needs a newSave function")
	assert(type(rules.newSave()) == "table", "newSave in src/server/Game must return a table")

	function Screens.build(session)
		local view = if rules.view then table.clone(rules.view(session) or {}) else {}
		for name, part in parts do
			if part.view then
				view[name] = part.view(session)
			end
		end
		return view
	end
	Requests.start(rules)
	Selling.start(core, rules)
	Stats.listen(core)
	Growth.start(core)
	if GameConfig.look then
		Look.set(GameConfig.look)
	end
	local spawning = build(rules)
	Ground.lay()
	letIn(spawning)
	Sessions.start(core, rules)

	while true do
		local seconds = task.wait(TICK)
		safely("tick", rules.tick, seconds)
		for name, part in parts do
			safely(`{name} tick`, part.tick, seconds)
		end
	end
end

return { start = start }
