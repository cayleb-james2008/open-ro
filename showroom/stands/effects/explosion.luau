-- A big round toy explosion: flash, balls of fire, smoke, a ring over the ground and bits that fly.
-- Explosion(position, { color = Color3.fromRGB(255, 140, 30), size = 1 }) -- size 1 is about 12 studs wide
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
	local color, size, luck = options.color or Color3.fromRGB(255, 128, 28), options.size or 1, Random.new()
	local seconds, calm = options.seconds or 1.25, options.calm or GuiService.ReducedMotionEnabled
	local hot, deep = color:Lerp(Color3.fromRGB(255, 236, 170), 0.75), color:Lerp(Color3.fromRGB(150, 20, 24), 0.7)
	local balls, bits = {}, {}
	local shine, flash, wave, lamp, dust, flames, sparks

	local box, stop = stage(where, options, seconds, 0, function(time, place, feet)
		local middle = place.Position
		local out = 1 - (1 - math.min(time / 0.5, 1)) ^ 3
		shine(middle, (5 + out * 4) * size, 0.95 * (1 - math.min(time / 0.6, 1)))
		flash(middle, (5.5 - time * 14) * size, (if calm then 0.25 else 1) * (1 - time / 0.16))
		lamp.Brightness = math.max(0, 6 - time * 11)
		local ground = new(middle - Vector3.new(0, feet - 0.15, 0))
		wave(ground, (1.5 + out * 10) * size, 2.4 * (1 - out) * size)
		dust.CFrame = new(middle)
		flames.Enabled, sparks.Enabled = time < 0.12, time < 0.12
		for _, ball in balls do
			local part = math.clamp((time - ball.late) / ball.life, 0, 1)
			local gone = 1 - (1 - part) ^ 3
			local wide = ball.wide * math.min(part * 9, 1) * (1 - part ^ 2.2)
			ball.puff.Size = Vector3.one * wide * size
			ball.puff.CFrame = new(middle + (ball.way * ball.far * gone + Vector3.new(0, ball.lift * part, 0)) * size)
			ball.puff.Color = if ball.smoke
				then ball.from:Lerp(ball.to, part)
				elseif part < 0.3 then hot:Lerp(color, part / 0.3)
				else color:Lerp(deep, (part - 0.3) / 0.7)
		end
		for _, bit in bits do
			local small = math.clamp((seconds - 0.2 - time) / 0.3, 0, 1)
			bit.block.Size = bit.shape * small * size
			local fall = math.max(bit.way.Y * bit.speed * time - 34 * time ^ 2, -feet / size + 0.2)
			bit.block.CFrame = new(
				middle + Vector3.new(bit.way.X * bit.speed * time, fall, bit.way.Z * bit.speed * time) * size
			) * turn(time * bit.spin, time * 7, 0)
		end
	end)
	shine, flash = glow(box, color), glow(box, Color3.fromRGB(255, 250, 220))
	wave = ring(box, hot, true)
	-- First the smoke, then the fire in front of it.
	for index = 1, 26 do
		local smoke = index <= 13
		local high, around = luck:NextNumber(if smoke then 0 else -0.25, 0.95), index * 2.4 + luck:NextNumber(-0.4, 0.4)
		local flat = math.sqrt(1 - high * high)
		local gray = Color3.fromRGB(74, 64, 74):Lerp(Color3.fromRGB(112, 102, 112), luck:NextNumber())
		balls[index] = {
			puff = piece(box, "Ball", gray, if smoke then Enum.Material.SmoothPlastic else nil),
			smoke = smoke,
			from = gray:Lerp(deep, 0.35),
			to = gray:Lerp(Color3.new(1, 1, 1), 0.3),
			way = Vector3.new(math.cos(around) * flat, high, math.sin(around) * flat),
			far = if smoke then luck:NextNumber(3.6, 5.4) else luck:NextNumber(2, 4.2),
			wide = if smoke then luck:NextNumber(2.6, 3.9) else luck:NextNumber(2.4, 4),
			lift = if smoke then 3 else 1,
			late = if smoke then 0.12 else 0,
			life = if smoke then luck:NextNumber(0.8, 1.1) else luck:NextNumber(0.4, 0.7),
		}
	end
	for index = 1, if calm then 4 else 12 do
		local around = index * 2.4
		bits[index] = {
			block = piece(
				box,
				"Block",
				if index % 3 == 0 then hot else Color3.fromRGB(84, 72, 84),
				if index % 3 == 0 then nil else Enum.Material.SmoothPlastic
			),
			way = Vector3.new(math.cos(around), luck:NextNumber(0.9, 2), math.sin(around)),
			shape = Vector3.new(luck:NextNumber(0.4, 0.8), luck:NextNumber(0.3, 0.6), luck:NextNumber(0.4, 0.8)),
			speed = luck:NextNumber(9, 15),
			spin = luck:NextNumber(8, 16),
		}
	end
	dust = piece(box, "Block", color)
	dust.Transparency, dust.CFrame = 1, new(spot(where).Position)
	lamp = make("PointLight", dust, { Color = color, Range = 26 * size })
	-- Real flames between the round ones, and sparks that shoot out.
	-- An emitter that was made a moment ago often shows nothing when it has to Emit, so it runs for a tenth of a second.
	flames = make("ParticleEmitter", dust, {
		TimeScale = math.min(options.speed or 1, 1),
		Rate = 90,
		Texture = "rbxasset://textures/particles/explosion01_core_main.dds",
		Size = NumberSequence.new(3 * size, 9 * size),
		Transparency = NumberSequence.new(0.1, 1),
		Lifetime = NumberRange.new(0.35, 0.6),
		Speed = NumberRange.new(5 * size, 12 * size),
		SpreadAngle = Vector2.new(180, 180),
		Drag = 4,
		Rotation = NumberRange.new(0, 360),
		LightEmission = 0.8,
		LightInfluence = 0,
		Brightness = 3,
		ZOffset = 2,
	})
	sparks = make("ParticleEmitter", dust, {
		TimeScale = math.min(options.speed or 1, 1),
		Rate = if calm then 60 else 220,
		Texture = "rbxasset://textures/particles/sparkles_main.dds",
		Color = ColorSequence.new(hot, color),
		Size = NumberSequence.new(1.5 * size, 0),
		Squash = NumberSequence.new(1),
		Orientation = Enum.ParticleOrientation.VelocityParallel,
		Lifetime = NumberRange.new(0.3, 0.7),
		Speed = NumberRange.new(24 * size, 46 * size),
		SpreadAngle = Vector2.new(180, 180),
		Drag = 4,
		Acceleration = Vector3.new(0, -30, 0),
		LightEmission = 1,
		LightInfluence = 0,
		Brightness = 2,
	})
	return stop
end
