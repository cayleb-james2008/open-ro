-- Somebody vanishes into a column of light, or arrives in one. Move them 0.45 seconds after the start of "out".
-- Teleport(character, { way = "out", color = Color3.fromRGB(80, 230, 255), size = 1 }) -- and then { way = "in" } at the new place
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
	local color, size, luck = options.color or Color3.fromRGB(60, 214, 255), options.size or 1, Random.new()
	local light, seconds, inward = color:Lerp(Color3.new(1, 1, 1), 0.65), options.seconds or 0.95, options.way == "in"
	local calm = options.calm or GuiService.ReducedMotionEnabled
	local start, feet = spot(where) -- the light stays here when they are gone
	local ground = new(start.Position - Vector3.new(0, feet, 0))
	local cubes, rings = {}, {}
	local low, high, wide, thin, plate, lamp

	-- Arriving is the same as leaving, played backwards.
	local box, stop = stage(where, options, seconds, 0, function(time)
		local part = math.clamp(if inward then 1 - time / seconds else time / seconds, 0, 1)
		local open = math.min(part / 0.3, 1)
		local close = math.clamp((1 - part) / 0.45, 0, 1)
		local full = (1 - (1 - open) ^ 3) * close ^ 1.5
		low.WorldPosition = ground.Position
		high.WorldPosition = ground.Position + Vector3.new(0, (5 + 15 * part) * size, 0)
		wide.Width0, wide.Width1 = 5.4 * full * size, 5 * full * size
		thin.Width0, thin.Width1 = (2.6 * full + 0.3 * close) * size, 2.2 * full * size
		plate.Size, plate.CFrame =
			Vector3.new(0.1, 6 * full, 6 * full) * size, ground * new(0, 0.08 * size, 0) * turn(0, 0, math.pi / 2)
		lamp.Brightness = 4 * full
		for index, put in rings do
			-- Hoops close around the body from the feet to the head.
			local rise = math.clamp((part - index * 0.1 + 0.1) / 0.6, 0, 1)
			put(
				ground * new(0, (0.3 + rise * 7.5) * size, 0),
				(3.2 - rise * 1.5) * size,
				0.6 * math.sin(rise * math.pi) * size
			)
		end
		for _, cube in cubes do
			local rise = math.clamp((part - cube.late) / 0.55, 0, 1)
			local small = cube.wide * math.sin(rise * math.pi) ^ 0.7
			cube.bit.Size = Vector3.one * small * size
			cube.bit.CFrame = ground
				* turn(0, cube.angle + rise, 0)
				* new(0, (cube.from + rise * cube.high) * size, -(cube.out * (1 - rise * 0.5)) * size)
				* turn(rise * 3, rise * 3, 0)
		end
	end)
	for index = 1, 3 do
		rings[index] = ring(box, if index == 2 then Color3.new(1, 1, 1) else light)
	end
	for index = 1, if calm then 8 else 22 do
		cubes[index] = {
			bit = piece(
				box,
				"Block",
				if index % 3 == 0 then Color3.new(1, 1, 1) elseif index % 3 == 1 then color else light
			),
			angle = index * 2.4,
			out = luck:NextNumber(0.8, 2.3),
			from = luck:NextNumber(0.3, 4.5),
			high = luck:NextNumber(5, 10),
			wide = luck:NextNumber(0.35, 0.75),
			late = luck:NextNumber(0.05, 0.42),
		}
	end
	plate = piece(box, "Cylinder", color)
	plate.Transparency = 0.35
	local hub = piece(box, "Block", color)
	hub.Transparency, hub.CFrame = 1, ground * new(0, 3 * size, 0)
	low, high = make("Attachment", hub, {}), make("Attachment", hub, {})
	local function column(tone, clear)
		return make("Beam", hub, {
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
	wide, thin = column(color, 0.25), column(light, 0.1)
	lamp = make("PointLight", hub, { Color = color, Range = 18 * size })
	return stop
end
