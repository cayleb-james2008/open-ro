-- A shining trail with stars behind anything that moves: a player, a pet, a ball. It stays until you stop it.
-- local stop = SparkleTrail(character, { color = Color3.fromRGB(255, 120, 200), size = 1 })
-- stop()
local RunService = game:GetService("RunService")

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
	local color, size = options.color or Color3.fromRGB(255, 108, 196), options.size or 1
	local light = color:Lerp(Color3.new(1, 1, 1), 0.65)
	local heart, stars, shine
	local ribbons = {}

	local box, stop = stage(where, options, options.seconds or math.huge, 0.9, function(_, place, _, power)
		heart.CFrame = place
		shine(place.Position, 2.2 * size, 0.55 * power)
		-- After stop() nothing new comes, and what is there fades by itself.
		stars.Enabled = power == 1
		for _, ribbon in ribbons do
			ribbon.Enabled = power == 1
		end
	end)
	heart, shine = piece(box, "Block", color), glow(box, color)
	heart.Transparency, heart.CFrame = 1, spot(where)
	for index, wide in { 2.4, 0.9 } do
		ribbons[index] = make("Trail", heart, {
			Attachment0 = make("Attachment", heart, { Position = Vector3.new(0, wide / 2 * size, 0) }),
			Attachment1 = make("Attachment", heart, { Position = Vector3.new(0, -wide / 2 * size, 0) }),
			Color = if index == 1
				then ColorSequence.new(light, color)
				else ColorSequence.new(Color3.new(1, 1, 1), light),
			Transparency = NumberSequence.new(if index == 1 then 0.25 else 0, 1),
			WidthScale = NumberSequence.new(1, 0),
			Lifetime = if index == 1 then 1.1 else 0.7,
			MinLength = 0.05,
			LightEmission = 0.7,
			LightInfluence = 0,
			Brightness = 2,
			FaceCamera = true,
		})
	end
	stars = make("ParticleEmitter", heart, {
		TimeScale = math.min(options.speed or 1, 1),
		Texture = "rbxasset://textures/particles/sparkles_main.dds",
		Color = ColorSequence.new(Color3.new(1, 1, 1), color),
		Size = NumberSequence.new(1.7 * size, 0),
		Lifetime = NumberRange.new(0.7, 1.3),
		Rate = 34,
		Speed = NumberRange.new(0.5, 3 * size),
		SpreadAngle = Vector2.new(180, 180),
		Acceleration = Vector3.new(0, -3, 0),
		Rotation = NumberRange.new(0, 45),
		RotSpeed = NumberRange.new(-120, 120),
		LightEmission = 0.8,
		LightInfluence = 0,
		Brightness = 2,
	})
	return stop
end
