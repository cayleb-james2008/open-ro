--!nonstrict
-- Time for the tests: Roblox's task library and events, on a clock that moves only when a test says so.
-- Events reach their listeners a moment later, as they do in a real game.
local FRAME = 1 / 30

local Clock = {}

function Clock.new()
	local clock = { now = 0, mistakes = {}, task = {} }
	local timers, later, stopped = {}, {}, {}
	local frames

	local function threadOf(work)
		return if type(work) == "thread" then work else coroutine.create(work)
	end
	local function run(thread, ...)
		if not stopped[thread] then
			local ran, problem = coroutine.resume(thread, ...)
			if not ran then
				table.insert(clock.mistakes, debug.traceback(thread, tostring(problem)))
			end
		end
		return thread
	end

	function clock.task.spawn(work, ...)
		return run(threadOf(work), ...)
	end
	function clock.task.defer(work, ...)
		local thread = threadOf(work)
		table.insert(later, table.pack(thread, ...))
		return thread
	end
	function clock.task.delay(seconds, work, ...)
		local thread = threadOf(work)
		table.insert(timers, { at = clock.now + math.max(seconds or 0, FRAME), work = table.pack(thread, ...) })
		return thread
	end
	function clock.task.wait(seconds)
		local began = clock.now
		clock.task.delay(seconds, coroutine.running())
		coroutine.yield()
		return clock.now - began
	end
	function clock.task.cancel(thread)
		stopped[thread] = true
	end

	-- Runs what is waiting for this moment. `clock.settle` looks for sizes that changed on the screen.
	function clock.flush()
		local count = 0
		repeat
			while later[1] do
				count += 1
				assert(count < 50000, "events keep causing each other for ever")
				local entry = table.remove(later, 1)
				run(table.unpack(entry, 1, entry.n))
			end
			if clock.settle then
				clock.settle()
			end
		until not later[1]
	end

	function clock.step(seconds)
		local goal = clock.now + (seconds or 0)
		clock.flush()
		while clock.now < goal do
			local moment = if frames and frames.listening() then math.min(goal, clock.now + FRAME) else goal
			for _, timer in timers do
				moment = math.min(moment, math.max(timer.at, clock.now))
			end
			local passed = moment - clock.now
			clock.now = moment
			local due = {}
			for index = #timers, 1, -1 do
				if timers[index].at <= clock.now then
					table.insert(due, 1, table.remove(timers, index))
				end
			end
			for _, timer in due do
				run(table.unpack(timer.work, 1, timer.work.n))
			end
			if frames then
				frames.fire(passed)
			end
			clock.flush()
		end
	end

	-- Everything still waiting, for a server that vanishes.
	function clock.forget()
		timers, later = {}, {}
	end

	-- keep: what comes before anybody listens waits for the first listener, as with a RemoteEvent.
	function clock.signal(keep)
		local signal, listeners, missed = {}, {}, {}
		function signal.Connect(_, listener)
			assert(type(listener) == "function", "Connect needs a function")
			local connection = { Connected = true, listener = listener }
			function connection.Disconnect()
				connection.Connected = false
				local index = table.find(listeners, connection)
				if index then
					table.remove(listeners, index)
				end
			end
			table.insert(listeners, connection)
			for _, given in missed do
				signal.fire(table.unpack(given, 1, given.n))
			end
			missed = {}
			return connection
		end
		function signal.Once(_, listener)
			local connection
			connection = signal:Connect(function(...)
				connection:Disconnect()
				listener(...)
			end)
			return connection
		end
		function signal.Wait()
			local thread = coroutine.running()
			signal:Once(function(...)
				run(thread, ...)
			end)
			return coroutine.yield()
		end
		function signal.fire(...)
			if keep and #listeners == 0 then
				table.insert(missed, table.pack(...))
			end
			for _, connection in table.clone(listeners) do
				local given = table.pack(...)
				clock.task.defer(function()
					if connection.Connected then
						connection.listener(table.unpack(given, 1, given.n))
					end
				end)
			end
		end
		function signal.listening()
			return #listeners > 0
		end
		return signal
	end

	frames = clock.signal()
	clock.frames = frames
	return clock
end

return Clock
