-- Colored paper shoots up, turns in the air and floats down. For a win, a birthday or a new record.
-- Confetti(position, { color = Color3.fromRGB(255, 80, 120), count = 70, size = 1 }) -- color only when it should be one color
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

local COLORS = {
	Color3.fromRGB(255, 84, 112),
	Color3.fromRGB(255, 196, 46),
	Color3.fromRGB(74, 214, 110),
	Color3.fromRGB(52, 170, 255),
	Color3.fromRGB(178, 104, 255),
	Color3.fromRGB(255, 134, 214),
}

return function(where, options)
	options = options or {}
	local size, luck, seconds = options.size or 1, Random.new(), options.seconds or 3.4
	local calm = options.calm or GuiService.ReducedMotionEnabled
	local start, feet = spot(where) -- the paper stays where it was thrown
	local papers, parts, places = {}, {}, {}

	local box, stop = stage(where, options, seconds, 0, function(time)
		for index, paper in papers do
			-- Air slows it down soon. From then on it only sinks and swings.
			local push = (1 - math.exp(-3.2 * time)) / 3.2
			local sway = Vector3.new(
				math.sin(time * paper.swing + index),
				0,
				math.cos(time * paper.swing * 0.8 + index)
			) * math.min(time, 1) * 0.8
			local at = paper.way * push + sway - Vector3.new(0, 3.9 * math.max(0, time - 0.35) ^ 1.15, 0)
			local floor = -feet / size + 0.06
			local down = at.Y <= floor
			places[index] = start
				* new(Vector3.new(at.X, math.max(at.Y, floor), at.Z) * size)
				* (if down then turn(0, index, 0) else turn(time * paper.flip + index, index, time * paper.roll))
			local small = math.clamp((seconds - time) / 0.4 - paper.late, 0, 1)
			if small < 1 or time < 0.2 then
				paper.part.Size = paper.shape * small * math.min(time * 12, 1) * size
			end
		end
		workspace:BulkMoveTo(parts, places, Enum.BulkMoveMode.FireCFrameChanged)
	end)
	for index = 1, if calm then 24 else options.count or 70 do
		local around, up = index * 2.4, luck:NextNumber(26, 58)
		local wide = luck:NextNumber(3, 19)
		local tone = options.color and options.color:Lerp(Color3.new(1, 1, 1), luck:NextNumber(0, 0.6))
			or COLORS[index % #COLORS + 1]
		local part = piece(box, "Block", tone, Enum.Material.SmoothPlastic)
		parts[index], places[index] = part, start
		papers[index] = {
			part = part,
			way = Vector3.new(math.cos(around) * wide, up, math.sin(around) * wide),
			shape = Vector3.new(luck:NextNumber(0.55, 0.8), 0.07, luck:NextNumber(0.75, 1.2)),
			swing = luck:NextNumber(1.6, 3),
			flip = luck:NextNumber(5, 11),
			roll = luck:NextNumber(-4, 4),
			late = luck:NextNumber(0, 1),
		}
	end
	return stop
end
