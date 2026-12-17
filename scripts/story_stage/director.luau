-- Client: plays a storyboard of staged Studio shots (capture build only).
-- DATA is JSON { cast = { ... }, shots = { ... }, lead = 0.5 }.
-- Supports Roblox R6 FacePlate expressions, Motor6D poses, real textured card/item decals,
-- optional CapStage props, lighting, camera easing/shake/follow, and HUD suppression (CapGuard).
local Http = game:GetService("HttpService")
local RS = game:GetService("RunService")
local Rep = game:GetService("ReplicatedStorage")
local Lighting = game:GetService("Lighting")
local P = game.Players.LocalPlayer
local DATA = Http:JSONDecode([==[__DATA__]==])

local old = workspace:FindFirstChild("CapActors")
if old then
	old:Destroy()
end
local scene = Instance.new("Folder")
scene.Name = "CapActors"
scene.Parent = workspace
local stage = Rep:WaitForChild("CapStage")

local function v(a)
	return Vector3.new(a[1], a[2], a[3])
end

---------------------------------------------------------------- faces
local function dot(parent, x, y, w, h, color, round, z, stroke)
	local f = Instance.new("Frame")
	f.AnchorPoint = Vector2.new(0.5, 0.5)
	f.Position = UDim2.fromOffset(x, y)
	f.Size = UDim2.fromOffset(w, h)
	f.BackgroundColor3 = color
	f.BorderSizePixel = 0
	f.ZIndex = z or 1
	if round then
		local c = Instance.new("UICorner")
		c.CornerRadius = UDim.new(round, 0)
		c.Parent = f
	end
	if stroke then
		local s = Instance.new("UIStroke")
		s.Thickness = stroke
		s.Color = Color3.fromRGB(20, 16, 20)
		s.Parent = f
	end
	f.Parent = parent
	return f
end

local INK = Color3.fromRGB(22, 18, 22)
local WHITE = Color3.new(1, 1, 1)

local function mouthCurve(gui, cx, cy, halfw, depth, thick)
	for i = -8, 8 do
		local t = i / 8
		dot(gui, cx + t * halfw, cy + depth * (1 - t * t), thick, thick, INK, 0.5)
	end
end

local function face(model, expr)
	local plate = model:FindFirstChild("FacePlate")
	if not plate then
		return
	end
	local gui = plate:FindFirstChildOfClass("SurfaceGui")
	if gui then
		if gui.Name == expr then
			return
		end
		gui:Destroy()
	end
	gui = Instance.new("SurfaceGui")
	gui.Name = expr
	gui.Face = Enum.NormalId.Front
	gui.CanvasSize = Vector2.new(200, 200)
	gui.LightInfluence = 0.35
	gui.ZIndexBehavior = Enum.ZIndexBehavior.Sibling
	gui.Parent = plate
	local function eye(x, w, h)
		dot(gui, x, 82, w, h, INK, 0.5)
		dot(gui, x + w * 0.18, 82 - h * 0.22, w * 0.3, h * 0.25, WHITE, 0.5, 2)
	end
	local function wide(x)
		dot(gui, x, 80, 56, 58, WHITE, 0.5, 1, 6)
		dot(gui, x, 82, 17, 19, INK, 0.5, 2)
	end
	local function brow(x, rot, y)
		local b = dot(gui, x, y or 44, 38, 9, INK, 0.5)
		b.Rotation = rot
	end
	if expr == "smile" then
		eye(68, 22, 32)
		eye(132, 22, 32)
		mouthCurve(gui, 100, 132, 34, 18, 10)
	elseif expr == "happy" then
		eye(68, 22, 32)
		eye(132, 22, 32)
		dot(gui, 100, 146, 62, 40, INK, 0.45)
		dot(gui, 100, 134, 52, 12, WHITE, 0.3, 2)
		dot(gui, 100, 156, 34, 14, Color3.fromRGB(230, 90, 100), 0.5, 2)
	elseif expr == "neutral" then
		eye(68, 20, 28)
		eye(132, 20, 28)
		dot(gui, 100, 142, 40, 9, INK, 0.5)
	elseif expr == "sad" then
		eye(68, 20, 26)
		eye(132, 20, 26)
		brow(68, -18)
		brow(132, 18)
		mouthCurve(gui, 100, 152, 28, -14, 10)
	elseif expr == "scared" then
		wide(64)
		wide(136)
		brow(64, -14, 36)
		brow(136, 14, 36)
		dot(gui, 100, 150, 24, 30, INK, 0.5)
	elseif expr == "shock" then
		wide(62)
		wide(138)
		dot(gui, 100, 154, 40, 48, INK, 0.5)
		dot(gui, 100, 166, 22, 14, Color3.fromRGB(210, 70, 80), 0.5, 2)
	elseif expr == "determined" then
		eye(68, 22, 26)
		eye(132, 22, 26)
		brow(68, 20, 56)
		brow(132, -20, 56)
		dot(gui, 102, 142, 44, 10, INK, 0.5)
	elseif expr == "grin" then
		dot(gui, 68, 84, 30, 12, INK, 0.5)
		dot(gui, 132, 84, 30, 12, INK, 0.5)
		brow(68, 22, 62)
		brow(132, -22, 62)
		dot(gui, 100, 146, 104, 40, INK, 0.5)
		dot(gui, 100, 136, 88, 12, WHITE, 0.2, 2)
		for i = -2, 2 do
			dot(gui, 100 + i * 18, 136, 3, 12, INK, 0, 3)
		end
	elseif expr == "serious" then
		dot(gui, 68, 84, 24, 16, INK, 0.5)
		dot(gui, 132, 84, 24, 16, INK, 0.5)
		brow(68, 8, 62)
		brow(132, -8, 62)
		dot(gui, 100, 144, 36, 8, INK, 0.5)
	end
end

---------------------------------------------------------------- actors
local actors = {}
local function actor(name)
	if actors[name] then
		return actors[name]
	end
	local template = stage:FindFirstChild(name)
	if not template then
		return nil
	end
	local m = template:Clone()
	m.Parent = scene
	local rec = { model = m, name = name }
	local root = m:FindFirstChild("HumanoidRootPart")
	if root then
		local cf, size = m:GetBoundingBox()
		rec.lift = root.Position.Y - (cf.Position.Y - size.Y / 2)
		local hum = m:FindFirstChildOfClass("Humanoid")
		rec.animator = hum and (hum:FindFirstChildOfClass("Animator") or Instance.new("Animator", hum))
		local torso = m:FindFirstChild("Torso")
		rec.joints = {}
		for _, motor in torso and torso:GetChildren() or {} do
			if motor:IsA("Motor6D") then
				rec.joints[motor.Name] = { motor = motor, c0 = motor.C0 }
			end
		end
	else
		rec.lift = 0
		local pivot = m:GetPivot()
		local cf, size = m:GetBoundingBox()
		rec.parts, rec.height = {}, size.Y
		for _, p in m:GetDescendants() do
			if p:IsA("BasePart") then
				local rel = pivot:ToObjectSpace(p.CFrame)
				local entry = { p = p, rel = rel, h = (p.Position.Y - (cf.Position.Y - size.Y / 2)) / math.max(size.Y, 0.01) }
				if p.Material == Enum.Material.Neon and p.Color.R > 0.9 and p.Color.G > 0.8 and p.Color.B < 0.5 then
					entry.eye, entry.size0, entry.rel0, entry.color0 = true, p.Size, rel, p.Color
				end
				table.insert(rec.parts, entry)
			end
		end
	end
	rec.tracks = {}
	actors[name] = rec
	return rec
end

local ANIMS = { idle = 180435571, walk = 180426354, run = 180426354, cheer = 129423030, point = 128777973 }
local function play(rec, kind, speed)
	if not rec.animator then
		return
	end
	for key, track in rec.tracks do
		if key ~= kind and track.IsPlaying then
			track:Stop(0)
		end
	end
	if not kind or kind == "none" then
		return
	end
	local track = rec.tracks[kind]
	if not track then
		local anim = Instance.new("Animation")
		anim.AnimationId = "rbxassetid://" .. ANIMS[kind]
		track = rec.animator:LoadAnimation(anim)
		track.Priority = Enum.AnimationPriority.Action
		track.Looped = true
		rec.tracks[kind] = track
	end
	if not track.IsPlaying then
		track:Play(0)
	end
	track:AdjustSpeed(speed or (kind == "run" and 1.6 or 1))
end

local function arms(rec, pose)
	for _, key in { "Right Shoulder", "Left Shoulder" } do
		local j = rec.joints and rec.joints[key]
		if j then
			local side = key == "Right Shoulder" and 1 or -1
			local turn = 0
			if pose == "aim" and side == 1 then
				turn = 92
			elseif pose == "aim" then
				turn = 60
			elseif pose == "hold" then
				turn = 176
			elseif pose == "reach" then
				turn = side == 1 and 96 or 80
			elseif pose == "wave" and side == 1 then
				turn = 160
			end
			j.motor.C0 = j.c0 * CFrame.Angles(0, 0, math.rad(turn * side))
		end
	end
	local neck = rec.joints and rec.joints["Neck"]
	if neck then
		local tilt = (pose == "lookup") and -28 or (pose == "lookdown" and 22 or 0)
		neck.motor.C0 = neck.c0 * CFrame.Angles(math.rad(tilt), 0, 0)
	end
end

---------------------------------------------------------------- props
local props = {}

local function buildTexturedCardProp(spec)
	local sz = spec.size or { 2.2, 3.0, 0.14 }
	local col = Color3.fromRGB(unpack(spec.frame_color or { 245, 200, 76 }))
	local model = Instance.new("Model")
	local body = Instance.new("Part")
	body.Size = Vector3.new(sz[1], sz[2], sz[3])
	body.Color = col
	body.Material = Enum.Material.Metal
	body.Parent = model
	model.PrimaryPart = body
	for _, faceNormal in { Enum.NormalId.Front, Enum.NormalId.Back } do
		local img = faceNormal == Enum.NormalId.Front and spec.image or (spec.back_image or spec.image)
		if type(img) == "string" and img ~= "" then
			local gui = Instance.new("SurfaceGui")
			gui.Face = faceNormal
			gui.SizingMode = Enum.SurfaceGuiSizingMode.PixelsPerStud
			gui.PixelsPerStud = 120
			gui.LightInfluence = 0.25
			local label = Instance.new("ImageLabel")
			label.Size = UDim2.fromScale(0.9, 0.9)
			label.Position = UDim2.fromScale(0.05, 0.05)
			label.BackgroundColor3 = Color3.fromRGB(16, 20, 32)
			label.ScaleType = Enum.ScaleType.Crop
			label.Image = img
			label.Parent = gui
			gui.Parent = body
		end
	end
	return model
end

local function prop(name, spec)
	local rec = props[name]
	if rec then
		return rec
	end
	local model
	if spec.kind == "card" or spec.kind == "item" then
		if spec.stage_name and stage:FindFirstChild(spec.stage_name) then
			model = stage:FindFirstChild(spec.stage_name):Clone()
			if spec.scale then
				model:ScaleTo(spec.scale)
			end
		elseif spec.image then
			model = buildTexturedCardProp(spec)
		end
	elseif spec.kind == "stage_prop" or spec.kind == "actor" then
		local template = stage:FindFirstChild(spec.stage_name or spec.name)
		if template then
			model = template:Clone()
			if spec.scale then
				model:ScaleTo(spec.scale)
			end
		end
	elseif spec.kind == "gift" then
		model = Instance.new("Model")
		local s = spec.size or 2
		local color = Color3.fromRGB(unpack(spec.color or { 214, 46, 56 }))
		local ribbon = Color3.fromRGB(unpack(spec.ribbon or { 255, 206, 70 }))
		for i, piece in {
			{ Vector3.new(s, s, s), Vector3.zero, color },
			{ Vector3.new(s + 0.06, s + 0.06, s * 0.2), Vector3.zero, ribbon },
			{ Vector3.new(s * 0.2, s + 0.06, s + 0.06), Vector3.zero, ribbon },
			{ Vector3.new(s * 0.55, s * 0.25, s * 0.35), Vector3.new(0, s * 0.6, 0), ribbon },
		} do
			local part = Instance.new("Part")
			part.Size, part.Color = piece[1], piece[3]
			part.CFrame = CFrame.new(piece[2])
			part.Parent = model
			if i == 1 then
				model.PrimaryPart = part
			end
		end
	elseif spec.kind == "bolt" or spec.kind == "flash" then
		model = Instance.new("Model")
		local part = Instance.new("Part")
		part.Shape = spec.kind == "flash" and Enum.PartType.Ball or Enum.PartType.Block
		part.Size = spec.kind == "flash" and Vector3.new(1, 1, 1) * (spec.size or 2.4) or Vector3.new(0.35, 0.35, spec.size or 5)
		part.Color = Color3.fromRGB(unpack(spec.color or { 255, 226, 120 }))
		part.Material = Enum.Material.Neon
		part.Parent = model
		model.PrimaryPart = part
		local light = Instance.new("PointLight")
		light.Color, light.Range, light.Brightness = part.Color, 18, 2
		light.Parent = part
	elseif spec.kind == "burst" then
		model = Instance.new("Model")
		local core = Instance.new("Part")
		core.Size, core.Transparency = Vector3.new(0.2, 0.2, 0.2), 1
		core.Parent = model
		model.PrimaryPart = core
		local colors = spec.colors or { { 255, 214, 70 }, { 255, 255, 255 }, { 90, 220, 255 }, { 255, 90, 180 } }
		for i = 1, spec.count or 36 do
			local part = Instance.new("Part")
			part.Size = Vector3.new(1, 1, 1) * (spec.size or 0.45)
			part.Color = Color3.fromRGB(unpack(colors[(i - 1) % #colors + 1]))
			part.Material = Enum.Material.Neon
			part.Name = "Spark"
			part.Parent = model
		end
	elseif spec.kind == "crown" then
		model = Instance.new("Model")
		local gold, red = Color3.fromRGB(255, 204, 48), Color3.fromRGB(220, 40, 60)
		local s = spec.size or 1
		local function add(size, at, color)
			local part = Instance.new("Part")
			part.Size, part.CFrame, part.Color = size * s, CFrame.new(at * s), color
			part.Parent = model
			return part
		end
		model.PrimaryPart = add(Vector3.new(1.6, 0.45, 1.6), Vector3.new(0, 0.22, 0), gold)
		for _, c in { { -0.65, -0.65 }, { 0.65, -0.65 }, { -0.65, 0.65 }, { 0.65, 0.65 }, { 0, -0.65 }, { 0, 0.65 } } do
			add(Vector3.new(0.3, 0.55, 0.3), Vector3.new(c[1], 0.7, c[2]), gold)
		end
		add(Vector3.new(0.3, 0.3, 0.1), Vector3.new(0, 0.22, -0.82), red)
	elseif spec.kind == "cane" then
		model = Instance.new("Model")
		for i = 0, 7 do
			local part = Instance.new("Part")
			part.Size = Vector3.new(0.3, 0.3, 0.3)
			part.Color = i % 2 == 0 and Color3.fromRGB(220, 30, 40) or WHITE
			local y = i < 6 and i * 0.28 or 6 * 0.28 - (i - 6) * 0.14
			local x = i < 6 and 0 or (i - 5) * 0.26
			part.CFrame = CFrame.new(x, y, 0)
			part.Parent = model
			if i == 0 then
				model.PrimaryPart = part
			end
		end
	end
	if not model then
		return nil
	end
	for _, part in model:GetDescendants() do
		if part:IsA("BasePart") then
			part.Anchored, part.CanCollide = true, false
		end
		if part:IsA("BillboardGui") then
			part.Enabled = false
		end
	end
	model.Parent = scene
	rec = { model = model }
	props[name] = rec
	return rec
end

local function hideAll()
	for _, rec in actors do
		rec.model:PivotTo(CFrame.new(0, -400, 0))
	end
	for _, rec in props do
		rec.model:PivotTo(CFrame.new(0, -400, 0))
	end
end

---------------------------------------------------------------- lighting
local function light(kind)
	if kind == "night" then
		Lighting.ClockTime, Lighting.Brightness = 0.3, 2.2
		Lighting.OutdoorAmbient = Color3.fromRGB(148, 162, 214)
	elseif kind == "sunrise" then
		Lighting.ClockTime, Lighting.Brightness = 7.2, 2.4
		Lighting.OutdoorAmbient = Color3.fromRGB(190, 170, 180)
	elseif kind == "dusk" then
		Lighting.ClockTime, Lighting.Brightness = 16.9, 2.1
		Lighting.OutdoorAmbient = Color3.fromRGB(150, 156, 200)
	else
		Lighting.ClockTime, Lighting.Brightness = 13.4, 2.4
		Lighting.OutdoorAmbient = Color3.fromRGB(158, 164, 184)
	end
end

---------------------------------------------------------------- follow a target folder cleanly
local function nearestTarget(followPath, near)
	if type(followPath) ~= "table" then
		return nil
	end
	local cur = workspace
	for _, seg in followPath do
		cur = cur and cur:FindFirstChild(seg)
		if not cur then
			return nil
		end
	end
	local best, gap = nil, math.huge
	for _, m in cur:GetChildren() do
		if m.PrimaryPart then
			local d = (m.PrimaryPart.Position - near).Magnitude
			if d < gap then
				best, gap = m, d
			end
		end
	end
	return best
end

---------------------------------------------------------------- timeline
local log = workspace:FindFirstChild("CapLog")
local function mark(text)
	if not log then
		return
	end
	local n = 1
	while log:GetAttribute("e" .. n) do
		n += 1
	end
	log:SetAttribute("e" .. n, string.format("%.3f %s", DateTime.now().UnixTimestampMillis / 1000, text))
end

local function ease(x, kind)
	if kind == "out" then
		return 1 - (1 - x) ^ 3
	end
	if kind == "in" then
		return x ^ 3
	end
	if kind == "linear" then
		return x
	end
	return x < 0.5 and 4 * x ^ 3 or 1 - (-2 * x + 2) ^ 3 / 2
end

local function lookCF(at, target)
	local flat = Vector3.new(target.X, at.Y, target.Z)
	if (flat - at).Magnitude < 0.01 then
		flat = at + Vector3.new(0, 0, -1)
	end
	return CFrame.lookAt(at, flat)
end

local function actorPos(name)
	local rec = actors[name]
	return rec and rec.model:GetPivot().Position
end

local follow = nil
local function enter(shot)
	hideAll()
	for name, a in shot.actors or {} do
		local rec = actor(name)
		if rec then
			face(rec.model, a.face or "neutral")
			play(rec, a.anim or "idle", a.speed)
			arms(rec, a.pose)
			for _, e in rec.parts or {} do
				if e.eye then
					if a.soft then
						e.p.Size = Vector3.new(e.size0.X * 0.62, e.size0.Y * 0.7, e.size0.Z)
						e.rel = e.rel0 * CFrame.new(0, -e.size0.Y * 0.2, 0)
						e.p.Color = Color3.fromRGB(255, 238, 190)
					else
						e.p.Size, e.rel, e.p.Color = e.size0, e.rel0, e.color0
					end
				end
			end
		end
	end
	for name, spec in shot.props or {} do
		prop(name, spec)
	end
	if shot.light then
		light(shot.light)
	end
	if shot.area then
		P:SetAttribute("Area", shot.area == "none" and nil or shot.area)
	end
	follow = nil
	if shot.cam and shot.cam.follow_path then
		follow = nearestTarget(shot.cam.follow_path, v(shot.cam.near or { 0, 0, 0 }))
	end
	mark("cue " .. shot.cue)
end

local function frame(shot, x)
	for name, a in shot.actors or {} do
		local rec = actors[name]
		if rec then
			local from, to = v(a.p), v(a.to or a.p)
			local at = from:Lerp(to, ease(x, a.ease or "linear"))
			if a.bob then
				at += Vector3.new(0, math.abs(math.sin(os.clock() * 9)) * a.bob, 0)
			end
			local look
			if type(a.look) == "string" then
				look = actorPos(a.look) or workspace.CurrentCamera.CFrame.Position
				if a.look == "cam" then
					look = workspace.CurrentCamera.CFrame.Position
				end
			elseif a.look then
				look = v(a.look)
			else
				look = at + (to - from).Unit * 5
				if (to - from).Magnitude < 0.01 then
					look = at + Vector3.new(0, 0, -5)
				end
			end
			local lift = rec.lift
			rec.model:PivotTo(lookCF(at + Vector3.new(0, lift, 0), look + Vector3.new(0, lift, 0)))
			if a.wiggle and rec.parts then
				local pivot = rec.model:GetPivot()
				local t = os.clock()
				for _, e in rec.parts do
					local low = math.max(0, 0.45 - e.h)
					local sway = low * rec.height * 0.09
					local off = CFrame.new(
						math.sin(t * 2.3 + e.rel.X * 0.35) * sway,
						math.sin(t * 3.1 + e.rel.Z * 0.4) * sway * 0.35,
						math.cos(t * 1.9 + e.rel.X * 0.3) * sway
					)
					local breathe = math.sin(t * 1.6) * rec.height * 0.008 * math.max(0, e.h - 0.45)
					e.p.CFrame = pivot * off * CFrame.new(0, breathe, 0) * e.rel
				end
			end
			-- Attach a textured held card/item from CapStage onto Right Arm.
			if a.held_prop then
				local arm = rec.model:FindFirstChild("Right Arm")
				local g = prop(name .. "_held_" .. tostring(a.held_prop), {
					kind = "stage_prop",
					stage_name = tostring(a.held_prop),
					scale = a.heldScale or 0.75,
				})
				if arm and g then
					local hand = arm.CFrame * CFrame.new(0, -0.95, -0.2)
					g.model:PivotTo(hand * CFrame.Angles(0, math.pi, 0))
				end
			end
		end
	end
	for name, spec in shot.props or {} do
		local rec = props[name]
		if rec and spec.p then
			local at = v(spec.p):Lerp(v(spec.to or spec.p), ease(x, spec.ease or "inout"))
			local turn = CFrame.Angles(math.rad(spec.tilt or 0), math.rad((spec.yaw or 0) + (spec.spin or 0) * x), math.rad(spec.roll or 0))
			if spec.tap then
				at += Vector3.new(0, 0, math.abs(math.sin(x * math.pi * spec.tap)) * 1.1)
			end
			rec.model:PivotTo(CFrame.new(at) * turn)
			if spec.kind == "flash" and spec.decay then
				local part = rec.model.PrimaryPart
				local k = math.max(0, 1 - x * 3)
				part.Size = Vector3.new(1, 1, 1) * math.max(0.05, (spec.size or 2.4) * k)
				part.Transparency = k <= 0 and 1 or 0
				local l = part:FindFirstChildOfClass("PointLight")
				if l then
					l.Brightness = 3 * k
				end
			end
			if spec.kind == "burst" then
				local i = 0
				for _, part in rec.model:GetChildren() do
					if part.Name == "Spark" then
						i += 1
						local yaw, tilt = i * 2.39996, math.asin(((i * 0.618) % 1) * 2 - 1)
						local dir = Vector3.new(math.cos(yaw) * math.cos(tilt), math.sin(tilt), math.sin(yaw) * math.cos(tilt))
						local reach = (spec.reach or 7) * (1 - (1 - math.min(1, x * 1.6)) ^ 2) * (0.6 + (i % 5) * 0.1)
						part.CFrame = CFrame.new(at + dir * reach + Vector3.new(0, -4 * x * x, 0)) * CFrame.Angles(x * 7 + i, i, x * 5)
						part.Size = Vector3.new(1, 1, 1) * (spec.size or 0.45) * math.max(0.05, 1 - x * 0.8)
					end
				end
			end
		end
	end
	local cam = workspace.CurrentCamera
	local c = shot.cam
	local k = ease(x, c.ease or "inout")
	local p = v(c.p):Lerp(v(c.p2 or c.p), k)
	local l = v(c.l):Lerp(v(c.l2 or c.l), k)
	if follow and follow.Parent and follow.PrimaryPart then
		local target = follow.PrimaryPart.Position
		l = target + v(c.l)
		p = target + v(c.p):Lerp(v(c.p2 or c.p), k)
	end
	if c.shake then
		p += Vector3.new(math.noise(os.clock() * 17, 0.3), math.noise(0.7, os.clock() * 17), 0) * c.shake
	end
	cam.CameraType = Enum.CameraType.Scriptable
	cam.FieldOfView = (c.f or 50) + ((c.f2 or c.f or 50) - (c.f or 50)) * k
	cam.CFrame = CFrame.lookAt(p, l)
end

pcall(function()
	RS:UnbindFromRenderStep("CapDirector")
end)
pcall(function()
	RS:UnbindFromRenderStep("CapGuard")
end)
-- Keep every ScreenGui and CoreGui disabled so zero HUD leaks into story captures.
RS:BindToRenderStep("CapGuard", Enum.RenderPriority.Last.Value, function()
	for _, g in P.PlayerGui:GetChildren() do
		if g:IsA("ScreenGui") and g.Enabled then
			g.Enabled = false
		end
	end
end)
pcall(function()
	game:GetService("StarterGui"):SetCoreGuiEnabled(Enum.CoreGuiType.All, false)
end)
for name in DATA.cast or {} do
	actor(name)
end
hideAll()

local shots = DATA.shots or {}
local T0 = os.clock() + (DATA.lead or 0.5)
local index, shotStart = 0, T0
RS:BindToRenderStep("CapDirector", Enum.RenderPriority.Camera.Value + 20, function()
	local now = os.clock()
	if now < T0 then
		if index == 0 and shots[1] then
			workspace.CurrentCamera.CameraType = Enum.CameraType.Scriptable
		end
		return
	end
	if index == 0 or now >= shotStart + shots[index].dur then
		shotStart = index == 0 and now or (shotStart + shots[index].dur)
		index += 1
		if index > #shots then
			RS:UnbindFromRenderStep("CapDirector")
			mark("director_end")
			return
		end
		enter(shots[index])
	end
	frame(shots[index], math.clamp((now - shotStart) / shots[index].dur, 0, 1))
end)
return "director " .. #shots
