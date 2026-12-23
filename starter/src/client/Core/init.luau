-- This player's side of what every game needs: the screen, sounds, effects, and hearing what the server says.
-- src/client/Game gets this as `core`. README.md lists every call.
local ReplicatedStorage = game:GetService("ReplicatedStorage")

local Look = require(ReplicatedStorage.Shared.Core.Look)

local Device = require(script.Device)
local Effects = require(script.Effects)
local Link = require(script.Link)
local SettingsMenu = require(script.SettingsMenu)
local Shop = require(script.Shop)
local Sounds = require(script.Sounds)
local Ui = require(script.Ui)
local say = require(script.say)

local core = {
	ask = Link.ask,
	onView = Link.onView,
	onTell = Link.onTell,
	device = Device.kind,
	ui = Ui,
	sounds = Sounds,
	effects = Effects,
	look = Look,
}

-- What core.tell on the server can show without any code on this side.
-- The data is a table with the options, or only the main thing: core.tell(session, "sound", "coins").
local function hear(kind, main, show)
	Link.onTell(kind, function(data)
		show(if type(data) == "table" then data else { [main] = data })
	end)
end

hear("toast", "text", function(data)
	Ui.toast(say(data.text), data)
end)
hear("banner", "title", function(data)
	Ui.banner(say(data.title), data.text and say(data.text), data)
end)
hear("sound", "name", function(data)
	Sounds.play(data.name, data)
end)
hear("burst", "at", function(data)
	Effects.burst(data.at, data)
end)
hear("floatUp", "at", function(data)
	Effects.floatUp(data.at, data.text, data)
end)
hear("shake", "strength", function(data)
	Effects.shake(data.strength)
end)
-- The reason a request came back with.
hear("@answer", "reason", function(data)
	Ui.toast(say(data.reason), { color = if data.ok then "good" else "bad" })
end)

local function start(game_)
	Look.follow()
	Sounds.start()
	Ui.shop, Ui.settings = Shop(), SettingsMenu()
	-- A mistake in the game's own screens is reported, and settings and messages go on.
	task.spawn(game_.start or function() end, core)
	Link.start()
end

return { start = start }
