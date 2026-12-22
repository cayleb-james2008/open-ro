-- Something heavy lands: rings race over the ground, stones jump up and dust rolls away.
-- Shockwave(position, { color = Color3.fromRGB(255, 236, 170), size = 1 }) -- size 1 reaches about 13 studs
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

-- The color of the ground under a place, so stones and dust look as if they came out of it.
local function groundColor(place, otherwise)
	local under = workspace:Raycast(place + Vector3.new(0, 1, 0), Vector3.new(0, -8, 0))
	if not under then
		return otherwise
	end
	return if under.Instance == workspace.Terrain
		then workspace.Terrain:GetMaterialColor(under.Material)
		else under.Instance.Color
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
	local color, size, luck = options.color or Color3.fromRGB(255, 214, 110), options.size or 1, Random.new()
	local white = color:Lerp(Color3.new(1, 1, 1), 0.7)
	local seconds, stones, clouds, streaks = options.seconds or 1.1, {}, {}, {}
	local first, second, third, shine, hub

	local box, stop = stage(where, options, seconds, 0, function(time, place, feet)
		local ground = new(place.Position - Vector3.new(0, feet, 0))
		local out = 1 - (1 - math.min(time / 0.6, 1)) ^ 3
		local late = 1 - (1 - math.clamp((time - 0.1) / 0.65, 0, 1)) ^ 3
		first(ground * new(0, 0.3 * size, 0), (1 + out * 11.5) * size, 3.4 * (1 - out) ^ 0.8 * size)
		second(ground * new(0, 0.36 * size, 0), (1.3 + out * 11.9) * size, 1.2 * (1 - out) ^ 0.8 * size)
		third(ground * new(0, 0.33 * size, 0), (0.6 + late * 8) * size, 2 * (1 - late) * math.min(late * 9, 1) * size)
		shine(ground.Position + Vector3.new(0, size, 0), (4 + out * 3) * size, 0.9 * (1 - math.min(time / 0.4, 1)))
		hub.CFrame = ground * new(0, 0.5 * size, 0)
		for _, streak in streaks do
			local far, near = 1 - (1 - math.min(time / 0.3, 1)) ^ 2, math.clamp((time - 0.08) / 0.4, 0, 1)
			streak.line(
				streak.way * streak.long * near * size,
				streak.way * streak.long * far * size,
				1.5 * (1 - near) * size,
				0,
				0.1
			)
		end
		for _, stone in stones do
			-- A stone jumps out of the ground as the ring passes, and sinks back.
			local age = time - stone.out * 0.022
			local up = math.clamp(age / 0.1, 0, 1) * math.clamp((seconds - 0.05 - time) / 0.35, 0, 1)
			stone.block.Size = stone.shape * math.max(up, 0.01) * size
			stone.block.CFrame = ground
				* turn(0, stone.angle, 0)
				* new(0, (up - 0.75) * stone.shape.Y * 0.8 * size, -stone.out * size)
				* turn(-0.5, stone.angle * 3, 0)
		end
		for _, cloud in clouds do
			local part = math.clamp((time - 0.05) / cloud.life, 0, 1)
			local far = cloud.near + (1 - (1 - part) ^ 2) * 7.5
			cloud.puff.Size = Vector3.one * cloud.wide * math.min(part * 7, 1) * (1 - part ^ 2) * size
			cloud.puff.CFrame = ground * turn(0, cloud.angle, 0) * new(0, (0.5 + part * 1.6) * size, -far * size)
		end
	end)
	first, second, third = ring(box, color, true), ring(box, white, true), ring(box, color, true)
	shine = glow(box, color)
	hub = piece(box, "Block", color)
	hub.Transparency = 1
	for index = 1, 10 do
		local angle = index * math.pi / 5 + luck:NextNumber(-0.2, 0.2)
		streaks[index] = {
			line = ray(hub, white, color),
			way = Vector3.new(math.sin(angle), 0.06, math.cos(angle)),
			long = luck:NextNumber(6, 10),
		}
	end
	local at, feet = spot(where)
	local earth = groundColor(at.Position - Vector3.new(0, feet, 0), Color3.fromRGB(150, 122, 96))
	for index = 1, 22 do
		local far = if index % 2 == 0 then luck:NextNumber(3.6, 4.6) else luck:NextNumber(6.6, 8.6)
		stones[index] = {
			block = piece(
				box,
				"Block",
				earth:Lerp(Color3.fromRGB(70, 56, 60), luck:NextNumber(0.1, 0.45)),
				Enum.Material.SmoothPlastic
			),
			angle = index * math.pi / 11 + luck:NextNumber(-0.1, 0.1),
			out = far,
			shape = Vector3.new(luck:NextNumber(1, 1.9), luck:NextNumber(1.3, 2.9), luck:NextNumber(0.9, 1.4)),
		}
	end
	for index = 1, 16 do
		clouds[index] = {
			puff = piece(
				box,
				"Ball",
				earth:Lerp(Color3.fromRGB(255, 248, 236), luck:NextNumber(0.55, 0.8)),
				Enum.Material.SmoothPlastic
			),
			angle = index * math.pi / 8 + luck:NextNumber(-0.2, 0.2),
			near = luck:NextNumber(1.5, 3),
			wide = luck:NextNumber(1.8, 3.2),
			life = luck:NextNumber(0.6, 0.95),
		}
	end
	return stop
end
