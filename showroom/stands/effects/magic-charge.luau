-- Light is pulled together into a glowing ball that grows, then it bursts.
-- MagicCharge(staff, { color = Color3.fromRGB(170, 96, 255), seconds = 1.7, size = 1 }) -- the burst comes 0.3 seconds before the end
local GuiService = game:GetService("GuiService")
local RunService = game:GetService("RunService")
local new, turn = CFrame.new, CFrame.Angles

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
	local color, size, luck = options.color or Color3.fromRGB(150, 70, 255), options.size or 1, Random.new()
	local light, seconds = color:Lerp(Color3.fromRGB(255, 226, 255), 0.7), options.seconds or 1.7
	local calm, ready = options.calm or GuiService.ReducedMotionEnabled, seconds - 0.3
	local drops, rings, burst = {}, {}, false
	local hub, ball, shine, heart, wave, stars, lamp

	local box, stop = stage(where, options, seconds, 0, function(time, place)
		local middle, full = new(place.Position), math.min(time / ready, 1)
		local after = math.clamp((time - ready) / 0.3, 0, 1)
		local out = 1 - (1 - after) ^ 3
		-- The ball beats like a heart while it grows, then opens and fades.
		local wide = 0.7 + full * 2.1 + 0.18 * math.sin(time * 20) * full
		ball.Size, ball.CFrame = Vector3.one * wide * (1 - after) * size, middle
		shine(middle.Position, (1.6 + full * 3.2 + out * 5) * size, (0.35 + full * 0.55) * (1 - after))
		heart(middle.Position, (wide * 0.75 + out * 2.2) * size, 1 - after)
		lamp.Brightness = 1 + full * 3 * (1 - after)
		hub.CFrame = middle
		wave(middle * turn(0.35, 0, 0.2), (1 + out * 8) * size, 1.7 * (1 - after) * math.min(after * 20, 1) * size)
		for index, put in rings do
			local tight = (4.6 - full * 2.2) * (1 - after) * size
			put(
				middle * turn(index * 1.05, time * (2.2 + index * 0.5), 0) * turn(0.5, 0, 0),
				tight,
				0.36 * math.min(time * 5, 1) * (1 - after) * size
			)
		end
		for _, drop in drops do
			-- Each streak falls inwards on a spiral, again and again, until the ball is full.
			local part = (time * drop.speed + drop.late) % 1
			local function at(step)
				local far = 7 * (1 - step) ^ 1.4 + 0.2
				return (drop.plane * turn(0, step * 4.2, 0) * new(0, 0, -far * size)).Position
			end
			drop.line(at(part), at(math.max(part - 0.13, 0)), 0.75 * math.min(part * 4, 1) * (1 - after) * size, 0, 0)
		end
		if time >= ready and not burst then
			burst = true
			stars:Emit(if calm then 8 else 30)
		end
	end)
	hub = piece(box, "Block", color)
	hub.Transparency = 1
	shine, ball = glow(box, color), piece(box, "Ball", light)
	heart = glow(box, Color3.fromRGB(255, 240, 255))
	wave = ring(box, light)
	for index = 1, 3 do
		rings[index] = ring(box, if index == 2 then light else color)
	end
	for index = 1, if calm then 8 else 20 do
		drops[index] = {
			line = ray(hub, if index % 3 == 0 then Color3.new(1, 1, 1) else light, color),
			plane = turn(luck:NextNumber(-1.2, 1.2), index * 2.4, luck:NextNumber(-0.6, 0.6)),
			speed = luck:NextNumber(1.1, 1.7),
			late = luck:NextNumber(),
		}
	end
	lamp = make("PointLight", ball, { Color = color, Range = 18 * size })
	stars = make("ParticleEmitter", hub, {
		TimeScale = math.min(options.speed or 1, 1),
		Enabled = false,
		Texture = "rbxasset://textures/particles/sparkles_main.dds",
		Color = ColorSequence.new(light, color),
		Size = NumberSequence.new(2.2 * size, 0),
		Lifetime = NumberRange.new(0.16, 0.29),
		Speed = NumberRange.new(24 * size, 42 * size),
		SpreadAngle = Vector2.new(180, 180),
		Drag = 3,
		LightEmission = 0.9,
		LightInfluence = 0,
		Brightness = 2,
	})
	return stop
end
