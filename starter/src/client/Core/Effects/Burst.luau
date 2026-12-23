-- core.effects.burst(where, { color, count }): bright bits fly out.
local Device = require(script.Parent.Parent.Device)
local Make = require(script.Parent.Parent.Ui.Make)
local Settings = require(script.Parent.Parent.Settings)
local Theme = require(script.Parent.Parent.Ui.Theme)
local Where = require(script.Parent.Where)

local STAR = "rbxasset://textures/particles/sparkles_main.dds"
local RING = "rbxasset://textures/particles/explosion01_shockwave_main.dds"
local LUCK = Random.new()

local AT_ONCE = 12 -- bursts in the world together, so a phone stays fast
local AGAIN = 0.25 -- seconds before the same emitters are used again

local onScreens = {}

local function points(...)
	local keys = {}
	for _, point in { ... } do
		table.insert(keys, NumberSequenceKeypoint.new(point[1], point[2]))
	end
	return NumberSequence.new(keys)
end

local function emitters()
	local at = Where.anchor(Vector3.zero, "Burst")
	return {
		at = at,
		used = -1,
		stars = Make.new("ParticleEmitter", {
			Enabled = false,
			Texture = STAR,
			Size = points({ 0, 1.3 }, { 0.5, 1 }, { 1, 0 }),
			Transparency = points({ 0, 0 }, { 0.7, 0.1 }, { 1, 1 }),
			Lifetime = NumberRange.new(0.5, 1),
			SpreadAngle = Vector2.new(180, 180),
			Acceleration = Vector3.new(0, -24, 0),
			Drag = 3,
			Rotation = NumberRange.new(0, 360),
			RotSpeed = NumberRange.new(-160, 160),
			LightEmission = 0.6,
			LightInfluence = 0,
			Brightness = 2,
		}, at),
		ring = Make.new("ParticleEmitter", {
			Enabled = false,
			Texture = RING,
			Size = points({ 0, 0.5 }, { 1, 8 }),
			Transparency = points({ 0, 0 }, { 1, 1 }),
			Lifetime = NumberRange.new(0.35),
			Speed = NumberRange.new(0),
			LightEmission = 0.7,
			LightInfluence = 0,
			Brightness = 2,
		}, at),
	}
end

-- Roblox often shows nothing when an emitter that was made a moment ago has to Emit. So they are made at the start, and
-- take turns.
local ready, all, turn = os.clock() + 0.1, {}, 0
for index = 1, AT_ONCE do
	all[index] = emitters()
end

local function inWorld(where, color, count, calm)
	turn = turn % AT_ONCE + 1
	local one = all[turn]
	if os.clock() - one.used < AGAIN then
		return -- so many at the same moment that nobody misses this one
	end
	one.used = os.clock()
	one.at.WorldPosition = Where.inWorld(where)
	one.stars.Color = ColorSequence.new(Theme.shade(color, 0.45), color)
	one.stars.Speed = if calm then NumberRange.new(3, 6) else NumberRange.new(9, 20)
	one.ring.Color = ColorSequence.new(Theme.shade(color, 0.3))
	task.delay(ready - os.clock(), function() -- in the next frame, when they are where they should be
		one.stars:Emit(count)
		if not calm then
			one.ring:Emit(1)
		end
	end)
end

local function onScreen(where, color, count, calm)
	local box = Make.frame(Where.layer, "Burst", UDim2.new(), Where.onScreen(where))
	Where.keep(onScreens, box, 0.8)
	local far = (if calm then 26 else 78) * Device.scale()
	for index = 1, count do
		local size = LUCK:NextInteger(7, 13) * Device.scale()
		local bit = Make.frame(box, "Bit", UDim2.fromOffset(size, size))
		bit.AnchorPoint, bit.BackgroundTransparency = Vector2.new(0.5, 0.5), 0
		bit.BackgroundColor3 = Theme.shade(color, LUCK:NextNumber(0, 0.55))
		Make.round(bit, if index % 3 == 0 then 2 else "full")
		local angle, reach = math.rad(360 / count * index + LUCK:NextInteger(-14, 14)), far * LUCK:NextNumber(0.55, 1)
		Make.tween(bit, LUCK:NextNumber(0.4, 0.7), {
			Position = UDim2.fromOffset(math.cos(angle) * reach, math.sin(angle) * reach),
			Size = UDim2.new(),
			Rotation = LUCK:NextInteger(-180, 180),
		})
	end
end

return function(where, more)
	if not where then
		return
	end
	more = more or {}
	local calm, count = Settings.calm(), math.clamp(math.round(more.count or 14), 1, 60)
	local run = if Where.isOnScreen(where) then onScreen else inWorld
	run(where, Theme.color(more.color or "gold"), if calm then math.ceil(count / 3) else count, calm)
end
