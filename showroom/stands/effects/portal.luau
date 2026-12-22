-- A tall round door of light that turns, for a place or a CFrame that looks out of it. It stays until you stop it.
-- local stop = Portal(CFrame.new(0, 0, -20), { color = Color3.fromRGB(120, 92, 255), size = 1 }) -- it stands on that place, 9 studs high
-- stop() -- closes it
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
	local color, size = options.color or Color3.fromRGB(126, 70, 255), options.size or 1
	local light, deep = color:Lerp(Color3.fromRGB(150, 220, 255), 0.6), color:Lerp(Color3.fromRGB(14, 4, 52), 0.78)
	local rim, arms, dots = {}, {}, {}
	local back, middleGlow, heart, lamp, shine, core

	local box, stop = stage(where, options, options.seconds or math.huge, 0.45, function(time, place, feet, power)
		-- It opens with a small jump and closes as it came.
		local open = math.min(time / 0.5, 1)
		open = math.max(0.02, (1 + 2.7 * (open - 1) ^ 3 + 1.7 * (open - 1) ^ 2) * power)
		local middle = place * new(0, (4.8 * size) - feet, 0)
		local wide, high = 3.2 * open * size, 4.4 * open * size
		heart.CFrame = middle
		lamp.Brightness = 2.4 * power
		shine(middle.Position, 5.6 * open * size, 0.55 + 0.08 * math.sin(time * 2.2))
		core(middle.Position, 1.5 * open * size, 0.8)
		back.Size, back.CFrame = Vector3.new(wide * 2, high * 2, 0.3), middle
		middleGlow.Size, middleGlow.CFrame = Vector3.new(wide * 1.3, high * 1.3, 0.36), middle
		middleGlow.Transparency = 0.62 + 0.1 * math.sin(time * 2.4)
		for index, bead in rim do
			local angle = index / #rim * math.pi * 2 + time * 0.7
			local beat = (0.9 + 0.32 * math.sin(angle * 5 - time * 5)) * open * size
			bead.Size = Vector3.new(1.4, 0.85, 0.85) * beat
			local on = Vector3.new(math.cos(angle) * wide, math.sin(angle) * high, 0)
			local along = math.atan2(math.cos(angle) * high, -math.sin(angle) * wide)
			bead.CFrame = middle * new(on) * turn(0, 0, along)
		end
		for index, arm in arms do
			-- An arm runs from the rim to the middle, and the whole wheel turns.
			local angle = index / #arms * math.pi * 2 - time * 1.9
			local from, to = Vector3.new(math.cos(angle) * wide, math.sin(angle) * high, 0), angle + 2.3
			arm.from.CFrame = new(from * 0.96) * turn(0, 0, angle + math.pi * 0.62)
			arm.to.CFrame = new(math.cos(to) * wide * 0.1, math.sin(to) * high * 0.1, 0)
				* turn(0, 0, to + math.pi * 0.9)
			arm.beam.CurveSize0, arm.beam.CurveSize1 = 2.6 * open * size, 1.2 * open * size
			arm.beam.Width0, arm.beam.Width1 = 1.5 * open * size, 0.1
		end
		for index, dot in dots do
			local part = (time * 0.55 + index / #dots) % 1
			local angle, out = index * 2.4 - part * 5, (1 - part) ^ 0.8 * 1.3
			dot.Size = Vector3.one * 0.5 * math.sin(part * math.pi) * open * size
			dot.CFrame = middle
				* new(math.cos(angle) * wide * out, math.sin(angle) * high * out, -(0.4 + (1 - part) * 1.8) * size)
		end
	end)
	heart = piece(box, "Block", color)
	heart.Transparency = 1
	shine, core = glow(box, color), glow(box, light)
	back, middleGlow = piece(box, "Egg", deep), piece(box, "Egg", color)
	for index = 1, 28 do
		rim[index] = piece(box, "Egg", if index % 2 == 0 then color else color:Lerp(light, 0.75))
	end
	for index = 1, 6 do
		local from, to = make("Attachment", heart, {}), make("Attachment", heart, {})
		arms[index] = {
			from = from,
			to = to,
			beam = make("Beam", heart, {
				Attachment0 = from,
				Attachment1 = to,
				Color = ColorSequence.new(color, light),
				Transparency = NumberSequence.new(0.5, 0),
				LightEmission = 0.8,
				LightInfluence = 0,
				Brightness = 1.4,
				FaceCamera = true,
				ZOffset = 0.4,
				Segments = 20,
			}),
		}
	end
	for index = 1, 12 do
		dots[index] = piece(box, "Ball", if index % 2 == 0 then light else Color3.new(1, 1, 1))
	end
	lamp = make("PointLight", heart, { Color = color, Range = 20 * size })
	return stop
end
