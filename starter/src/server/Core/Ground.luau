-- The green field a new game starts on. It stands aside as soon as the game has a world of its own:
-- a model called Map in Workspace, kept from Studio or made in `start`, or terrain that is there already.
local FLAT = 110 -- studs from the middle that stay flat
local HILLS = 300 -- where the hills end
local FAR = 1400 -- how wide the whole field is
local SAND = 11 -- studs around the middle where no grass grows, so no blade sticks through the place to arrive

local Ground = {}

local function height(x, z)
	local away = math.sqrt(x * x + z * z)
	local rise = math.clamp((away - FLAT) / 90, 0, 1) * math.clamp((HILLS - away) / 70, 0, 1)
	return rise * rise * (3 - 2 * rise) * (12 + 10 * math.noise(x / 75, z / 75, 4.2))
end

local function grass()
	local terrain = workspace.Terrain
	terrain:SetMaterialColor(Enum.Material.Grass, Color3.fromRGB(96, 162, 83))
	terrain:SetMaterialColor(Enum.Material.Sand, Color3.fromRGB(224, 206, 160))
	terrain:FillBlock(CFrame.new(0, -8, 0), Vector3.new(FAR, 16, FAR), Enum.Material.Grass)
	-- Terrain is made of cubes of 4 studs. How full each one is makes the slopes smooth.
	local low, high = Vector3.new(-HILLS, -8, -HILLS), Vector3.new(HILLS, 24, HILLS)
	local size = (high - low) / 4
	local materials, filled = {}, {}
	for x = 1, size.X do
		materials[x], filled[x] = {}, {}
		for y = 1, size.Y do
			materials[x][y], filled[x][y] = table.create(size.Z, Enum.Material.Grass), table.create(size.Z, 0)
		end
		for z = 1, size.Z do
			local east, south = low.X + x * 4 - 2, low.Z + z * 4 - 2
			local top, sand = height(east, south), east * east + south * south < SAND * SAND
			for y = 1, size.Y do
				filled[x][y][z] = math.clamp((top - low.Y) / 4 - (y - 1), 0, 1)
				if sand then
					materials[x][y][z] = Enum.Material.Sand
				end
			end
		end
	end
	terrain:WriteVoxels(Region3.new(low, high), 4, materials, filled)
end

local function part(name, class, size, position, look)
	local made = Instance.new(class)
	made.Name = name
	made.Anchored = true
	made.Size = size
	made.CFrame = position
	for key, value in look do
		made[key] = value
	end
	return made
end

local function pad()
	local field = Instance.new("Model")
	field.Name = "Field"
	local flat = CFrame.Angles(0, 0, math.rad(90))
	local round = {
		Shape = Enum.PartType.Cylinder,
		Material = Enum.Material.SmoothPlastic,
		Color = Color3.fromRGB(246, 240, 222),
	}
	-- Two heights: surfaces at the same height flicker.
	part("Rim", "Part", Vector3.new(0.5, 18, 18), flat, round).Parent = field
	round.Color = Color3.fromRGB(226, 214, 184)
	part("Pad", "Part", Vector3.new(0.9, 15, 15), flat, round).Parent = field
	local unseen = { Transparency = 1, CanCollide = false, CanQuery = false, Duration = 0, Neutral = true }
	part("Spawn", "SpawnLocation", Vector3.new(12, 1, 12), CFrame.new(0, -0.05, 0), unseen).Parent = field
	field.Parent = workspace
end

function Ground.lay()
	local map = workspace:FindFirstChild("Map")
	if not map and workspace.Terrain:CountCells() == 0 then
		grass()
	end
	if not workspace:FindFirstChildWhichIsA("SpawnLocation", true) then
		if map then
			warn("Map has no SpawnLocation, so players arrive high up in the middle. Put one where they should start.")
		else
			pad()
		end
	end
end

return Ground
