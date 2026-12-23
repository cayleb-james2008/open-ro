-- Every sound of the game: core.sounds.play("coins"), core.sounds.music("battle").
-- The names are in GameConfig.sounds and GameConfig.songs. Those of buttons and menus come with the core.
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local SoundService = game:GetService("SoundService")
local TweenService = game:GetService("TweenService")

local Defaults = require(ReplicatedStorage.Shared.Core.Defaults)
local GameConfig = require(ReplicatedStorage.Shared.GameConfig)
local Settings = require(script.Parent.Settings)
local Where = require(script.Parent.Effects.Where)

local SONG, SOUND = 0.4, 0.7 -- how loud, when the config does not say. Music stays behind everything else
local FADE = 1.5 -- seconds from one song to the next
local AT_ONCE = 4 -- times the same sound can be heard together
local PAUSE = 0.04 -- seconds before the same sound may start again
local LOADS_AT_MOST = 10 -- seconds

local Sounds = {}
local pools, last, missing = {}, {}, {}
local song = nil

local home = Instance.new("Folder")
home.Name = "GameSounds"
home.Parent = SoundService

local function wire(from, to)
	local made = Instance.new("Wire")
	made.SourceInstance, made.TargetInstance = from, to
	made.Parent = from
end

local output = Instance.new("AudioDeviceOutput")
output.Parent = home
local faders = {}
for _, name in { "music", "effects" } do
	local fader = Instance.new("AudioFader")
	fader.Name, fader.Parent = name, home
	wire(fader, output)
	faders[name] = fader
end
Settings.watch(function(now)
	faders.music.Volume, faders.effects.Volume = now.music, now.effects
end)

-- A number, an address or a table all become { id, volume, speed }. nil when there is nothing to play.
local function find(name, songs)
	local entry = songs and GameConfig.songs and GameConfig.songs[name]
		or GameConfig.sounds and GameConfig.sounds[name]
		or Defaults.sounds[name]
	local sound = if type(entry) == "table" then entry else { id = entry }
	if sound.id and sound.id ~= "" and sound.id ~= 0 then
		return sound
	elseif not missing[name] then
		missing[name] = true
		warn(
			`There is no sound called "{name}" in GameConfig.{if songs then "songs" else "sounds"} yet, so it stays silent.`
		)
	end
	return nil
end

local function player(name, sound)
	local made = Instance.new("AudioPlayer")
	made.Name = name
	made.Asset = if type(sound.id) == "number" then `rbxassetid://{sound.id}` else sound.id
	made.PlaybackSpeed = sound.speed or 1
	made.Parent = home
	return made
end

-- One that is free, a new one, or the one that has played longest.
local function take(name, sound)
	local pool = pools[name] or {}
	pools[name] = pool
	for index, one in pool do
		if not one.IsPlaying or #pool >= AT_ONCE then
			table.insert(pool, table.remove(pool, index))
			return one
		end
	end
	local made = player(name, sound)
	wire(made, faders.effects)
	table.insert(pool, made)
	return made
end

-- A sound that comes from a place in the world: louder when you are close.
local function playAt(name, sound, spot, volume, speed)
	local place = Where.anchor(spot)
	local emitter = Instance.new("AudioEmitter")
	emitter.Parent = place
	local made = player(name, sound)
	made.Volume, made.PlaybackSpeed = volume * Settings.now.effects, speed
	wire(made, emitter)
	local function finish()
		made:Destroy()
		place:Destroy()
	end
	made.Ended:Once(finish)
	made:Play() -- while it still loads, Roblox remembers this
	task.delay(LOADS_AT_MOST, function()
		if not made.IsReady then
			finish() -- it cannot be loaded, so it never ends
		end
	end)
end

-- more: { at = a position, a part or a model, volume, speed }. Something on the screen sounds as if without `at`.
function Sounds.play(name, more)
	more = more or {}
	local sound = find(name)
	if not sound or os.clock() - (last[name] or -1) < PAUSE then
		return
	end
	last[name] = os.clock()
	local volume = (sound.volume or SOUND) * (more.volume or 1)
	local speed = (sound.speed or 1) * (more.speed or 1)
	if more.at and not Where.isOnScreen(more.at) then
		return playAt(name, sound, (Where.inWorld(more.at)), volume, speed)
	end
	local one = take(name, sound)
	one.Volume, one.PlaybackSpeed = volume, speed
	one.TimePosition = 0
	one:Play()
end

local function fade(one, volume)
	TweenService:Create(one, TweenInfo.new(FADE), { Volume = volume }):Play()
end

-- Music that repeats. Another name fades over to that song, no name ends it.
function Sounds.music(name)
	local sound = name and find(name, true)
	if song and song.name == name then
		return
	elseif song then
		fade(song.player, 0)
		task.delay(FADE, song.player.Destroy, song.player)
		song = nil
	end
	if sound then
		local made = player(name, sound)
		made.Looping, made.Volume = true, 0
		wire(made, faders.music)
		made:Play()
		fade(made, sound.volume or SONG)
		song = { name = name, player = made }
	end
end

-- The sounds of the interface are loaded early, so the first press is not silent.
function Sounds.start()
	for name in Defaults.sounds do
		local sound = find(name)
		if sound then
			take(name, sound)
		end
	end
	if GameConfig.music then
		Sounds.music(GameConfig.music)
	end
end

return Sounds
