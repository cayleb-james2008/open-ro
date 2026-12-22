--!nonstrict
-- What a player's device gets from the server: a second copy of the world that follows the first, and messages.
-- Everything travels as a copy and arrives a moment later, as in a real game.
local LAG = 0.05
local SHARED = { "Workspace", "ReplicatedStorage", "Lighting", "Players", "TextChatService" }

-- A copy with nothing shared. `turn` finds the same object on the other side, or nil when it is not there.
local function copy(objects, value, turn, where)
	if objects.is(value) then
		return turn(value)
	end
	local kind = type(value)
	assert(kind ~= "function" and kind ~= "thread", `{where}: a {kind} cannot be sent`)
	if kind ~= "table" then
		return value
	end
	local result, words, numbers = {}, false, false
	for key, inner in value do
		words, numbers = words or type(key) == "string", numbers or type(key) == "number"
		assert(type(key) == "string" or type(key) == "number", `{where}: a {type(key)} cannot be a key`)
		result[key] = copy(objects, inner, turn, `{where}.{key}`)
	end
	assert(not (words and numbers), `{where}: names and numbers mixed as keys, so half of it would be lost`)
	return result
end

local function send(objects, clock, remote, turn, given, arrive)
	for index = 1, given.n do
		given[index] = copy(objects, given[index], turn, `{remote.Name} {index}`)
	end
	clock.task.delay(LAG, arrive, given)
end

local Wire = {}

function Wire.server(world)
	local objects = world.objects
	local function toOne(remote, player, ...)
		local person = world.people[player.UserId]
		if person and person.player == player then
			person.hear(remote, table.pack(...))
		end
	end
	objects.methods.RemoteEvent = {
		FireClient = toOne,
		FireAllClients = function(remote, ...)
			for _, player in world.game:GetService("Players"):GetPlayers() do
				toOne(remote, player, ...)
			end
		end,
	}
end

function Wire.client(world, person)
	local server, client, clock = world.objects, person.objects, world.clock
	local twins, origins, sent = {}, {}, {}
	local synced = -1

	local function copyOf(object)
		return twins[object]
	end
	local function visit(object, parent, seen)
		local own, twin = server.data(object), twins[object]
		if not twin then
			twin = if parent then client.new(own.class.name, nil, true) else person.game:GetService(own.class.name)
			twins[object], origins[twin], sent[twin] = twin, object, {}
			client.data(twin).source = own.source
		end
		seen[object] = true
		local last = sent[twin]
		for key in last do
			if own.values[key] == nil then
				last[key] = nil
				client.put(twin, key, nil)
			end
		end
		for key, value in own.values do
			if last[key] ~= value then
				if server.is(value) and not twins[value] then
					continue -- not here yet. It comes with one of the next looks
				end
				last[key] = value
				client.put(twin, key, if server.is(value) then twins[value] else value)
			end
		end
		for key, value in own.attributes do
			twin:SetAttribute(key, value)
		end
		client.data(twin).tags = table.clone(own.tags)
		for _, child in own.children do
			visit(child, twin, seen)
		end
		if parent and twin.Parent ~= parent then
			client.move(twin, parent)
		end
	end

	function person.sync()
		if synced == server.version then
			return
		end
		synced = server.version
		local seen = {}
		for _ = 1, 2 do -- the second time finds what the first one could not point to yet
			for _, name in SHARED do
				visit(world.game:GetService(name), nil, seen)
			end
		end
		for object, twin in twins do
			if not seen[object] then
				twins[object], origins[twin], sent[twin] = nil, nil, nil
				twin:Destroy()
			end
		end
	end
	person.twin = copyOf

	function person.hear(remote, given)
		send(
			server,
			clock,
			remote,
			function(object)
				return { object }
			end,
			given,
			function(message)
				if person.gone then
					return
				end
				person.sync()
				-- What is not on this device arrives as nil.
				local function open(value)
					if type(value) ~= "table" then
						return value
					elseif server.is(value[1]) then
						return twins[value[1]]
					end
					for key, inner in value do
						value[key] = open(inner)
					end
					return value
				end
				for index = 1, message.n do
					message[index] = open(message[index])
				end
				client.fire(twins[remote], "OnClientEvent", table.unpack(message, 1, message.n))
			end
		)
	end
	client.methods.RemoteEvent = {
		FireServer = function(remote, ...)
			send(
				client,
				clock,
				remote,
				function(twin)
					return origins[twin]
				end,
				table.pack(...),
				function(message)
					if not person.gone then
						server.fire(
							origins[remote],
							"OnServerEvent",
							person.player,
							table.unpack(message, 1, message.n)
						)
					end
				end
			)
		end,
	}
end

return Wire
