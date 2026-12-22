-- Round toy flames that burn until you stop them. Good on a torch (size 0.4), a stove or a whole camp.
-- local stop = Fire(torch, { color = Color3.fromRGB(255, 140, 36), size = 1 }) -- size 1 is about 6 studs high
-- stop() -- puts it out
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
	local color, size, luck = options.color or Color3.fromRGB(255, 122, 24), options.size or 1, Random.new()
	local hot, deep = color:Lerp(Color3.fromRGB(255, 226, 130), 0.72), color:Lerp(Color3.fromRGB(214, 28, 24), 0.6)
	local white = color:Lerp(Color3.fromRGB(255, 250, 226), 0.85)
	local tongues, bits = {}, {}
	local heart, lamp, sparks, smoke, shine, core

	local box, stop = stage(where, options, options.seconds or math.huge, 0.6, function(time, place, feet, power)
		-- On a part it burns on top of it.
		local ground = new(place.Position + Vector3.new(0, if typeof(where) == "Instance" then feet else 0, 0))
		local start = math.min(time / 0.4, 1) * power
		heart.CFrame = ground * new(0, 1.5 * size, 0)
		-- The light breathes slowly. A quick flicker would hurt some eyes.
		local breath = 0.5 + 0.3 * math.sin(time * 3.1) + 0.2 * math.sin(time * 5.3)
		lamp.Brightness = (1.6 + 0.6 * breath) * start
		shine(ground.Position + Vector3.new(0, 2.6 * size, 0), (4.4 + 0.5 * breath) * start * size, 0.6 * start)
		core(ground.Position + Vector3.new(0, 1.1 * size, 0), 1.6 * start * size, 0.75 * start)
		sparks.Enabled, smoke.Enabled = power == 1, power == 1
		for _, tongue in tongues do
			-- Three drops inside each other, each thinner and higher. They stretch, and the tip sways most.
			local wide = tongue.size * start * size
			local tall = wide * (1 + 0.24 * math.sin(time * tongue.quick + tongue.late))
			local sway = 0.3 * math.sin(time * tongue.quick * 0.55 + tongue.late * 2)
			local at = ground
				* turn(0, tongue.angle, 0)
				* new(0, 0.7 * wide, -tongue.out * size)
				* turn(-tongue.lean, 0, sway * 0.3)
			tongue.low.Size, tongue.low.CFrame = Vector3.new(1.8 * wide, 2 * tall, 1.8 * wide), at
			tongue.middle.Size = Vector3.new(1.34 * wide, 2.5 * tall, 1.34 * wide)
			tongue.middle.CFrame = at * new(sway * 0.3 * wide, 0.65 * tall, 0) * turn(0, 0, -sway * 0.5)
			tongue.tip.Size = Vector3.new(0.72 * wide, 2.4 * tall, 0.72 * wide)
			tongue.tip.CFrame = at * new(sway * 1.1 * wide, 1.45 * tall, 0) * turn(0, 0, -sway)
		end
		for _, bit in bits do
			-- Small pieces leave the tips, rise and are gone.
			local part = (time * 0.85 + bit.late) % 1
			local wide = 0.8 * math.min(part * 5, 1) * (1 - part) * start * size
			bit.drop.Size = Vector3.new(wide, wide * 1.9, wide)
			bit.drop.CFrame = ground
				* new(
					(math.sin(bit.angle) * 0.7 + math.sin(time * 3 + bit.angle) * 0.3) * size,
					(2.8 + part * 3.8) * size,
					math.cos(bit.angle) * 0.7 * size
				)
		end
	end)
	shine, core = glow(box, color), glow(box, white)
	-- A tall one in the middle, shorter and brighter ones around it.
	for index = 0, 11 do
		local ringed = if index == 0 then 0 elseif index <= 3 then 1 elseif index <= 7 then 2 else 3
		local tone = ({ [0] = deep, color, hot, white })[ringed]
		tongues[index + 1] = {
			low = piece(box, "Egg", tone),
			middle = piece(box, "Egg", tone),
			tip = piece(box, "Egg", tone),
			size = ({ [0] = 1.7, luck:NextNumber(1.2, 1.42), luck:NextNumber(0.8, 1), luck:NextNumber(0.42, 0.56) })[ringed],
			out = ({ [0] = 0, 0.8, 1.4, 1.75 })[ringed],
			angle = index * ({ [0] = 0, 2.1, 1.571, 1.571 })[ringed] + ringed * 0.6,
			lean = ringed * 0.05,
			quick = luck:NextNumber(5, 7.5),
			late = index * 1.7,
		}
	end
	for index = 1, 7 do
		bits[index] =
			{ drop = piece(box, "Egg", if index % 2 == 0 then color else deep), angle = index * 2.4, late = index / 7 }
	end
	heart = piece(box, "Block", color)
	heart.Transparency = 1
	lamp = make("PointLight", heart, { Color = color, Range = 18 * size })
	sparks = make("ParticleEmitter", heart, {
		TimeScale = math.min(options.speed or 1, 1),
		Texture = "rbxasset://textures/particles/sparkles_main.dds",
		Color = ColorSequence.new(white, color),
		Size = NumberSequence.new(0.7 * size, 0),
		Lifetime = NumberRange.new(0.9, 1.6),
		Rate = 14,
		Speed = NumberRange.new(4 * size, 9 * size),
		SpreadAngle = Vector2.new(24, 24),
		Acceleration = Vector3.new(1, 3, 0),
		LightEmission = 1,
		LightInfluence = 0,
		Brightness = 2,
	})
	smoke = make("ParticleEmitter", heart, {
		TimeScale = math.min(options.speed or 1, 1),
		Texture = "rbxasset://textures/particles/smoke_main.dds",
		Color = ColorSequence.new(deep:Lerp(Color3.fromRGB(60, 50, 60), 0.6), Color3.fromRGB(120, 112, 122)),
		Size = NumberSequence.new(1.6 * size, 4.4 * size),
		Transparency = NumberSequence.new({
			NumberSequenceKeypoint.new(0, 1),
			NumberSequenceKeypoint.new(0.35, 0.55),
			NumberSequenceKeypoint.new(1, 1),
		}),
		Lifetime = NumberRange.new(1.4, 2),
		Rate = 5,
		Speed = NumberRange.new(5 * size, 7 * size),
		SpreadAngle = Vector2.new(10, 10),
		Rotation = NumberRange.new(0, 360),
		RotSpeed = NumberRange.new(-30, 30),
		ZOffset = -1.5,
	})
	return stop
end
