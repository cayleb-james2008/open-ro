--!strict
-- AnimeUiKit: Sleek Obsidian Glass UI Kit (< 260 lines, --!strict).
-- Paired fonts, 1.5px luminous hairline rims, TweenService springs,
-- auto-framed studio-lit ViewportFrame (65-75% fill), and Trove/Fusion lifecycle.

local ReplicatedStorage = game:GetService("ReplicatedStorage")
local RunService = game:GetService("RunService")
local TweenService = game:GetService("TweenService")

export type TroveHandle = {
	Add: <T>(self: TroveHandle, item: T) -> T,
	Connect: (self: TroveHandle, sig: RBXScriptSignal, fn: (...any) -> ()) -> RBXScriptConnection,
	Clean: (self: TroveHandle) -> (),
}
export type Dict = { [string]: any }

local AnimeUiKit = {}
AnimeUiKit.Fonts = { Display = Enum.Font.GothamBold, Body = Enum.Font.SourceSans, Mono = Enum.Font.RobotoMono }
local C = {
	ObsidianTop = Color3.fromRGB(16, 20, 30),
	ObsidianBottom = Color3.fromRGB(9, 11, 18),
	Ink = Color3.fromRGB(248, 250, 252),
	InkMuted = Color3.fromRGB(178, 188, 206),
	RimPrimary = Color3.fromRGB(112, 232, 255),
	RimSecondary = Color3.fromRGB(148, 163, 184),
	Accent = Color3.fromRGB(88, 247, 3),
	AccentInk = Color3.fromRGB(11, 20, 0),
}
AnimeUiKit.Colors = C
AnimeUiKit.SanctumPalettes = {
	glassTransparency = 0.10, -- 90% opacity glass over blurred SanctumBackdrop
	Dark = {
		surface = Color3.fromRGB(16, 20, 30),
		surfaceAlt = Color3.fromRGB(22, 26, 40),
		goldTrim = Color3.fromRGB(250, 204, 21),
		crimsonAccent = Color3.fromRGB(225, 29, 72),
		ink = Color3.fromRGB(248, 250, 252),
	},
	Light = { -- Washi Parchment & Vermilion Gold (#67 Settings-only toggle)
		surface = Color3.fromRGB(244, 239, 229),
		surfaceAlt = Color3.fromRGB(233, 226, 212),
		goldTrim = Color3.fromRGB(194, 134, 24),
		crimsonAccent = Color3.fromRGB(190, 24, 58),
		ink = Color3.fromRGB(24, 24, 32),
	},
}
AnimeUiKit.RarityColors = {
	Common = Color3.fromRGB(185, 192, 204),
	Uncommon = Color3.fromRGB(55, 231, 103),
	Rare = Color3.fromRGB(62, 129, 237),
	Epic = Color3.fromRGB(195, 86, 224),
	Legendary = Color3.fromRGB(251, 204, 72),
	Mythic = Color3.fromRGB(249, 1, 7),
	Keystone = Color3.fromRGB(250, 204, 21),
	CursedEvent = Color3.fromRGB(220, 38, 127),
}

function AnimeUiKit.AttachCornerFiligree(parent: GuiObject, filigreeAssetId: string, color: Color3?)
	local col = color or AnimeUiKit.SanctumPalettes.Dark.goldTrim
	for idx, pos in ipairs({
		UDim2.fromOffset(3, 3),
		UDim2.new(1, -17, 0, 3),
	}) do
		local cornerImg = Instance.new("ImageLabel")
		cornerImg.Name = "CornerFiligree_" .. tostring(idx)
		cornerImg.BackgroundTransparency = 1
		cornerImg.Size = UDim2.fromOffset(14, 14)
		cornerImg.Position = pos
		cornerImg.Image = filigreeAssetId
		cornerImg.ImageColor3 = col
		cornerImg.ImageTransparency = 0.25
		cornerImg.Rotation = if idx == 2 then 90 else 0
		cornerImg.ZIndex = parent.ZIndex + 1
		cornerImg.Parent = parent
	end
end

local function pkg(name: string): any
	local pkgs = ReplicatedStorage:FindFirstChild("Packages")
	local mod = if pkgs then pkgs:FindFirstChild(name) else nil
	if mod and mod:IsA("ModuleScript") then
		local ok, res = pcall(require, mod)
		if ok then
			return res
		end
		warn("AnimeUiKit: optional package " .. name .. " failed to load: " .. tostring(res))
	end
	return nil
end

local function add(c: string, p: Instance): any
	local i = Instance.new(c)
	i.Parent = p
	return i
end

local function addCorner(p: Instance, px: number)
	add("UICorner", p).CornerRadius = UDim.new(0, px)
end

function AnimeUiKit.CreateTrove(): TroveHandle
	local mod = pkg("Trove")
	if type(mod) == "table" and type(mod.new) == "function" then
		return mod.new() :: TroveHandle
	end
	local items: { any }, handle = {}, {} :: TroveHandle
	function handle:Add<T>(item: T): T
		table.insert(items, item)
		return item
	end
	function handle:Connect(sig: RBXScriptSignal, fn: (...any) -> ()): RBXScriptConnection
		return self:Add(sig:Connect(fn))
	end
	function handle:Clean()
		while #items > 0 do
			local obj = table.remove(items)
			if typeof(obj) == "RBXScriptConnection" then
				obj:Disconnect()
			elseif typeof(obj) == "Instance" or (type(obj) == "table" and type(obj.Destroy) == "function") then
				obj:Destroy()
			elseif type(obj) == "function" then
				obj()
			end
		end
	end
	return handle
end

function AnimeUiKit.ApplyGlass(target: GuiObject, options: Dict?)
	local opts = options or {} :: Dict
	local r = (opts.cornerRadius or 14) :: number
	target.BackgroundColor3, target.BackgroundTransparency, target.BorderSizePixel =
		Color3.new(1, 1, 1), (opts.transparency or 0.08) :: number, 0
	addCorner(target, r)
	local bg = Instance.new("UIGradient")
	bg.Rotation, bg.Color, bg.Parent = 90, ColorSequence.new(C.ObsidianTop, C.ObsidianBottom), target
	local st = Instance.new("UIStroke")
	st.Thickness, st.ApplyStrokeMode, st.Transparency, st.Color, st.Parent =
		opts.strokeThickness or 1.5, Enum.ApplyStrokeMode.Border, 0.22, Color3.new(1, 1, 1), target
	local rg = Instance.new("UIGradient")
	rg.Rotation, rg.Color, rg.Parent =
		35, ColorSequence.new(opts.rimColor or C.RimPrimary, opts.rimSecondary or C.RimSecondary), st
	if opts.shadow ~= false then
		local sh = Instance.new("Frame")
		sh.Name, sh.BackgroundColor3, sh.BackgroundTransparency, sh.BorderSizePixel =
			"SoftShadow", Color3.new(0, 0, 0), 0.45, 0
		sh.Size, sh.Position, sh.ZIndex, sh.Parent =
			UDim2.new(1, 4, 1, 4), UDim2.fromOffset(-2, 4), math.max(0, target.ZIndex - 1), target
		addCorner(sh, r + 2)
	end
end

function AnimeUiKit.AttachSpringFeedback(btn: GuiButton, trove: TroveHandle?)
	local t, sc = trove or AnimeUiKit.CreateTrove(), btn:FindFirstChildOfClass("UIScale") or add("UIScale", btn)
	local hi, pi, hov =
		TweenInfo.new(0.12, Enum.EasingStyle.Quad, Enum.EasingDirection.Out),
		TweenInfo.new(0.10, Enum.EasingStyle.Back, Enum.EasingDirection.Out),
		false
	local function go(g: number, i: TweenInfo)
		TweenService:Create(sc, i, { Scale = g }):Play()
	end
	t:Connect(btn.MouseEnter, function()
		hov = true
		go(1.03, hi)
	end)
	t:Connect(btn.MouseLeave, function()
		hov = false
		go(1, hi)
	end)
	t:Connect(btn.MouseButton1Down, function()
		go(0.95, pi)
	end)
	t:Connect(btn.MouseButton1Up, function()
		go(if hov then 1.03 else 1, pi)
	end)
end

function AnimeUiKit.BindValue(source: any, applyFn: (any) -> (), trove: TroveHandle?): () -> ()
	local fusion = if type(source) == "table" then pkg("Fusion") else nil
	if type(fusion) == "table" and type(fusion.Observer) == "function" then
		applyFn(fusion.peek(source))
		local off = fusion.Observer(source):onChange(function()
			applyFn(fusion.peek(source))
		end)
		return if trove then trove:Add(off) else off
	elseif typeof(source) == "Instance" and source:IsA("ValueBase") then
		applyFn((source :: any).Value)
		local conn = source.Changed:Connect(applyFn)
		if trove then
			trove:Add(conn)
		end
		return function()
			conn:Disconnect()
		end
	end
	applyFn(source)
	return function() end
end

function AnimeUiKit.CreateGlassPanel(opts: Dict)
	local trove, hasTitle = AnimeUiKit.CreateTrove(), type(opts.title) == "string"
	local root = Instance.new(if opts.useCanvasGroup then "CanvasGroup" else "Frame") :: GuiObject
	root.Name, root.Size, root.Position, root.AnchorPoint =
		opts.name or "ObsidianPanel",
		opts.size or UDim2.fromOffset(420, 300),
		opts.position or UDim2.fromScale(0.5, 0.5),
		opts.anchorPoint or Vector2.new(0.5, 0.5)
	AnimeUiKit.ApplyGlass(root, opts)
	local p, pad = UDim.new(0, 16), add("UIPadding", root) :: UIPadding
	pad.PaddingTop, pad.PaddingBottom, pad.PaddingLeft, pad.PaddingRight = p, p, p, p
	if hasTitle then
		local h = add("TextLabel", root)
		h.Name, h.BackgroundTransparency, h.Size, h.Font, h.TextSize =
			"Header", 1, UDim2.new(1, 0, 0, 28), AnimeUiKit.Fonts.Display, 20
		h.TextXAlignment, h.TextColor3, h.TextStrokeTransparency, h.Text =
			Enum.TextXAlignment.Left, C.Ink, 0.55, string.upper(opts.title)
	end
	local content = add("Frame", root)
	content.Name, content.BackgroundTransparency = "Content", 1
	content.Size, content.Position =
		if hasTitle then UDim2.new(1, 0, 1, -36) else UDim2.fromScale(1, 1),
		if hasTitle then UDim2.fromOffset(0, 36) else UDim2.new()
	root.Parent = opts.parent
	return { Root = trove:Add(root), Content = content, Trove = trove }
end

function AnimeUiKit.CreateButton(opts: Dict)
	local trove, btn = AnimeUiKit.CreateTrove(), Instance.new("TextButton")
	btn.Name, btn.AutoButtonColor, btn.Size, btn.Position =
		opts.name or "GlassButton", false, opts.size or UDim2.fromOffset(168, 48), opts.position or UDim2.new()
	btn.Font, btn.TextSize, btn.Text = AnimeUiKit.Fonts.Display, 18, opts.text or "CONFIRM"
	if opts.accent then
		btn.BackgroundColor3, btn.TextColor3 = C.Accent, C.AccentInk
		addCorner(btn, 12)
		local st = add("UIStroke", btn)
		st.Thickness, st.Color = 1.5, Color3.fromRGB(220, 255, 190)
	else
		AnimeUiKit.ApplyGlass(btn, { cornerRadius = 12, strokeThickness = 1.5, shadow = true })
		btn.TextColor3, btn.TextStrokeTransparency = C.Ink, 0.55
	end
	AnimeUiKit.AttachSpringFeedback(btn, trove)
	if opts.onClick then
		trove:Connect(btn.MouseButton1Click, opts.onClick)
	end
	btn.Parent = opts.parent
	return { Button = trove:Add(btn), Trove = trove }
end

function AnimeUiKit.CreateStudioViewport(opts: Dict)
	local trove, rarity =
		AnimeUiKit.CreateTrove(), AnimeUiKit.RarityColors[opts.rarity or "Common"] or AnimeUiKit.RarityColors.Common
	local fill, fov = math.clamp(opts.targetFill or 0.70, 0.65, 0.75), (opts.fov or 34) :: number
	local holder = Instance.new("Frame")
	holder.Name, holder.BackgroundTransparency, holder.Size =
		"StudioViewportHolder", 1, opts.size or UDim2.fromScale(1, 1)
	local sb = add("Frame", holder)
	sb.Name, sb.Size, sb.Position, sb.AnchorPoint =
		"RaritySunburst", UDim2.fromScale(0.92, 0.92), UDim2.fromScale(0.5, 0.5), Vector2.new(0.5, 0.5)
	sb.BackgroundColor3, sb.BackgroundTransparency = rarity, 0.68
	addCorner(sb, 999)
	add("UIGradient", sb).Transparency = NumberSequence.new(0.15, 1)
	local vp = add("ViewportFrame", holder) :: ViewportFrame
	vp.Name, vp.Size, vp.BackgroundTransparency = "StudioViewport", UDim2.fromScale(1, 1), 1
	vp.Ambient, vp.LightColor, vp.LightDirection =
		Color3.fromRGB(205, 215, 235), Color3.fromRGB(255, 246, 224), Vector3.new(-1, -1.2, -0.8)
	local clone = (opts.subject :: Instance):Clone()
	clone.Parent = add("WorldModel", vp)
	local size = Vector3.new(2, 2, 2)
	if clone:IsA("Model") then
		clone:PivotTo(CFrame.new())
		local _, bs = clone:GetBoundingBox()
		size = bs
	elseif clone:IsA("BasePart") then
		clone.CFrame, size = CFrame.new(), clone.Size
	end
	local dist = (math.max(size.X, size.Y, 0.1) * 0.5 / (fill * math.tan(math.rad(fov * 0.5)))) + size.Z * 0.5
	local cam, angle = add("Camera", vp) :: Camera, 0
	cam.FieldOfView = fov
	local function updateCam()
		cam.CFrame = CFrame.lookAt(
			Vector3.new(math.sin(angle) * 0.8 + 0.35, 0.28, math.cos(angle) * 0.8 + 0.55).Unit * dist,
			Vector3.zero
		)
	end
	updateCam()
	vp.CurrentCamera = cam
	if (opts.spinSpeed or 0) ~= 0 then
		trove:Connect(RunService.RenderStepped, function(dt: number)
			angle += dt * (opts.spinSpeed :: number)
			updateCam()
		end)
	end
	holder.Parent = opts.parent
	return { Holder = trove:Add(holder), Viewport = vp, Camera = cam, Trove = trove }
end

return AnimeUiKit
