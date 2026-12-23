-- Keeps each player's progress in the data store "Players", under User_<id>.
-- One visit owns a save at a time: it writes its own mark into it, and only the owner may write.
-- A save that somebody else has, that cannot be read or that cannot be reached is never written.
local DataStoreService = game:GetService("DataStoreService")
local HttpService = game:GetService("HttpService")
local RunService = game:GetService("RunService")

local Defaults = require(game:GetService("ReplicatedStorage").Shared.Core.Defaults)
local storable = require(script.Parent.storable)

local LOCK_LASTS = 120 -- seconds without a sign of life before another visit may take the save
local TRIES = if RunService:IsStudio() then 1 else 5
local RECEIPTS_KEPT = 100

local Saves = {}
local store

local function update(session, change)
	return pcall(function()
		store = store or DataStoreService:GetDataStore("Players")
		return store:UpdateAsync(`User_{session.id}`, change)
	end)
end

-- The core's own corner of a save: what was bought, the settings and the first steps.
local function tidy(kept)
	kept = if type(kept) == "table" then kept else {}
	local settings = table.clone(Defaults.settings)
	for name, value in if type(kept.settings) == "table" then kept.settings else {} do
		if type(value) == type(settings[name]) then
			settings[name] = value
		end
	end
	return {
		settings = settings,
		receipts = if type(kept.receipts) == "table" then kept.receipts else {},
		steps = if type(kept.steps) == "table" then kept.steps else {},
	}
end

-- What the store holds, made ready to play with: the save, or nil when it cannot be understood.
local function read(old, rules)
	local fresh = rules.newSave()
	if old == nil then
		return fresh
	end
	local ran, fixed = true, old
	if rules.fixSave then
		ran, fixed = pcall(rules.fixSave, old)
	end
	if not ran or type(fixed) ~= "table" then
		return nil
	end
	-- Something added to newSave later reaches players who already have a save.
	for name, value in fresh do
		if fixed[name] == nil then
			fixed[name] = value
		end
	end
	return fixed
end

-- Takes the save for this visit and fills session.save. Returns nil when it may be written back,
-- or the reason why not. `waiting` runs while another server still has it.
function Saves.open(session, rules, waiting)
	-- ./ro play --save NAME puts a prepared save here, so the middle and the end of a game can be photographed.
	local prepared = if RunService:IsStudio() then workspace:GetAttribute("OpenRoSave") else nil
	if prepared then
		local save = read(HttpService:JSONDecode(prepared), rules)
		if save then
			session.save, session.kept, session.canSave, session.prepared = save, tidy(nil), true, true
			return nil
		end
		warn("The prepared save could not be read")
	end
	local failures, since = 0, os.clock()
	local reason
	while not session.closed and not reason do
		local outcome, save, kept
		local ran, problem = update(session, function(old)
			outcome, save = "saveUnreadable", nil
			if old ~= nil and type(old) ~= "table" then
				return nil
			end
			old = old or {}
			local lock = old.lock
			if
				type(lock) == "table"
				and lock.id ~= session.mark
				and os.time() - (tonumber(lock.at) or 0) < LOCK_LASTS
			then
				outcome = "saveBusy"
				return nil
			end
			save, kept = read(old.save, rules), old.core
			if not save then
				return nil
			end
			outcome = "open"
			old.lock = { id = session.mark, at = os.time() }
			return old, { session.id }
		end)
		if not ran then
			failures += 1
			if failures >= TRIES then
				reason = if RunService:IsStudio() then "saveStudio" else "saveFailed"
				if not RunService:IsStudio() then
					warn(`The save of {session.id} could not be loaded: {problem}`)
				end
			else
				task.wait(2 ^ (failures - 1))
			end
		elseif outcome == "open" then
			session.save, session.kept, session.canSave = save, tidy(kept), true
			return nil
		elseif outcome == "saveBusy" and os.clock() - since < LOCK_LASTS * 1.5 then
			waiting()
			task.wait(3)
		else
			reason = outcome
			warn(`The save of {session.id} was left alone: {outcome}`)
		end
	end
	session.save, session.kept = rules.newSave(), tidy(nil)
	return reason
end

-- Writes the save. True only when Roblox confirmed it and this visit still owned it.
-- `release` gives it free in the same write, for the next server.
function Saves.write(session, release)
	if session.prepared then
		return true -- never over a real save
	end
	while session.writing do
		task.wait()
	end
	if not session.canSave then
		return false
	end
	session.writing = true
	local saved = false
	for try = 1, TRIES do
		local owned = false
		local ran, problem = update(session, function(old)
			owned = type(old) == "table" and type(old.lock) == "table" and old.lock.id == session.mark
			if not owned then
				return nil
			end
			old.save, old.core = storable(session.save, old.save, "save"), session.kept
			old.lock = if release then nil else { id = session.mark, at = os.time() }
			return old, { session.id }
		end)
		if ran then
			saved = owned
			session.canSave = owned
			break
		elseif try == TRIES then
			warn(`The save of {session.id} could not be written: {problem}`)
		else
			task.wait(2 ^ (try - 1))
		end
	end
	session.writing = nil
	return saved
end

-- Remembers a purchase as given. The oldest are dropped: Roblox only asks again about recent ones.
function Saves.addReceipt(session, purchase)
	local receipts, count = session.kept.receipts, 0
	receipts[purchase] = os.time()
	local oldest
	for id, at in receipts do
		count += 1
		if id ~= purchase and (not oldest or at < receipts[oldest]) then
			oldest = id
		end
	end
	if count > RECEIPTS_KEPT and oldest then
		receipts[oldest] = nil
	end
end

return Saves
