-- Ice grows around somebody, holds them, and breaks into pieces. Stop their walking yourself for as long.
-- Freeze(enemy, { seconds = 2.5, color = Color3.fromRGB(150, 220, 255), size = 1 })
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

-- A ring of light. The function it returns puts it flat at a place: (place, radius, width).
local function ring(box, color)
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
			FaceCamera = true,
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
	local color, size, luck = options.color or Color3.fromRGB(140, 214, 255), options.size or 1, Random.new()
	local light, seconds = color:Lerp(Color3.new(1, 1, 1), 0.6), options.seconds or 2.5
	local breaks = seconds - 0.7 -- the last part is for the pieces that fly
	local spikes, shards, puffs, burst = {}, {}, {}, false
	local block, shine, wave, snow, lamp

	local box, stop = stage(where, options, seconds, 0, function(time, place, feet)
		local ground = new(place.Position - Vector3.new(0, feet, 0)) * place.Rotation
		local tall = math.max(feet * 2, 3) + 1.4 * size
		local grow = math.clamp(time / 0.28, 0, 1)
		grow = 1 + 2.7 * (grow - 1) ^ 3 + 1.7 * (grow - 1) ^ 2
		local after = time - breaks
		if after > 0 then
			grow = 0
		end
		block.Size, block.CFrame = Vector3.new(4.6 * size, tall, 3.4 * size) * grow, ground * new(0, tall / 2 * grow, 0)
		shine.Size, shine.CFrame =
			Vector3.new(0.34 * size, tall * 0.6, 0.06) * grow,
			block.CFrame * new(-1.3 * size, tall * 0.08, -1.72 * size) * turn(0, 0, -0.25)
		lamp.Brightness = 1.6 * math.max(0, grow)
		for _, spike in spikes do
			local up = math.clamp((time - spike.late) / 0.2, 0, 1)
				* (if after > 0 then math.clamp(1 - after / 0.3, 0, 1) else 1)
			local at = ground * turn(0, spike.angle, 0) * new(0, 0, -spike.out * size) * turn(-0.42, 0, 0)
			spike.body.Size = Vector3.new(spike.wide, spike.high, spike.wide) * up * size
			spike.body.CFrame = at * new(0, spike.high * 0.5 * up * size, 0) * turn(0, 0.785, 0)
			for side, corner in spike.tip do
				corner.Size = Vector3.new(spike.wide / 2, spike.wide * 1.5, spike.wide / 2) * up * size
				corner.CFrame = at
					* new(0, (spike.high + spike.wide * 0.75) * up * size, 0)
					* turn(0, 0.785 + side * math.pi / 2, 0)
					* new(-spike.wide / 4 * up * size, 0, spike.wide / 4 * up * size)
			end
		end
		local out = if after > 0 then 1 - (1 - math.min(after / 0.4, 1)) ^ 3 else 0
		wave(ground * new(0, tall * 0.4, 0), (1.5 + out * 6) * size, if after > 0 then 1.1 * (1 - out) * size else 0)
		if after > 0 and not burst then
			burst = true
			snow:Emit(20)
		end
		for _, shard in shards do
			local small = if after > 0 then math.clamp(1 - after / shard.life, 0, 1) ^ 0.6 else 0
			shard.bit.Size = shard.shape * small * size
			local rise = math.max(shard.up * after - 36 * after ^ 2 + shard.high * tall / size, 0.2)
			shard.bit.CFrame = ground
				* turn(0, shard.angle, 0)
				* new(0, rise * size, -(1 + shard.out * after) * size)
				* turn(after * shard.spin, after * 5, 0)
		end
		for _, puff in puffs do
			local part = math.clamp(time / 0.6, 0, 1)
			puff.ball.Size = Vector3.one * puff.wide * math.min(part * 7, 1) * (1 - part ^ 2) * size
			puff.ball.CFrame = ground
				* turn(0, puff.angle, 0)
				* new(0, (0.5 + part * 0.8) * size, -(1.6 + part * 3) * size)
		end
	end)
	block, shine = piece(box, "Block", color, Enum.Material.SmoothPlastic), piece(box, "Block", Color3.new(1, 1, 1))
	block.Transparency, shine.Transparency = 0.45, 0.35
	wave = ring(box, light)
	for index = 1, 8 do
		local high, tone = luck:NextNumber(1.5, 3.4), if index % 2 == 0 then color else light
		local spike = { tip = {}, body = piece(box, "Block", tone, Enum.Material.SmoothPlastic) }
		for side = 1, 4 do
			spike.tip[side] =
				piece(box, "CornerWedge", if side % 2 == 0 then light else color, Enum.Material.SmoothPlastic)
		end
		spike.angle, spike.out, spike.high, spike.wide, spike.late =
			index * 0.785 + luck:NextNumber(-0.2, 0.2), luck:NextNumber(2.1, 2.7), high, high * 0.36, index * 0.02
		spikes[index] = spike
	end
	for index = 1, 18 do
		shards[index] = {
			bit = piece(
				box,
				"Wedge",
				if index % 3 == 0 then Color3.new(1, 1, 1) else color:Lerp(light, luck:NextNumber()),
				Enum.Material.SmoothPlastic
			),
			angle = index * 2.4,
			high = luck:NextNumber(0.1, 0.9),
			shape = Vector3.new(luck:NextNumber(0.5, 1), luck:NextNumber(0.6, 1.4), luck:NextNumber(0.5, 1)),
			out = luck:NextNumber(8, 15),
			up = luck:NextNumber(8, 18),
			spin = luck:NextNumber(6, 14),
			life = luck:NextNumber(0.5, 0.68),
		}
	end
	for index = 1, 10 do
		puffs[index] = {
			ball = piece(box, "Ball", Color3.fromRGB(240, 250, 255), Enum.Material.SmoothPlastic),
			angle = index * 0.628,
			wide = luck:NextNumber(1, 1.8),
		}
	end
	lamp = make("PointLight", block, { Color = color, Range = 12 * size })
	snow = make("ParticleEmitter", block, {
		TimeScale = math.min(options.speed or 1, 1),
		Enabled = false,
		Texture = "rbxasset://textures/particles/sparkles_main.dds",
		Color = ColorSequence.new(Color3.new(1, 1, 1), color),
		Size = NumberSequence.new(1 * size, 0),
		Lifetime = NumberRange.new(0.4, 0.68),
		Speed = NumberRange.new(8 * size, 18 * size),
		SpreadAngle = Vector2.new(180, 180),
		Drag = 3,
		LightEmission = 0.6,
		LightInfluence = 0,
	})
	return stop
end
