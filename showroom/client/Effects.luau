-- Plays an effect on its stand, on what stands there: a figure, a chest, water, a little flyer or nothing at all.
local Players = game:GetService("Players")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local RunService = game:GetService("RunService")

local Scenes = require(ReplicatedStorage.Shared.Scenes)
local Settings = require(script.Parent.Parent.Core.Settings)
local Stands = ReplicatedStorage.Shared.Stands

local TOP = 0.9 -- studs from the ground to the top of a stand
local HIDES = { ["smoke-puff"] = 0.15, teleport = 0.42 } -- when the figure is gone, or is there again

local Effects = {}

local function hide(figure, hidden)
	for _, part in figure:GetDescendants() do
		if part:IsA("BasePart") then
			part.LocalTransparencyModifier = if hidden then 1 else 0
		end
	end
end

-- The figure is there again, whatever happened to it.
function Effects.tidy(model)
	local target = model:FindFirstChild("Target")
	if target then
		hide(target, false)
	end
end

local function jump(figure, high, still)
	local home, time, lasts = figure:GetPivot(), 0, 0.16 + high * 0.055
	while time < lasts and still() do
		time += RunService.PreRender:Wait()
		local part = math.min(time / lasts, 1)
		figure:PivotTo(home + Vector3.new(0, 4 * high * part * (1 - part), 0))
	end
	figure:PivotTo(home)
end

-- Flies around the stand in waves until nobody looks any more.
local function fly(bird, options, still)
	local home, time = bird:GetPivot(), 0
	while still() do
		time += RunService.PreRender:Wait() * (options.speed or 1)
		local function at(moment)
			return home
				* Vector3.new(math.sin(moment * 2.1) * 5, math.sin(moment * 4.2) * 1.3, -math.cos(moment * 2.1) * 3.4)
		end
		bird:PivotTo(CFrame.lookAt(at(time), at(time + 0.05)))
	end
	bird:PivotTo(home)
end

-- Starts it once. turn: how often it has been played, so `versions` follow each other. still(): false when nobody looks
-- any more. options: filled in here, and may be changed while it plays. Returns stop, or nil when nobody waited for it.
function Effects.play(core, row, stand, model, turn, still, options)
	local scene, target = Scenes[row.name], model:FindFirstChild("Target")
	for key, value in scene.versions and scene.versions[(turn - 1) % #scene.versions + 1] or {} do
		options[key] = value
	end
	options.calm = Settings.calm()
	if scene.jump and not options.calm then
		jump(target, scene.jump, still)
	end
	if not still() then
		return nil
	end

	local where = if scene.on == "water"
		then target.Water.Position + Vector3.new(0, 0.4, 0)
		elseif scene.on == "nothing" then stand.place * CFrame.new(0, TOP + (scene.up or 0), 0)
		else target
	if scene.on == "critter" then
		task.spawn(fly, target, options, still)
	elseif HIDES[row.name] then
		-- It vanishes the first time and comes back the second time.
		task.spawn(function()
			local time, hidden = 0, turn % 2 == 1
			hide(target, not hidden)
			while time < HIDES[row.name] and still() do
				time += RunService.PreRender:Wait() * (options.speed or 1)
			end
			hide(target, hidden and still())
		end)
	elseif row.name == "coin-burst" and not options.alone then
		options.to = Players.LocalPlayer.Character
	end
	if scene.sound and not options.alone then
		core.sounds.play(scene.sound, { at = stand.place.Position + Vector3.new(0, 4, 0), volume = 0.7 })
	end
	return require(Stands.effects[row.name])(where, options)
end

return Effects
