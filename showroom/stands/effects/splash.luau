-- Something falls into water: a crown of drops, foam and two rings on the surface.
-- Splash(positionOnTheWater, { color = Color3.fromRGB(84, 190, 255), size = 1 })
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
	local color, size, luck = options.color or Color3.fromRGB(72, 182, 255), options.size or 1, Random.new()
	local light, seconds = color:Lerp(Color3.new(1, 1, 1), 0.6), options.seconds or 1.15
	local drops, foam = {}, {}
	local column, peak, crown, near, far

	local box, stop = stage(where, options, seconds, 0, function(time, place)
		local water = new(place.Position)
		-- A column in the middle jumps up last and falls back. One drop leaves its tip and stays up a little longer.
		local jump = math.sin(math.clamp((time - 0.06) / 0.6, 0, 1) * math.pi)
		column.Size, column.CFrame =
			Vector3.new(2.6 * jump, 3.4 * jump, 2.6 * jump) * size, water * new(0, 0.6 * jump * size, 0)
		peak.Size, peak.CFrame =
			Vector3.new(1.1 * jump, 6.6 * jump, 1.1 * jump) * size, water * new(0, 2.6 * jump * size, 0)
		local late = math.clamp((time - 0.1) / 0.8, 0, 1)
		local fly = math.sin(late * math.pi)
		crown.Size, crown.CFrame =
			Vector3.new(0.85, 1.1, 0.85) * math.min(fly * 3, 1) * size, water * new(0, 7.6 * fly * size, 0)
		for index, put in { near, far } do
			local part = math.clamp((time - (index - 1) * 0.16) / 0.85, 0, 1)
			local out = 1 - (1 - part) ^ 2
			put(
				water * new(0, 0.12 * size, 0),
				(0.8 + out * (7.4 - index * 1.4)) * size,
				0.75 * (1 - part) * math.min(part * 12, 1) * size
			)
		end
		for _, drop in drops do
			-- Drops are long while they are fast.
			local speed = Vector3.new(0, drop.up - 62 * time, -drop.out)
			local high = drop.up * time - 31 * time ^ 2
			local small = if high < -0.3 then 0 else drop.wide * math.min(time * 14, 1)
			local long = 1 + math.min(speed.Magnitude * 0.07, 1.6)
			drop.bead.Size = Vector3.new(small, small, small * long) * size
			local at = Vector3.new(0, high, -0.7 - drop.out * time) * size
			drop.bead.CFrame = water * turn(0, drop.angle, 0) * CFrame.lookAt(at, at + speed)
		end
		for _, bubble in foam do
			local part = math.clamp(time / bubble.life, 0, 1)
			local wide = bubble.wide * math.min(part * 8, 1) * (1 - part ^ 2) * size
			bubble.ball.Size = Vector3.one * wide
			bubble.ball.CFrame = water
				* turn(0, bubble.angle, 0)
				* new(0, wide * 0.15, -(1 + (1 - (1 - part) ^ 2) * bubble.far) * size)
		end
	end)
	column, peak =
		piece(box, "Egg", color, Enum.Material.SmoothPlastic), piece(box, "Egg", light, Enum.Material.SmoothPlastic)
	crown = piece(box, "Egg", light, Enum.Material.SmoothPlastic)
	near, far = ring(box, Color3.new(1, 1, 1)), ring(box, light)
	for index = 1, 22 do
		local inner = index % 2 == 0
		drops[index] = {
			bead = piece(
				box,
				"Egg",
				if index % 3 == 0 then Color3.new(1, 1, 1) else color:Lerp(light, luck:NextNumber()),
				Enum.Material.SmoothPlastic
			),
			angle = index * math.pi / 11 + luck:NextNumber(-0.1, 0.1),
			out = if inner then luck:NextNumber(3, 4.5) else luck:NextNumber(6, 8.5),
			up = if inner then luck:NextNumber(19, 26) else luck:NextNumber(13, 19),
			wide = luck:NextNumber(0.5, 0.95),
		}
	end
	for index = 1, 14 do
		foam[index] = {
			ball = piece(
				box,
				"Ball",
				Color3.new(1, 1, 1):Lerp(light, luck:NextNumber(0, 0.5)),
				Enum.Material.SmoothPlastic
			),
			angle = index * 0.449,
			far = luck:NextNumber(1.4, 3.2),
			wide = luck:NextNumber(0.8, 1.6),
			life = luck:NextNumber(0.6, 1.05),
		}
	end
	return stop
end
