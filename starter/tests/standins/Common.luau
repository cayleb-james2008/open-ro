--!nonstrict
-- Services that the server and every player's device both have.
local serde = require("@lune/serde")

local FRAMES = { "Heartbeat", "RenderStepped", "PreRender", "PreSimulation", "PostSimulation" }

local function mix(from, to, part, kind)
	if type(to) == "number" then
		local now = from + (to - from) * part
		return if string.sub(kind, 1, 3) == "Int" then math.round(now) else now
	end
	return from:Lerp(to, part)
end

return function(side, onServer, studio)
	local objects, clock, game = side.objects, side.clock, side.game
	local methods, data, task = objects.methods, objects.data, clock.task

	methods.DataModel = {
		GetService = function(self, name)
			return self:FindFirstChildOfClass(name) or objects.new(name, self, true)
		end,
		IsLoaded = function()
			return true
		end,
		BindToClose = function(_, work)
			table.insert(side.closing, work)
		end,
	}

	local steps = {}
	methods.RunService = {
		IsServer = function()
			return onServer
		end,
		IsClient = function()
			return not onServer
		end,
		IsStudio = function()
			return studio == true
		end,
		BindToRenderStep = function(_, name, _, step)
			assert(not steps[name], `{name} is bound already`)
			steps[name] = clock.frames:Connect(step)
		end,
		UnbindFromRenderStep = function(_, name)
			assert(steps[name], `{name} is not bound`):Disconnect()
			steps[name] = nil
		end,
	}
	local run = game:GetService("RunService")
	for _, event in FRAMES do
		data(run).signals[event] = clock.frames
	end

	methods.HttpService = {
		GenerateGUID = function()
			side.guids = (side.guids or 0) + 1
			return `{side.name}-{side.guids}`
		end,
		JSONEncode = function(_, value)
			return serde.encode("json", value)
		end,
		JSONDecode = function(_, text)
			return serde.decode("json", text)
		end,
	}
	methods.Debris = {
		AddItem = function(_, object, seconds)
			task.delay(seconds or 10, object.Destroy, object)
		end,
	}

	-- A later tween takes over what an earlier one was moving.
	local movers = setmetatable({}, { __mode = "k" })
	methods.TweenService = {
		Create = function(_, object, info, goal)
			assert(type(info) == "table" and info.isTweenInfo, "TweenService:Create needs a TweenInfo")
			for key, value in goal do
				assert(typeof(object[key]) == typeof(value), `{key} of a {object.ClassName} cannot move to {value}`)
			end
			local tween = { Completed = clock.signal(), Instance = object }
			function tween.Play()
				local from, own = {}, movers[object] or {}
				movers[object] = own
				for key in goal do
					from[key], own[key] = object[key], tween
				end
				local began = clock.now + info.DelayTime
				task.spawn(function()
					local part = 0
					repeat
						task.wait()
						part = if info.Time > 0 then math.clamp((clock.now - began) / info.Time, 0, 1) else 1
						for key, value in goal do
							if own[key] == tween then
								object[key] = if part == 1
									then value
									else mix(from[key], value, part, data(object).class.kinds[key])
							end
						end
					until part == 1
					tween.Completed.fire()
				end)
			end
			function tween.Cancel()
				for key, mover in movers[object] or {} do
					if mover == tween then
						movers[object][key] = nil
					end
				end
			end
			return tween
		end,
	}

	local tagged, added, removed = {}, {}, {}
	local function note(object)
		local here = object:IsDescendantOf(game)
		for tag in data(object).tags do
			tagged[tag] = tagged[tag] or {}
			local at = table.find(tagged[tag], object)
			if here and not at then
				table.insert(tagged[tag], object)
				if added[tag] then
					added[tag].fire(object)
				end
			elseif at and not here then
				table.remove(tagged[tag], at)
				if removed[tag] then
					removed[tag].fire(object)
				end
			end
		end
	end
	function objects.moved(object)
		note(object)
		for _, member in object:GetDescendants() do
			note(member)
		end
	end
	local function signal(list)
		return function(_, tag)
			list[tag] = list[tag] or clock.signal()
			return list[tag]
		end
	end
	methods.CollectionService = {
		GetTagged = function(_, tag)
			return table.clone(tagged[tag] or {})
		end,
		GetInstanceAddedSignal = signal(added),
		GetInstanceRemovedSignal = signal(removed),
	}
end
