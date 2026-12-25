-- Who is here. Loads a player's save when they come, writes it while they play and when they go.
local HttpService = game:GetService("HttpService")
local Players = game:GetService("Players")

local Saves = require(script.Parent.Saves)
local Screens = require(script.Parent.Screens)
local safely = require(script.Parent.safely)

local SAVE_EVERY = 40
local LOADING_AT_MOST = 30 -- seconds to wait for a device that is still loading or shows an advert
local ASKING_AT_MOST = 5 -- seconds to wait for Roblox to say which passes they own
local CLOSING_AT_MOST = 25 -- Roblox stops a server after 30

local Sessions = { arriving = nil } -- arriving(session) asks Roblox about their passes. Selling sets it.
local all = {}
local core, rules

function Sessions.get(player)
	local session = all[player]
	return if session and session.ready then session else nil
end

function Sessions.each(visit)
	for _, player in Players:GetPlayers() do
		local session = Sessions.get(player)
		if session then
			visit(session)
		end
	end
end

-- For a purchase that comes in while the save is still loading.
function Sessions.await(player)
	while player.Parent and not Sessions.get(player) do
		task.wait(0.2)
	end
	return Sessions.get(player)
end

function Sessions.write(session, release)
	local could = session.canSave
	local saved = Saves.write(session, release)
	if could and not session.canSave and not session.closed then
		Screens.tell(session, "toast", "saveTaken")
		Screens.changed(session)
	end
	return saved
end

-- A player is here before the game is on their screen. Timers and first steps wait until it is.
-- Ready for the Feb 15, 2027 Player.Presence rollout with safe fallback when the enum or property is missing.
local function onScreen(session)
	local known, presence = pcall(function()
		return session.player.Presence
	end)
	if not known or presence == nil then
		return true
	end
	local ok, name = pcall(function()
		return presence.Name
	end)
	return not ok or name ~= "Loading"
end

local function waitFor(session, seconds, done)
	local limit = os.clock() + seconds
	while not session.closed and not done(session) and os.clock() < limit do
		task.wait(0.1)
	end
end

local function answered(session)
	return session.answered
end

local function watchBody(session)
	local function arrived(character)
		local humanoid = character:WaitForChild("Humanoid", 10)
		if humanoid then
			humanoid.Died:Once(function()
				core.fire("died", session)
			end)
		end
	end
	session.player.CharacterAdded:Connect(arrived)
	if session.player.Character then
		task.spawn(arrived, session.player.Character)
	end
end

local function arrive(player)
	if all[player] then
		return
	end
	local session = {
		player = player,
		id = player.UserId,
		save = nil,
		passes = {},
		temp = {},
		canSave = false,
		mark = HttpService:GenerateGUID(false),
	}
	all[player] = session
	task.spawn(function()
		Sessions.arriving(session)
		session.answered = true
	end)
	local told = false
	local reason = Saves.open(session, rules, function()
		if not told then
			told = true
			Screens.tell(session, "toast", "saveBusy")
		end
	end)
	waitFor(session, ASKING_AT_MOST, answered)
	waitFor(session, LOADING_AT_MOST, onScreen)
	if session.closed then
		-- They left while it loaded. Give the save free, so the next server does not have to wait.
		Saves.write(session, true)
		session.freed = true
		return
	end
	session.ready = true
	core.fire("joined", session)
	task.spawn(safely, "joined", rules.joined, session)
	if reason then
		Screens.tell(session, "toast", reason)
	end
	Screens.changed(session)
	watchBody(session)
	while not session.closed do
		task.wait(SAVE_EVERY)
		if not session.closed then
			Sessions.write(session)
		end
	end
end

-- Safe to call twice: the second call waits for the first.
local function leave(session)
	if session.closed then
		while session.closed ~= "done" do
			task.wait()
		end
		return
	end
	session.closed = "saving"
	if session.ready then
		safely("left", rules.left, session)
		core.fire("left", session)
		session.saved = Sessions.write(session, true)
	else
		while not session.freed do
			task.wait()
		end
	end
	session.closed = "done"
	all[session.player] = nil
end

function Sessions.start(givenCore, givenRules)
	core, rules = givenCore, givenRules
	Players.PlayerAdded:Connect(arrive)
	Players.PlayerRemoving:Connect(function(player)
		if all[player] then
			leave(all[player])
		end
	end)
	for _, player in Players:GetPlayers() do
		task.spawn(arrive, player)
	end
	game:BindToClose(function()
		local open, limit = 0, os.clock() + CLOSING_AT_MOST
		for _, session in table.clone(all) do
			open += 1
			task.spawn(function()
				leave(session)
				open -= 1
			end)
		end
		while open > 0 and os.clock() < limit do
			task.wait(0.1)
		end
	end)
end

return Sessions
