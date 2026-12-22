-- Green plus signs and soft rings rise around somebody who gets better. It follows them.
-- Heal(character, { color = Color3.fromRGB(86, 226, 112), size = 1 })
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
	local color, size, luck = options.color or Color3.fromRGB(60, 214, 104), options.size or 1, Random.new()
	local light, seconds = color:Lerp(Color3.new(1, 1, 1), 0.65), options.seconds or 1.7
	local signs, rings = {}, {}
	local heart, lamp, shine, low, high, column

	local box, stop = stage(where, options, seconds, 0, function(time, place, feet)
		local ground = new(place.Position - Vector3.new(0, feet, 0))
		local look = workspace.CurrentCamera.CFrame.Rotation
		local power = math.sin(math.min(time / seconds, 1) * math.pi)
		heart.CFrame = ground
		lamp.Brightness = 1.6 * power
		shine(ground.Position + Vector3.new(0, 2.6 * size, 0), 4.2 * size, 0.4 * power)
		low.Position, high.Position = Vector3.new(0, 0.1, 0), Vector3.new(0, 7.5 * size, 0)
		column.Width0, column.Width1 = 6 * math.min(power * 1.6, 1) * size, 5 * math.min(power * 1.6, 1) * size
		for index, put in rings do
			local part = math.clamp((time - index * 0.32 + 0.32) / 0.95, 0, 1)
			put(
				ground * new(0, (0.25 + part * 5) * size, 0),
				(3.1 - part * 0.7) * size,
				0.6 * math.sin(part * math.pi) * size
			)
		end
		for _, sign in signs do
			local part = math.clamp((time - sign.late) / 0.95, 0, 1)
			-- It pops up, rises and gets small again.
			local grow = sign.wide * math.min(part * 6, 1) * math.min((1 - part) * 3.5, 1) * size
			local at = ground
				* turn(0, sign.angle + part * 0.9, 0)
				* new(0, (0.8 + part * 5.6) * size, -sign.out * size)
			sign.up.Size, sign.across.Size = Vector3.new(0.44, 1.3, 0.4) * grow, Vector3.new(1.3, 0.44, 0.38) * grow
			sign.up.CFrame = new(at.Position) * look
			sign.across.CFrame = sign.up.CFrame
		end
	end)
	shine = glow(box, color)
	for index = 1, 3 do
		rings[index] = ring(box, if index == 2 then light else color)
	end
	for index = 1, 13 do
		local tone = if index % 3 == 0 then light else color
		signs[index] = {
			up = piece(box, "Block", tone),
			across = piece(box, "Block", tone),
			angle = index * 2.4,
			out = luck:NextNumber(2, 3.4),
			wide = luck:NextNumber(0.9, 1.5),
			late = (index - 1) * 0.058,
		}
	end
	heart = piece(box, "Block", color)
	heart.Transparency = 1
	low, high = make("Attachment", heart, {}), make("Attachment", heart, {})
	column = make("Beam", heart, {
		Attachment0 = low,
		Attachment1 = high,
		Color = ColorSequence.new(color),
		Transparency = NumberSequence.new(0.5, 1),
		LightEmission = 0.6,
		LightInfluence = 0,
		Brightness = 2,
		FaceCamera = true,
	})
	lamp = make("PointLight", heart, { Color = color, Range = 12 * size })
	make("ParticleEmitter", heart, {
		TimeScale = math.min(options.speed or 1, 1),
		Texture = "rbxasset://textures/particles/sparkles_main.dds",
		Color = ColorSequence.new(light, color),
		Size = NumberSequence.new(1.1 * size, 0),
		Lifetime = NumberRange.new(0.5, 0.9),
		Rate = 26,
		Speed = NumberRange.new(4 * size, 8 * size),
		Shape = Enum.ParticleEmitterShape.Disc,
		ShapeStyle = Enum.ParticleEmitterShapeStyle.Volume,
		SpreadAngle = Vector2.new(35, 35),
		LightEmission = 0.7,
		LightInfluence = 0,
	})
	return stop
end
