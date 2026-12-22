-- One bolt of lightning strikes a place. It flashes once, never more.
-- Lightning(position, { color = Color3.fromRGB(120, 200, 255), size = 1 }) -- size 1 comes from 34 studs up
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

-- A straight line of light. The function it returns draws it, counted from the middle of `hub`: (from, to, width, width at the end).
local function line(hub, color, clear)
	local from, to = make("Attachment", hub, {}), make("Attachment", hub, {})
	local beam = make("Beam", hub, {
		Attachment0 = from,
		Attachment1 = to,
		Color = ColorSequence.new(color),
		Transparency = NumberSequence.new(clear),
		LightEmission = 0.6,
		LightInfluence = 0,
		Brightness = 2,
		FaceCamera = true,
	})
	return function(start, goal, wide, thin)
		from.Position, to.Position = start, goal
		beam.Width0, beam.Width1 = wide, thin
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
	local color, size, luck = options.color or Color3.fromRGB(70, 150, 255), options.size or 1, Random.new()
	local light, seconds = color:Lerp(Color3.new(1, 1, 1), 0.7), options.seconds or 0.9
	local calm = options.calm or GuiService.ReducedMotionEnabled
	local pieces, sparks, cracks = {}, {}, {}
	local hub, flash, shine, wave, lamp

	local box, stop = stage(where, options, seconds, 0, function(time, place, feet)
		local ground = new(place.Position - Vector3.new(0, feet, 0))
		hub.CFrame = ground
		-- The bolt is there at once, from the sky down, and gets thinner until it is gone.
		local thin = math.clamp(1 - (time - 0.1) / 0.36, 0, 1) ^ 1.3
		for _, bolt in pieces do
			local there = if time * 26 > bolt.turn then thin * bolt.wide * size else 0
			bolt.halo(bolt.from, bolt.to, 3.4 * there, 3.4 * there)
			bolt.core(bolt.from, bolt.to, 1.15 * there, 1.15 * there)
		end
		local burst = 1 - (1 - math.min(time / 0.4, 1)) ^ 3
		local power = math.clamp(1 - time / 0.4, 0, 1)
		shine(ground.Position + Vector3.new(0, size, 0), (5 + burst * 4) * size, 0.95 * power)
		flash(
			ground.Position + Vector3.new(0, 0.8 * size, 0),
			3 * size,
			(if calm then 0.3 else 1) * math.clamp(1 - time / 0.24, 0, 1)
		)
		wave(ground * new(0, 0.3 * size, 0), (0.8 + burst * 7.5) * size, 1.8 * (1 - burst) * size)
		lamp.Brightness = (if calm then 1.5 else 6) * power
		for _, crack in cracks do
			local left = math.clamp((seconds - time) / 0.55, 0, 1) * math.min(time * 14, 1)
			crack.line.Size = Vector3.new(0.5 * left, 0.12, crack.long * math.min(time * 14, 1)) * size
			crack.line.CFrame = ground * turn(0, crack.angle, 0) * new(0, 0.06 * size, -crack.long / 2 * size)
		end
		for _, spark in sparks do
			local small = math.clamp(1 - time / spark.life, 0, 1)
			spark.dot.Size = Vector3.one * 0.55 * small * size
			local high = math.abs(spark.up * time - 40 * time ^ 2) * (1 - time * 0.6)
			spark.dot.CFrame = ground * turn(0, spark.angle, 0) * new(0, (high + 0.2) * size, -spark.out * time * size)
		end
	end)
	hub = piece(box, "Block", color)
	hub.Transparency = 1
	-- A jagged way from the sky to the ground, with side arms that end in the air.
	local function bolt(from, to, steps, wide, late)
		local last, rough = from, (from - to).Magnitude * 0.09
		for index = 1, steps do
			local point = from:Lerp(to, index / steps)
			if index < steps then
				point += Vector3.new(
					luck:NextNumber(-rough, rough),
					luck:NextNumber(-rough, rough) * 0.4,
					luck:NextNumber(-rough, rough)
				)
			end
			local over = (point - last).Unit * 0.25 -- so the corners close
			table.insert(pieces, {
				halo = line(hub, color, 0.5),
				core = line(hub, Color3.new(1, 1, 1), 0),
				from = (last - over) * size,
				to = (point + over) * size,
				wide = wide * (if wide < 1 then 1 - 0.75 * (index - 1) / steps else 1),
				turn = late + index / steps,
			})
			if wide == 1 and index % 2 == 0 and index < steps - 1 then
				local side = Vector3.new(
					luck:NextNumber(3.5, 6) * (if index % 4 == 0 then -1 else 1),
					-luck:NextNumber(5, 8),
					luck:NextNumber(-3, 3)
				)
				bolt(point, point + side, 4, 0.55, late + index / steps)
			end
			last = point
		end
	end
	bolt(Vector3.new(luck:NextNumber(-4, 4), 34, luck:NextNumber(-4, 4)), Vector3.zero, 9, 1, 0)
	shine, flash = glow(box, color), glow(box, Color3.new(1, 1, 1))
	wave = ring(box, light, true)
	for index = 1, 8 do
		cracks[index] = {
			line = piece(box, "Block", light),
			angle = index * 0.785 + luck:NextNumber(-0.2, 0.2),
			long = luck:NextNumber(2.4, 5),
		}
	end
	for index = 1, if calm then 4 else 14 do
		sparks[index] = {
			dot = piece(box, "Ball", if index % 2 == 0 then color else Color3.new(1, 1, 1)),
			angle = index * 2.4,
			out = luck:NextNumber(6, 14),
			up = luck:NextNumber(12, 26),
			life = luck:NextNumber(0.4, 0.8),
		}
	end
	lamp = make("PointLight", cracks[1].line, { Color = color, Range = 36 * size })
	return stop
end
