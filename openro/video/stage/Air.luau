-- Snow, rain, sparkles and bangs. Everything is worked out from the time, so it is the same however long a picture takes.
local color = require(script.Parent.color)
local make = require(script.Parent.Make)
local rays = require(script.Parent.Rays)

local new, turn, vec = CFrame.new, CFrame.Angles, Vector3.new
local NEON, BALL = Enum.Material.Neon, Enum.PartType.Ball
local FAR = new(0, -500, 0)

-- Always the same number between 0 and 1 for the same two numbers.
local function dice(one, two)
	local value = math.sin(one * 127.1 + two * 311.7) * 43758.5453
	return value - math.floor(value)
end

-- how many, size, color, how fast it falls, how far it drifts, glows
local WEATHER = {
	snow = { 260, vec(0.22, 0.22, 0.22), "#ffffff", 5, 1.6, true },
	rain = { 240, vec(0.06, 2.4, 0.06), "#a9c8ee", 62, 0, false },
	leaves = { 60, vec(0.6, 0.08, 0.4), "#e8913c", 4, 3, false },
	fireflies = { 70, vec(0.2, 0.2, 0.2), "#ffe27a", 0, 2.4, true },
}

local Air = {}

-- Returns show(t, middle, camera): a box of weather around what the camera looks at. Nothing of it comes right in front of the lens.
function Air.weather(home, kind)
	local rule = WEATHER[kind]
	if not rule then
		error(`There is no weather "{kind}". There is: snow, rain, leaves, fireflies`, 0)
	end
	local many, size, tint, speed, drift, glows = table.unpack(rule)
	local pieces = {}
	for index = 1, many do
		pieces[index] = make(home, size * (0.7 + dice(index, 9) * 0.7), FAR, color(tint), {
			material = glows and NEON or nil,
			shadow = false,
			clear = kind == "rain" and 0.45 or 0,
			shape = glows and BALL or nil,
		})
	end
	return function(t, middle, camera)
		local places = table.create(many)
		for index = 1, many do
			local high = if speed > 0
				then (dice(index, 3) * 40 - t * speed * (0.8 + dice(index, 4) * 0.4)) % 40
				else 1 + dice(index, 3) * 12 + math.sin(t + index) * 0.8
			places[index] = new(
				middle.X + (dice(index, 1) - 0.5) * 64 + math.sin(t * 1.3 + index) * drift,
				high,
				middle.Z + (dice(index, 2) - 0.5) * 64 + math.cos(t * 1.1 + index) * drift
			) * turn(0, index, if kind == "leaves" then t * 3 + index else 0)
			if (places[index].Position - camera.Position):Dot(camera.LookVector) < 9 then
				places[index] = FAR
			end
		end
		workspace:BulkMoveTo(pieces, places, Enum.BulkMoveMode.FireCFrameChanged)
	end
end

local EFFECTS = {}

-- Little stars that rise around something, as long as the shot goes on. They stay behind it or over it, clear of faces in front.
function EFFECTS.sparkles(home, tint)
	local stars = {}
	for index = 1, 34 do
		stars[index] =
			make(home, vec(0.16, 0.16, 0.16), FAR, tint or color("gold"), { material = NEON, shadow = false })
	end
	return function(t, at, wide, high, camera)
		local away = (camera.LookVector * vec(1, 0, 1)).Unit
		for index, star in stars do
			local life = (t * (0.35 + dice(index, 1) * 0.35) + dice(index, 2)) % 1
			local angle, big = dice(index, 3) * 6.3 + t * 0.6, math.sin(life * math.pi) * (0.12 + dice(index, 5) * 0.26)
			star.Size = vec(big, big, big)
			local side, deep = math.cos(angle) * wide * 0.7, math.sin(angle) * wide * 0.5
			local up = (life * 1.25 - 0.05) * high
			if up < high then -- in front of it only over its top
				deep = math.abs(deep) + wide * 0.3
			end
			star.CFrame = new(at + camera.RightVector * side + away * deep + vec(0, up, 0))
				* turn(t * 2 + index, 0.8, 0.8)
		end
	end
end

-- One bang: a flash, a ring and pieces that fly.
function EFFECTS.bang(home, tint)
	local warm = tint or color("orange")
	local flash = make(home, Vector3.one, FAR, Color3.new(1, 1, 1), { shape = BALL, material = NEON, shadow = false })
	local ball = make(home, Vector3.one, FAR, warm, { shape = BALL, material = NEON, shadow = false })
	local bits = {}
	for index = 1, 40 do
		bits[index] = make(
			home,
			Vector3.one * (0.3 + dice(index, 1) * 0.5),
			FAR,
			warm:Lerp(color("yellow"), dice(index, 2)),
			{ material = NEON, shadow = false }
		)
	end
	return function(t, at, wide, high)
		local middle, big = at + vec(0, high * 0.4, 0), math.max(wide, 3) * 2.2
		local part = math.clamp(t / 0.32, 0, 1)
		flash.Size, flash.Transparency = Vector3.one * math.max(0.1, big * (0.5 + part * 0.6)), part
		ball.Size, ball.Transparency = Vector3.one * math.max(0.1, big * math.sqrt(part)), 0.1 + part * 0.9
		flash.CFrame, ball.CFrame = if part < 1 then new(middle) else FAR, if part < 1 then new(middle) else FAR
		for index, bit in bits do
			local angle, up, speed = dice(index, 3) * 6.3, dice(index, 4) * 1.1, 8 + dice(index, 5) * 16
			local place = middle
				+ vec(math.cos(angle) * math.cos(up), math.sin(up), math.sin(angle) * math.cos(up)) * speed * t
				- vec(0, 22 * t * t, 0)
			bit.CFrame = if t < 1.1 and place.Y > 0 then new(place) * turn(t * 9 + index, t * 7, 0) else FAR
		end
	end
end

-- Poof: something appears or is gone.
function EFFECTS.smoke(home, tint)
	local puffs = {}
	for index = 1, 22 do
		puffs[index] = make(
			home,
			Vector3.one,
			FAR,
			(tint or color("white")):Lerp(color("grey"), dice(index, 1) * 0.35),
			{ shape = BALL, shadow = false }
		)
	end
	return function(t, at, wide, high)
		local part = math.clamp(t / 0.9, 0, 1)
		for index, puff in puffs do
			local angle, out = dice(index, 2) * 6.3, wide * (0.3 + math.sqrt(part) * (0.5 + dice(index, 3)))
			puff.Size = Vector3.one * math.max(0.1, wide * (0.5 + dice(index, 4) * 0.6) * (1 - part * part))
			puff.CFrame = if part < 1
				then new(at + vec(math.cos(angle) * out, high * dice(index, 5) + part * 2, math.sin(angle) * out))
				else FAR
		end
	end
end

-- Light that stands behind something special and turns slowly.
function EFFECTS.rays(home, tint)
	local shine
	return function(t, at, wide, high, camera)
		local middle, long = at + vec(0, high * 0.5, 0), math.max(wide, high) * 1.6
		shine = shine or rays(home, 10, long, tint or color("gold"), 0.45)
		local away = (middle - camera.Position).Unit
		shine(CFrame.lookAlong(middle + away * (wide * 0.7 + 0.5), away, camera.UpVector), t * 0.5)
	end
end

-- Returns show(t, at, wide, high, camera). `t` begins at 0 when the effect begins.
function Air.effect(home, kind, tint)
	if not EFFECTS[kind] then
		error(`There is no effect "{kind}". There is: sparkles, rays, bang, smoke`, 0)
	end
	return EFFECTS[kind](home, tint and color(tint))
end

return Air
