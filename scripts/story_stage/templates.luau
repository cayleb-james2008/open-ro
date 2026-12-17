-- Server: builds the story cast into ReplicatedStorage.CapStage (capture build only).
-- Uses real Roblox R6 HumanoidDescription rigs + FacePlate + optional game actors/textured props.
-- Parameterized via optional JSON __CONFIG__ (zero game-specific hardcoded paths).
local Http = game:GetService("HttpService")
local Players = game:GetService("Players")
local Rep = game:GetService("ReplicatedStorage")
local SSS = game:GetService("ServerScriptService")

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

local stage = Rep:FindFirstChild("CapStage") or Instance.new("Folder")
stage.Name = "CapStage"
stage.Parent = Rep
stage:ClearAllChildren()

local function rgb(t, fallback)
	local src = type(t) == "table" and t or fallback
	return Color3.fromRGB(src[1], src[2], src[3])
end

local DEFAULT_SKIN = CFG.default_skin or { 255, 204, 153 }
-- Blocky R6 Roblox characters using catalog HairAccessory / HatAccessory IDs.
local DEFAULT_CAST = {
	hero = { hair = "376524487", torso = { 196, 40, 48 }, arms = { 196, 40, 48 }, legs = { 36, 46, 84 }, scarf = { 248, 248, 250 } },
	friend = { hair = "3814456274", torso = { 40, 130, 84 }, arms = { 40, 130, 84 }, legs = { 50, 56, 80 }, scarf = { 226, 56, 60 } },
	newcomer = { hair = "13655562", torso = { 34, 34, 40 }, arms = { 34, 34, 40 }, legs = { 22, 22, 28 } },
}
local cast = CFG.cast or DEFAULT_CAST

for name, spec in cast do
	local d = Instance.new("HumanoidDescription")
	d.HatAccessory = spec.hat or ""
	d.HairAccessory = spec.hair or ""
	d.Face = tonumber(spec.face_id) or 0
	d.HeadColor = rgb(spec.skin, DEFAULT_SKIN)
	d.LeftArmColor = rgb(spec.arms, spec.torso)
	d.RightArmColor = rgb(spec.arms, spec.torso)
	d.TorsoColor = rgb(spec.torso, { 64, 72, 92 })
	d.LeftLegColor = rgb(spec.legs, { 34, 38, 52 })
	d.RightLegColor = rgb(spec.legs, { 34, 38, 52 })
	local ok, m = pcall(function()
		return Players:CreateHumanoidModelFromDescriptionAsync(d, Enum.HumanoidRigType.R6)
	end)
	if not ok then
		d.HatAccessory, d.HairAccessory = "", ""
		m = Players:CreateHumanoidModelFromDescriptionAsync(d, Enum.HumanoidRigType.R6)
	end
	m.Name = name
	local head = m:FindFirstChild("Head")
	local decal = head and head:FindFirstChild("face")
	if decal and spec.keep_catalog_face ~= true then
		decal:Destroy()
	end
	-- Flat transparent plate just in front of the head for expressive Frame-drawn faces.
	if head and spec.keep_catalog_face ~= true then
		local plate = Instance.new("Part")
		plate.Name = "FacePlate"
		plate.Size = Vector3.new(1.2, 1.2, 0.05)
		plate.Transparency = 1
		plate.CanCollide, plate.CanQuery, plate.CanTouch, plate.Massless = false, false, false, true
		plate.CFrame = head.CFrame * CFrame.new(0, 0, -0.645)
		local weld = Instance.new("WeldConstraint")
		weld.Part0, weld.Part1 = head, plate
		weld.Parent = plate
		plate.Parent = m
	end
	if spec.scarf then
		local torso = m:FindFirstChild("Torso")
		if torso then
			for _, piece in {
				{ Vector3.new(2.14, 0.34, 1.14), CFrame.new(0, 0.92, 0) },
				{ Vector3.new(0.44, 1.0, 0.16), CFrame.new(0.42, 0.34, -0.6) },
			} do
				local p = Instance.new("Part")
				p.Size, p.Color, p.Material = piece[1], rgb(spec.scarf, { 248, 248, 250 }), Enum.Material.Fabric
				p.CanCollide, p.CanQuery, p.CanTouch, p.Massless = false, false, false, true
				p.CFrame = torso.CFrame * piece[2]
				local w = Instance.new("WeldConstraint")
				w.Part0, w.Part1 = torso, p
				w.Parent = p
				p.Parent = m
			end
		end
	end
	local hum = m:FindFirstChildOfClass("Humanoid")
	if hum then
		hum.DisplayDistanceType = Enum.HumanoidDisplayDistanceType.None
	end
	if m:FindFirstChild("HumanoidRootPart") then
		m.HumanoidRootPart.Anchored = true
	end
	if spec.scale then
		m:ScaleTo(spec.scale)
	end
	m.Parent = stage
end

-- Optional game actor loader: pass actor_module = "Server.MyActorBuilder" and
-- actors = { { name = "boss_id", scale = 32, fn = "build" }, ... }.
local function resolveModule(dotPath)
	if type(dotPath) ~= "string" or dotPath == "" then
		return nil
	end
	local roots = { SSS, Rep }
	for _, root in roots do
		local cur = root
		local found = true
		for seg in string.gmatch(dotPath, "[^%.]+") do
			cur = cur and cur:FindFirstChild(seg)
			if not cur then
				found = false
				break
			end
		end
		if found and cur and cur:IsA("ModuleScript") then
			local ok, mod = pcall(require, cur)
			if ok then
				return mod
			end
		end
	end
	return nil
end

local actorMod = resolveModule(CFG.actor_module)
if actorMod and type(CFG.actors) == "table" then
	for _, spec in CFG.actors do
		local name = type(spec) == "table" and spec.name or tostring(spec)
		local scale = type(spec) == "table" and (spec.scale or 5) or 5
		local fnName = type(spec) == "table" and (spec.fn or "build") or "build"
		local builder = type(actorMod) == "table" and actorMod[fnName] or actorMod
		if type(builder) == "function" then
			local ok, m = pcall(builder, name, scale)
			if ok and typeof(m) == "Instance" then
				m.Name = name
				m.Parent = stage
			end
		end
	end
end

-- Optional textured card / item props so cards/items NEVER render as blank white planes.
-- Pass cards = { { name = "card_hero", image = "rbxassetid://...", back_image = "...", frame_color = {255,206,70}, size = {2.2, 3.0, 0.14} } }.
local function buildTexturedCard(spec)
	local sz = spec.size or { 2.2, 3.0, 0.14 }
	local frameCol = rgb(spec.frame_color, { 245, 200, 76 })
	local m = Instance.new("Model")
	m.Name = spec.name
	local body = Instance.new("Part")
	body.Name = "Frame"
	body.Size = Vector3.new(sz[1], sz[2], sz[3])
	body.Color = frameCol
	body.Material = Enum.Material.Metal
	body.Anchored, body.CanCollide, body.CanQuery, body.CanTouch = true, false, false, false
	body.Parent = m
	m.PrimaryPart = body

	local function addFace(faceNormal, img)
		if type(img) ~= "string" or img == "" then
			return
		end
		local gui = Instance.new("SurfaceGui")
		gui.Face = faceNormal
		gui.SizingMode = Enum.SurfaceGuiSizingMode.PixelsPerStud
		gui.PixelsPerStud = 120
		gui.LightInfluence = 0.25
		local frame = Instance.new("Frame")
		frame.Size = UDim2.fromScale(0.9, 0.9)
		frame.Position = UDim2.fromScale(0.05, 0.05)
		frame.BackgroundColor3 = Color3.fromRGB(16, 20, 32)
		frame.BorderSizePixel = 0
		frame.Parent = gui
		local corner = Instance.new("UICorner")
		corner.CornerRadius = UDim.new(0.06, 0)
		corner.Parent = frame
		local label = Instance.new("ImageLabel")
		label.Size = UDim2.fromScale(1, 1)
		label.BackgroundTransparency = 1
		label.ScaleType = Enum.ScaleType.Crop
		label.Image = img
		label.Parent = frame
		gui.Parent = body
	end

	addFace(Enum.NormalId.Front, spec.image)
	addFace(Enum.NormalId.Back, spec.back_image or spec.image)
	return m
end

for _, cardSpec in CFG.cards or {} do
	if type(cardSpec) == "table" and cardSpec.name and cardSpec.image then
		buildTexturedCard(cardSpec).Parent = stage
	end
end

-- Optional seasonal Santa hats for named stage actors: CFG.hat_actors = { "actor1", ... }.
local function santaHat(model)
	local cf, size = model:GetBoundingBox()
	local top = cf.Position + Vector3.new(0, size.Y / 2, 0)
	local w = math.min(size.X, size.Z)
	local red, white = Color3.fromRGB(214, 36, 46), Color3.fromRGB(246, 246, 250)
	local function add(sx, sy, sz, ox, oy, color)
		local p = Instance.new("Part")
		p.Anchored, p.CanCollide, p.CanQuery, p.CanTouch = true, false, false, false
		p.Material = Enum.Material.SmoothPlastic
		p.Size = Vector3.new(sx, sy, sz)
		p.CFrame = CFrame.new(top + Vector3.new(ox, oy, 0))
		p.Color = color
		p.Parent = model
	end
	local u = w * 0.16
	add(u * 4.4, u * 0.9, u * 4.4, 0, u * 0.3, white)
	add(u * 3.6, u * 1.0, u * 3.6, u * 0.1, u * 1.2, red)
	add(u * 2.6, u * 1.0, u * 2.6, u * 0.5, u * 2.1, red)
	add(u * 1.6, u * 0.9, u * 1.6, u * 1.2, u * 2.8, red)
	add(u * 1.2, u * 1.2, u * 1.2, u * 2.2, u * 2.8, white)
end

for _, name in CFG.hat_actors or {} do
	local m = stage:FindFirstChild(name)
	if m then
		santaHat(m)
	end
end

local names = {}
for _, child in stage:GetChildren() do
	table.insert(names, child.Name)
end
return table.concat(names, ",")
