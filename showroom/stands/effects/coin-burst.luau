-- Coins jump out, bounce once and fly up, or to the player who gets them.
-- CoinBurst(chest) or CoinBurst(position, { count = 14, to = character, color = Color3.fromRGB(255, 196, 46), size = 1 })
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
	local gold, size, luck = options.color or Color3.fromRGB(255, 190, 40), options.size or 1, Random.new()
	local light = gold:Lerp(Color3.fromRGB(255, 255, 190), 0.6)
	local seconds, coins = options.seconds or 1.5, {}
	local wave, lamp, shine, stars

	local box, stop = stage(where, options, seconds, 0, function(time, place, feet)
		local middle, ground = place.Position, -feet
		wave(
			new(middle + Vector3.new(0, ground + 0.15, 0)),
			size * (1.5 + math.min(time * 11, 4.5)),
			size * math.max(0, 1.2 - time * 3.4)
		)
		lamp.Brightness = math.max(0, 2.6 - time * 4)
		stars.Enabled = time < 0.12
		shine(middle, (3 + time * 3) * size, 0.8 * (1 - math.min(time / 0.6, 1)))
		for index, coin in coins do
			local age = time - index * 0.018
			-- Up, down, and one lower jump. Heights are counted from the ground.
			local first = (coin.up + math.sqrt(coin.up ^ 2 + 2 * 78 * feet / size)) / 78
			local high = if age < first
				then feet / size + coin.up * age - 39 * age ^ 2
				else (age - first) * (coin.up * 0.42 - 39 * (age - first))
			high = math.max(high, 0) + 0.9
			local spin = turn(0, coin.angle, 0) * turn(age * coin.spin, 0, 0) * turn(0, 0, math.pi / 2)
			local at = middle
				+ Vector3.new(
						math.sin(coin.angle) * coin.out * age,
						ground / size + high,
						math.cos(coin.angle) * coin.out * age
					)
					* size
			local last = math.clamp((time - seconds + 0.42) / 0.4 - index * 0.012, 0, 1)
			local goal = if options.to then spot(options.to).Position else at + Vector3.new(0, 5 * size, 0)
			at = at:Lerp(goal, last * last)
			local grow = size * math.clamp(age * 12, 0, 1) * (1 - last ^ 4)
			coin.rim.Size, coin.face.Size = Vector3.new(0.34, 1.8, 1.8) * grow, Vector3.new(0.42, 1.2, 1.2) * grow
			coin.rim.CFrame = new(at) * spin
			coin.face.CFrame = coin.rim.CFrame
		end
	end)
	wave, shine = ring(box, light, true), glow(box, gold)
	for index = 1, options.count or 14 do
		coins[index] = {
			rim = piece(box, "Cylinder", gold, Enum.Material.SmoothPlastic),
			face = piece(box, "Cylinder", light),
			angle = index * 2.4 + luck:NextNumber(-0.3, 0.3),
			out = luck:NextNumber(2.5, 6.5),
			up = luck:NextNumber(20, 31),
			spin = luck:NextNumber(9, 16),
		}
	end
	local heart = piece(box, "Block", gold)
	heart.Transparency, heart.CFrame = 1, spot(where)
	lamp = make("PointLight", heart, { Color = gold, Range = 14 * size, Brightness = 4 })
	-- An emitter that was made a moment ago often shows nothing when it has to Emit, so it runs for a tenth of a second.
	stars = make("ParticleEmitter", heart, {
		TimeScale = math.min(options.speed or 1, 1),
		Rate = 120,
		Texture = "rbxasset://textures/particles/sparkles_main.dds",
		Color = ColorSequence.new(light, gold),
		Size = NumberSequence.new(1.2 * size, 0),
		Lifetime = NumberRange.new(0.4, 0.8),
		Speed = NumberRange.new(8 * size, 16 * size),
		SpreadAngle = Vector2.new(180, 180),
		Drag = 4,
		RotSpeed = NumberRange.new(-200, 200),
		LightEmission = 0.8,
		LightInfluence = 0,
	})
	return stop
end
