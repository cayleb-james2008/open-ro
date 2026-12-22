-- Light shoots up around a player, rings rise and big words pop out. It follows them.
-- LevelUp(character, { text = "LEVEL 5!", color = Color3.fromRGB(255, 206, 60), size = 1 }) -- text = "" leaves the words out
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
	local color, size, luck = options.color or Color3.fromRGB(255, 200, 50), options.size or 1, Random.new()
	local light, seconds = color:Lerp(Color3.new(1, 1, 1), 0.65), options.seconds or 1.9
	local rings, streaks = {}, {}
	local low, high, wide, thin, words, lamp, shine, stars

	local box, stop = stage(where, options, seconds, 0, function(time, place, feet)
		local ground = new(place.Position - Vector3.new(0, feet, 0))
		-- Two columns of light: quick up, slowly thinner.
		local rise, fade = 1 - (1 - math.min(time / 0.3, 1)) ^ 3, math.clamp(1 - (time - 0.3) / 0.8, 0, 1)
		low.WorldPosition, high.WorldPosition = ground.Position, ground.Position + Vector3.new(0, 17 * rise * size, 0)
		wide.Width0, wide.Width1 = 6 * fade * size, 4.4 * fade * size
		thin.Width0, thin.Width1 = 3.4 * fade * size, 2.4 * fade * size
		lamp.Brightness = 2.6 * fade
		stars.Enabled = time < 0.12
		shine(ground.Position + Vector3.new(0, 2.4 * size, 0), (4 + rise * 1.6) * size, 0.75 * fade)
		for index, put in rings do
			local part = math.clamp((time - index * 0.17 + 0.12) / 0.75, 0, 1)
			local up = 1 - (1 - part) ^ 2
			put(
				ground * new(0, (0.2 + up * 7) * size, 0),
				(3.6 - up * 1.1) * size,
				0.75 * size * (1 - part) * math.min(part * 12, 1)
			)
		end
		for _, streak in streaks do
			local part = math.clamp((time - streak.late) / 0.6, 0, 1)
			local long = math.sin(part * math.pi)
			streak.line.Size = Vector3.new(0.22 * long, 3.4 * long, 0.22 * long) * size
			streak.line.CFrame = ground * turn(0, streak.angle, 0) * new(0, (0.5 + part * 9) * size, -streak.out * size)
		end
		-- The words jump out, swing back to their size and get small again at the end.
		local pop = math.clamp((time - 0.12) / 0.45, 0, 1)
		pop = 1 + 2.7 * (pop - 1) ^ 3 + 1.7 * (pop - 1) ^ 2
		pop = math.max(0.01, pop * math.clamp((seconds - time) / 0.2, 0, 1)) * size
		words.Size = UDim2.fromScale(10 * pop, 2.9 * pop) -- in studs
		words.StudsOffsetWorldSpace = Vector3.new(0, (3.9 + math.min(time, 1) * 1.5) * size, 0)
	end)
	for index = 1, 3 do
		rings[index] = ring(box, if index == 2 then light else color)
	end
	for index = 1, 12 do
		streaks[index] = {
			line = piece(box, "Egg", light),
			angle = index * 2.4,
			out = luck:NextNumber(1.9, 3.4),
			late = luck:NextNumber(0, 0.75),
		}
	end
	local heart = piece(box, "Block", color)
	heart.Transparency, heart.CFrame = 1, spot(where)
	low, high = make("Attachment", heart, {}), make("Attachment", heart, {})
	local function column(tone, clear)
		return make("Beam", heart, {
			Attachment0 = low,
			Attachment1 = high,
			Color = ColorSequence.new(tone),
			Transparency = NumberSequence.new(clear, 1),
			LightEmission = 0.5,
			LightInfluence = 0,
			Brightness = 2,
			FaceCamera = true,
		})
	end
	wide, thin = column(color, 0.3), column(light, 0.35)
	shine = glow(box, color)
	lamp = make("PointLight", heart, { Color = color, Range = 18 * size })
	-- An emitter that was made a moment ago often shows nothing when it has to Emit, so it runs for a tenth of a second.
	stars = make("ParticleEmitter", heart, {
		TimeScale = math.min(options.speed or 1, 1),
		Rate = 260,
		Texture = "rbxasset://textures/particles/sparkles_main.dds",
		Color = ColorSequence.new(light, color),
		Size = NumberSequence.new(1.5 * size, 0),
		Lifetime = NumberRange.new(0.7, 1.3),
		Speed = NumberRange.new(8 * size, 20 * size),
		SpreadAngle = Vector2.new(180, 180),
		Acceleration = Vector3.new(0, 10, 0),
		Drag = 3,
		RotSpeed = NumberRange.new(-180, 180),
		LightEmission = 0.7,
		LightInfluence = 0,
	})

	words = make("BillboardGui", box, { Adornee = heart, AlwaysOnTop = true, LightInfluence = 0, MaxDistance = 200 })
	local label = make("TextLabel", words, {
		Size = UDim2.fromScale(1, 1),
		BackgroundTransparency = 1,
		FontFace = Font.new("rbxasset://fonts/families/FredokaOne.json"),
		Text = options.text or "LEVEL UP!",
		TextScaled = true,
		TextColor3 = Color3.new(1, 1, 1),
	})
	make("UIStroke", label, {
		Color = color:Lerp(Color3.fromRGB(60, 24, 10), 0.8),
		LineJoinMode = Enum.LineJoinMode.Round,
		StrokeSizingMode = Enum.StrokeSizingMode.ScaledSize,
		Thickness = 0.1,
	})
	make("UIGradient", label, { Color = ColorSequence.new(light, color), Rotation = 90 })
	return stop
end
