-- Wide rays of light and slow stars around a chest, a prize or an open gift. It stays until you stop it.
-- local stop = TreasureGlow(chest, { color = Color3.fromRGB(255, 206, 84), size = 1 })
-- stop()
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
	local color, size, luck = options.color or Color3.fromRGB(255, 200, 66), options.size or 1, Random.new()
	local light = color:Lerp(Color3.fromRGB(255, 255, 220), 0.65)
	local rays = {}
	local heart, lamp, halo, stars

	local box, stop = stage(where, options, options.seconds or math.huge, 0.5, function(time, place, _, power)
		local start = math.min(time / 0.5, 1) * power
		heart.CFrame = new(place.Position)
		lamp.Brightness = (2.6 + 0.5 * math.sin(time * 2)) * start
		halo.Enabled, stars.Enabled = power == 1, power == 1
		for _, ray in rays do
			-- The rays turn slowly and breathe, each in its own time.
			local breath = 0.72 + 0.28 * math.sin(time * ray.quick + ray.late)
			local long = ray.long * breath * start * size
			ray.tip.Position = (turn(0, ray.angle + time * 0.35, 0) * turn(ray.lift, 0, 0)).LookVector * long
			ray.beam.Width0, ray.beam.Width1 = 0.5 * start * size, ray.wide * breath * start * size
		end
	end)
	heart = piece(box, "Block", color)
	heart.Transparency = 1
	local root = make("Attachment", heart, {})
	for index = 1, 14 do
		local tip = make("Attachment", heart, {})
		rays[index] = {
			tip = tip,
			angle = index * 2.4,
			lift = luck:NextNumber(0.1, 1.35),
			long = luck:NextNumber(5.5, 9),
			wide = luck:NextNumber(1.3, 2.6),
			quick = luck:NextNumber(1.1, 2),
			late = index * 1.3,
			beam = make("Beam", heart, {
				Attachment0 = root,
				Attachment1 = tip,
				Color = ColorSequence.new(light, color),
				Transparency = NumberSequence.new(0.35, 1),
				LightEmission = 0.7,
				LightInfluence = 0,
				Brightness = 2,
				FaceCamera = true,
			}),
		}
	end
	lamp = make("PointLight", heart, { Color = color, Range = 20 * size })
	halo = make("ParticleEmitter", heart, {
		TimeScale = math.min(options.speed or 1, 1),
		Texture = "rbxasset://textures/particles/explosion01_implosion_main.dds",
		Color = ColorSequence.new(color),
		Size = NumberSequence.new(7 * size, 10 * size),
		Transparency = NumberSequence.new({
			NumberSequenceKeypoint.new(0, 1),
			NumberSequenceKeypoint.new(0.5, 0.5),
			NumberSequenceKeypoint.new(1, 1),
		}),
		Lifetime = NumberRange.new(1.4),
		Rate = 2.5,
		Speed = NumberRange.new(0),
		LockedToPart = true,
		LightEmission = 0.9,
		LightInfluence = 0,
		ZOffset = -1,
	})
	stars = make("ParticleEmitter", heart, {
		TimeScale = math.min(options.speed or 1, 1),
		Texture = "rbxasset://textures/particles/sparkles_main.dds",
		Color = ColorSequence.new(Color3.new(1, 1, 1), color),
		Size = NumberSequence.new({
			NumberSequenceKeypoint.new(0, 0),
			NumberSequenceKeypoint.new(0.3, 1.1 * size),
			NumberSequenceKeypoint.new(1, 0),
		}),
		Lifetime = NumberRange.new(1, 1.9),
		Rate = 14,
		Speed = NumberRange.new(2 * size, 4.5 * size),
		Shape = Enum.ParticleEmitterShape.Sphere,
		SpreadAngle = Vector2.new(70, 70),
		Acceleration = Vector3.new(0, 1.2, 0),
		RotSpeed = NumberRange.new(-60, 60),
		LightEmission = 0.8,
		LightInfluence = 0,
		Brightness = 2,
	})
	return stop
end
