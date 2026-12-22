-- Light that stands around somebody or something special. The rarer it is, the more there is of it. It stays until you stop it.
-- local stop = Aura(pet, { rarity = "legendary", size = 1 }) -- common, uncommon, rare, epic, legendary or mythic; or color = ...
-- stop()
local RunService = game:GetService("RunService")
local new, turn = CFrame.new, CFrame.Angles

-- color, how many blades of light, how many balls that circle around
local RARITY = {
	common = { Color3.fromRGB(196, 208, 226), 6, 0 },
	uncommon = { Color3.fromRGB(72, 214, 104), 8, 1 },
	rare = { Color3.fromRGB(56, 156, 255), 9, 2 },
	epic = { Color3.fromRGB(172, 84, 255), 11, 3 },
	legendary = { Color3.fromRGB(255, 176, 26), 13, 4 },
	mythic = { Color3.fromRGB(255, 62, 122), 15, 5 },
}

local function make(class, parent, properties)
	local object = Instance.new(class)
	for key, value in properties do
		object[key] = value
	end
	object.Parent = parent
	return object
end

-- One piece that only shows. kind: Block, Ball, Cylinder (it lies along X) or Egg, a ball of any size.
local function piece(box, kind, color, material)
	local egg = kind == "Egg"
	local part = make("Part", nil, {
		Anchored = true,
		CanCollide = false,
		CanTouch = false,
		CanQuery = false,
		CastShadow = false,
		Material = material or Enum.Material.Neon,
		Shape = Enum.PartType[if egg then "Block" else kind],
		Color = color,
		Size = Vector3.zero,
	})
	if egg then
		make("SpecialMesh", part, { MeshType = Enum.MeshType.Sphere })
	end
	part.Parent = box
	return part
end

-- A ring of light. The function it returns puts it at a place: (place, radius, width). `flat` lies on the ground like paint.
local function ring(box, color, flat)
	local hub, ends, halves = piece(box, "Block", color), {}, {}
	hub.Transparency = 1
	for side = 1, 2 do
		ends[side] = make("Attachment", hub, {})
	end
	for side = 1, 2 do
		halves[side] = make("Beam", hub, {
			Attachment0 = ends[side],
			Attachment1 = ends[3 - side],
			Color = ColorSequence.new(color),
			Transparency = NumberSequence.new(0),
			LightEmission = 0.4,
			LightInfluence = 0,
			Brightness = 2,
			FaceCamera = not flat,
			Segments = 24,
		})
	end
	return function(place, radius, width)
		hub.CFrame = place
		ends[1].CFrame = CFrame.new(radius, 0, 0) * CFrame.Angles(0, -math.pi / 2, 0)
		ends[2].CFrame = CFrame.new(-radius, 0, 0) * CFrame.Angles(0, math.pi / 2, 0)
		for _, half in halves do
			half.CurveSize0, half.CurveSize1 = radius * 4 / 3, radius * 4 / 3
			half.Width0, half.Width1 = width, width
		end
	end
end

-- A soft round light that always faces the camera. The function it returns puts it somewhere: (position, radius, strength).
local function glow(box, color)
	local hub = piece(box, "Block", color)
	hub.Transparency = 1
	local left, right = make("Attachment", hub, {}), make("Attachment", hub, {})
	local beam = make("Beam", hub, {
		Attachment0 = left,
		Attachment1 = right,
		Texture = "rbxasset://textures/particles/explosion01_implosion_main.dds",
		TextureMode = Enum.TextureMode.Stretch,
		TextureSpeed = 0,
		Color = ColorSequence.new(color),
		LightEmission = 1,
		LightInfluence = 0,
		Brightness = 2,
		FaceCamera = true,
		ZOffset = 1,
		Segments = 1,
	})
	return function(position, radius, strength)
		hub.CFrame = CFrame.new(position) * workspace.CurrentCamera.CFrame.Rotation
		left.Position, right.Position = Vector3.new(-2 * radius, 0, 0), Vector3.new(2 * radius, 0, 0)
		beam.Width0, beam.Width1 = 4 * radius, 4 * radius
		beam.Transparency = NumberSequence.new(1 - math.clamp(strength, 0, 1))
	end
end

-- A straight line of light that ends in a point. The function it returns draws it, counted from the middle of `hub`:
-- (from, to, width at the start, width at the end, how clear it is at the start).
local function ray(hub, color, tip)
	local from, to = make("Attachment", hub, {}), make("Attachment", hub, {})
	local beam = make("Beam", hub, {
		Attachment0 = from,
		Attachment1 = to,
		Color = ColorSequence.new(color, tip or color),
		LightEmission = 0.6,
		LightInfluence = 0,
		Brightness = 2,
		FaceCamera = true,
	})
	return function(start, goal, wide, thin, clear)
		from.Position, to.Position = start, goal
		beam.Width0, beam.Width1 = wide, thin
		beam.Transparency = NumberSequence.new(clear, 1)
	end
end

-- The middle of `where` right now, and how far it is from there down to its feet.
local function spot(where)
	if typeof(where) ~= "Instance" then
		return if typeof(where) == "Vector3" then CFrame.new(where) else where, 0
	elseif where:IsA("BasePart") then
		return where.CFrame, where.Size.Y / 2
	end
	local root = where:FindFirstChild("HumanoidRootPart")
	if root then
		return root.CFrame, root.Size.Y * 1.5
	end
	local middle, size = where:GetBoundingBox()
	return middle, size.Y / 2
end

-- Runs step(time, place, feet, power) on every frame. Everything in the box goes away after `seconds`, after stop(),
-- and when `where` is gone. `power` is 1 and falls to 0 in the last `leave` seconds. options.speed may change on the way.
local function stage(where, options, seconds, leave, step)
	local box = make("Folder", workspace, { Name = "Effect" })
	local time, ends, slowest, frames = 0, seconds, 0, nil
	frames = RunService.PreRender:Connect(function(delta)
		time += delta * math.max(options.speed or 1, slowest)
		if time >= ends or typeof(where) == "Instance" and not where:IsDescendantOf(workspace) then
			frames:Disconnect()
			box:Destroy()
			return
		end
		local place, feet = spot(where)
		step(time, place, feet, if leave > 0 then math.min(1, (ends - time) / leave) else 1)
	end)
	return box,
		function()
			ends, slowest = math.min(ends, time + leave), 1 -- so it also ends when it was standing still
		end
end

return function(where, options)
	options = options or {}
	local rarity = RARITY[options.rarity or "legendary"] or RARITY.legendary
	local color, size, luck = options.color or rarity[1], options.size or 1, Random.new()
	local light = color:Lerp(Color3.new(1, 1, 1), 0.6)
	local blades, orbs, marks = {}, {}, {}
	local outer, inner, shine, hub, lamp, stars

	local box, stop = stage(where, options, options.seconds or math.huge, 0.5, function(time, place, feet, power)
		local ground = new(place.Position - Vector3.new(0, feet, 0))
		local start = math.min(time / 0.4, 1) * power
		hub.CFrame = ground * turn(0, time * 0.5, 0)
		lamp.Brightness, stars.Enabled = 1.1 * start, power == 1
		shine(ground.Position + Vector3.new(0, 2.2 * size, 0), 4.4 * size, (0.34 + 0.05 * math.sin(time * 2)) * start)
		outer(ground * new(0, 0.14 * size, 0), (3.2 + 0.12 * math.sin(time * 2.6)) * start * size, 0.5 * start * size)
		inner(ground * new(0, 0.12 * size, 0), 2.35 * start * size, 0.22 * start * size)
		for index, mark in marks do
			-- Small diamonds between the two rings turn like the marks of a clock.
			mark.Size = Vector3.new(0.5, 0.1, 0.5) * start * size
			mark.CFrame = ground
				* turn(0, index / #marks * math.pi * 2 - time * 0.6, 0)
				* new(0, 0.1 * size, -2.76 * size)
				* turn(0, math.pi / 4, 0)
		end
		for _, blade in blades do
			-- A blade of light grows out of the ring, stretches and gets thin.
			local part = (time * blade.speed + blade.late) % 1
			local wide = 1.5 * math.sin(math.min(part * 1.8, 1) * math.pi / 2) * (1 - part) ^ 0.7 * start * size
			local foot = blade.way * (2.9 - part * 0.3) * size
			blade.line(
				foot,
				foot * 0.94 + Vector3.new(0, (1.5 + part * blade.high) * start * size, 0),
				wide,
				wide * 0.35,
				0.15 + part * 0.5
			)
		end
		for index, orb in orbs do
			local angle = index / #orbs * math.pi * 2 + time * 2
			local high = 2.8 + math.sin(time * 1.7 + index * 2) * 1.4
			orb.Size = Vector3.one * 0.6 * start * size
			orb.CFrame = ground * turn(0, angle, 0) * new(0, high * size, -3.4 * size)
			orb.Trail.Enabled = power == 1
		end
	end)
	hub = piece(box, "Block", color)
	hub.Transparency = 1
	shine = glow(box, color)
	outer, inner = ring(box, color, true), ring(box, light, true)
	for index = 1, 10 do
		marks[index] = piece(box, "Block", if index % 2 == 0 then light else color)
	end
	for index = 1, rarity[2] do
		local angle = index / rarity[2] * math.pi * 2
		blades[index] = {
			line = ray(hub, if index % 3 == 0 then light else color, color),
			way = Vector3.new(math.sin(angle), 0, math.cos(angle)),
			high = luck:NextNumber(3.6, 6.4),
			speed = luck:NextNumber(0.6, 0.95),
			late = luck:NextNumber(),
		}
	end
	for index = 1, rarity[3] do
		local orb = piece(box, "Ball", light)
		orbs[index] = orb
		make("Trail", orb, {
			Attachment0 = make("Attachment", orb, { Position = Vector3.new(0, 0.3 * size, 0) }),
			Attachment1 = make("Attachment", orb, { Position = Vector3.new(0, -0.3 * size, 0) }),
			Color = ColorSequence.new(light, color),
			Transparency = NumberSequence.new(0.1, 1),
			WidthScale = NumberSequence.new(1, 0),
			Lifetime = 0.6,
			LightEmission = 0.6,
			LightInfluence = 0,
			Brightness = 2,
			FaceCamera = true,
		})
	end
	lamp = make("PointLight", hub, { Color = color, Range = 11 * size })
	stars = make("ParticleEmitter", hub, {
		TimeScale = math.min(options.speed or 1, 1),
		Texture = "rbxasset://textures/particles/sparkles_main.dds",
		Color = ColorSequence.new(light, color),
		Size = NumberSequence.new({
			NumberSequenceKeypoint.new(0, 0),
			NumberSequenceKeypoint.new(0.25, 0.95 * size),
			NumberSequenceKeypoint.new(1, 0),
		}),
		Lifetime = NumberRange.new(0.9, 1.5),
		Rate = 6 + rarity[2],
		Speed = NumberRange.new(2.5 * size, 5.5 * size),
		SpreadAngle = Vector2.new(60, 60),
		RotSpeed = NumberRange.new(-90, 90),
		LightEmission = 0.8,
		LightInfluence = 0,
		Brightness = 2,
	})
	return stop
end
