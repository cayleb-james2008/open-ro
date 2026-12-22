-- The ground: round islands of grass and rock above a sea of clouds, the paths on them and the bridges between them.
local ReplicatedStorage = game:GetService("ReplicatedStorage")

local Bridge = require(ReplicatedStorage.Shared.Stands.props.bridge)
local Layout = require(ReplicatedStorage.Shared.Layout)

local Build = require(script.Parent.Build)

local CELL = 4 -- terrain is made of cubes of 4 studs
local LAYERS = 11 -- how many of them an island is deep at most
local HALF = 0.5 -- a full cube with air above it ends 2 studs too high, a half one ends right at its top
local SPAN = 14 -- studs a bridge crosses. What is left of a gap is a tongue of land
local Material = Enum.Material
local COLORS = {
	Grass = Color3.fromRGB(116, 186, 78),
	Ground = Color3.fromRGB(158, 112, 78),
	Sandstone = Color3.fromRGB(206, 160, 122),
	Rock = Color3.fromRGB(150, 134, 158),
	Pavement = Color3.fromRGB(238, 222, 190),
}

local Islands = {}

-- True where people walk: x to the right and z towards the plaza, seen from the middle of the island.
local function isPath(island, x, z)
	local far = math.sqrt(x * x + z * z)
	if math.abs(x) < 7 and z > 0 then
		return true
	end
	local from = math.abs(math.deg(math.atan2(x, -z)))
	for _, row in island.rows or {} do
		local walk = row.far - row.base - 5
		if math.abs(far - walk) < 5.5 and from < row.spread + 14 then
			return true
		end
	end
	return false
end

-- island.gap is how far the plaza is. The plaza itself has none.
local function raise(island, middle, seed)
	local here, radius = middle.Position, island.radius
	local tongue = radius + (island.gap or Layout.GAP) - SPAN
	local reach = math.ceil((math.max(radius, tongue) + 8) / CELL) * CELL
	local corner =
		Vector3.new(math.round(here.X / CELL) * CELL - reach, -LAYERS * CELL, math.round(here.Z / CELL) * CELL - reach)
	local count = reach * 2 / CELL
	local materials, filled = {}, {}
	for x = 1, count do
		materials[x], filled[x] = {}, {}
		for y = 1, LAYERS do
			materials[x][y], filled[x][y] = table.create(count, Material.Air), table.create(count, 0)
		end
		for z = 1, count do
			local at = corner + Vector3.new(x - 0.5, 0, z - 0.5) * CELL
			local away = Vector3.new(at.X - here.X, 0, at.Z - here.Z)
			local seen = middle:PointToObjectSpace(at)
			local edge = radius + 3.5 * math.noise(at.X / 17, at.Z / 17, seed)
			local inside = edge - away.Magnitude
			if seen.Z > 0 then
				inside = math.max(inside, math.min(9 - math.abs(seen.X), tongue - seen.Z))
			end
			if inside < -CELL then
				continue
			end
			-- Thin at the edge and thick in the middle, with a rough underside.
			local part = math.clamp(inside / radius, 0, 1)
			local deep = 5 + part ^ 0.7 * (8 + radius * 0.4) + 5 * math.noise(at.X / 11, at.Z / 11, seed + 5)
			local top = if isPath(island, seen.X, seen.Z) then Material.Pavement else Material.Grass
			for y = 1, LAYERS do
				local under = (LAYERS - y) * CELL -- from the surface to the top of this layer
				filled[x][y][z] = math.min(
					math.clamp(inside / CELL + 0.5, 0, 1),
					math.clamp((deep - under) / CELL, 0, 1)
				) * (if y == LAYERS then HALF else 1)
				materials[x][y][z] = if y == LAYERS
					then top
					elseif y == LAYERS - 1 then Material.Ground
					elseif y == LAYERS - 3 then Material.Sandstone
					else Material.Rock
			end
		end
	end
	local size = Vector3.new(count, LAYERS, count) * CELL
	workspace.Terrain:WriteVoxels(Region3.new(corner, corner + size), CELL, materials, filled)
end

local function bridge(map, island)
	local gap = island.gap or Layout.GAP
	local made = Bridge()
	-- 16 studs of it are the way over. It reaches a little into both sides.
	made:ScaleTo((SPAN + 7) / 16)
	made:PivotTo(Layout.middle(island) * CFrame.new(0, -0.6, island.radius + gap - SPAN / 2))
	made.Parent = map
end

-- Round clouds below everything, so nobody sees where the world ends.
local function clouds(map)
	local luck, home = Random.new(3), Instance.new("Model")
	home.Name = "Clouds"
	for index = 1, 54 do
		local angle, away = index * 2.4, 60 + math.sqrt(index / 54) * 330
		local place = CFrame.new(math.cos(angle) * away, luck:NextNumber(-64, -50), math.sin(angle) * away)
		for puff = 1, 3 do
			local wide = luck:NextNumber(48, 84) * (if puff == 1 then 1.2 else 0.8)
			local at = place * CFrame.new((puff - 2) * 30, luck:NextNumber(-3, 4), luck:NextNumber(-18, 18))
			Build.part(
				home,
				"Egg",
				Vector3.new(wide, wide * 0.34, wide * 0.8),
				at,
				Color3.fromRGB(250, 252, 255),
				{ CastShadow = false }
			)
		end
	end
	home.Parent = map
end

function Islands.build(map)
	for name, color in COLORS do
		workspace.Terrain:SetMaterialColor(Material[name], color)
	end
	raise({ radius = Layout.PLAZA, gap = 0, rows = { { far = 34, base = 5, spread = 180 } } }, CFrame.new(), 1)
	raise(Layout.start, Layout.middle(Layout.start), 2)
	bridge(map, Layout.start)
	for index, name in Layout.order do
		local island = Layout.areas[name]
		raise(island, Layout.middle(island), 10 * index + 0.5)
		bridge(map, island)
	end
	clouds(map)
end

return Islands
