-- What stands on each kind of stand. Each function gets (model, row, place, color); place is the top of the base.
-- The part or model somebody came for is called Target.
local ReplicatedStorage = game:GetService("ReplicatedStorage")

local Moods = require(ReplicatedStorage.Shared.Core.Moods)
local Scenes = require(ReplicatedStorage.Shared.Scenes)
local Stands = ReplicatedStorage.Shared.Stands

local Build = require(script.Parent.Build)
local Pictures = require(script.Parent.Pictures)
local Puppet = require(script.Parent.Puppet)

local new, turn = CFrame.new, CFrame.Angles
local WHITE, DARK = Color3.new(1, 1, 1), Color3.fromRGB(38, 31, 70)
local LIFT = { ["floating-island"] = 11 } -- studs above the base, for what hangs in the air
local WORDS = { sign = { text = "Lemon Shop" } }

local Fixtures = {}

local function named(object, name, parent)
	object.Name, object.Parent = name, parent
	return object
end

-- What an effect plays on. Without anything there is only the empty stage.
local Things = {}
function Things.figure(place, color)
	return Puppet(place, color)
end
function Things.chest(place)
	local chest = require(Stands.props.chest)()
	chest:PivotTo(place)
	chest.Lid:PivotTo(chest.Lid:GetPivot() * turn(math.rad(105), 0, 0))
	return chest
end
function Things.water(place)
	local basin = Instance.new("Model")
	Build.part(basin, "Cylinder", Vector3.new(12, 0.7, 12), place * new(0, 0.35, 0), Color3.fromRGB(214, 208, 228))
	local water =
		Build.part(basin, "Cylinder", Vector3.new(11, 0.76, 11), place * new(0, 0.38, 0), Color3.fromRGB(52, 150, 235))
	water.Name, basin.PrimaryPart = "Water", water
	return basin
end
-- A round little flyer with wings, for effects that follow something.
function Things.critter(place, color)
	local bird, at = Instance.new("Model"), place * new(0, 5, 0)
	local body = Build.part(bird, "Egg", Vector3.new(2, 1.9, 2.3), at, color:Lerp(WHITE, 0.35))
	for _, side in { -1, 1 } do
		Build.part(
			bird,
			"Egg",
			Vector3.new(1.7, 0.3, 1.1),
			at * new(side * 1.5, 0.3, 0.2) * turn(0, 0, side * 0.4),
			WHITE
		)
		Build.part(bird, "Egg", Vector3.new(0.3, 0.44, 0.2), at * new(side * 0.4, 0.25, -1.06), DARK)
	end
	Build.part(bird, "Egg", Vector3.new(0.5, 0.34, 0.5), at * new(0, -0.08, -1.2), Color3.fromRGB(255, 190, 70))
	bird.PrimaryPart = body
	return bird
end

function Fixtures.effect(model, row, place, color)
	-- A dark wall in a half circle behind it, with the number large enough to read from far away.
	local wall, light = Color3.fromRGB(58, 46, 122), color:Lerp(WHITE, 0.45)
	for index = -2, 2 do
		-- Highest in the middle, like a shell.
		local high = 12.6 - math.abs(index) * 1.5
		local at = place * turn(0, math.rad(index * 25), 0) * new(0, 0, 9.6)
		Build.part(model, "Block", Vector3.new(4.5, high + 1, 0.5), at * new(0, high / 2 - 0.5, 0), wall)
		Build.part(
			model,
			"Block",
			Vector3.new(4.5, 0.45, 0.7),
			at * new(0, high + 0.2, 0),
			color,
			{ Material = Enum.Material.Neon }
		)
		if index == 0 then
			local board = Build.part(model, "Block", Vector3.new(4.1, 2.6, 0.2), at * new(0, high - 1.7, -0.3), wall)
			Build.words(Build.face(board, "Front", 40, 260), tostring(row.number), light, 0, 0, 1, 1)
		end
	end
	local on = Scenes[row.name].on
	if on ~= "nothing" then
		local thing = Things[on](place, color)
		named(thing, "Target", model)
	end
end

function Fixtures.prop(model, row, place)
	local prop = require(Stands.props[row.name])(WORDS[row.name])
	prop:PivotTo(place * new(0, LIFT[row.name] or 0, 0))
	named(prop, "Target", model)
end

-- A thick rounded picture on a foot, leaning back a little.
local function easel(model, place, frame)
	local at = place * new(0, 4.6, 1) * turn(math.rad(7), 0, 0)
	Build.part(model, "Block", Vector3.new(1, 3, 0.8), place * new(0, 1.2, 1.5), DARK)
	Build.part(model, "Cylinder", Vector3.new(4.4, 0.4, 3), place * new(0, 0.2, 1.4), DARK)
	Build.part(model, "Block", Vector3.new(9.4, 6.6, 0.5), at, frame)
	local canvas = Build.part(model, "Block", Vector3.new(8.7, 5.9, 0.3), at * new(0, 0, -0.2), WHITE)
	canvas.Name = "Target"
	return canvas
end

function Fixtures.screen(model, row, place, color)
	local canvas = easel(model, place, color)
	Pictures.screen(Build.face(canvas, "Front", 36), row.name, color)
	-- One button for touch, mouse and gamepad: Roblox draws the right one for each.
	local prompt = Instance.new("ProximityPrompt")
	prompt.ActionText, prompt.ObjectText = "Try it", row.title
	prompt.MaxActivationDistance, prompt.HoldDuration = 15, 0
	prompt.RequiresLineOfSight, prompt.ClickablePrompt = false, true
	prompt.KeyboardKeyCode, prompt.GamepadKeyCode = Enum.KeyCode.E, Enum.KeyCode.ButtonX
	prompt.Parent = canvas
end

function Fixtures.mood(model, row, place, color)
	local canvas = easel(model, place, color)
	for _, mood in Moods do
		if `mood-{mood.name}` == row.name then
			Pictures.mood(Build.face(canvas, "Front", 36), mood)
		end
	end
end

-- A speaker with two round mouths. The small one is higher.
function Fixtures.sound(model, _, place, color)
	local speaker, white = Instance.new("Model"), color:Lerp(WHITE, 0.85)
	local body = Build.part(speaker, "Block", Vector3.new(3.4, 5, 2.8), place * new(0, 2.6, 0.2), color)
	Build.part(speaker, "Block", Vector3.new(3, 4.6, 0.3), place * new(0, 2.6, -1.25), DARK)
	for _, mouth in { { 1.75, 2.5 }, { 3.95, 1.5 } } do
		local at = place * new(0, mouth[1], -1.4) * turn(math.pi / 2, 0, 0)
		Build.part(speaker, "Cylinder", Vector3.new(mouth[2], 0.36, mouth[2]), at, white)
		Build.part(speaker, "Cylinder", Vector3.new(mouth[2] - 0.5, 0.44, mouth[2] - 0.5), at, DARK)
		Build.part(speaker, "Egg", Vector3.new(mouth[2] * 0.42, 0.6, mouth[2] * 0.42), at * new(0, -0.24, 0), color)
	end
	speaker.PrimaryPart = body
	named(speaker, "Target", model)
end

-- A record player. The record has the color of its song and is called Record, so it can turn.
function Fixtures.music(model, row, place, color)
	local player, own = Instance.new("Model"), Color3.fromHSV(row.number * 0.077 % 1, 0.6, 1)
	local body = Build.part(player, "Block", Vector3.new(4.8, 1.3, 4.2), place * new(0, 2.5, 0), color)
	Build.part(player, "Cylinder", Vector3.new(2.4, 1.9, 2.4), place * new(0, 0.95, 0), DARK)
	Build.part(player, "Block", Vector3.new(4.4, 0.2, 3.8), place * new(0, 3.2, 0), color:Lerp(WHITE, 0.75))
	local record, at = Instance.new("Model"), place * new(-0.35, 3.42, 0)
	Build.part(record, "Cylinder", Vector3.new(3.5, 0.24, 3.5), at, DARK)
	Build.part(record, "Cylinder", Vector3.new(2.6, 0.26, 2.6), at, Color3.fromRGB(66, 58, 104))
	record.PrimaryPart = Build.part(record, "Cylinder", Vector3.new(1.5, 0.3, 1.5), at, own)
	Build.part(record, "Block", Vector3.new(0.3, 0.32, 1.1), at * new(0, 0.01, 0.1), WHITE)
	named(record, "Record", player)
	Build.part(player, "Cylinder", Vector3.new(0.6, 0.7, 0.6), place * new(1.8, 3.6, 1.4), WHITE)
	Build.part(player, "Block", Vector3.new(0.22, 0.2, 2.5), place * new(1.45, 3.86, 0.35) * turn(0, 0.28, 0), WHITE)
	player.PrimaryPart = body
	named(player, "Target", model)
end

return Fixtures
