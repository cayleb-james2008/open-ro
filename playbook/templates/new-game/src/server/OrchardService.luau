-- Server authority over every player's orchard. Clients only ask; this decides.
local OrchardService = {}
OrchardService.__index = OrchardService

-- `scheduler` is the Roblox task library; `newToken` returns a unique session id.
function OrchardService.new(orchard, config, store, random, newToken, scheduler)
	return setmetatable({
		orchard = orchard,
		config = config,
		store = store,
		random = random,
		newToken = newToken,
		scheduler = scheduler,
		sessions = {},
		pending = 0, -- store calls still in flight
		closing = false,
	}, OrchardService)
end

function OrchardService:freePlot()
	local used = {}
	for _, session in self.sessions do
		used[session.plot] = true
	end
	local index = 1
	while used[index] do
		index += 1
	end
	return index
end

function OrchardService:join(userId)
	if self.closing then
		return nil
	end
	-- Reserve the plot before the load yields, so two joins never share one.
	local session = {
		plot = self:freePlot(),
		token = self.newToken(),
		lastRequest = -math.huge,
		ready = false,
	}
	self.sessions[userId] = session
	local function wanted()
		return self.sessions[userId] == session and not self.closing
	end
	self.pending += 1
	local profile, canSave = self.store:load(userId, session.token, wanted)
	if not wanted() then
		-- Left or shutting down while loading: give the lock back.
		if canSave then
			self.store:save(userId, profile, session.token, true)
		end
		self.pending -= 1
		return nil
	end
	self.pending -= 1
	session.profile, session.canSave, session.ready = profile, canSave, true
	return session
end

function OrchardService:get(userId)
	local session = self.sessions[userId]
	return if session and session.ready and not session.leaving then session else nil
end

function OrchardService:write(userId, session, release)
	if not session.canSave then
		return false
	end
	self.pending += 1
	local result = self.store:save(userId, session.profile, session.token, release)
	self.pending -= 1
	if result == "lost" then
		session.canSave = false
	end
	return result == "saved"
end

function OrchardService:save(userId)
	local session = self:get(userId)
	return session ~= nil and self:write(userId, session, false)
end

function OrchardService:leave(userId)
	local session = self.sessions[userId]
	if not session or session.leaving then
		return
	end
	if session.ready then
		session.leaving = true
		self:write(userId, session, true)
	end
	-- Saving yields; a quick rejoin may already have replaced this session.
	if self.sessions[userId] == session then
		self.sessions[userId] = nil
	end
end

-- Shutdown: save everyone at once, then wait for every write in flight, but not forever.
function OrchardService:close()
	self.closing = true
	for userId in self.sessions do
		self.scheduler.spawn(self.leave, self, userId)
	end
	local waited = 0
	while self.pending > 0 and waited < self.config.closeSeconds do
		waited += self.scheduler.wait(0.25)
	end
end

function OrchardService:tick(seconds, raining)
	for _, session in self.sessions do
		if session.ready then
			self.orchard.grow(session.profile, self.config, seconds, raining)
		end
	end
end

-- World actions. `distance` is measured by the server from the character to the target.
function OrchardService:harvest(userId, slot, distance)
	local session = self:get(userId)
	if not session then
		return false, "not_ready"
	end
	if not (distance <= self.config.reach) then
		return false, "too_far"
	end
	return self.orchard.harvest(session.profile, self.config, slot, self.random())
end

function OrchardService:sell(userId, distance)
	local session = self:get(userId)
	if not session then
		return false, "not_ready"
	end
	if not (distance <= self.config.reach) then
		return false, "too_far"
	end
	return self.orchard.sell(session.profile)
end

-- Remote actions. Arguments are untrusted.
function OrchardService:request(userId, now, action, argument)
	local session = self:get(userId)
	if not session then
		return false, "not_ready"
	end
	if now - session.lastRequest < self.config.requestCooldown then
		return false, "too_fast"
	end
	session.lastRequest = now
	if action == "buyTree" then
		return self.orchard.buyTree(session.profile, self.config, argument)
	elseif action == "upgradeBasket" then
		return self.orchard.upgradeBasket(session.profile, self.config)
	elseif action == "sync" then
		return true, "sync"
	end
	return false, "unknown_action"
end

return OrchardService
