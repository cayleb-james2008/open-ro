-- Client: builds the story town (isolated from the live gameplay map) and a bedroom interior.
-- Parameterized via optional JSON __CONFIG__ (origin, room_origin, snow, strip_names).
local Http = game:GetService("HttpService")
local Lighting = game:GetService("Lighting")

local function decodeConfig()
	local raw = [==[__CONFIG__]==]
	if raw == "__CON" .. "FIG__" or raw == "" then
		return {}
	end
	local ok, decoded = pcall(function()
		return Http:JSONDecode(raw)
	end)
	return (ok and type(decoded) == "table") and decoded or {}
end

local CFG = decodeConfig()
local function vec(t, fallback)
	local a = type(t) == "table" and t or fallback
	return Vector3.new(a[1], a[2], a[3])
end

local O = vec(CFG.origin, { -600, 0, -3000 })
local ROOM = vec(CFG.room_origin, { -600, 0, -3500 })
local WITH_SNOW = CFG.snow ~= false

local old = workspace:FindFirstChild("CapTown")
if old then
	old:Destroy()
end
local town = Instance.new("Folder")
town.Name = "CapTown"
town.Parent = workspace

local rgb = Color3.fromRGB
local SNOW = WITH_SNOW and rgb(233, 240, 250) or rgb(118, 174, 96)
local WHITE = rgb(244, 244, 248)

local function part(parent, size, cf, color, mat, shape)
	local p = Instance.new("Part")
	p.Anchored, p.CanCollide, p.CanQuery, p.CanTouch = true, false, false, false
	p.TopSurface, p.BottomSurface = Enum.SurfaceType.Smooth, Enum.SurfaceType.Smooth
	if shape then
		p.Shape = shape
	end
	p.Size, p.CFrame, p.Color = size, cf, color
	p.Material = mat or Enum.Material.SmoothPlastic
	p.Parent = parent
	return p
end

local function wedge(parent, size, cf, color)
	local p = Instance.new("WedgePart")
	p.Anchored, p.CanCollide, p.CanQuery, p.CanTouch = true, false, false, false
	p.Size, p.CFrame, p.Color = size, cf, color
	p.Material = Enum.Material.SmoothPlastic
	p.Parent = parent
	return p
end

local function at(x, y, z)
	return CFrame.new(O + Vector3.new(x, y, z))
end

local function glow(parent, size, cf, color, range, bright)
	local p = part(parent, size, cf, color, Enum.Material.Neon)
	p.CastShadow = false
	if range then
		local l = Instance.new("PointLight")
		l.Color, l.Range, l.Brightness, l.Shadows = color, range, bright or 1, false
		l.Parent = p
	end
	return p
end

local BULBS = { rgb(255, 72, 82), rgb(80, 220, 120), rgb(255, 204, 70), rgb(90, 170, 255) }

-- ground, road, sidewalks ------------------------------------------------------------
part(town, Vector3.new(900, 4, 900), at(0, -2, 0), SNOW)
part(town, Vector3.new(300, 0.3, 22), at(0, 0.05, 0), rgb(96, 102, 116))
for x = -140, 140, 14 do
	part(town, Vector3.new(7, 0.1, 0.7), at(x, 0.24, 0), WHITE)
end
for _, side in { -1, 1 } do
	part(town, Vector3.new(300, 0.6, 7), at(0, 0.2, side * 14.6), rgb(190, 193, 204))
	part(town, Vector3.new(300, 0.8, 0.9), at(0, 0.3, side * 11.3), rgb(214, 218, 230))
	for x = -148, 148, 4 do
		part(town, Vector3.new(0.15, 0.05, 7), at(x, 0.52, side * 14.6), rgb(168, 170, 182))
	end
	for _, o in { 12.9, 16.3 } do
		part(town, Vector3.new(300, 0.05, 0.12), at(0, 0.52, side * o), rgb(168, 170, 182))
	end
	if WITH_SNOW then
		for x = -146, 146, 11 do
			part(town, Vector3.new(5 + (x % 3), 1.1, 1.6), at(x + (side * 3), 0.55, side * 10.4), SNOW)
		end
	end
end

-- picket fence -------------------------------------------------------------------------
local HOUSE_X = { -72, -44, -16, 12, 40, 68 }
local function nearDoor(x)
	for _, hx in HOUSE_X do
		if math.abs(x - hx) < 3.2 then
			return true
		end
	end
	return false
end
for _, side in { -1, 1 } do
	local z = side * 20
	for i = 0, 190 do
		local x = -133 + i * 1.4
		if not nearDoor(x) then
			part(town, Vector3.new(0.5, 2.3, 0.25), at(x, 1.15, z), WHITE)
			part(town, Vector3.new(0.55, 0.25, 0.3), at(x, 2.4, z), WITH_SNOW and rgb(226, 238, 252) or WHITE)
		end
	end
	local edges = { -133.5 }
	for _, hx in HOUSE_X do
		table.insert(edges, hx - 3.2)
		table.insert(edges, hx + 3.2)
	end
	table.insert(edges, 133.5)
	for i = 1, #edges, 2 do
		local a, b = edges[i], edges[i + 1]
		for _, y in { 0.8, 1.75 } do
			part(town, Vector3.new(b - a, 0.22, 0.2), at((a + b) / 2, y, z + side * 0.18), WHITE)
		end
	end
end

-- houses -----------------------------------------------------------------------------
local STYLES = {
	{ wall = rgb(96, 146, 206), roof = rgb(40, 62, 112) },
	{ wall = rgb(238, 232, 224), roof = rgb(178, 42, 48) },
	{ wall = rgb(240, 196, 92), roof = rgb(122, 72, 42) },
	{ wall = rgb(126, 196, 162), roof = rgb(42, 108, 92) },
	{ wall = rgb(196, 72, 66), roof = rgb(92, 36, 36) },
	{ wall = rgb(168, 148, 214), roof = rgb(86, 62, 138) },
}
local function house(hx, side, style)
	local g = Instance.new("Model")
	g.Name = "House"
	local base = at(hx, 0, side * 37)
	if side < 0 then
		base = base * CFrame.Angles(0, math.pi, 0)
	end
	local function L(x, y, z)
		return base * CFrame.new(x, y, z)
	end
	local W, D, H = 20, 16, 11
	part(g, Vector3.new(W, H, D), L(0, H / 2, 0), style.wall)
	part(g, Vector3.new(W + 0.5, 1.1, D + 0.5), L(0, 0.55, 0), style.roof)
	for _, cx in { -W / 2, W / 2 } do
		part(g, Vector3.new(0.7, H, 0.7), L(cx, H / 2, -D / 2), WHITE)
	end
	part(g, Vector3.new(W + 0.3, 0.6, 0.4), L(0, H - 0.3, -D / 2 - 0.05), WHITE)
	-- door, wreath, step
	part(g, Vector3.new(4.4, 7, 0.3), L(0, 3.5, -D / 2 - 0.08), WHITE)
	part(g, Vector3.new(3.6, 6.4, 0.3), L(0, 3.2, -D / 2 - 0.2), style.roof)
	part(g, Vector3.new(0.35, 0.35, 0.3), L(1.2, 3.1, -D / 2 - 0.42), rgb(255, 204, 70))
	for i = 0, 7 do
		local a = i / 8 * math.pi * 2
		part(g, Vector3.new(0.55, 0.55, 0.3), L(math.cos(a) * 0.85, 4.9 + math.sin(a) * 0.85, -D / 2 - 0.45), rgb(46, 130, 70))
	end
	part(g, Vector3.new(0.8, 0.45, 0.35), L(0, 4.05, -D / 2 - 0.5), rgb(220, 40, 50))
	part(g, Vector3.new(6.4, 0.6, 2.4), L(0, 0.3, -D / 2 - 1.2), rgb(200, 200, 212))
	-- windows
	for _, wx in { -5.9, 5.9 } do
		part(g, Vector3.new(4.8, 4.6, 0.25), L(wx, 5.6, -D / 2 - 0.1), WHITE)
		glow(g, Vector3.new(3.8, 3.6, 0.3), L(wx, 5.6, -D / 2 - 0.16), rgb(255, 214, 138))
		part(g, Vector3.new(0.25, 3.6, 0.35), L(wx, 5.6, -D / 2 - 0.2), WHITE)
		part(g, Vector3.new(3.8, 0.25, 0.35), L(wx, 5.6, -D / 2 - 0.2), WHITE)
		part(g, Vector3.new(5.2, 0.5, 0.9), L(wx, 3.2, -D / 2 - 0.4), WHITE)
		part(g, Vector3.new(4.4, 0.35, 0.8), L(wx, 3.6, -D / 2 - 0.45), SNOW)
	end
	for _, wx in { -10.1, 10.1 } do
		part(g, Vector3.new(0.25, 3.8, 3.8), L(wx, 5.6, 0), WHITE)
		glow(g, Vector3.new(0.3, 3, 3), L(wx * 1.008, 5.6, 0), rgb(255, 214, 138))
	end
	-- pitched roof
	local RH = 7
	wedge(g, Vector3.new(W + 2.4, RH, D / 2 + 1.2), L(0, H + RH / 2, -(D / 4 + 0.6)), style.roof)
	wedge(g, Vector3.new(W + 2.4, RH, D / 2 + 1.2), L(0, H + RH / 2, D / 4 + 0.6) * CFrame.Angles(0, math.pi, 0), style.roof)
	if WITH_SNOW then
		wedge(g, Vector3.new(W + 2.6, RH - 0.9, D / 2), L(0, H + 1.1 + (RH - 0.9) / 2, -D / 4), SNOW)
		wedge(g, Vector3.new(W + 2.6, RH - 0.9, D / 2), L(0, H + 1.1 + (RH - 0.9) / 2, D / 4) * CFrame.Angles(0, math.pi, 0), SNOW)
	end
	part(g, Vector3.new(2.4, 5, 2.4), L(6, H + 4.6, 3), rgb(150, 80, 66))
	if WITH_SNOW then
		part(g, Vector3.new(2.8, 0.7, 2.8), L(6, H + 7.4, 3), SNOW)
	end
	local n = 0
	for x = -W / 2 - 0.6, W / 2 + 0.6, 1.9 do
		n += 1
		glow(g, Vector3.new(0.45, 0.55, 0.45), L(x, H - 0.45, -D / 2 - 1.35), BULBS[n % 4 + 1])
		if WITH_SNOW then
			part(g, Vector3.new(0.25, 0.7 + (n % 3) * 0.35, 0.25), L(x + 0.9, H - 0.5, -D / 2 - 1.15), rgb(200, 232, 255))
		end
	end
	part(g, Vector3.new(4.6, 0.2, 9.4), L(0, 0.12, -D / 2 - 5), rgb(202, 204, 214))
	g.Parent = town
	return g
end
for i, hx in HOUSE_X do
	house(hx, 1, STYLES[(i - 1) % 6 + 1])
	house(hx, -1, STYLES[(i + 2) % 6 + 1])
end

-- trees, bushes ------------------------------------------------------------------------
local function pine(x, z, h)
	h = h or 1
	part(town, Vector3.new(1.3 * h, 3 * h, 1.3 * h), at(x, 1.5 * h, z), rgb(112, 76, 48))
	local y = 3 * h
	for i, w in { 7.4, 5.8, 4.2, 2.6 } do
		part(town, Vector3.new(w * h, 2.4 * h, w * h), at(x, y + 1.2 * h, z), i % 2 == 0 and rgb(48, 118, 82) or rgb(38, 102, 70))
		if WITH_SNOW then
			part(town, Vector3.new(w * h + 0.3, 0.45 * h, w * h + 0.3), at(x, y + 2.4 * h, z), SNOW)
		end
		y += 2.3 * h
	end
end
local function bush(x, z, d)
	part(town, Vector3.new(d, d, d), at(x, d * 0.34, z), rgb(52, 122, 80), nil, Enum.PartType.Ball)
	if WITH_SNOW then
		part(town, Vector3.new(d * 0.72, d * 0.72, d * 0.72), at(x, d * 0.6, z), SNOW, nil, Enum.PartType.Ball)
	end
end
for _, hx in HOUSE_X do
	for _, side in { -1, 1 } do
		bush(hx - 7.4, side * 26.6, 3)
		bush(hx + 7.4, side * 26.6, 2.4)
	end
end
for i, hx in { -86, -58, -30, -2, 26, 54, 82 } do
	pine(hx, 34 + (i % 2) * 4, 1.1)
	pine(hx, -34 - (i % 3) * 3, 1.2)
end
for i = 0, 22 do
	pine(-150 + i * 14 + (i % 3) * 3, 68 + (i % 4) * 7, 1.5 + (i % 2) * 0.3)
	pine(-145 + i * 14 + (i % 4) * 2, -72 - (i % 3) * 8, 1.6 + (i % 2) * 0.4)
end

-- street lamps and mailboxes ------------------------------------------------------------
for _, lx in { -58, -30, -2, 26, 54 } do
	for _, side in { -1, 1 } do
		local z = side * 17.8
		part(town, Vector3.new(0.55, 9.4, 0.55), at(lx, 4.7, z), rgb(34, 36, 44))
		part(town, Vector3.new(1.1, 0.35, 1.1), at(lx, 0.6, z), rgb(34, 36, 44))
		glow(town, Vector3.new(1.3, 1.5, 1.3), at(lx, 9.9, z), rgb(255, 226, 150))
		part(town, Vector3.new(1.9, 0.4, 1.9), at(lx, 10.85, z), rgb(34, 36, 44))
		if WITH_SNOW then
			part(town, Vector3.new(2.1, 0.3, 2.1), at(lx, 11.15, z), SNOW)
		end
	end
end
for i, hx in HOUSE_X do
	for _, side in { -1, 1 } do
		local x = hx + 4.6
		part(town, Vector3.new(0.3, 2.6, 0.3), at(x, 1.3, side * 18.9), rgb(90, 70, 56))
		part(town, Vector3.new(1.1, 1, 1.7), at(x, 3, side * 18.9), (i % 2 == 0) and rgb(210, 48, 54) or rgb(52, 110, 196))
		if WITH_SNOW then
			part(town, Vector3.new(1.2, 0.3, 1.8), at(x, 3.6, side * 18.9), SNOW)
		end
	end
end

-- presents and plaza centerpiece tree ---------------------------------------------------
local function present(x, z, s, color, ribbon, parent)
	local g = parent or town
	part(g, Vector3.new(s, s, s), at(x, s / 2, z), color)
	part(g, Vector3.new(s + 0.05, s + 0.05, s * 0.18), at(x, s / 2, z), ribbon)
	part(g, Vector3.new(s * 0.18, s + 0.05, s + 0.05), at(x, s / 2, z), ribbon)
	part(g, Vector3.new(s * 0.45, s * 0.22, s * 0.3), at(x, s + s * 0.1, z), ribbon)
end
local TX = 104
part(town, Vector3.new(3, 5, 3), at(TX, 2.5, 0), rgb(112, 76, 48))
local y = 5
for i, w in { 20, 17, 14, 11, 8, 5, 3 } do
	part(town, Vector3.new(w, 3.4, w), at(TX, y + 1.7, 0) * CFrame.Angles(0, (i % 2) * math.rad(45), 0), rgb(36, 112, 72))
	if WITH_SNOW then
		part(town, Vector3.new(w + 0.3, 0.4, w + 0.3), at(TX, y + 3.4, 0) * CFrame.Angles(0, (i % 2) * math.rad(45), 0), SNOW)
	end
	for k = 0, 5 do
		local a = k / 6 * math.pi * 2 + i
		glow(town, Vector3.new(0.9, 0.9, 0.9), at(TX + math.cos(a) * w * 0.52, y + 1.4, math.sin(a) * w * 0.52), BULBS[(k + i) % 4 + 1])
	end
	y += 3.3
end
glow(town, Vector3.new(3, 3, 0.8), at(TX, y + 1.6, 0) * CFrame.Angles(0, 0, math.rad(45)), rgb(255, 222, 80), 26, 1.4)
glow(town, Vector3.new(3, 3, 0.8), at(TX, y + 1.6, 0), rgb(255, 222, 80))
for i = 1, 14 do
	local a = i / 14 * math.pi * 2
	local c = BULBS[i % 4 + 1]
	present(TX + math.cos(a) * 13, math.sin(a) * 13, 2 + (i % 3) * 0.6, c, WHITE)
end
for i, hx in HOUSE_X do
	if i % 2 == 1 then
		present(hx + 3.4, 27.2, 1.8, rgb(44, 160, 90), rgb(255, 204, 70))
	end
	if i % 2 == 0 then
		present(hx - 3.6, -27.2, 1.6, rgb(214, 46, 56), rgb(244, 244, 248))
	end
end

-- hills ----------------------------------------------------------------------------------
for i = 0, 11 do
	local x = -330 + i * 60
	for _, side in { -1, 1 } do
		local d = 90 + (i * 37 % 70)
		local col = WITH_SNOW and ((i % 3 == 0) and rgb(160, 206, 180) or rgb(214, 232, 244)) or rgb(92, 146, 86)
		part(town, Vector3.new(d, d, d), at(x + side * 17, -d * 0.3, side * (170 + (i % 3) * 25)), col, nil, Enum.PartType.Ball)
	end
end
for _, x in { -320, 330 } do
	for k = 0, 4 do
		local d = 120 + k * 18
		part(town, Vector3.new(d, d, d), at(x, -d * 0.35, -160 + k * 80), WITH_SNOW and rgb(206, 226, 240) or rgb(86, 138, 82), nil, Enum.PartType.Ball)
	end
end

if WITH_SNOW then
	local sky = part(town, Vector3.new(220, 1, 90), at(0, 55, 0), WHITE)
	sky.Transparency = 1
	local flakes = Instance.new("ParticleEmitter")
	flakes.Rate, flakes.Lifetime, flakes.Speed = 90, NumberRange.new(9, 12), NumberRange.new(4, 6)
	flakes.Size = NumberSequence.new(0.28)
	flakes.EmissionDirection = Enum.NormalId.Bottom
	flakes.SpreadAngle = Vector2.new(20, 20)
	flakes.LightEmission, flakes.LightInfluence = 0.6, 0.4
	flakes.Color = ColorSequence.new(WHITE)
	flakes.Parent = sky
end

-- bedroom interior set -------------------------------------------------------------------
local room = Instance.new("Folder")
room.Name = "Room"
room.Parent = town
local function R(x, y, z)
	return CFrame.new(ROOM + Vector3.new(x, y, z))
end
part(room, Vector3.new(44, 1, 34), R(0, -0.5, 4), rgb(158, 108, 68))
for i = -10, 10 do
	part(room, Vector3.new(0.12, 0.05, 34), R(i * 2.1, 0.03, 4), rgb(128, 84, 52))
end
local WALL = rgb(92, 122, 170)
part(room, Vector3.new(21, 20, 1), R(-11.5, 10, -12), WALL)
part(room, Vector3.new(11, 20, 1), R(16.5, 10, -12), WALL)
part(room, Vector3.new(12, 4, 1), R(5, 2, -12), WALL)
part(room, Vector3.new(12, 6, 1), R(5, 17, -12), WALL)
for _, s in { -1, 1 } do
	part(room, Vector3.new(1, 20, 34), R(s * 22.5, 10, 4), rgb(104, 138, 184))
end
for x = -20, 20, 4 do
	if x + 1 < -2 or x + 1 > 13 then
		part(room, Vector3.new(1.4, 20, 0.1), R(x + 1, 10, -11.45), rgb(126, 162, 208))
	end
end
for _, f in { { 12.6, 0.8, 5, 4.1 }, { 12.6, 0.8, 5, 13.9 } } do
	part(room, Vector3.new(f[1], f[2], 1.4), R(f[3], f[4], -12), WHITE)
end
for _, x in { -1.1, 11.1 } do
	part(room, Vector3.new(0.8, 10, 1.4), R(x, 9, -12), WHITE)
end
part(room, Vector3.new(0.3, 9.6, 0.4), R(5, 9, -12), WHITE)
part(room, Vector3.new(11.6, 0.3, 0.4), R(5, 9, -12), WHITE)
part(room, Vector3.new(13.4, 0.5, 1.8), R(5, 3.9, -11.8), WHITE)
for _, x in { -2.6, 12.6 } do
	part(room, Vector3.new(2.4, 11.4, 0.6), R(x, 9.2, -11.2), rgb(206, 52, 60))
end
part(room, Vector3.new(17, 0.7, 1.2), R(5, 14.9, -11.2), rgb(206, 52, 60))
-- bed
part(room, Vector3.new(9, 1.6, 13), R(-15, 0.8, -4), rgb(108, 70, 44))
part(room, Vector3.new(8.4, 1, 12.4), R(-15, 2, -4), WHITE)
part(room, Vector3.new(8.6, 0.6, 8.4), R(-15, 2.7, -1.9), rgb(206, 52, 60))
part(room, Vector3.new(8.6, 0.62, 1.4), R(-15, 2.72, -4.2), WHITE)
part(room, Vector3.new(5, 1, 2.4), R(-15, 3, -8.6), rgb(226, 236, 250))
part(room, Vector3.new(9, 5, 0.8), R(-15, 3, -10.8), rgb(108, 70, 44))
-- rug, table, lamp, small tree, presents
part(room, Vector3.new(14, 0.12, 9), R(0, 0.08, 2), rgb(196, 60, 66))
part(room, Vector3.new(10, 0.14, 5), R(0, 0.1, 2), rgb(238, 232, 224))
part(room, Vector3.new(4, 0.5, 4), R(-8, 3, -9.4), rgb(140, 92, 56))
part(room, Vector3.new(0.6, 3, 0.6), R(-8, 1.5, -9.4), rgb(140, 92, 56))
part(room, Vector3.new(0.4, 1.6, 0.4), R(-8, 4, -9.4), rgb(60, 60, 70))
glow(room, Vector3.new(1.8, 1.4, 1.8), R(-8, 5.4, -9.4), rgb(255, 206, 130), 24, 0.7)
local ty = 1.2
part(room, Vector3.new(1, 2, 1), R(17.5, 1, -8), rgb(112, 76, 48))
for i, w in { 6, 4.8, 3.6, 2.4, 1.2 } do
	part(room, Vector3.new(w, 1.8, w), R(17.5, ty + 1.8 * i - 0.6, -8), rgb(36, 112, 72))
	for k = 0, 2 do
		glow(room, Vector3.new(0.4, 0.4, 0.4), R(17.5 + math.cos(k * 2.1 + i) * w * 0.55, ty + 1.8 * i - 0.6, -8 + math.sin(k * 2.1 + i) * w * 0.55), BULBS[(k + i) % 4 + 1])
	end
end
glow(room, Vector3.new(1, 1, 0.3), R(17.5, ty + 10, -8) * CFrame.Angles(0, 0, math.rad(45)), rgb(255, 222, 80))
for i = 0, 22 do
	local x = -20 + i * 1.8
	glow(room, Vector3.new(0.4, 0.5, 0.4), R(x, 17.6 + math.sin(i * 0.9) * 0.6, -11.2), BULBS[i % 4 + 1])
end
part(room, Vector3.new(2, 2, 2), R(14, 1, -6.5), rgb(44, 160, 90))
part(room, Vector3.new(2.05, 2.05, 0.4), R(14, 1, -6.5), rgb(255, 204, 70))
part(room, Vector3.new(1.5, 1.5, 1.5), R(19.6, 0.75, -4), rgb(214, 46, 56))
part(room, Vector3.new(1.55, 1.55, 0.3), R(19.6, 0.75, -4), WHITE)
local fill = part(room, Vector3.new(1, 1, 1), R(2, 14, 8), WHITE)
fill.Transparency = 1
local fl = Instance.new("PointLight")
fl.Color, fl.Range, fl.Brightness, fl.Shadows = rgb(255, 224, 196), 36, 0.6, false
fl.Parent = fill
part(room, Vector3.new(160, 2, 90), R(0, -1, -57), SNOW)
for i = -4, 4 do
	local x = i * 9 + 5
	part(room, Vector3.new(1.2, 3, 1.2), R(x, 1.5, -70), rgb(112, 76, 48))
	local yy = 3
	for _, w in { 7, 5.4, 3.8, 2.2 } do
		part(room, Vector3.new(w, 2.4, w), R(x, yy + 1.2, -70), rgb(38, 102, 70))
		if WITH_SNOW then
			part(room, Vector3.new(w + 0.3, 0.4, w + 0.3), R(x, yy + 2.4, -70), SNOW)
		end
		yy += 2.3
	end
end

for _, c in Lighting:GetChildren() do
	if c:IsA("BloomEffect") or c:IsA("SunRaysEffect") or c:IsA("BlurEffect") or c:IsA("DepthOfFieldEffect") then
		c.Enabled = false
	elseif c:IsA("ColorCorrectionEffect") then
		c.Saturation, c.Contrast, c.Brightness = 0.08, 0.06, 0
	elseif c:IsA("Atmosphere") then
		c.Density, c.Haze, c.Glare = 0.22, 0, 0
		c.Color, c.Decay = rgb(196, 220, 250), rgb(120, 160, 230)
	end
end
for _, targetName in CFG.strip_names or { "VfxWeather" } do
	local found = workspace:FindFirstChild(targetName, true)
	if found then
		found:Destroy()
	end
end
return "town " .. #town:GetDescendants() .. " parts"
