--!nonstrict
-- A stand-in game to test with: the real server code and, for every player, the real client code, on stand-in Roblox
-- services and a clock that only moves when a test says so. README.md shows how to write a test with it.
local roblox = require("@lune/roblox")
local serde = require("@lune/serde")

local Clock = require("./standins/Clock")
local Cloud = require("./standins/Cloud")
local Common = require("./standins/Common")
local Device = require("./standins/Device")
local Globals = require("./standins/Globals")
local Objects = require("./standins/Objects")
local Project = require("./standins/Project")
local Wire = require("./standins/Wire")
local CFrame, Vector3 = roblox.CFrame, roblox.Vector3

-- The config of a small stand-in game, so these tests do not depend on what yours has in GameConfig.
local PLAIN = {
	name = "Test game",
	theme = "bubble",
	look = "sunny",
	music = false,
	shop = {},
	steps = {},
	currencies = {},
	messages = {},
	sounds = {},
	songs = {},
}

local World = { cloud = Cloud.new, devices = Device.names }

local function copy(value)
	if type(value) ~= "table" then
		return value
	end
	local twin = {}
	for key, inner in value do
		twin[key] = copy(inner)
	end
	return twin
end

local function people(world)
	local objects, task = world.objects, world.clock.task
	local players, workspace = world.game:GetService("Players"), world.game:GetService("Workspace")

	-- A fresh body where players arrive. It comes back after dying, as in a real game.
	local function body(player)
		if player.Character then
			player.Character:Destroy()
		end
		local model = objects.new("Model")
		model.Name = player.Name
		local root, humanoid = objects.new("Part", model), objects.new("Humanoid", model)
		root.Name, root.CFrame = "HumanoidRootPart", CFrame.new(0, 3.5, 0)
		model.PrimaryPart = root
		model.Parent = workspace
		objects.put(player, "Character", model)
		objects.fire(player, "CharacterAdded", model)
		humanoid.Died:Once(function()
			task.delay(players.RespawnTime, function()
				if player.Parent and player.Character == model and players.CharacterAutoLoads then
					body(player)
				end
			end)
		end)
	end

	objects.methods.Players = {
		GetPlayers = function()
			return players:GetChildren()
		end,
		GetPlayerByUserId = function(_, id)
			return world.people[id] and world.people[id].player
		end,
		GetPlayerFromCharacter = function(_, model)
			for _, player in players:GetChildren() do
				if player.Character == model then
					return player
				end
			end
			return nil
		end,
	}
	objects.methods.Player = {
		LoadCharacterAsync = body,
		RequestStreamAroundAsync = function() end,
		Kick = function(player)
			world.leave(world.people[player.UserId])
		end,
	}

	-- A player comes in. options: device ("phone", "small", "tablet", "laptop", "computer" or "tv"), calm (less
	-- movement), loading (true: the game is not on their screen yet).
	function world.join(id, options)
		options = options or {}
		local player = objects.new("Player", nil, true)
		for key, value in { Name = `Player{id}`, DisplayName = `Player {id}`, UserId = id } do
			objects.put(player, key, value)
		end
		objects.put(player, "Presence", { Name = if options.loading then "Loading" else "Active" })
		objects.new("Backpack", player, true)
		player.Parent = players
		objects.fire(players, "PlayerAdded", player)
		if players.CharacterAutoLoads then
			task.defer(body, player)
		end
		local person = Device.open(world, player, options)
		world.people[id] = person
		for _, payment in world.cloud.payments do
			if payment.player == id and not payment.done and world.receipt then
				world.deliver(payment)
			end
		end
		world.clock.flush()
		return person
	end

	function world.leave(person)
		objects.fire(players, "PlayerRemoving", person.player)
		task.delay(0, function()
			person.gone = true
			if world.people[person.id] == person then
				world.people[person.id] = nil
			end
			if person.player.Character then
				person.player.Character:Destroy()
			end
			objects.move(person.player, nil)
		end)
		world.clock.flush()
	end
end

-- Without options: this game, as it is. Everything can be replaced for a test:
--   rules     what src/server/Game returns: a small stand-in game, with a plain config
--   screens   what src/client/Game returns
--   config    changes to GameConfig            ids      { passes = {}, products = {} } instead of ProductIds
--   cloud     World.cloud(), shared by two servers
--   start     the time it begins, in seconds   studio   true: as in Studio
--   before    before(world) runs before the game starts, to put things into the world as if they came from Studio
function World.new(options)
	options = options or {}
	local clock = Clock.new()
	local objects = Objects(clock)
	local world = {
		name = `server{math.random(1e6)}`,
		clock = clock,
		began = options.start or 1_800_000_000,
		cloud = options.cloud or Cloud.new(),
		studio = options.studio,
		objects = objects,
		game = objects.new("DataModel", nil, true),
		people = {},
		closing = {},
		warnings = {}, -- what warn() said, on every side
		mistakes = clock.mistakes, -- errors that stopped something
	}

	-- What some modules give back instead of their own files, for the server or for a player's scripts.
	function world.instead(scripts)
		local config = if options.rules then copy(PLAIN) else nil
		if options.config then
			if not config then
				local shared = world.game:GetService("ReplicatedStorage").Shared
				config = copy(Project.loader(objects, Globals.make(world), {})(shared.GameConfig)) -- it may use Color3
			end
			for key, value in options.config do
				config[key] = copy(value)
			end
		end
		return {
			["ReplicatedStorage.Shared.GameConfig"] = config,
			["ReplicatedStorage.Shared.ProductIds"] = options.ids
				or (if options.rules then { passes = {}, products = {} } else nil),
			["ServerScriptService.Server.Game"] = options.rules,
			[`{scripts}.Client.Game`] = options.screens or (if options.rules then {} else nil),
		}
	end

	Common(world, true, options.studio)
	Cloud.connect(world.cloud, world, objects)
	Wire.server(world)
	local terrain = { filled = if options.rules then 1 else 0 } -- a stand-in game needs no field, which saves time
	world.terrain = terrain
	objects.methods.Terrain = {
		CountCells = function()
			return terrain.filled
		end,
		FillBlock = function(_, _, size)
			terrain.filled += size.X * size.Y * size.Z / 64
		end,
		WriteVoxels = function(_, region, _, _, filled)
			assert(
				#filled == region.Size.X / 4 and #filled[1] == region.Size.Y / 4,
				"WriteVoxels: the lists do not fit the region"
			)
			terrain.filled += #filled
		end,
		SetMaterialColor = function() end,
	}
	Project.build(objects, world.game)
	local workspace = world.game:GetService("Workspace")
	objects.put(workspace, "Terrain", objects.new("Terrain", workspace, true))
	people(world)
	clock.settle = function()
		for _, person in world.people do
			person.sync()
			person.layout()
		end
	end

	local server = world.game:GetService("ServerScriptService").Server
	local load = Project.loader(objects, Globals.make(world), world.instead("-"))
	-- A module of the server: world.load("Core.Sessions"). On a player's side it is person.load("Core.Link").
	function world.load(path)
		local at = server
		for _, name in string.split(path, ".") do
			at = at:FindFirstChild(name)
		end
		return load(at)
	end
	-- What core.get(player) gives the game: the save, the passes and the rest.
	function world.session(person)
		return world.load("Core.Sessions").get(person.player)
	end
	-- What the data store holds for somebody right now.
	function world.saved(id)
		local text = world.cloud.saves[`Players/User_{id}`]
		return if text then serde.decode("json", text) else nil
	end
	world.step = clock.step
	-- The time on this server's clock. For a second server that begins now: World.new({ start = first.time() }).
	function world.time()
		return world.began + clock.now
	end

	-- A server that stops from one moment to the next: nothing it still wanted to do happens.
	function world.crash()
		clock.forget()
		world.step, world.dead = function() end, true
	end
	-- A server that Roblox closes, with everybody still on it.
	function world.close()
		local open = #world.closing
		for _, person in world.people do
			world.leave(person)
		end
		for _, work in world.closing do
			clock.task.spawn(function()
				work()
				open -= 1
			end)
		end
		for _ = 1, 300 do
			if open == 0 then
				break
			end
			clock.step(0.1)
		end
		local inTime = open == 0
		world.crash()
		return inTime
	end

	if options.before then
		options.before(world)
	end
	for _, script in server:GetDescendants() do
		if script.ClassName == "Script" then
			clock.task.spawn(load, script)
		end
	end
	clock.step(0.1)
	return world
end

return World
