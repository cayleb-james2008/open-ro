-- DataStore saving with one owner per profile. Loading takes a lock inside UpdateAsync and
-- only the lock holder may write, so an older session can never overwrite newer progress.
-- A profile that could not be loaded and locked is never written.
local ProfileStore = {}
ProfileStore.__index = ProfileStore

-- `clock` returns unix seconds and `wait` yields, both supplied by the server.
function ProfileStore.new(dataStore, orchard, config, clock, wait)
	return setmetatable({
		dataStore = dataStore,
		orchard = orchard,
		config = config,
		clock = clock,
		wait = wait,
	}, ProfileStore)
end

function ProfileStore:update(userId, transform)
	return pcall(self.dataStore.UpdateAsync, self.dataStore, tostring(userId), transform)
end

function ProfileStore:claim(userId, token)
	local profile, outcome
	local ok, failure = self:update(userId, function(saved)
		profile, outcome = nil, "invalid"
		if saved ~= nil and type(saved) ~= "table" then
			return nil
		end
		local record = if saved then table.clone(saved) else {}
		local lock = record.lock
		if
			type(lock) == "table"
			and lock.id ~= token
			and type(lock.at) == "number"
			and self.clock() - lock.at < self.config.lockSeconds
		then
			outcome = "busy"
			return nil
		end
		record.lock = nil
		profile = if next(record)
			then self.orchard.restore(record, self.config)
			else self.orchard.newProfile(self.config)
		if not profile then
			return nil
		end
		outcome = "claimed"
		record.lock = { id = token, at = self.clock() }
		return record
	end)
	if not ok then
		warn(`load failed for {userId}: {failure}`)
		return nil, "failed"
	end
	return profile, outcome
end

-- Returns profile, canSave. Retries a failed read, and waits a few tries for another session
-- to finish saving, giving up early once `wanted` returns false.
function ProfileStore:load(userId, token, wanted)
	if self.dataStore then
		local failures = 0
		for attempt = 1, self.config.lockAttempts do
			local profile, outcome = self:claim(userId, token)
			if outcome == "claimed" then
				return profile, true
			end
			if outcome == "failed" then
				failures += 1
			end
			if
				outcome == "invalid"
				or failures >= self.config.storeAttempts
				or attempt == self.config.lockAttempts
				or not wanted()
			then
				if outcome ~= "failed" then
					warn(`profile {userId} is {outcome}; leaving it untouched`)
				end
				break
			end
			self.wait(self.config.lockRetrySeconds)
		end
	end
	return self.orchard.newProfile(self.config), false
end

-- Returns "saved", "lost" (another session owns the record now) or "failed".
-- `release` gives up the lock in the same write.
function ProfileStore:save(userId, profile, token, release)
	local failure
	for attempt = 1, self.config.storeAttempts do
		local owned = false
		local ok, result = self:update(userId, function(saved)
			owned = type(saved) == "table"
				and type(saved.lock) == "table"
				and saved.lock.id == token
			if not owned then
				return nil
			end
			local record = table.clone(profile)
			record.lock = if release then nil else { id = token, at = self.clock() }
			return record
		end)
		if ok then
			if not owned then
				warn(`save skipped for {userId}: another session owns this profile`)
				return "lost"
			end
			return "saved"
		end
		failure = result
		if attempt < self.config.storeAttempts then
			self.wait(attempt * self.config.lockRetrySeconds)
		end
	end
	warn(`save failed for {userId}: {failure}`)
	return "failed"
end

return ProfileStore
