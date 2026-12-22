-- What a stand does while somebody is close: effects repeat, props turn, menus open, the light changes, music plays.
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local RunService = game:GetService("RunService")

local GameConfig = require(ReplicatedStorage.Shared.GameConfig)
local Scenes = require(ReplicatedStorage.Shared.Scenes)
local Settings = require(script.Parent.Parent.Core.Settings)
local Stands = ReplicatedStorage.Shared.Stands

local Doors = require(script.Parent.Doors)
local Effects = require(script.Parent.Effects)
local Examples = require(script.Parent.Examples)

local AGAIN = 2.6 -- seconds from one sound to the next
local FADE = 1.5 -- seconds from one light to another
local Shows = {}
local kinds = {}

-- "song-eight-bit" plays eightBit.
local function keyOf(name)
	local words = string.split(name, "-")
	for index = 3, #words do
		words[index] = string.upper(string.sub(words[index], 1, 1)) .. string.sub(words[index], 2)
	end
	return table.concat(words, "", 2)
end

function kinds.effect(core, row, stand, model)
	local scene, open, stop = Scenes[row.name], true, nil
	local function still()
		return open
	end
	task.spawn(function()
		local turn = 0
		while open do
			turn += 1
			stop = Effects.play(core, row, stand, model, turn, still, {})
			if scene.lasting and not scene.versions then
				return
			end
			task.wait(scene.every)
			if scene.lasting and stop then
				stop()
			end
		end
	end)
	return function()
		open = false
		if stop then
			stop()
		end
		Effects.tidy(model)
	end
end

function kinds.prop(core, row, stand, model)
	local prop = model.Target
	if Doors[row.name] then
		return Doors[row.name](prop)
	end
	core.effects.pop(prop)
	-- What is small turns, so it can be seen from every side. What people walk on or through stays.
	if stand.base > 7 or Settings.calm() then
		return function() end
	end
	local home, angle = prop:GetPivot(), 0
	local frames = RunService.PreRender:Connect(function(delta)
		angle += delta * 0.8
		prop:PivotTo(home * CFrame.Angles(0, angle, 0))
	end)
	return function()
		frames:Disconnect()
		prop:PivotTo(home)
	end
end

-- A menu is made once, with something in it to show.
function Shows.screen(core, name)
	local screens = Examples.screens
	screens[name] = screens[name] or require(Stands.screens[name])(core, Examples[name](core))
	return screens[name]
end

function kinds.screen(core, row, _, model)
	local screen, demo, turn = Shows.screen(core, row.name), Examples.demos[row.name], 0
	local press = model.Target.ProximityPrompt.Triggered:Connect(function()
		turn += 1
		local mine = turn
		screen.close()
		screen.open()
		if demo then
			demo(screen, function()
				return turn == mine
			end)
		end
	end)
	return function()
		turn += 1
		press:Disconnect()
		if not Examples.STAYS[row.name] then
			screen.close()
		end
	end
end

function kinds.mood(core, row)
	core.look.set(keyOf(row.name), FADE)
	return function()
		core.look.set(GameConfig.look, FADE)
	end
end

function kinds.sound(core, row, _, model)
	local open, speaker = true, model.Target
	task.spawn(function()
		while open do
			core.sounds.play(keyOf(row.name), { at = speaker })
			core.effects.pop(speaker)
			task.wait(AGAIN)
		end
	end)
	return function()
		open = false
	end
end

function kinds.music(core, row, _, model)
	local record = model.Target.Record
	core.sounds.music(keyOf(row.name))
	core.effects.pop(model.Target)
	local frames = RunService.PreRender:Connect(function(delta)
		record:PivotTo(record:GetPivot() * CFrame.Angles(0, -delta * 3.4, 0))
	end)
	return function()
		frames:Disconnect()
		core.sounds.music(GameConfig.music)
	end
end

-- Starts it and returns the function that ends it.
function Shows.start(core, row, stand, model)
	return kinds[row.kind](core, row, stand, model)
end

return Shows
