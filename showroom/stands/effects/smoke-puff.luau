-- Poof! A round cloud. Use it where something appears, vanishes or changes into something else.
-- SmokePuff(position, { color = Color3.fromRGB(244, 246, 255), size = 1 }) -- size 1 hides a player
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

return function(where, options)
	options = options or {}
	local color, size, luck = options.color or Color3.fromRGB(244, 246, 255), options.size or 1, Random.new()
	local shade, seconds = color:Lerp(Color3.fromRGB(120, 130, 190), 0.3), options.seconds or 0.95
	local puffs, lines = {}, {}

	local _box, stop
	_box, stop = stage(where, options, seconds, 0, function(time, place)
		local middle = place.Position
		for _, puff in puffs do
			local part = math.clamp((time - puff.late) / puff.life, 0, 1)
			local out = 1 - (1 - part) ^ 3
			puff.ball.Size = Vector3.one * puff.wide * math.min(part * 8, 1) * (1 - part ^ 2.4) * size
			puff.ball.CFrame = new(middle + (puff.way * puff.far * out + Vector3.new(0, part * 1.6, 0)) * size)
		end
		for _, line in lines do
			-- Short strokes that shoot out of the cloud.
			local part = math.clamp(time / 0.4, 0, 1)
			local long = math.sin(part * math.pi) * 1.9
			line.dash.Size = Vector3.new(0.2, long, 0.2) * size
			line.dash.CFrame = new(middle) * line.turn * new(0, (2.8 + part * 3.2) * size, 0)
		end
	end)
	for index = 1, 20 do
		local high, around = luck:NextNumber(-0.75, 1), index * 2.4
		local flat = math.sqrt(1 - high * high)
		local inner = index <= 6
		puffs[index] = {
			ball = piece(_box, "Ball", color:Lerp(shade, luck:NextNumber(0, 1)), Enum.Material.SmoothPlastic),
			way = Vector3.new(math.cos(around) * flat, high, math.sin(around) * flat),
			far = if inner then luck:NextNumber(0.6, 1.2) else luck:NextNumber(2.4, 3.6),
			wide = if inner then luck:NextNumber(3.4, 4.2) else luck:NextNumber(1.7, 2.9),
			late = if inner then 0 else luck:NextNumber(0, 0.06),
			life = if inner then luck:NextNumber(0.45, 0.6) else luck:NextNumber(0.65, 0.88),
		}
	end
	for index = 1, 9 do
		lines[index] = {
			dash = piece(_box, "Egg", Color3.new(1, 1, 1)),
			turn = turn(0, index * 0.698, 0) * turn(luck:NextNumber(0.7, 1.7), 0, 0),
		}
	end
	return stop
end
