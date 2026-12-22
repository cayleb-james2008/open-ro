-- A bright arc in front of whoever swings a sword or a paw.
-- SlashArc(character, { color = Color3.fromRGB(90, 200, 255), tilt = 20, size = 1 }) -- tilt = -20 for the swing back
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

-- A crescent of light. The function it returns draws it on a circle in front of a place:
-- (place, angle of the tail, angle of the tip, radius, width at its thickest).
local THICK = { 0, 0.5, 0.92, 0.95, 0 }
local function crescent(box, color, clear)
	local hub, pieces = piece(box, "Block", color), {}
	hub.Transparency = 1
	for index = 1, 4 do
		local from, to = make("Attachment", hub, {}), make("Attachment", hub, {})
		pieces[index] = {
			from = from,
			to = to,
			beam = make("Beam", hub, {
				Attachment0 = from,
				Attachment1 = to,
				Color = ColorSequence.new(color),
				-- The tail is almost gone, the tip is bright.
				Transparency = NumberSequence.new(1 - (1 - clear) * (index - 1) / 4, 1 - (1 - clear) * index / 4),
				LightEmission = 0.6,
				LightInfluence = 0,
				Brightness = 2,
				FaceCamera = true,
				Segments = 8,
			}),
		}
	end
	return function(place, tail, tip, radius, wide)
		hub.CFrame = place
		local part = (tip - tail) / #pieces
		local pull = 4 / 3 * math.tan(part / 4) * radius
		for index, one in pieces do
			one.from.CFrame = turn(0, -tail - part * (index - 1), 0) * new(0, 0, -radius)
			one.to.CFrame = turn(0, -tail - part * index, 0) * new(0, 0, -radius)
			one.beam.CurveSize0, one.beam.CurveSize1 = pull, pull
			one.beam.Width0, one.beam.Width1 = THICK[index] * wide, THICK[index + 1] * wide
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
	local color, size, luck = options.color or Color3.fromRGB(60, 170, 255), options.size or 1, Random.new()
	local seconds, tilt = options.seconds or 0.45, math.rad(options.tilt or 20)
	local side, shards = if tilt < 0 then -1 else 1, {}
	local outer, inner, core, shine

	local box, stop = stage(where, options, seconds, 0, function(time, place)
		local part = time / seconds
		-- The tip races ahead, the tail comes after it.
		local tip = -1.75 + 3.6 * (1 - (1 - math.min(part * 2.4, 1)) ^ 3)
		local tail = -1.8 + 3.6 * math.clamp(part * 1.35 - 0.3, 0, 1) ^ 1.5
		local thick = size * math.min(1, (1 - part) * 1.6)
		local plane = place * turn(0, 0, tilt) * turn(0, 0, if side < 0 then math.pi else 0)
		outer(plane, tail, tip, 5.1 * size, 3.4 * thick)
		inner(plane, tail + 0.08, tip, 5.4 * size, 2 * thick)
		core(plane, tail + 0.2, tip, 5.7 * size, 0.9 * thick)
		shine((plane * turn(0, -tip, 0) * new(0, 0, -5.5 * size)).Position, 1.6 * size, 0.9 * (1 - part))
		for _, shard in shards do
			local age = time - shard.late
			local long = math.clamp(1 - age / 0.24, 0, 1) * (if age > 0 then 1 else 0)
			shard.line.Size = Vector3.new(1.7 * long, 0.2 * long, 0.2 * long) * size
			shard.line.CFrame = plane
				* turn(0, -shard.angle - age * 2.6, 0)
				* new(0, shard.high * size, -(5.6 + age * 9) * size)
		end
	end)
	outer = crescent(box, color, 0.35)
	inner = crescent(box, color:Lerp(Color3.new(1, 1, 1), 0.45), 0.1)
	core = crescent(box, Color3.new(1, 1, 1), 0)
	shine = glow(box, color)
	for index = 1, 7 do
		local angle = -1.3 + index * 0.42
		shards[index] = {
			line = piece(box, "Egg", if index % 2 == 0 then color else Color3.new(1, 1, 1)),
			angle = angle,
			late = 0.03 + index * 0.014,
			high = luck:NextNumber(-0.7, 0.7),
		}
	end
	return stop
end
