-- What the player chose: how loud music and effects are, and whether things should move less.
-- The server keeps it for the next visit.
local GuiService = game:GetService("GuiService")
local ReplicatedStorage = game:GetService("ReplicatedStorage")

local Defaults = require(ReplicatedStorage.Shared.Core.Defaults)
local Link = require(script.Parent.Link)

local Settings = { now = table.clone(Defaults.settings) }
local listeners = {}
local loaded = false

local function tellAll()
	for _, run in listeners do
		run(Settings.now)
	end
end

-- Runs now and after every change.
function Settings.watch(run)
	table.insert(listeners, run)
	run(Settings.now)
end

function Settings.set(name, value)
	Settings.now[name] = value
	Link.ask(if type(value) == "number" then "@volume" else "@switch", name, value)
	tellAll()
end

-- True when things should move less: chosen here, or for all of Roblox in its own settings.
function Settings.calm()
	return Settings.now.calm or GuiService.ReducedMotionEnabled
end

-- Only the first answer counts. After that this side knows better than a message that was still on its way.
Link.onOwn(function(own)
	if not loaded then
		loaded = true
		for name, value in own.settings do
			Settings.now[name] = value
		end
		tellAll()
	end
end)

return Settings
