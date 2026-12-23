--!nonstrict
-- How much of what a new player sees is plain parts, and how much is a made model (a mesh). Runs on the player's side.
-- Ground, paths and roads are left out: plain parts are right for those. Walls in the way are not counted for, so what
-- stands behind a house counts too.
local Players = game:GetService("Players")

local camera = workspace.CurrentCamera
local FAR, MOST = 300, 0.02 -- studs; the most one part may weigh, so a hill cannot outvote everything else

local bodies = {}
for _, player in Players:GetPlayers() do
	if player.Character then
		table.insert(bodies, player.Character)
	end
end

local function skipped(part)
	if part.Transparency > 0.9 or part:IsA("Terrain") then
		return true
	end
	for _, body in bodies do
		if part:IsDescendantOf(body) then
			return true
		end
	end
	local size = part.Size
	return size.Y <= 1.5 and math.max(size.X, size.Z) >= 4 -- ground
end

local function isMade(part)
	local mesh = part:FindFirstChildOfClass("SpecialMesh")
	return part:IsA("MeshPart") or mesh ~= nil and mesh.MeshId ~= ""
end

local plain, made, parts, heavy = 0, 0, 0, {}
for _, part in workspace:GetDescendants() do
	if not part:IsA("BasePart") or skipped(part) then
		continue
	end
	local point, onScreen = camera:WorldToViewportPoint(part.Position)
	if not onScreen or point.Z > FAR then
		continue
	end
	local sides = { part.Size.X, part.Size.Y, part.Size.Z }
	table.sort(sides)
	local weight = math.min(sides[3] * sides[2] / math.max(point.Z, 1) ^ 2, MOST)
	parts += 1
	if isMade(part) then
		made += weight
	else
		plain += weight
		local top = part
		while top.Parent ~= workspace and top.Parent.Name ~= "Map" do
			top = top.Parent
		end
		heavy[top.Name] = (heavy[top.Name] or 0) + weight
	end
end

local names = {}
for name in heavy do
	table.insert(names, name)
end
table.sort(names, function(a, b)
	return heavy[a] > heavy[b]
end)
while #names > 6 do
	table.remove(names)
end
return game:GetService("HttpService"):JSONEncode({ plain = plain, made = made, parts = parts, names = names })
