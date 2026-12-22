-- A small ring of dust under somebody who lands or starts to run.
-- DustLanding(character, { size = 1 }) -- color = ... when it should not look like the ground it is on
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

return function(where, options)
	options = options or {}
	local size, luck, puffs = options.size or 1, Random.new(), {}
	local seconds = options.seconds or 0.65
	local start, feet = spot(where)
	local ground = new(start.Position - Vector3.new(0, feet, 0)) -- it stays where they landed
	local color = options.color
		or groundColor(ground.Position, Color3.fromRGB(214, 196, 164)):Lerp(Color3.fromRGB(255, 250, 238), 0.6)

	local box, stop = stage(where, options, seconds, 0, function(time)
		for _, puff in puffs do
			local part = math.clamp(time / puff.life, 0, 1)
			local out = 1 - (1 - part) ^ 3
			local wide = puff.wide * math.min(part * 9, 1) * (1 - part ^ 1.8) * size
			puff.ball.Size = Vector3.new(wide * 1.15, wide, wide * 1.15)
			puff.ball.CFrame = ground
				* turn(0, puff.angle, 0)
				* new(0, wide * 0.4 + part * puff.lift * size, -(0.9 + out * puff.far) * size)
		end
	end)
	for index = 1, 15 do
		local low = index % 3 ~= 0
		puffs[index] = {
			ball = piece(
				box,
				"Egg",
				color:Lerp(Color3.new(1, 1, 1), luck:NextNumber(0, 0.3)),
				Enum.Material.SmoothPlastic
			),
			angle = index * math.pi * 2 / 15 + luck:NextNumber(-0.15, 0.15),
			far = if low then luck:NextNumber(2.6, 3.8) else luck:NextNumber(1.2, 2),
			lift = if low then 0.3 else 1.3,
			wide = if low then luck:NextNumber(1, 1.6) else luck:NextNumber(0.7, 1.1),
			life = luck:NextNumber(0.45, 0.62),
		}
	end
	return stop
end
