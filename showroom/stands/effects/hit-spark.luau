-- A sharp flash where something was hit.
-- HitSpark(position) or HitSpark(enemy, { color = Color3.fromRGB(255, 196, 60), size = 1 })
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
	local color, size, luck = options.color or Color3.fromRGB(255, 160, 40), options.size or 1, Random.new()
	local seconds, calm = options.seconds or 0.42, options.calm or GuiService.ReducedMotionEnabled
	local white, spikes, bits = Color3.fromRGB(255, 250, 226), {}, {}
	local hub, shine, heart, wave
	local camera = workspace.CurrentCamera.CFrame -- the star is flat, looks at the player and stands in front of what was hit

	local box, stop = stage(where, options, seconds, 0, function(time, place)
		local part = time / seconds
		local middle = place.Position + (camera.Position - place.Position).Unit * 1.9 * size
		local burst = 1 - (1 - part) ^ 4
		hub.CFrame = new(middle) * camera.Rotation
		shine(middle, (2.4 + burst * 2.4) * size, (if calm then 0.35 else 0.9) * (1 - part) ^ 1.4)
		heart(middle, (2.1 - part * 1.2) * size, 1 - part * 2.2)
		wave(hub.CFrame * turn(math.pi / 2, 0, 0), (0.9 + burst * 2.7) * size, 0.75 * (1 - part) ^ 2 * size)
		for _, spike in spikes do
			-- Each needle shoots out, then its inner end follows.
			local far, near = spike.long * burst, spike.long * math.clamp(part * 1.7 - 0.4, 0, 1)
			spike.line(spike.way * near * size, spike.way * far * size, spike.wide * (1 - part * 0.7) * size, 0, 0)
		end
		for _, bit in bits do
			bit.dot.Size = Vector3.one * 0.5 * size * (1 - part)
			bit.dot.CFrame = new(middle + (bit.way * bit.speed * time - Vector3.new(0, 40 * time ^ 2, 0)) * size)
		end
	end)
	hub = piece(box, "Block", color)
	hub.Transparency = 1
	shine, heart = glow(box, color), glow(box, white)
	wave = ring(box, color:Lerp(white, 0.45))
	for index = 1, 12 do
		local long = index % 3 == 0
		local angle = index * math.pi / 6 + luck:NextNumber(-0.14, 0.14)
		spikes[index] = {
			line = ray(hub, white, if long then white else color),
			way = Vector3.new(math.sin(angle), math.cos(angle), 0),
			long = if long then luck:NextNumber(6, 7.4) else luck:NextNumber(3, 4.6),
			wide = if long then 1.5 else 1,
		}
	end
	for index = 1, if calm then 0 else 9 do
		local way = Vector3.new(luck:NextNumber(-1, 1), luck:NextNumber(0, 1), luck:NextNumber(-1, 1))
		bits[index] = {
			dot = piece(box, "Ball", if index % 3 == 0 then white else color),
			way = way,
			speed = luck:NextNumber(12, 24),
		}
	end
	return stop
end
