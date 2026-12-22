-- Lets `./ro showroom see 12` take pictures. From outside it sets the player's attribute See to "12 1 word": the first
-- picture of stand 12. The camera goes there, the stand plays and stands still at the right moment, and then the attribute
-- Seen says "word 3": it is ready, and there are three pictures of this stand. See = "" gives the camera back.
local Players = game:GetService("Players")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local RunService = game:GetService("RunService")

local GameConfig = require(ReplicatedStorage.Shared.GameConfig)
local Layout = require(ReplicatedStorage.Shared.Layout)
local Scenes = require(ReplicatedStorage.Shared.Scenes)

local Doors = require(script.Parent.Doors)
local Effects = require(script.Parent.Effects)
local Shows = require(script.Parent.Shows)

local TOP = 0.9 -- studs from the ground to the top of a stand
local WIDE = { CFrame.new(0, 34, 104), Vector3.new(0, 4, -20) } -- over the start and the plaza, for a whole light

local views = {}

-- far: from the stand. high: the camera. aim: how high it looks. side: to the right of the stand, as a share of far.
local function look(stand, far, high, aim, side)
	local from = stand.place * Vector3.new((side or 0.32) * far, high, -far)
	workspace.CurrentCamera.CFrame = CFrame.lookAt(from, stand.place * Vector3.new(0, aim, 0))
end

local function wait(seconds)
	local time = 0
	while time < seconds do
		time += RunService.PreRender:Wait()
	end
end

-- Each view gets (core, row, stand, model, index) and returns how many pictures there are, and how to undo it.
function views.effect(core, row, stand, model, index)
	local scene, options, open = Scenes[row.name], { alone = true }, true
	look(stand, scene.far or 16, scene.high or 7.5, scene.aim or 4.5)
	local stop = Effects.play(core, row, stand, model, index, function()
		return open
	end, options)
	wait(scene.moments[index])
	-- Now it stands still, with its particles.
	options.speed = 0
	for _, box in workspace:GetChildren() do
		for _, one in if box.Name == "Effect" then box:GetDescendants() else {} do
			if one:IsA("ParticleEmitter") then
				one.TimeScale = 0
			end
		end
	end
	return #scene.moments, function()
		open = false
		stop()
		Effects.tidy(model)
	end
end

function views.prop(_, row, stand, model, index)
	local prop, close = model.Target, nil
	local size = prop:GetExtentsSize()
	local far = math.max(size.X, size.Y, size.Z * 0.8) * 0.95 + 6
	local aim = prop:GetPivot().Position.Y + size.Y * 0.45
	if row.name == "floating-island" then
		aim = TOP + 9
	end
	if index == 2 and Doors[row.name] then
		close = Doors[row.name](prop)
		wait(0.8)
	end
	-- The second one is from behind, or shows it open.
	look(stand, if index == 2 and not close then -far else far, aim + far * 0.28, aim, 0.42)
	return 2, close
end

function views.mood(core, row, stand, model, index)
	local close = Shows.start(core, row, stand, model)
	if index == 1 then
		look(stand, 14, 6, 4.8)
	else
		workspace.CurrentCamera.CFrame = CFrame.lookAt(WIDE[1].Position, WIDE[2])
	end
	wait(1.8)
	return 2, function()
		close()
		core.look.set(GameConfig.look)
	end
end

function views.screen(core, row, stand)
	look(stand, 15, 6.5, 4.6)
	local screen = Shows.screen(core, row.name)
	screen.open()
	wait(1.6)
	return 1, screen.close
end

function views.sound(_, _, stand)
	look(stand, 10, 5.4, 2.9)
	return 1, nil
end
views.music = views.sound

-- place: { stands, rows, home, leave }
return function(core, place)
	local player, camera = Players.LocalPlayer, workspace.CurrentCamera
	local busy, undo, hidden = false, nil, {}

	local function clear()
		if undo then
			undo()
		end
		undo = nil
		for layer in hidden do
			layer.Enabled = true
		end
		hidden = {}
	end
	local function hold(still)
		local root = player.Character and player.Character:FindFirstChild("HumanoidRootPart")
		if root then
			root.Anchored = still
		end
	end

	local function show(number, index, word)
		local row, stand = place.rows[number], place.stands[number]
		busy = true
		place.leave()
		clear()
		hold(true)
		camera.CameraType = Enum.CameraType.Scriptable
		-- Out of the picture, but close enough that everything there is loaded.
		player.Character:PivotTo(stand.place * CFrame.new(0, 40, -30))
		if row.kind ~= "screen" then
			for _, layer in player.PlayerGui:GetChildren() do
				if layer:IsA("ScreenGui") and layer.Enabled then
					hidden[layer], layer.Enabled = true, false
				end
			end
		end
		local count
		count, undo = views[row.kind](core, row, stand, place.home[tostring(number)], index)
		wait(0.05)
		player:SetAttribute("Seen", `{word} {count}`)
	end

	player:GetAttributeChangedSignal("See"):Connect(function()
		local number, index, word = string.match(player:GetAttribute("See") or "", "^(%d+) (%d+) (%w+)$")
		if number then
			show(tonumber(number), tonumber(index), word)
		elseif busy then
			clear()
			hold(false)
			player.Character:PivotTo(Layout.middle(Layout.start) + Vector3.new(0, 4, 0))
			camera.CameraType = Enum.CameraType.Custom
			busy = false
		end
	end)

	return {
		busy = function()
			return busy
		end,
	}
end
