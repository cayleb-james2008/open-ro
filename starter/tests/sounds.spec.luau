--!nonstrict
-- Sounds: from the store only, loaded when they are used, and as loud as the player wants.
local fs = require("@lune/fs")
local roblox = require("@lune/roblox")
local Project = require("./standins/Project")
local World = require("./World")
local check = require("./check")("sounds")

local ID = 1001

local function open(config, cloud)
	local core
	local world = World.new({
		cloud = cloud,
		config = config,
		rules = {
			newSave = function()
				return {}
			end,
		},
		screens = {
			start = function(given)
				core = given
			end,
		},
	})
	local person = world.join(ID, { device = "phone" })
	world.step(1)
	return world, person, core
end

-- The players of this sound that exist right now.
local function made(person, name)
	local found = {}
	for _, object in person.game:GetService("SoundService"):GetDescendants() do
		if object:IsA("AudioPlayer") and object.Name == name then
			table.insert(found, object)
		end
	end
	return found
end

local function heard(person, name)
	local times = 0
	for _, one in person.heard do
		times += if one == name then 1 else 0
	end
	return times
end

do -- no sound from the files of Roblox itself: phones do not have those
	local function visit(folder)
		for _, name in fs.readDir(folder) do
			local path = `{folder}/{name}`
			if fs.isDir(path) then
				visit(path)
			else
				check.that(
					not string.find(fs.readFile(path), "rbxasset://sounds", 1, true),
					`{path} uses a sound phones do not have`
				)
			end
		end
	end
	visit(`{Project.root}/src`)
end

do -- a new game: calm music, and the sounds of the interface are ready
	local sounds = { coins = 9113849651, hit = 9117969687, door = { id = 9120839581, volume = 0.3 } }
	local world, person, core = open({ music = "calm", songs = { calm = 9046862941 }, sounds = sounds })
	check.same(table.concat(person.heard, " "), "calm", "only the music plays at the start")
	local song = made(person, "calm")[1]
	world.step(2)
	check.that(
		song.Looping and song.Volume > 0.1 and song.Volume <= 0.5,
		`the music repeats and is not loud: {song.Volume}`
	)
	check.that(#made(person, "click") == 1, "the click is loaded before the first press")
	for name in sounds do
		check.same(#made(person, name), 0, `{name} is not loaded before it is used`)
	end
	core.sounds.play("coins")
	check.same(made(person, "coins")[1].Asset, "rbxassetid://9113849651", "it loads when it is played")
	person.press("Hud.Buttons.Settings")
	check.same(heard(person, "click"), 1, "a button clicks")
	check.same(heard(person, "open"), 1, "a menu opens with a sound")
	check.quiet(world, "sounds of a new game")
end

do -- one song after the other
	local world, person, core = open({ songs = { calm = 1, battle = 2 } })
	core.sounds.music("calm")
	world.step(3)
	core.sounds.music("calm")
	check.same(heard(person, "calm"), 1, "the same song again just goes on")
	core.sounds.music("battle")
	world.step(3)
	check.same(#made(person, "calm"), 0, "the song before is gone")
	check.that(made(person, "battle")[1].Volume > 0.1, "the new one can be heard")
	core.sounds.music(nil)
	world.step(3)
	check.same(#made(person, "battle"), 0, "no name ends the music")
	core.sounds.music("dance")
	core.sounds.music("dance")
	check.warned(world, 'no sound called "dance" in GameConfig.songs', "a song nobody has is reported")
end

do -- many, far away, and unknown
	local world, person, core = open({ sounds = { hit = 5, beep = { id = 6, volume = 0.2, speed = 2 } } })
	for _ = 1, 100 do
		core.sounds.play("hit")
	end
	check.same(heard(person, "hit"), 1, "a hundred at the same moment sound once")
	for _ = 1, 20 do
		world.step(0.05)
		core.sounds.play("hit")
	end
	check.that(#made(person, "hit") <= 4, "the same sound plays at most four times at once")
	core.sounds.play("beep")
	local beep = made(person, "beep")[1]
	check.that(math.abs(beep.Volume - 0.2) < 0.001 and beep.PlaybackSpeed == 2, "a sound has its own volume and speed")
	local terrain = person.game:GetService("Workspace"):FindFirstChildOfClass("Terrain")
	world.step(0.1)
	local before = #terrain:GetDescendants()
	core.sounds.play("hit", { at = person.player.Character:GetPivot().Position })
	check.that(#terrain:GetDescendants() > before, "a sound can come from a place in the world")
	world.step(1)
	check.same(#terrain:GetDescendants(), before, "after that nothing of it is left")
	local point = person.objects.new("Attachment", terrain)
	for kind, place in { cframe = roblox.CFrame.new(1, 2, 3), point = point } do
		core.sounds.play("hit", { at = place })
		check.that(#terrain:GetDescendants() > before + 1, `a sound can come from a {kind}, as effects can`)
		world.step(1)
	end
	local times = heard(person, "hit")
	core.sounds.play("hit", { at = person.find("Hud.Buttons.Settings") })
	check.same(heard(person, "hit"), times + 1, "a sound for something on the screen plays as any other")
	check.same(#terrain:GetDescendants(), before + 1, "and not from a place in the world")
	person.deaf = true
	core.sounds.play("beep", { at = roblox.Vector3.zero })
	world.step(12)
	check.same(#terrain:GetDescendants(), before + 1, "of a sound that cannot be loaded nothing is left either")
	person.deaf = false
	check.quiet(world, "many sounds")
	core.sounds.play("trumpet")
	core.sounds.play("trumpet")
	check.same(#world.warnings, 1, "a sound nobody has is reported once")
end

do -- the player's own settings, now and on the next visit
	local cloud = World.cloud()
	local world, person = open({ sounds = { hit = 5 } }, cloud)
	local function fader(who, name)
		return who.game:GetService("SoundService"):FindFirstChild(name, true).Volume
	end
	person.press("Hud.Buttons.Settings")
	world.step(0.5)
	for _ = 1, 5 do
		person.press("Menus.Settings.Music.Less")
		world.step(0.2)
	end
	person.press("Menus.Settings.Sounds.More")
	person.press("Menus.Settings.Lessmovement.Switch")
	check.same(fader(person, "music"), 0, "the music is off")
	check.that(math.abs(fader(person, "effects") - 0.9) < 0.001, "the sounds are one step louder")
	world.step(1)
	world.leave(person)
	world.step(1)

	local later, again = open({ sounds = { hit = 5 } }, cloud)
	check.same(fader(again, "music"), 0, "the next visit remembers the music")
	check.that(math.abs(fader(again, "effects") - 0.9) < 0.001, "the next visit remembers the sounds")
	check.same(again.load("Core.Settings").calm(), true, "the next visit remembers less movement")
	again.ask("@volume", "music", 7)
	again.ask("@volume", "cheating", 1)
	again.ask("@switch", "music", true)
	later.step(0.5)
	local kept = later.session(again).kept.settings
	check.same(kept.music, 1, "a volume is never more than 1")
	check.same(kept.cheating, nil, "a setting that does not exist is not kept")
	check.quiet(world, "settings")
	check.quiet(later, "settings on the next visit")
end

return check.finish()
