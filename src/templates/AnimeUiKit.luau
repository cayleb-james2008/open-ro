--!strict
-- AnimeUiKit: True Dark ACX Matte Obsidian UI Component Kit (--!strict).
-- Matte obsidian surfaces (#07080C..#181C26), 1.5px cool-slate #2D3240 hairline borders,
-- 10px corners, flat lipPx=0 bevels (zero glossy white bubble cap, zero corner filigree),
-- icon-prominent controls (30px button / 36px hero iconSlot/iconPopout, tight 4px LabelRow gap),
-- reclaimed Roblox topbar lane (IgnoreGuiInset = true, ScreenInsets = Enum.ScreenInsets.None,
-- X >= 166px safe left inset keeping 0..160x54 CoreGui corner clear),
-- smoked neon-rimmed HUD tiles, matte ACX windows with angled ribbon & unclipped corner [X],
-- zoomed 150px scrollable card lists, Day/Night icon switching, and twin-door Summon Gate
-- + Signature Character Pull Intro helper.

local ReplicatedStorage = game:GetService("ReplicatedStorage")
local RunService = game:GetService("RunService")
local TweenService = game:GetService("TweenService")

export type TroveHandle = {
	Add: <T>(self: TroveHandle, item: T) -> T,
	Connect: (self: TroveHandle, sig: RBXScriptSignal, fn: (...any) -> ()) -> RBXScriptConnection,
	Clean: (self: TroveHandle) -> (),
}
export type Dict = { [string]: any }
export type ThemeMode = "Dark" | "Light"
export type ActionVariant = "primary" | "success" | "danger" | "gold" | "neutral"
export type PullIntroKind = "cinematic" | "splash" | "slash" | "breach"

export type HudTileOptions = {
	name: string?,
	text: string?,
	icon: string?,
	hotkey: string?,
	badge: (string | number)?,
	badgeColor: Color3?,
	accentColor: Color3?,
	radialGlowAsset: string?,
	themeMode: ThemeMode?,
	iconDayMap: { [string]: string }?,
	size: UDim2?,
	position: UDim2?,
	anchorPoint: Vector2?,
	layoutOrder: number?,
	zIndex: number?,
	selected: boolean?,
	onClick: (() -> ())?,
	parent: Instance?,
}

export type HudScreenGuiOptions = {
	name: string?,
	displayOrder: number?,
	resetOnSpawn: boolean?,
	zIndexBehavior: Enum.ZIndexBehavior?,
	ignoreGuiInset: boolean?,
	screenInsets: Enum.ScreenInsets?,
	parent: Instance?,
}

export type TopbarLaneOptions = {
	topOffsetPx: number?,
	heightPx: number?,
	rightMarginPx: number?,
	leftClearancePx: number?,
	parentOffsetX: number?,
}

export type TopbarLaneRect = {
	position: UDim2,
	size: UDim2,
	safeLeftPx: number,
}

export type ActionButtonOptions = {
	name: string?,
	text: string?,
	variant: ActionVariant?,
	hero: boolean?,
	icon: string?,
	iconSlot: number?,
	iconPopout: number?,
	iconGapPx: number?,
	costPillText: string?,
	costPillIcon: string?,
	accentBarColor: Color3?,
	lipPx: number?,
	cornerRadius: number?,
	textSize: number?,
	disabled: boolean?,
	themeMode: ThemeMode?,
	iconDayMap: { [string]: string }?,
	size: UDim2?,
	position: UDim2?,
	anchorPoint: Vector2?,
	layoutOrder: number?,
	zIndex: number?,
	onClick: (() -> ())?,
	parent: Instance?,
}

export type AcxWindowOptions = {
	name: string?,
	title: string,
	icon: string?,
	accentColor: Color3?,
	radialGlowAsset: string?,
	themeMode: ThemeMode?,
	iconDayMap: { [string]: string }?,
	headerHeight: number?,
	size: UDim2?,
	position: UDim2?,
	anchorPoint: Vector2?,
	zIndex: number?,
	onClose: (() -> ())?,
	parent: Instance?,
}

export type ScrollableCardListOptions = {
	name: string?,
	columns: number?,
	cardHeight: number?,
	iconSize: number?,
	minBodyPx: number?,
	gapPx: number?,
	themeMode: ThemeMode?,
	iconDayMap: { [string]: string }?,
	size: UDim2?,
	position: UDim2?,
	parent: Instance?,
}

export type ScrollCardItemOptions = {
	name: string?,
	title: string,
	body: string?,
	tag: string?,
	levelText: string?,
	icon: string?,
	accentColor: Color3?,
	progressRatio: number?,
	ctaText: string?,
	ctaVariant: ActionVariant?,
	costPillText: string?,
	costPillIcon: string?,
	disabled: boolean?,
	layoutOrder: number?,
	onAction: (() -> ())?,
}

export type SignaturePullIntroSpec = {
	kind: PullIntroKind,
	callout: string,
	subtitle: string,
	accentColor: Color3?,
	cinematicFrames: { string }?,
	-- 4-6 bespoke Anime Sakuga Impact Frames (~45ms/frame, stark B&W ink fracture / whiteout rupture).
	-- Sloppy generic spinning radial speed-line overlays are strictly forbidden.
	impactFrames: { string }?,
	impactFrameMs: number?,
	splashAsset: string?,
	cutoutAsset: string?,
	portraitAsset: string?,
	durationSec: number?,
	onHitStop: (() -> ())?,
	onStageShake: ((trauma: number) -> ())?,
}

export type SakugaImpactOptions = {
	frameMs: number?,
	zIndex: number?,
	reducedMotion: boolean?,
	onHitStop: (() -> ())?,
	onStageShake: ((trauma: number) -> ())?,
	onComplete: (() -> ())?,
}

export type SummonGateOptions = {
	parent: Instance,
	rarityColor: Color3?,
	glowColor: Color3?,
	leftDoorAsset: string?,
	rightDoorAsset: string?,
	stageBackdropAsset: string?,
	rarityRank: number?,
	reducedMotion: boolean?,
	zIndex: number?,
	signatureIntro: SignaturePullIntroSpec?,
	onGateOpen: (() -> ())?,
	onRevealImpact: (() -> ())?,
	onComplete: (() -> ())?,
}

local AnimeUiKit = {}
-- Enum.Font values: assign them to `.Font`. Assigning one to `.FontFace` errors in play.
AnimeUiKit.Fonts = {
	Display = Enum.Font.GothamBold,
	Body = Enum.Font.SourceSans,
	Mono = Enum.Font.RobotoMono,
}

local C = {
	BgBase = Color3.fromRGB(7, 8, 12), -- #07080C
	Surface = Color3.fromRGB(12, 14, 20), -- #0C0E14
	SurfaceAlt = Color3.fromRGB(18, 21, 29), -- #12151D
	SurfaceElevated = Color3.fromRGB(24, 28, 38), -- #181C26
	WindowMatte = Color3.fromRGB(11, 12, 17), -- #0B0C11
	HudTileBg = Color3.fromRGB(11, 13, 19), -- #0B0D13
	HudTileSelected = Color3.fromRGB(18, 22, 32), -- #121620
	CostPillBg = Color3.fromRGB(12, 14, 20), -- #0C0E14
	ObsidianTop = Color3.fromRGB(18, 21, 29), -- #12151D
	ObsidianBottom = Color3.fromRGB(11, 12, 17), -- #0B0C11
	HairlineStroke = Color3.fromRGB(45, 50, 64), -- #2D3240
	InkStroke = Color3.fromRGB(5, 6, 8), -- #050608
	Ink = Color3.fromRGB(255, 255, 255), -- #FFFFFF
	InkSecondary = Color3.fromRGB(184, 192, 207), -- #B8C0CF
	InkMuted = Color3.fromRGB(136, 146, 166), -- #8892A6
	RimPrimary = Color3.fromRGB(56, 189, 248), -- #38BDF8
	RimSecondary = Color3.fromRGB(45, 50, 64), -- #2D3240
	Accent = Color3.fromRGB(91, 33, 182), -- #5B21B6 Royal Violet CTA
	AccentInk = Color3.fromRGB(255, 255, 255), -- #FFFFFF
	CtaPrimary = Color3.fromRGB(91, 33, 182), -- #5B21B6 Royal Violet
	CtaEmerald = Color3.fromRGB(21, 117, 57), -- #157539 Deep Saturated Emerald
	CtaCrimson = Color3.fromRGB(185, 28, 28), -- #B91C1C Deep Crimson
	CtaGold = Color3.fromRGB(170, 76, 8), -- #AA4C08 Burnished Amber-Gold
	CtaNeutral = Color3.fromRGB(23, 26, 35), -- #171A23 Matte Charcoal
	BurnishedGold = Color3.fromRGB(212, 161, 59), -- #D4A13B
	Danger = Color3.fromRGB(185, 28, 28), -- #B91C1C
}
AnimeUiKit.Colors = C

AnimeUiKit.Metrics = {
	CornerRadiusPx = 10,
	StrokeHairlinePx = 1.5,
	HudTileRimPx = 2.5,
	DepthLipPx = 0,
	MinBodyPx = 14,
	ButtonIconPx = 30,
	HeroIconPx = 36,
	IconToTextRatio = 1.75,
	IconTextGapPx = 4,
	CardIconPx = 56,
	ScrollableCardHeightPx = 150,
	MinHitPx = 44,
	UseRobloxTopbarLane = true,
	TopbarSafeLeftPx = 166,
	TopbarCoreGuiWidthPx = 160,
	TopbarCoreGuiHeightPx = 54,
	MaxFighterNameChars = 14,
}

AnimeUiKit.SanctumPalettes = {
	glassTransparency = 0.10, -- 90% opacity obsidian glass over blurred SanctumBackdrop
	Dark = {
		bgBase = Color3.fromRGB(7, 8, 12),
		surface = Color3.fromRGB(12, 14, 20),
		surfaceAlt = Color3.fromRGB(18, 21, 29),
		surfaceElevated = Color3.fromRGB(24, 28, 38),
		windowMatte = Color3.fromRGB(11, 12, 17),
		hairline = Color3.fromRGB(45, 50, 64),
		goldTrim = Color3.fromRGB(212, 161, 59),
		crimsonAccent = Color3.fromRGB(185, 28, 28),
		emeraldAccent = Color3.fromRGB(21, 117, 57),
		violetAccent = Color3.fromRGB(91, 33, 182),
		ink = Color3.fromRGB(255, 255, 255),
		inkMuted = Color3.fromRGB(184, 192, 207),
	},
	Light = { -- Crisp Alabaster Daylight (#67 Settings-only toggle)
		bgBase = Color3.fromRGB(236, 240, 246),
		surface = Color3.fromRGB(255, 255, 255),
		surfaceAlt = Color3.fromRGB(243, 245, 249),
		surfaceElevated = Color3.fromRGB(255, 255, 255),
		windowMatte = Color3.fromRGB(247, 249, 252),
		hairline = Color3.fromRGB(196, 204, 218),
		goldTrim = Color3.fromRGB(180, 122, 24),
		crimsonAccent = Color3.fromRGB(185, 28, 28),
		emeraldAccent = Color3.fromRGB(21, 117, 57),
		violetAccent = Color3.fromRGB(91, 33, 182),
		ink = Color3.fromRGB(15, 23, 42),
		inkMuted = Color3.fromRGB(64, 76, 98),
	},
}

AnimeUiKit.RarityColors = {
	Common = Color3.fromRGB(148, 163, 184),
	Uncommon = Color3.fromRGB(52, 211, 153),
	Rare = Color3.fromRGB(56, 189, 248),
	Epic = Color3.fromRGB(168, 85, 247),
	Legendary = Color3.fromRGB(244, 196, 78),
	Mythic = Color3.fromRGB(244, 63, 94),
	Celestial = Color3.fromRGB(103, 232, 249),
	Secret = Color3.fromRGB(244, 196, 78),
	Keystone = Color3.fromRGB(212, 161, 59),
	CursedEvent = Color3.fromRGB(220, 38, 127),
}

local registeredDayIcons: { [string]: string } = {}

function AnimeUiKit.RegisterIconPairs(nightToDay: { [string]: string })
	for nightUrl, dayUrl in pairs(nightToDay) do
		if type(nightUrl) == "string" and type(dayUrl) == "string" and nightUrl ~= "" and dayUrl ~= "" then
			registeredDayIcons[nightUrl] = dayUrl
		end
	end
end

-- Resolves matched Day-mode twin icons when themeMode == "Light", preserving Night icons in Dark mode.
function AnimeUiKit.ResolveThemedIcon(url: string?, themeMode: string?, dayMap: { [string]: string }?): string
	if type(url) ~= "string" or url == "" then
		return ""
	end
	if themeMode ~= "Light" then
		return url
	end
	if dayMap ~= nil and type(dayMap[url]) == "string" and dayMap[url] ~= "" then
		return dayMap[url]
	end
	local registered = registeredDayIcons[url]
	if registered ~= nil then
		return registered
	end
	if string.find(url, "/icons/", 1, true) ~= nil and string.find(url, "/icons_day/", 1, true) == nil then
		local replaced = string.gsub(url, "/icons/", "/icons_day/", 1)
		return replaced
	end
	return url
end

-- Creates a HUD ScreenGui reclaiming the Roblox topbar band by default (IgnoreGuiInset = true,
-- ScreenInsets = Enum.ScreenInsets.None). Pair top headers with GetTopbarSafeInset() so X >= 166px
-- keeps Roblox's 0..160x54 CoreGui corner completely unobstructed.
function AnimeUiKit.CreateHudScreenGui(opts: HudScreenGuiOptions?): ScreenGui
	local o: HudScreenGuiOptions = opts or ({} :: HudScreenGuiOptions)
	local gui = Instance.new("ScreenGui")
	gui.Name = o.name or "AnimeHudGui"
	gui.IgnoreGuiInset = if o.ignoreGuiInset ~= nil then o.ignoreGuiInset else true
	gui.ScreenInsets = o.screenInsets or Enum.ScreenInsets.None
	gui.ZIndexBehavior = o.zIndexBehavior or Enum.ZIndexBehavior.Sibling
	gui.ResetOnSpawn = if o.resetOnSpawn ~= nil then o.resetOnSpawn else false
	gui.DisplayOrder = o.displayOrder or 5
	if o.parent ~= nil then
		gui.Parent = o.parent
	end
	return gui
end

-- Computes a top-left safe inset rect inside the reclaimed Roblox topbar lane, keeping Roblox's
-- top-left 0..160x54 CoreGui buttons completely clear (safeLeftPx >= 166).
function AnimeUiKit.GetTopbarSafeInset(opts: TopbarLaneOptions?): TopbarLaneRect
	local o: TopbarLaneOptions = opts or ({} :: TopbarLaneOptions)
	local safeLeft = math.max(
		AnimeUiKit.Metrics.TopbarSafeLeftPx,
		o.leftClearancePx or AnimeUiKit.Metrics.TopbarSafeLeftPx
	)
	local parentOffsetX = o.parentOffsetX or 0
	local localLeft = math.max(0, safeLeft - parentOffsetX)
	local topY = o.topOffsetPx or 6
	local heightPx = o.heightPx or 44
	local rightMargin = o.rightMarginPx or 8
	return {
		position = UDim2.fromOffset(localLeft, topY),
		size = UDim2.new(1, -(localLeft + rightMargin), 0, heightPx),
		safeLeftPx = safeLeft,
	}
end

function AnimeUiKit.ApplyTopbarSafeInset(target: GuiObject, opts: TopbarLaneOptions?): TopbarLaneRect
	local rect = AnimeUiKit.GetTopbarSafeInset(opts)
	target.Position = rect.position
	target.Size = rect.size
	return rect
end

-- Computes default iconSlot, iconPopout (>= 28-36px, >= 1.75x label textSize), and tight 4px LabelRow gap.
function AnimeUiKit.ResolveIconMetrics(textSize: number, hero: boolean?): (number, number, number)
	local isHero = hero == true
	local baseSlot = if isHero then AnimeUiKit.Metrics.HeroIconPx else AnimeUiKit.Metrics.ButtonIconPx
	local ratioPx = math.round(math.max(AnimeUiKit.Metrics.MinBodyPx, textSize) * AnimeUiKit.Metrics.IconToTextRatio)
	local iconSlot = math.clamp(math.max(baseSlot, ratioPx), if isHero then 34 else 28, if isHero then 40 else 36)
	local iconPopout = math.clamp(iconSlot + 2, if isHero then 36 else 30, if isHero then 42 else 38)
	local iconGapPx = AnimeUiKit.Metrics.IconTextGapPx
	return iconSlot, iconPopout, iconGapPx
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

local function addCorner(p: Instance, px: number): UICorner
	local corner = add("UICorner", p) :: UICorner
	corner.CornerRadius = UDim.new(0, px)
	return corner
end

local function addStroke(p: Instance, color: Color3, thickness: number, mode: Enum.ApplyStrokeMode?): UIStroke
	local st = add("UIStroke", p) :: UIStroke
	st.Color = color
	st.Thickness = thickness
	st.Transparency = 0
	st.ApplyStrokeMode = mode or Enum.ApplyStrokeMode.Border
	return st
end

local function computeGradientPair(base: Color3): (Color3, Color3)
	local h, s, v = base:ToHSV()
	local topCol = Color3.fromHSV(h, math.clamp(s * 0.94, 0, 1), math.clamp(v * 1.10, 0, 1))
	local botCol = Color3.fromHSV(h, math.clamp(s * 1.04, 0, 1), math.clamp(v * 0.84, 0, 1))
	return topCol, botCol
end

local function resolveVariantFill(variant: ActionVariant, themeMode: ThemeMode?): (Color3, Color3)
	if variant == "success" then
		return C.CtaEmerald, C.Ink
	elseif variant == "danger" then
		return C.CtaCrimson, C.Ink
	elseif variant == "gold" then
		return C.CtaGold, C.Ink
	elseif variant == "neutral" then
		if themeMode == "Light" then
			return Color3.fromRGB(228, 233, 241), Color3.fromRGB(15, 23, 42)
		end
		return C.CtaNeutral, Color3.fromRGB(243, 246, 250)
	end
	return C.CtaPrimary, C.Ink
end

local function easeOutCubic(t: number): number
	local inv = 1 - math.clamp(t, 0, 1)
	return 1 - inv * inv * inv
end

local function easeInOutQuad(t: number): number
	local x = math.clamp(t, 0, 1)
	if x < 0.5 then
		return 2 * x * x
	end
	return 1 - ((-2 * x + 2) ^ 2) / 2
end

function AnimeUiKit.CreateTrove(): TroveHandle
	local mod = pkg("Trove")
	if type(mod) == "table" and type(mod.new) == "function" then
		return mod.new() :: TroveHandle
	end
	local items: { any } = {}
	local handle = {} :: TroveHandle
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

-- Applies True Dark ACX matte obsidian surface treatment: 10px corners, 1.5px #2D3240 hairline stroke,
-- subtle matte dark vertical gradient, and zero glossy white bubble cap.
function AnimeUiKit.ApplyGlass(target: GuiObject, options: Dict?)
	local opts = options or {} :: Dict
	local r = (opts.cornerRadius or AnimeUiKit.Metrics.CornerRadiusPx) :: number
	local isLight = opts.themeMode == "Light"
	target.BackgroundColor3 = Color3.new(1, 1, 1)
	target.BackgroundTransparency = (opts.transparency or 0.06) :: number
	target.BorderSizePixel = 0
	addCorner(target, r)

	local bg = Instance.new("UIGradient")
	bg.Rotation = 90
	bg.Color = if isLight
		then ColorSequence.new(Color3.fromRGB(255, 255, 255), Color3.fromRGB(243, 245, 249))
		else ColorSequence.new(C.ObsidianTop, C.ObsidianBottom)
	bg.Parent = target

	local strokeColor = if opts.rimColor
		then opts.rimColor :: Color3
		elseif isLight then AnimeUiKit.SanctumPalettes.Light.hairline
		else C.HairlineStroke
	local st = addStroke(target, strokeColor, (opts.strokeThickness or 1.5) :: number, Enum.ApplyStrokeMode.Border)
	st.Transparency = 0

	if opts.shadow == true then
		local sh = Instance.new("Frame")
		sh.Name = "SoftShadow"
		sh.Active = false
		sh.BackgroundColor3 = Color3.fromRGB(2, 3, 5)
		sh.BackgroundTransparency = 0.52
		sh.BorderSizePixel = 0
		sh.Size = UDim2.new(1, 2, 1, 4)
		sh.Position = UDim2.fromOffset(-1, 3)
		sh.ZIndex = math.max(0, target.ZIndex - 1)
		sh.Parent = target
		addCorner(sh, r + 1)
	end
end

function AnimeUiKit.AttachSpringFeedback(btn: GuiButton, trove: TroveHandle?)
	local t = trove or AnimeUiKit.CreateTrove()
	local sc = btn:FindFirstChildOfClass("UIScale") or add("UIScale", btn)
	local hi = TweenInfo.new(0.12, Enum.EasingStyle.Quad, Enum.EasingDirection.Out)
	local pi = TweenInfo.new(0.10, Enum.EasingStyle.Back, Enum.EasingDirection.Out)
	local hov = false
	local function go(g: number, info: TweenInfo)
		TweenService:Create(sc, info, { Scale = g }):Play()
	end
	t:Connect(btn.MouseEnter, function()
		hov = true
		go(1.04, hi)
	end)
	t:Connect(btn.MouseLeave, function()
		hov = false
		go(1.0, hi)
	end)
	t:Connect(btn.MouseButton1Down, function()
		go(0.95, pi)
	end)
	t:Connect(btn.MouseButton1Up, function()
		go(if hov then 1.04 else 1.0, pi)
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

-- Smoked True Dark ACX floating HUD tile (#0B0D13 square, 2.5px neon rim, subtle bottom radial glow,
-- oversized untinted icon, top-left 20x20 circular hotkey badge, top-right notification badge).
function AnimeUiKit.CreateHudTile(opts: HudTileOptions)
	local trove = AnimeUiKit.CreateTrove()
	local accent = opts.accentColor or C.RimPrimary
	local themeMode: ThemeMode = (opts.themeMode or "Dark") :: ThemeMode
	local rawIcon = opts.icon or ""
	local isSelected = opts.selected == true

	local root = Instance.new("Frame")
	root.Name = opts.name or "HudTile"
	root.BackgroundTransparency = 1
	root.ClipsDescendants = false
	root.Size = opts.size or UDim2.fromOffset(68, 68)
	root.Position = opts.position or UDim2.new()
	root.AnchorPoint = opts.anchorPoint or Vector2.zero
	root.LayoutOrder = opts.layoutOrder or 0
	root.ZIndex = opts.zIndex or 4

	local minSize = add("UISizeConstraint", root) :: UISizeConstraint
	minSize.MinSize = Vector2.new(AnimeUiKit.Metrics.MinHitPx, AnimeUiKit.Metrics.MinHitPx)

	local btn = add("TextButton", root) :: TextButton
	btn.Name = "FacePlate"
	btn.Active = true
	btn.AutoButtonColor = false
	btn.Text = ""
	btn.Size = UDim2.fromScale(1, 1)
	btn.BackgroundColor3 = if isSelected then C.HudTileSelected else C.HudTileBg
	btn.BackgroundTransparency = if isSelected then 0.08 else 0.16
	btn.BorderSizePixel = 0
	btn.ClipsDescendants = false
	btn.ZIndex = 2
	addCorner(btn, AnimeUiKit.Metrics.CornerRadiusPx)

	local rimStroke = addStroke(btn, accent, if isSelected then 2.8 else AnimeUiKit.Metrics.HudTileRimPx, Enum.ApplyStrokeMode.Border)

	-- Clipped interior decorative layer (bottom radial accent glow, zero white bubble cap)
	local clipLayer = add("Frame", btn) :: Frame
	clipLayer.Name = "FaceClipLayer"
	clipLayer.Active = false
	clipLayer.BackgroundTransparency = 1
	clipLayer.BorderSizePixel = 0
	clipLayer.ClipsDescendants = true
	clipLayer.Size = UDim2.fromScale(1, 1)
	clipLayer.ZIndex = 1
	addCorner(clipLayer, AnimeUiKit.Metrics.CornerRadiusPx)

	local glowBg = add("Frame", clipLayer) :: Frame
	glowBg.Name = "TileBottomGlow"
	glowBg.Active = false
	glowBg.AnchorPoint = Vector2.new(0.5, 1)
	glowBg.Position = UDim2.fromScale(0.5, 1)
	glowBg.Size = UDim2.fromScale(1.2, 0.55)
	glowBg.BackgroundColor3 = accent
	glowBg.BackgroundTransparency = 0
	glowBg.BorderSizePixel = 0
	glowBg.ZIndex = 1
	local glowGrad = add("UIGradient", glowBg) :: UIGradient
	glowGrad.Rotation = 90
	glowGrad.Transparency = NumberSequence.new({
		NumberSequenceKeypoint.new(0, 1),
		NumberSequenceKeypoint.new(0.55, 0.82),
		NumberSequenceKeypoint.new(1, 0.65),
	})

	if opts.radialGlowAsset and opts.radialGlowAsset ~= "" then
		local radial = add("ImageLabel", clipLayer) :: ImageLabel
		radial.Name = "TileBottomRadialGlow"
		radial.Active = false
		radial.BackgroundTransparency = 1
		radial.AnchorPoint = Vector2.new(0.5, 0.5)
		radial.Position = UDim2.fromScale(0.5, 0.96)
		radial.Size = UDim2.fromScale(1.45, 1.02)
		radial.Image = opts.radialGlowAsset
		radial.ImageColor3 = accent
		radial.ImageTransparency = 0.65
		radial.ScaleType = Enum.ScaleType.Stretch
		radial.ZIndex = 2
	end

	local hasText = type(opts.text) == "string" and opts.text ~= ""
	local iconImg: ImageLabel? = nil
	if rawIcon ~= "" then
		local img = add("ImageLabel", btn) :: ImageLabel
		img.Name = "Icon"
		img.Active = false
		img.BackgroundTransparency = 1
		img.AnchorPoint = Vector2.new(0.5, 0.5)
		img.Position = UDim2.fromScale(0.5, if hasText then 0.40 else 0.50)
		img.Size = UDim2.fromOffset(44, 44)
		img.Image = AnimeUiKit.ResolveThemedIcon(rawIcon, themeMode, opts.iconDayMap)
		img.ImageColor3 = Color3.new(1, 1, 1)
		img.ScaleType = Enum.ScaleType.Fit
		img.ZIndex = 4
		iconImg = img
	end

	if hasText then
		local lbl = add("TextLabel", btn) :: TextLabel
		lbl.Name = "Label"
		lbl.Active = false
		lbl.BackgroundTransparency = 1
		lbl.AnchorPoint = Vector2.new(0.5, 1)
		lbl.Position = UDim2.new(0.5, 0, 1, -2)
		lbl.Size = UDim2.new(1, -4, 0, 17)
		lbl.Font = AnimeUiKit.Fonts.Display
		lbl.Text = opts.text :: string
		lbl.TextSize = 13
		lbl.TextScaled = true
		lbl.TextColor3 = C.Ink
		lbl.TextXAlignment = Enum.TextXAlignment.Center
		lbl.TextYAlignment = Enum.TextYAlignment.Center
		lbl.TextTruncate = Enum.TextTruncate.AtEnd
		lbl.ZIndex = 6
		local tc = add("UITextSizeConstraint", lbl) :: UITextSizeConstraint
		tc.MinTextSize = 10
		tc.MaxTextSize = 13
		addStroke(lbl, C.InkStroke, 2.0, Enum.ApplyStrokeMode.Contextual)
	end

	-- Top-left 20x20 circular black hotkey badge
	if type(opts.hotkey) == "string" and opts.hotkey ~= "" then
		local hk = add("TextLabel", root) :: TextLabel
		hk.Name = "HotkeyChip"
		hk.Active = false
		hk.BackgroundColor3 = Color3.fromRGB(8, 10, 14)
		hk.BackgroundTransparency = 0.04
		hk.AnchorPoint = Vector2.new(0.5, 0.5)
		hk.Position = UDim2.fromOffset(3, 3)
		hk.Size = UDim2.fromOffset(20, 20)
		hk.Font = AnimeUiKit.Fonts.Display
		hk.Text = opts.hotkey
		hk.TextSize = 11
		hk.TextColor3 = C.Ink
		hk.TextXAlignment = Enum.TextXAlignment.Center
		hk.TextYAlignment = Enum.TextYAlignment.Center
		hk.ZIndex = 12
		addCorner(hk, 999)
		addStroke(hk, Color3.fromRGB(55, 62, 78), 1.5, Enum.ApplyStrokeMode.Border)
	end

	-- Top-right circular notification badge (auto-sized for "!", counts, or "CLAIM!")
	local badgePill = add("Frame", root) :: Frame
	badgePill.Name = "BadgePill"
	badgePill.Active = false
	badgePill.BackgroundColor3 = opts.badgeColor or Color3.fromRGB(220, 38, 38)
	badgePill.AnchorPoint = Vector2.new(0.5, 0.5)
	badgePill.Position = UDim2.new(1, -3, 0, 3)
	badgePill.Size = UDim2.fromOffset(20, 20)
	badgePill.Visible = false
	badgePill.ZIndex = 12
	addCorner(badgePill, 999)
	addStroke(badgePill, C.InkStroke, 1.5, Enum.ApplyStrokeMode.Border)

	local badgeLbl = add("TextLabel", badgePill) :: TextLabel
	badgeLbl.Name = "BadgeText"
	badgeLbl.Active = false
	badgeLbl.BackgroundTransparency = 1
	badgeLbl.Size = UDim2.fromScale(1, 1)
	badgeLbl.Font = AnimeUiKit.Fonts.Display
	badgeLbl.Text = ""
	badgeLbl.TextSize = 11
	badgeLbl.TextScaled = true
	badgeLbl.TextColor3 = C.Ink
	local badgeConstraint = add("UITextSizeConstraint", badgeLbl) :: UITextSizeConstraint
	badgeConstraint.MinTextSize = 8
	badgeConstraint.MaxTextSize = 11

	local function setBadge(value: (string | number)?)
		if value == nil or value == "" or value == 0 or value == "0" then
			badgePill.Visible = false
			badgeLbl.Text = ""
			return
		end
		local txt = if type(value) == "number"
			then (if value > 99 then "99+" else tostring(math.floor(value)))
			else tostring(value)
		badgeLbl.Text = txt
		badgePill.Size = UDim2.fromOffset(math.max(20, #txt * 8 + 12), 20)
		badgePill.Visible = true
	end
	setBadge(opts.badge)

	local function setSelected(sel: boolean)
		isSelected = sel
		btn.BackgroundColor3 = if sel then C.HudTileSelected else C.HudTileBg
		btn.BackgroundTransparency = if sel then 0.08 else 0.16
		rimStroke.Thickness = if sel then 2.8 else AnimeUiKit.Metrics.HudTileRimPx
		rimStroke.Color = if sel then accent:Lerp(Color3.new(1, 1, 1), 0.22) else accent
	end

	local function setThemeMode(mode: ThemeMode)
		themeMode = mode
		if iconImg ~= nil and rawIcon ~= "" then
			iconImg.Image = AnimeUiKit.ResolveThemedIcon(rawIcon, themeMode, opts.iconDayMap)
		end
	end

	trove:Connect(btn.MouseEnter, function()
		btn.BackgroundColor3 = C.HudTileSelected
		btn.BackgroundTransparency = 0.08
		rimStroke.Color = accent:Lerp(Color3.new(1, 1, 1), 0.22)
	end)
	trove:Connect(btn.MouseLeave, function()
		setSelected(isSelected)
	end)

	AnimeUiKit.AttachSpringFeedback(btn, trove)
	if opts.onClick then
		trove:Connect(btn.MouseButton1Click, opts.onClick)
	end

	root.Parent = opts.parent
	return {
		Root = trove:Add(root),
		Button = btn,
		SetBadge = setBadge,
		SetSelected = setSelected,
		SetThemeMode = setThemeMode,
		Trove = trove,
	}
end

-- Flat-bevel True Dark ACX CTA button (lipPx = 0 default, 1.5px stroke, matte vertical gradient,
-- prominent iconSlot/iconPopout >= 28-36px with tight 4px LabelRow gap, optional embedded dark CostPill,
-- zero plastic bubble gloss).
function AnimeUiKit.CreateActionButton(opts: ActionButtonOptions)
	local trove = AnimeUiKit.CreateTrove()
	local variant: ActionVariant = opts.variant or "primary"
	local radius = opts.cornerRadius or AnimeUiKit.Metrics.CornerRadiusPx
	local lipPx = math.clamp(opts.lipPx or 0, 0, 8)
	local themeMode: ThemeMode = (opts.themeMode or "Dark") :: ThemeMode
	local disabled = opts.disabled == true
	local fillBase, textCol = resolveVariantFill(variant, themeMode)
	local labelTextSize = math.max(
		AnimeUiKit.Metrics.MinBodyPx,
		opts.textSize or (if opts.hero == true then 17 else 15)
	)
	local defaultSlot, defaultPopout, defaultGap = AnimeUiKit.ResolveIconMetrics(labelTextSize, opts.hero)
	local iconSlot = math.max(28, opts.iconSlot or defaultSlot)
	local iconPopout = math.max(iconSlot, opts.iconPopout or defaultPopout)
	local iconGapPx = opts.iconGapPx or defaultGap

	local root = Instance.new("Frame")
	root.Name = opts.name or "AcxActionButton"
	root.BackgroundTransparency = 1
	root.ClipsDescendants = false
	root.Size = opts.size or UDim2.fromOffset(176, 48)
	root.Position = opts.position or UDim2.new()
	root.AnchorPoint = opts.anchorPoint or Vector2.zero
	root.LayoutOrder = opts.layoutOrder or 0
	root.ZIndex = opts.zIndex or 4

	local minSize = add("UISizeConstraint", root) :: UISizeConstraint
	minSize.MinSize = Vector2.new(AnimeUiKit.Metrics.MinHitPx, AnimeUiKit.Metrics.MinHitPx)

	if lipPx > 0 then
		local depthShell = add("Frame", root) :: Frame
		depthShell.Name = "DepthShell"
		depthShell.Active = false
		depthShell.BackgroundColor3 = C.InkStroke
		depthShell.BorderSizePixel = 0
		depthShell.Size = UDim2.fromScale(1, 1)
		depthShell.ZIndex = 1
		addCorner(depthShell, radius)
	end

	local btn = add("TextButton", root) :: TextButton
	btn.Name = "FacePlate"
	btn.Active = true
	btn.AutoButtonColor = false
	btn.Text = ""
	btn.Size = UDim2.new(1, 0, 1, -lipPx)
	btn.BackgroundColor3 = Color3.new(1, 1, 1)
	btn.BorderSizePixel = 0
	btn.ClipsDescendants = false
	btn.ZIndex = 2
	addCorner(btn, radius)

	local faceGrad = add("UIGradient", btn) :: UIGradient
	faceGrad.Rotation = 90
	local topCol, botCol = computeGradientPair(if disabled then C.SurfaceElevated else fillBase)
	faceGrad.Color = ColorSequence.new(topCol, botCol)

	local strokeColor = if disabled
		then C.HairlineStroke
		elseif variant == "neutral" then C.HairlineStroke
		else fillBase:Lerp(Color3.new(1, 1, 1), 0.24)
	local stroke = addStroke(btn, strokeColor, AnimeUiKit.Metrics.StrokeHairlinePx, Enum.ApplyStrokeMode.Border)

	if opts.accentBarColor ~= nil then
		local rail = add("Frame", btn) :: Frame
		rail.Name = "AccentBar"
		rail.Active = false
		rail.AnchorPoint = Vector2.new(0, 0.5)
		rail.Position = UDim2.new(0, 3, 0.5, 0)
		rail.Size = UDim2.new(0, 3, 1, -12)
		rail.BackgroundColor3 = opts.accentBarColor
		rail.BorderSizePixel = 0
		rail.ZIndex = 3
		addCorner(rail, 999)
	end

	local row = add("Frame", btn) :: Frame
	row.Name = "LabelRow"
	row.Active = false
	row.BackgroundTransparency = 1
	row.Size = UDim2.fromScale(1, 1)
	row.ZIndex = 4

	local pad = add("UIPadding", row) :: UIPadding
	pad.PaddingTop = UDim.new(0, 4)
	pad.PaddingBottom = UDim.new(0, 4)
	pad.PaddingLeft = UDim.new(0, if opts.accentBarColor ~= nil then 16 else 12)
	pad.PaddingRight = UDim.new(0, 12)

	local list = add("UIListLayout", row) :: UIListLayout
	list.FillDirection = Enum.FillDirection.Horizontal
	list.Padding = UDim.new(0, iconGapPx)
	list.HorizontalAlignment = Enum.HorizontalAlignment.Center
	list.VerticalAlignment = Enum.VerticalAlignment.Center
	list.SortOrder = Enum.SortOrder.LayoutOrder

	if type(opts.icon) == "string" and opts.icon ~= "" then
		local slot = add("Frame", row) :: Frame
		slot.Name = "IconSlot"
		slot.Active = false
		slot.BackgroundTransparency = 1
		slot.ClipsDescendants = false
		slot.Size = UDim2.fromOffset(iconSlot, iconSlot)
		slot.LayoutOrder = 1

		local ico = add("ImageLabel", slot) :: ImageLabel
		ico.Name = "Icon"
		ico.Active = false
		ico.BackgroundTransparency = 1
		ico.AnchorPoint = Vector2.new(0.5, 0.5)
		ico.Position = UDim2.fromScale(0.5, 0.5)
		ico.Size = UDim2.fromOffset(iconPopout, iconPopout)
		ico.Image = AnimeUiKit.ResolveThemedIcon(opts.icon, themeMode, opts.iconDayMap)
		ico.ImageColor3 = Color3.new(1, 1, 1)
		ico.ScaleType = Enum.ScaleType.Fit
	end

	local label = add("TextLabel", row) :: TextLabel
	label.Name = "Label"
	label.Active = false
	label.BackgroundTransparency = 1
	label.AutomaticSize = Enum.AutomaticSize.X
	label.Size = UDim2.fromScale(0, 1)
	label.LayoutOrder = 2
	label.Font = AnimeUiKit.Fonts.Display
	label.Text = opts.text or "CONFIRM"
	label.TextSize = labelTextSize
	label.TextColor3 = if disabled then C.InkMuted else textCol
	label.TextTruncate = Enum.TextTruncate.AtEnd

	-- Embedded dark ACX CostPill (e.g. "100", "649/1")
	local costPill: Frame? = nil
	local costTextLbl: TextLabel? = nil
	if opts.costPillText ~= nil then
		local pill = add("Frame", row) :: Frame
		pill.Name = "CostPill"
		pill.Active = false
		pill.BackgroundColor3 = C.CostPillBg
		pill.BackgroundTransparency = 0.06
		pill.BorderSizePixel = 0
		pill.AutomaticSize = Enum.AutomaticSize.X
		pill.Size = UDim2.fromOffset(0, 26)
		pill.LayoutOrder = 3
		pill.Visible = opts.costPillText ~= ""
		addCorner(pill, 8)
		addStroke(pill, C.HairlineStroke, 1.0, Enum.ApplyStrokeMode.Border)

		local pPad = add("UIPadding", pill) :: UIPadding
		pPad.PaddingTop = UDim.new(0, 2)
		pPad.PaddingBottom = UDim.new(0, 2)
		pPad.PaddingLeft = UDim.new(0, 8)
		pPad.PaddingRight = UDim.new(0, 8)

		local pList = add("UIListLayout", pill) :: UIListLayout
		pList.FillDirection = Enum.FillDirection.Horizontal
		pList.Padding = UDim.new(0, AnimeUiKit.Metrics.IconTextGapPx)
		pList.HorizontalAlignment = Enum.HorizontalAlignment.Center
		pList.VerticalAlignment = Enum.VerticalAlignment.Center
		pList.SortOrder = Enum.SortOrder.LayoutOrder

		local cLbl = add("TextLabel", pill) :: TextLabel
		cLbl.Name = "CostText"
		cLbl.Active = false
		cLbl.BackgroundTransparency = 1
		cLbl.AutomaticSize = Enum.AutomaticSize.X
		cLbl.Size = UDim2.fromScale(0, 1)
		cLbl.LayoutOrder = 1
		cLbl.Font = AnimeUiKit.Fonts.Display
		cLbl.Text = opts.costPillText
		cLbl.TextSize = 13
		cLbl.TextColor3 = C.Ink
		costTextLbl = cLbl

		if type(opts.costPillIcon) == "string" and opts.costPillIcon ~= "" then
			local cIco = add("ImageLabel", pill) :: ImageLabel
			cIco.Name = "CostIcon"
			cIco.Active = false
			cIco.BackgroundTransparency = 1
			cIco.Size = UDim2.fromOffset(22, 22)
			cIco.LayoutOrder = 2
			cIco.Image = AnimeUiKit.ResolveThemedIcon(opts.costPillIcon, themeMode, opts.iconDayMap)
			cIco.ImageColor3 = Color3.new(1, 1, 1)
			cIco.ScaleType = Enum.ScaleType.Fit
		end
		costPill = pill
	end

	local function applyDisabled(nextDisabled: boolean)
		disabled = nextDisabled
		local tCol, bCol = computeGradientPair(if disabled then C.SurfaceElevated else fillBase)
		faceGrad.Color = ColorSequence.new(tCol, bCol)
		label.TextColor3 = if disabled then C.InkMuted else textCol
		stroke.Color = if disabled
			then C.HairlineStroke
			elseif variant == "neutral" then C.HairlineStroke
			else fillBase:Lerp(Color3.new(1, 1, 1), 0.24)
	end

	local function setCost(costStr: string)
		if costPill ~= nil and costTextLbl ~= nil then
			costTextLbl.Text = costStr
			costPill.Visible = costStr ~= ""
		end
	end

	local function setText(newText: string)
		label.Text = newText
	end

	AnimeUiKit.AttachSpringFeedback(btn, trove)
	if opts.onClick then
		trove:Connect(btn.MouseButton1Click, function()
			if not disabled then
				opts.onClick()
			end
		end)
	end

	root.Parent = opts.parent
	return {
		Root = trove:Add(root),
		Button = btn,
		CostPill = costPill,
		SetCost = setCost,
		SetText = setText,
		SetDisabled = applyDisabled,
		Trove = trove,
	}
end

-- Matte #0B0C11 ACX Window with angled colored accent ribbon header and unclipped glowing corner [X].
function AnimeUiKit.CreateAcxWindow(opts: AcxWindowOptions)
	local trove = AnimeUiKit.CreateTrove()
	local accent = opts.accentColor or C.CtaPrimary
	local themeMode: ThemeMode = (opts.themeMode or "Dark") :: ThemeMode
	local isLight = themeMode == "Light"
	local surfaceCol = if isLight then AnimeUiKit.SanctumPalettes.Light.surface else C.WindowMatte
	local hairlineCol = if isLight then AnimeUiKit.SanctumPalettes.Light.hairline else C.HairlineStroke
	local headerH = math.max(46, opts.headerHeight or 54)

	-- Outer wrapper keeps ClipsDescendants = false so the glowing corner [X] is never clipped.
	local root = Instance.new("Frame")
	root.Name = opts.name or "AcxWindow"
	root.BackgroundColor3 = surfaceCol
	root.BackgroundTransparency = 0
	root.BorderSizePixel = 0
	root.ClipsDescendants = false
	root.Size = opts.size or UDim2.fromOffset(760, 520)
	root.Position = opts.position or UDim2.fromScale(0.5, 0.5)
	root.AnchorPoint = opts.anchorPoint or Vector2.new(0.5, 0.5)
	root.ZIndex = opts.zIndex or 8
	addCorner(root, AnimeUiKit.Metrics.CornerRadiusPx)
	addStroke(root, hairlineCol, AnimeUiKit.Metrics.StrokeHairlinePx, Enum.ApplyStrokeMode.Border)

	-- Header bar with angled ribbon + RightSlot + perched unclipped corner [X]
	local header = add("Frame", root) :: Frame
	header.Name = "AcxWindowHeader"
	header.BackgroundColor3 = surfaceCol
	header.BackgroundTransparency = 0
	header.BorderSizePixel = 0
	header.ClipsDescendants = false
	header.Size = UDim2.new(1, 0, 0, headerH)
	header.ZIndex = 5
	addCorner(header, AnimeUiKit.Metrics.CornerRadiusPx)

	local divider = add("Frame", header) :: Frame
	divider.Name = "HeaderDivider"
	divider.Active = false
	divider.AnchorPoint = Vector2.new(0, 1)
	divider.Position = UDim2.fromScale(0, 1)
	divider.Size = UDim2.new(1, 0, 0, 1)
	divider.BackgroundColor3 = hairlineCol
	divider.BorderSizePixel = 0
	divider.ZIndex = 2

	-- Angled accent ribbon on top-left
	local ribbon = add("Frame", header) :: Frame
	ribbon.Name = "TitleRibbon"
	ribbon.Active = false
	ribbon.BackgroundColor3 = Color3.new(1, 1, 1)
	ribbon.BorderSizePixel = 0
	ribbon.ClipsDescendants = true
	ribbon.AutomaticSize = Enum.AutomaticSize.X
	ribbon.Position = UDim2.fromOffset(4, 4)
	ribbon.Size = UDim2.new(0, 0, 1, -8)
	ribbon.ZIndex = 3
	addCorner(ribbon, 8)

	local rTop, rBot = computeGradientPair(accent)
	local rGrad = add("UIGradient", ribbon) :: UIGradient
	rGrad.Rotation = 18
	rGrad.Color = ColorSequence.new({
		ColorSequenceKeypoint.new(0, rTop),
		ColorSequenceKeypoint.new(0.75, accent),
		ColorSequenceKeypoint.new(1, rBot),
	})

	local leadEdge = add("Frame", ribbon) :: Frame
	leadEdge.Name = "RibbonLeadEdge"
	leadEdge.Active = false
	leadEdge.BackgroundColor3 = accent:Lerp(Color3.new(1, 1, 1), 0.45)
	leadEdge.BorderSizePixel = 0
	leadEdge.Size = UDim2.new(0, 4, 1, 0)
	leadEdge.ZIndex = 2

	local slantEdge = add("Frame", ribbon) :: Frame
	slantEdge.Name = "RibbonSlantEdge"
	slantEdge.Active = false
	slantEdge.AnchorPoint = Vector2.new(0.5, 0.5)
	slantEdge.Position = UDim2.new(1, -13, 0.5, 0)
	slantEdge.Size = UDim2.fromOffset(3, headerH * 2)
	slantEdge.Rotation = 22
	slantEdge.BackgroundColor3 = accent:Lerp(Color3.new(1, 1, 1), 0.40)
	slantEdge.BorderSizePixel = 0
	slantEdge.ZIndex = 3

	local slantCut = add("Frame", ribbon) :: Frame
	slantCut.Name = "RibbonSlantCut"
	slantCut.Active = false
	slantCut.AnchorPoint = Vector2.new(0.5, 0.5)
	slantCut.Position = UDim2.new(1, 2, 0.5, 0)
	slantCut.Size = UDim2.fromOffset(30, headerH * 2)
	slantCut.Rotation = 22
	slantCut.BackgroundColor3 = surfaceCol
	slantCut.BorderSizePixel = 0
	slantCut.ZIndex = 3

	local ribbonContent = add("Frame", ribbon) :: Frame
	ribbonContent.Name = "RibbonContent"
	ribbonContent.Active = false
	ribbonContent.BackgroundTransparency = 1
	ribbonContent.AutomaticSize = Enum.AutomaticSize.X
	ribbonContent.Size = UDim2.fromScale(0, 1)
	ribbonContent.ZIndex = 4

	local rPad = add("UIPadding", ribbonContent) :: UIPadding
	rPad.PaddingTop = UDim.new(0, 4)
	rPad.PaddingBottom = UDim.new(0, 4)
	rPad.PaddingLeft = UDim.new(0, 14)
	rPad.PaddingRight = UDim.new(0, 36)

	local rList = add("UIListLayout", ribbonContent) :: UIListLayout
	rList.FillDirection = Enum.FillDirection.Horizontal
	rList.Padding = UDim.new(0, AnimeUiKit.Metrics.IconTextGapPx)
	rList.HorizontalAlignment = Enum.HorizontalAlignment.Left
	rList.VerticalAlignment = Enum.VerticalAlignment.Center
	rList.SortOrder = Enum.SortOrder.LayoutOrder

	if type(opts.icon) == "string" and opts.icon ~= "" then
		local hIcon = add("ImageLabel", ribbonContent) :: ImageLabel
		hIcon.Name = "HeaderIcon"
		hIcon.Active = false
		hIcon.BackgroundTransparency = 1
		hIcon.Size = UDim2.fromOffset(32, 32)
		hIcon.LayoutOrder = 1
		hIcon.Image = AnimeUiKit.ResolveThemedIcon(opts.icon, themeMode, opts.iconDayMap)
		hIcon.ImageColor3 = Color3.new(1, 1, 1)
		hIcon.ScaleType = Enum.ScaleType.Fit
	end

	local hTitle = add("TextLabel", ribbonContent) :: TextLabel
	hTitle.Name = "HeaderTitle"
	hTitle.Active = false
	hTitle.BackgroundTransparency = 1
	hTitle.AutomaticSize = Enum.AutomaticSize.X
	hTitle.Size = UDim2.fromScale(0, 1)
	hTitle.LayoutOrder = 2
	hTitle.Font = AnimeUiKit.Fonts.Display
	hTitle.Text = string.upper(opts.title)
	hTitle.TextSize = 18
	hTitle.TextColor3 = C.Ink
	addStroke(hTitle, C.InkStroke, 1.8, Enum.ApplyStrokeMode.Contextual)

	local rightSlot = add("Frame", header) :: Frame
	rightSlot.Name = "RightSlot"
	rightSlot.Active = false
	rightSlot.BackgroundTransparency = 1
	rightSlot.AutomaticSize = Enum.AutomaticSize.X
	rightSlot.AnchorPoint = Vector2.new(1, 0.5)
	rightSlot.Position = UDim2.new(1, if opts.onClose ~= nil then -56 else -12, 0.5, 0)
	rightSlot.Size = UDim2.new(0, 0, 1, -8)
	rightSlot.ZIndex = 4
	local rsList = add("UIListLayout", rightSlot) :: UIListLayout
	rsList.FillDirection = Enum.FillDirection.Horizontal
	rsList.Padding = UDim.new(0, 8)
	rsList.HorizontalAlignment = Enum.HorizontalAlignment.Right
	rsList.VerticalAlignment = Enum.VerticalAlignment.Center

	-- Unclipped glowing corner [X] (44x44 tap target, 46x46 aura inset inside bounds)
	local closeBtn: TextButton? = nil
	if opts.onClose ~= nil then
		local closeWrap = add("Frame", header) :: Frame
		closeWrap.Name = "CloseButton"
		closeWrap.BackgroundTransparency = 1
		closeWrap.ClipsDescendants = false
		closeWrap.AnchorPoint = Vector2.new(1, 0.5)
		closeWrap.Position = UDim2.new(1, -6, 0.5, 0)
		closeWrap.Size = UDim2.fromOffset(44, 44)
		closeWrap.ZIndex = 12
		local cMin = add("UISizeConstraint", closeWrap) :: UISizeConstraint
		cMin.MinSize = Vector2.new(44, 44)

		if opts.radialGlowAsset and opts.radialGlowAsset ~= "" then
			local aura = add("ImageLabel", closeWrap) :: ImageLabel
			aura.Name = "CloseAuraOuter"
			aura.Active = false
			aura.BackgroundTransparency = 1
			aura.AnchorPoint = Vector2.new(0.5, 0.5)
			aura.Position = UDim2.fromScale(0.5, 0.5)
			aura.Size = UDim2.fromOffset(46, 46)
			aura.Image = opts.radialGlowAsset
			aura.ImageColor3 = accent
			aura.ImageTransparency = 0.24
			aura.ScaleType = Enum.ScaleType.Stretch
			aura.ZIndex = 1
		end

		local badgeBody = add("Frame", closeWrap) :: Frame
		badgeBody.Name = "CloseBadgeBody"
		badgeBody.Active = false
		badgeBody.AnchorPoint = Vector2.new(0.5, 0.5)
		badgeBody.Position = UDim2.fromScale(0.5, 0.5)
		badgeBody.Size = UDim2.fromOffset(36, 36)
		badgeBody.BackgroundColor3 = Color3.new(1, 1, 1)
		badgeBody.BorderSizePixel = 0
		badgeBody.ZIndex = 2
		addCorner(badgeBody, 999)
		local cbGrad = add("UIGradient", badgeBody) :: UIGradient
		cbGrad.Rotation = 90
		cbGrad.Color = ColorSequence.new(
			accent:Lerp(Color3.new(1, 1, 1), 0.16),
			accent:Lerp(C.WindowMatte, 0.42)
		)
		addStroke(badgeBody, accent:Lerp(Color3.new(1, 1, 1), 0.46), 2.0, Enum.ApplyStrokeMode.Border)

		local cBtn = add("TextButton", closeWrap) :: TextButton
		cBtn.Name = "FacePlate"
		cBtn.AutoButtonColor = false
		cBtn.BackgroundTransparency = 1
		cBtn.BorderSizePixel = 0
		cBtn.Size = UDim2.fromScale(1, 1)
		cBtn.Font = AnimeUiKit.Fonts.Display
		cBtn.Text = "X"
		cBtn.TextSize = 20
		cBtn.TextColor3 = C.Ink
		cBtn.ZIndex = 4
		addStroke(cBtn, C.InkStroke, 2.2, Enum.ApplyStrokeMode.Contextual)

		AnimeUiKit.AttachSpringFeedback(cBtn, trove)
		trove:Connect(cBtn.MouseButton1Click, opts.onClose)
		closeBtn = cBtn
	end

	local body = add("Frame", root) :: Frame
	body.Name = "WindowBody"
	body.BackgroundTransparency = 1
	body.Position = UDim2.fromOffset(0, headerH + 2)
	body.Size = UDim2.new(1, 0, 1, -(headerH + 2))
	body.ClipsDescendants = true
	body.ZIndex = 3
	local bPad = add("UIPadding", body) :: UIPadding
	bPad.PaddingTop = UDim.new(0, 12)
	bPad.PaddingBottom = UDim.new(0, 12)
	bPad.PaddingLeft = UDim.new(0, 14)
	bPad.PaddingRight = UDim.new(0, 14)

	root.Parent = opts.parent
	return {
		Root = trove:Add(root),
		Header = header,
		Body = body,
		RightSlot = rightSlot,
		CloseButton = closeBtn,
		Trove = trove,
	}
end

-- Zoomed-in readable scrollable card list (default 150px tall cards, 56px icons, >=14px body text).
function AnimeUiKit.CreateScrollableCardList(opts: ScrollableCardListOptions)
	local trove = AnimeUiKit.CreateTrove()
	local columns = math.clamp(opts.columns or 1, 1, 2)
	local cardHeight = math.max(132, opts.cardHeight or AnimeUiKit.Metrics.ScrollableCardHeightPx)
	local iconSize = math.max(48, opts.iconSize or AnimeUiKit.Metrics.CardIconPx)
	local minBodyPx = math.max(14, opts.minBodyPx or AnimeUiKit.Metrics.MinBodyPx)
	local gapPx = opts.gapPx or 12
	local themeMode: ThemeMode = (opts.themeMode or "Dark") :: ThemeMode
	local isLight = themeMode == "Light"

	local scroll = Instance.new("ScrollingFrame")
	scroll.Name = opts.name or "ScrollableCardList"
	scroll.BackgroundTransparency = 1
	scroll.BorderSizePixel = 0
	scroll.Size = opts.size or UDim2.fromScale(1, 1)
	scroll.Position = opts.position or UDim2.new()
	scroll.CanvasSize = UDim2.fromOffset(0, 0)
	scroll.AutomaticCanvasSize = Enum.AutomaticSize.Y
	scroll.ScrollingDirection = Enum.ScrollingDirection.Y
	scroll.ScrollBarThickness = 5
	scroll.ScrollBarImageColor3 = if isLight then AnimeUiKit.SanctumPalettes.Light.hairline else C.HairlineStroke
	scroll.VerticalScrollBarInset = Enum.ScrollBarInset.ScrollBar

	local pad = add("UIPadding", scroll) :: UIPadding
	pad.PaddingTop = UDim.new(0, 4)
	pad.PaddingBottom = UDim.new(0, 16)
	pad.PaddingLeft = UDim.new(0, 4)
	pad.PaddingRight = UDim.new(0, 8)

	local layout: UIGridStyleLayout
	if columns == 2 then
		local grid = add("UIGridLayout", scroll) :: UIGridLayout
		grid.CellSize = UDim2.new(0.5, -math.ceil(gapPx * 0.5) - 2, 0, cardHeight)
		grid.CellPadding = UDim2.fromOffset(gapPx, gapPx)
		grid.SortOrder = Enum.SortOrder.LayoutOrder
		layout = grid
	else
		local list = add("UIListLayout", scroll) :: UIListLayout
		list.FillDirection = Enum.FillDirection.Vertical
		list.Padding = UDim.new(0, gapPx)
		list.SortOrder = Enum.SortOrder.LayoutOrder
		layout = list
	end

	local cards: { Frame } = {}

	local function addCard(item: ScrollCardItemOptions)
		local accent = item.accentColor or C.RimPrimary
		local card = Instance.new("Frame")
		card.Name = item.name or ("Card_" .. tostring(#cards + 1))
		card.BackgroundColor3 = if isLight then AnimeUiKit.SanctumPalettes.Light.surface else C.SurfaceAlt
		card.BorderSizePixel = 0
		card.ClipsDescendants = true
		card.LayoutOrder = item.layoutOrder or (#cards + 1)
		card.Size = if columns == 2 then UDim2.new(0.5, -gapPx, 0, cardHeight) else UDim2.new(1, 0, 0, cardHeight)
		addCorner(card, AnimeUiKit.Metrics.CornerRadiusPx)
		addStroke(
			card,
			if isLight then AnimeUiKit.SanctumPalettes.Light.hairline else C.HairlineStroke,
			AnimeUiKit.Metrics.StrokeHairlinePx,
			Enum.ApplyStrokeMode.Border
		)

		-- Subtle 3px left accent rail
		local rail = add("Frame", card) :: Frame
		rail.Name = "AccentRail"
		rail.Active = false
		rail.AnchorPoint = Vector2.new(0, 0.5)
		rail.Position = UDim2.new(0, 3, 0.5, 0)
		rail.Size = UDim2.new(0, 3, 1, -18)
		rail.BackgroundColor3 = accent
		rail.BorderSizePixel = 0
		rail.ZIndex = 2
		addCorner(rail, 999)

		local inner = add("Frame", card) :: Frame
		inner.Name = "CardContent"
		inner.BackgroundTransparency = 1
		inner.Size = UDim2.fromScale(1, 1)
		inner.ZIndex = 3
		local cPad = add("UIPadding", inner) :: UIPadding
		cPad.PaddingTop = UDim.new(0, 12)
		cPad.PaddingBottom = UDim.new(0, 12)
		cPad.PaddingLeft = UDim.new(0, 16)
		cPad.PaddingRight = UDim.new(0, 14)

		-- Framed 56x56 icon tile
		local iconTile = add("Frame", inner) :: Frame
		iconTile.Name = "IconTile"
		iconTile.BackgroundColor3 = if isLight then AnimeUiKit.SanctumPalettes.Light.surfaceAlt else C.WindowMatte
		iconTile.AnchorPoint = Vector2.new(0, 0.5)
		iconTile.Position = UDim2.fromScale(0, 0.36)
		iconTile.Size = UDim2.fromOffset(iconSize, iconSize)
		iconTile.ClipsDescendants = true
		addCorner(iconTile, AnimeUiKit.Metrics.CornerRadiusPx)
		addStroke(iconTile, accent:Lerp(C.HairlineStroke, 0.35), 1.5, Enum.ApplyStrokeMode.Border)

		if type(item.icon) == "string" and item.icon ~= "" then
			local iconArt = add("ImageLabel", iconTile) :: ImageLabel
			iconArt.Name = "IconArt"
			iconArt.Active = false
			iconArt.BackgroundTransparency = 1
			iconArt.AnchorPoint = Vector2.new(0.5, 0.5)
			iconArt.Position = UDim2.fromScale(0.5, 0.5)
			iconArt.Size = UDim2.fromScale(0.78, 0.78)
			iconArt.Image = AnimeUiKit.ResolveThemedIcon(item.icon, themeMode, opts.iconDayMap)
			iconArt.ImageColor3 = Color3.new(1, 1, 1)
			iconArt.ScaleType = Enum.ScaleType.Fit
		end

		local textLeft = iconSize + 14
		local rightReserve = if item.ctaText ~= nil then 154 else 16
		local textCol = add("Frame", inner) :: Frame
		textCol.Name = "TextCol"
		textCol.BackgroundTransparency = 1
		textCol.Position = UDim2.fromOffset(textLeft, 0)
		textCol.Size = UDim2.new(1, -(textLeft + rightReserve), 0, cardHeight - 54)

		local tList = add("UIListLayout", textCol) :: UIListLayout
		tList.FillDirection = Enum.FillDirection.Vertical
		tList.Padding = UDim.new(0, 4)
		tList.SortOrder = Enum.SortOrder.LayoutOrder

		local titleLbl = add("TextLabel", textCol) :: TextLabel
		titleLbl.Name = "CardTitle"
		titleLbl.BackgroundTransparency = 1
		titleLbl.Size = UDim2.new(1, 0, 0, 22)
		titleLbl.LayoutOrder = 1
		titleLbl.Font = AnimeUiKit.Fonts.Display
		titleLbl.Text = item.title
		titleLbl.TextSize = 17
		titleLbl.TextColor3 = if isLight then AnimeUiKit.SanctumPalettes.Light.ink else C.Ink
		titleLbl.TextXAlignment = Enum.TextXAlignment.Left
		titleLbl.TextTruncate = Enum.TextTruncate.AtEnd

		if type(item.body) == "string" and item.body ~= "" then
			local bodyLbl = add("TextLabel", textCol) :: TextLabel
			bodyLbl.Name = "CardBody"
			bodyLbl.BackgroundTransparency = 1
			bodyLbl.Size = UDim2.new(1, 0, 0, 44)
			bodyLbl.LayoutOrder = 2
			bodyLbl.Font = AnimeUiKit.Fonts.Body
			bodyLbl.Text = item.body
			bodyLbl.TextSize = minBodyPx
			bodyLbl.TextWrapped = true
			bodyLbl.TextColor3 = if isLight then AnimeUiKit.SanctumPalettes.Light.inkMuted else C.InkSecondary
			bodyLbl.TextXAlignment = Enum.TextXAlignment.Left
			bodyLbl.TextYAlignment = Enum.TextYAlignment.Top
			bodyLbl.TextTruncate = Enum.TextTruncate.AtEnd
		end

		-- Optional level badge top-right (wrap in Frame so UIPadding + AutomaticSize.X never subpixel-clips TextLabel)
		if type(item.levelText) == "string" and item.levelText ~= "" then
			local lvChip = add("Frame", inner) :: Frame
			lvChip.Name = "LevelTag"
			lvChip.Active = false
			lvChip.BackgroundColor3 = if isLight then AnimeUiKit.SanctumPalettes.Light.surfaceAlt else C.WindowMatte
			lvChip.BorderSizePixel = 0
			lvChip.AnchorPoint = Vector2.new(1, 0)
			lvChip.Position = UDim2.fromScale(1, 0)
			lvChip.AutomaticSize = Enum.AutomaticSize.X
			lvChip.Size = UDim2.fromOffset(0, 24)
			addCorner(lvChip, 8)
			addStroke(lvChip, C.HairlineStroke, 1.2, Enum.ApplyStrokeMode.Border)
			local lPad = add("UIPadding", lvChip) :: UIPadding
			lPad.PaddingLeft = UDim.new(0, 8)
			lPad.PaddingRight = UDim.new(0, 8)

			local lvLbl = add("TextLabel", lvChip) :: TextLabel
			lvLbl.Name = "Label"
			lvLbl.Active = false
			lvLbl.BackgroundTransparency = 1
			lvLbl.AutomaticSize = Enum.AutomaticSize.X
			lvLbl.Size = UDim2.fromScale(0, 1)
			lvLbl.Font = AnimeUiKit.Fonts.Display
			lvLbl.Text = item.levelText
			lvLbl.TextSize = 12
			lvLbl.TextColor3 = if isLight then AnimeUiKit.SanctumPalettes.Light.inkMuted else C.InkSecondary
		end

		-- Optional thin bottom progress track
		if item.progressRatio ~= nil then
			local track = add("Frame", inner) :: Frame
			track.Name = "ProgressTrack"
			track.AnchorPoint = Vector2.new(0, 1)
			track.Position = UDim2.new(0, 0, 1, -4)
			track.Size = UDim2.new(1, -(rightReserve + 6), 0, 10)
			track.BackgroundColor3 = if isLight then Color3.fromRGB(214, 222, 234) else C.WindowMatte
			track.BorderSizePixel = 0
			addCorner(track, 999)

			local fill = add("Frame", track) :: Frame
			fill.Name = "ProgressFill"
			fill.Size = UDim2.fromScale(math.clamp(item.progressRatio, 0, 1), 1)
			fill.BackgroundColor3 = accent
			fill.BorderSizePixel = 0
			addCorner(fill, 999)
		end

		local actionBtn: any = nil
		if item.ctaText ~= nil then
			actionBtn = AnimeUiKit.CreateActionButton({
				name = "CardActionBtn",
				text = item.ctaText,
				variant = item.ctaVariant or "success",
				costPillText = item.costPillText,
				costPillIcon = item.costPillIcon,
				disabled = item.disabled,
				themeMode = themeMode,
				iconDayMap = opts.iconDayMap,
				anchorPoint = Vector2.new(1, 1),
				position = UDim2.fromScale(1, 1),
				size = UDim2.fromOffset(144, 44),
				onClick = item.onAction,
				parent = inner,
			})
			trove:Add(function()
				actionBtn.Trove:Clean()
			end)
		end

		card.Parent = scroll
		table.insert(cards, card)
		return { Card = card, ActionButton = actionBtn }
	end

	local function clear()
		for _, c in ipairs(cards) do
			c:Destroy()
		end
		table.clear(cards)
	end

	scroll.Parent = opts.parent
	return {
		Scroll = trove:Add(scroll),
		Layout = layout,
		AddCard = addCard,
		Clear = clear,
		Trove = trove,
	}
end

-- Multi-frame Anime Sakuga Impact Frame burst helper (~45ms/frame, 4-6 stark high-contrast B&W ink
-- fracture / whiteout shockwave frames synced with HitStop & StageShake; bans sloppy generic speed lines).
function AnimeUiKit.PlaySakugaImpactFrames(
	parent: Instance,
	frames: { string },
	opts: SakugaImpactOptions?
)
	local o: SakugaImpactOptions = opts or ({} :: SakugaImpactOptions)
	if o.reducedMotion == true or #frames == 0 then
		if o.onComplete then
			o.onComplete()
		end
		return
	end
	local stepSec = math.clamp((o.frameMs or 45) / 1000, 0.025, 0.08)
	local host = Instance.new("Frame")
	host.Name = "SakugaImpactBurst"
	host.Active = false
	host.BackgroundColor3 = Color3.fromRGB(0, 0, 0)
	host.BackgroundTransparency = 0.08
	host.BorderSizePixel = 0
	host.Size = UDim2.fromScale(1, 1)
	host.ZIndex = o.zIndex or 45
	host.Parent = parent

	local img = add("ImageLabel", host) :: ImageLabel
	img.Name = "SakugaImpactFrame"
	img.Active = false
	img.BackgroundTransparency = 1
	img.Size = UDim2.fromScale(1, 1)
	img.ImageColor3 = Color3.new(1, 1, 1)
	img.ScaleType = Enum.ScaleType.Crop

	if o.onHitStop then
		o.onHitStop()
	end
	if o.onStageShake then
		o.onStageShake(0.55)
	end

	task.spawn(function()
		for _, uri in ipairs(frames) do
			if not host.Parent then
				return
			end
			img.Image = uri
			task.wait(stepSec)
		end
		if host.Parent then
			host:Destroy()
		end
		if o.onComplete then
			o.onComplete()
		end
	end)
end

-- Twin parting dimensional portal doors + Signature Character Pull Intro choreography helper.
-- Pure Frame + ClipsDescendants (zero persistent CanvasGroup overhead, zero generic speed-line loops)
-- with bespoke Sakuga Impact Frames (~45ms/frame), Skip(), and reducedMotion support.
function AnimeUiKit.CreateSummonGateSequence(opts: SummonGateOptions)
	local trove = AnimeUiKit.CreateTrove()
	local rarityCol = opts.rarityColor or AnimeUiKit.RarityColors.Mythic
	local glowCol = opts.glowColor or rarityCol:Lerp(Color3.new(1, 1, 1), 0.35)
	local rank = opts.rarityRank or 6
	local reduced = opts.reducedMotion == true
	local introSpec = if not reduced then opts.signatureIntro else nil

	local stage = Instance.new("Frame")
	stage.Name = "SummonGateSequence"
	stage.BackgroundColor3 = C.BgBase
	stage.BackgroundTransparency = 0.06
	stage.BorderSizePixel = 0
	stage.ClipsDescendants = true
	stage.Size = UDim2.fromScale(1, 1)
	stage.ZIndex = opts.zIndex or 40

	if type(opts.stageBackdropAsset) == "string" and opts.stageBackdropAsset ~= "" then
		local bgImg = add("ImageLabel", stage) :: ImageLabel
		bgImg.Name = "StageBackdrop"
		bgImg.Active = false
		bgImg.BackgroundTransparency = 1
		bgImg.Size = UDim2.fromScale(1, 1)
		bgImg.Image = opts.stageBackdropAsset
		bgImg.ImageTransparency = 0.28
		bgImg.ScaleType = Enum.ScaleType.Crop
		bgImg.ZIndex = 1
	end

	-- Vertical GateLightPillar erupting down center seam as doors crack open
	local lightPillar = add("Frame", stage) :: Frame
	lightPillar.Name = "GateLightPillar"
	lightPillar.Active = false
	lightPillar.AnchorPoint = Vector2.new(0.5, 0.5)
	lightPillar.Position = UDim2.fromScale(0.5, 0.5)
	lightPillar.Size = UDim2.new(0, 8, 1.04, 0)
	lightPillar.BackgroundColor3 = glowCol
	lightPillar.BackgroundTransparency = 0.9
	lightPillar.BorderSizePixel = 0
	lightPillar.ZIndex = 4
	local pillarGrad = add("UIGradient", lightPillar) :: UIGradient
	pillarGrad.Rotation = 0
	pillarGrad.Transparency = NumberSequence.new({
		NumberSequenceKeypoint.new(0, 1),
		NumberSequenceKeypoint.new(0.5, 0.05),
		NumberSequenceKeypoint.new(1, 1),
	})

	-- Twin Dimensional Shrine Gate Doors meeting flush down X = 0.5
	local leftDoor = add("Frame", stage) :: Frame
	leftDoor.Name = "SummonGateLeft"
	leftDoor.Active = false
	leftDoor.BackgroundColor3 = Color3.fromRGB(9, 10, 15)
	leftDoor.BorderSizePixel = 0
	leftDoor.ClipsDescendants = true
	leftDoor.AnchorPoint = Vector2.new(1, 0.5)
	leftDoor.Position = UDim2.fromScale(0.50, 0.5)
	leftDoor.Size = UDim2.fromScale(0.52, 1.02)
	leftDoor.ZIndex = 6

	if type(opts.leftDoorAsset) == "string" and opts.leftDoorAsset ~= "" then
		local lArt = add("ImageLabel", leftDoor) :: ImageLabel
		lArt.Name = "GateLeftArt"
		lArt.Active = false
		lArt.BackgroundTransparency = 1
		lArt.AnchorPoint = Vector2.new(1, 0.5)
		lArt.Position = UDim2.fromScale(1, 0.5)
		lArt.Size = UDim2.fromScale(1, 1)
		lArt.Image = opts.leftDoorAsset
		lArt.ScaleType = Enum.ScaleType.Crop
		lArt.ZIndex = 1
	end
	local leftTrim = add("Frame", leftDoor) :: Frame
	leftTrim.Name = "LeftDoorTrim"
	leftTrim.Active = false
	leftTrim.AnchorPoint = Vector2.new(1, 0)
	leftTrim.Position = UDim2.fromScale(1, 0)
	leftTrim.Size = UDim2.new(0, 2, 1, 0)
	leftTrim.BackgroundColor3 = C.BurnishedGold
	leftTrim.BorderSizePixel = 0
	leftTrim.ZIndex = 2

	local rightDoor = add("Frame", stage) :: Frame
	rightDoor.Name = "SummonGateRight"
	rightDoor.Active = false
	rightDoor.BackgroundColor3 = Color3.fromRGB(9, 10, 15)
	rightDoor.BorderSizePixel = 0
	rightDoor.ClipsDescendants = true
	rightDoor.AnchorPoint = Vector2.new(0, 0.5)
	rightDoor.Position = UDim2.fromScale(0.50, 0.5)
	rightDoor.Size = UDim2.fromScale(0.52, 1.02)
	rightDoor.ZIndex = 6

	if type(opts.rightDoorAsset) == "string" and opts.rightDoorAsset ~= "" then
		local rArt = add("ImageLabel", rightDoor) :: ImageLabel
		rArt.Name = "GateRightArt"
		rArt.Active = false
		rArt.BackgroundTransparency = 1
		rArt.AnchorPoint = Vector2.new(0, 0.5)
		rArt.Position = UDim2.fromScale(0, 0.5)
		rArt.Size = UDim2.fromScale(1, 1)
		rArt.Image = opts.rightDoorAsset
		rArt.ScaleType = Enum.ScaleType.Crop
		rArt.ZIndex = 1
	end
	local rightTrim = add("Frame", rightDoor) :: Frame
	rightTrim.Name = "RightDoorTrim"
	rightTrim.Active = false
	rightTrim.AnchorPoint = Vector2.new(0, 0)
	rightTrim.Position = UDim2.fromScale(0, 0)
	rightTrim.Size = UDim2.new(0, 2, 1, 0)
	rightTrim.BackgroundColor3 = C.BurnishedGold
	rightTrim.BorderSizePixel = 0
	rightTrim.ZIndex = 2

	-- Glowing center GateSeamGlow along X = 0.5
	local seamGlow = add("Frame", stage) :: Frame
	seamGlow.Name = "GateSeamGlow"
	seamGlow.Active = false
	seamGlow.AnchorPoint = Vector2.new(0.5, 0.5)
	seamGlow.Position = UDim2.fromScale(0.5, 0.5)
	seamGlow.Size = UDim2.new(0, 14, 1.02, 0)
	seamGlow.BackgroundColor3 = glowCol
	seamGlow.BackgroundTransparency = 0.35
	seamGlow.BorderSizePixel = 0
	seamGlow.ZIndex = 7
	local seamGrad = add("UIGradient", seamGlow) :: UIGradient
	seamGrad.Rotation = 0
	seamGrad.Transparency = NumberSequence.new({
		NumberSequenceKeypoint.new(0, 1),
		NumberSequenceKeypoint.new(0.5, 0),
		NumberSequenceKeypoint.new(1, 1),
	})

	-- Signature Character Pull Intro helper (mounted ONLY during intro phase, strict face clearance)
	local introOverlay: Frame? = nil
	local introArtImg: ImageLabel? = nil
	local introDashFrame: Frame? = nil
	if introSpec ~= nil then
		local spec = introSpec
		local iAccent = spec.accentColor or rarityCol
		local ov = add("Frame", stage) :: Frame
		ov.Name = "SignaturePullIntroOverlay"
		ov.Active = false
		ov.BackgroundColor3 = C.BgBase
		ov.BackgroundTransparency = 0.04
		ov.BorderSizePixel = 0
		ov.ClipsDescendants = true
		ov.Size = UDim2.fromScale(1, 1)
		ov.Visible = false
		ov.ZIndex = 12

		if type(spec.splashAsset) == "string" and spec.splashAsset ~= "" then
			local sp = add("ImageLabel", ov) :: ImageLabel
			sp.Name = "IntroSplashArt"
			sp.Active = false
			sp.BackgroundTransparency = 1
			sp.Size = UDim2.fromScale(1.06, 1.06)
			sp.AnchorPoint = Vector2.new(0.5, 0.5)
			sp.Position = UDim2.fromScale(0.5, 0.5)
			sp.Image = spec.splashAsset
			sp.ImageTransparency = 0.16
			sp.ScaleType = Enum.ScaleType.Crop
			sp.ZIndex = 1
		end

		if spec.kind == "cinematic" and spec.cinematicFrames and #spec.cinematicFrames > 0 then
			local sbWrap = add("Frame", ov) :: Frame
			sbWrap.Name = "IntroStoryboardFrame"
			sbWrap.AnchorPoint = Vector2.new(0.5, 0.45)
			sbWrap.Position = UDim2.fromScale(0.5, 0.45)
			sbWrap.Size = UDim2.fromOffset(760, 428)
			sbWrap.BackgroundColor3 = C.WindowMatte
			sbWrap.ClipsDescendants = true
			sbWrap.ZIndex = 5
			addCorner(sbWrap, 12)
			addStroke(sbWrap, iAccent, 2.0, Enum.ApplyStrokeMode.Border)

			local sbImg = add("ImageLabel", sbWrap) :: ImageLabel
			sbImg.Name = "IntroStoryboardArt"
			sbImg.BackgroundTransparency = 1
			sbImg.Size = UDim2.fromScale(1, 1)
			sbImg.Image = spec.cinematicFrames[1]
			sbImg.ScaleType = Enum.ScaleType.Crop
			introArtImg = sbImg
		else
			-- Diagonal elemental slash beam strictly behind and right of the hero dash (face clearance!)
			local slashBar = add("Frame", ov) :: Frame
			slashBar.Name = "ElementalSlashBar"
			slashBar.Active = false
			slashBar.AnchorPoint = Vector2.new(0.5, 0.5)
			slashBar.Position = UDim2.fromScale(0.5, 0.46)
			slashBar.Rotation = -5
			slashBar.Size = UDim2.new(1.14, 0, 0, 180)
			slashBar.BackgroundColor3 = C.WindowMatte
			slashBar.BackgroundTransparency = 0.20
			slashBar.BorderSizePixel = 0
			slashBar.ZIndex = 2
			addStroke(slashBar, iAccent, 1.8, Enum.ApplyStrokeMode.Border)

			local dashWrap = add("Frame", ov) :: Frame
			dashWrap.Name = "IntroHeroDash"
			dashWrap.Active = false
			dashWrap.BackgroundColor3 = C.WindowMatte
			dashWrap.BackgroundTransparency = if spec.cutoutAsset then 1 else 0
			dashWrap.AnchorPoint = Vector2.new(0.5, 0.5)
			dashWrap.Position = UDim2.fromScale(-0.10, 0.46)
			dashWrap.Size = if spec.cutoutAsset then UDim2.fromOffset(290, 290) else UDim2.fromOffset(186, 248)
			dashWrap.ClipsDescendants = spec.cutoutAsset == nil
			dashWrap.ZIndex = 6
			if spec.cutoutAsset == nil then
				addCorner(dashWrap, 12)
				addStroke(dashWrap, iAccent, 2.0, Enum.ApplyStrokeMode.Border)
			end
			local dashArt = add("ImageLabel", dashWrap) :: ImageLabel
			dashArt.Name = "HeroDashArt"
			dashArt.BackgroundTransparency = 1
			dashArt.Size = UDim2.fromScale(1, 1)
			dashArt.Image = spec.cutoutAsset or spec.portraitAsset or ""
			dashArt.ScaleType = if spec.cutoutAsset then Enum.ScaleType.Fit else Enum.ScaleType.Crop
			introDashFrame = dashWrap
		end

		-- Callout banner using TitleContent wrapper so UIListLayout never collides with sibling borders
		local banner = add("Frame", ov) :: Frame
		banner.Name = "IntroCalloutBanner"
		banner.Active = false
		banner.BackgroundColor3 = C.WindowMatte
		banner.BackgroundTransparency = 0.06
		banner.AnchorPoint = Vector2.new(0.5, 0.5)
		banner.Position = if spec.kind == "cinematic"
			then UDim2.fromScale(0.5, 0.85)
			else UDim2.fromScale(0.58, 0.46)
		banner.AutomaticSize = Enum.AutomaticSize.XY
		banner.Size = UDim2.fromOffset(0, 0)
		banner.ZIndex = 9
		addCorner(banner, AnimeUiKit.Metrics.CornerRadiusPx)
		addStroke(banner, iAccent, 1.8, Enum.ApplyStrokeMode.Border)

		local contentWrap = add("Frame", banner) :: Frame
		contentWrap.Name = "TitleContent"
		contentWrap.BackgroundTransparency = 1
		contentWrap.AutomaticSize = Enum.AutomaticSize.XY
		contentWrap.Size = UDim2.fromOffset(0, 0)
		contentWrap.ZIndex = 3
		local bMin = add("UISizeConstraint", contentWrap) :: UISizeConstraint
		bMin.MinSize = Vector2.new(220, 52)
		local bPad = add("UIPadding", contentWrap) :: UIPadding
		bPad.PaddingTop = UDim.new(0, 6)
		bPad.PaddingBottom = UDim.new(0, 6)
		bPad.PaddingLeft = UDim.new(0, 22)
		bPad.PaddingRight = UDim.new(0, 22)
		local bList = add("UIListLayout", contentWrap) :: UIListLayout
		bList.FillDirection = Enum.FillDirection.Vertical
		bList.Padding = UDim.new(0, 2)
		bList.HorizontalAlignment = Enum.HorizontalAlignment.Center
		bList.VerticalAlignment = Enum.VerticalAlignment.Center
		bList.SortOrder = Enum.SortOrder.LayoutOrder

		local subLbl = add("TextLabel", contentWrap) :: TextLabel
		subLbl.Name = "IntroSubtitle"
		subLbl.BackgroundTransparency = 1
		subLbl.AutomaticSize = Enum.AutomaticSize.X
		subLbl.Size = UDim2.fromOffset(0, 16)
		subLbl.LayoutOrder = 1
		subLbl.Font = AnimeUiKit.Fonts.Display
		subLbl.Text = string.upper(spec.subtitle)
		subLbl.TextSize = 13
		subLbl.TextColor3 = iAccent

		local callLbl = add("TextLabel", contentWrap) :: TextLabel
		callLbl.Name = "IntroCalloutTitle"
		callLbl.BackgroundTransparency = 1
		callLbl.AutomaticSize = Enum.AutomaticSize.X
		callLbl.Size = UDim2.fromOffset(0, 30)
		callLbl.LayoutOrder = 2
		callLbl.Font = AnimeUiKit.Fonts.Display
		callLbl.Text = string.upper(spec.callout)
		callLbl.TextSize = 24
		callLbl.TextColor3 = C.Ink
		addStroke(callLbl, C.InkStroke, 2.2, Enum.ApplyStrokeMode.Contextual)

		introOverlay = ov
	end

	local finished = false
	local gateOpenedFired = false
	local impactFired = false
	local introImpactFired = false
	local elapsed = 0

	local crackStart = if rank >= 6 then 0.24 elseif rank == 5 then 0.18 else 0.08
	local openStart = if rank >= 6 then 0.56 elseif rank == 5 then 0.42 else 0.20
	local openEnd = if rank >= 6 then 1.00 elseif rank == 5 then 0.80 else 0.46
	local introDur = if introSpec ~= nil then (introSpec.durationSec or 0.78) else 0
	local introStart = if introSpec ~= nil then openEnd - 0.04 else openEnd
	local introEnd = introStart + introDur

	local function finishSequence()
		if finished then
			return
		end
		finished = true
		leftDoor.Visible = false
		rightDoor.Visible = false
		seamGlow.Visible = false
		lightPillar.Visible = false
		if introOverlay ~= nil then
			introOverlay.Visible = false
		end
		if not gateOpenedFired then
			gateOpenedFired = true
			if opts.onGateOpen then
				opts.onGateOpen()
			end
		end
		if not impactFired then
			impactFired = true
			if opts.onRevealImpact then
				opts.onRevealImpact()
			end
		end
		if opts.onComplete then
			opts.onComplete()
		end
	end

	local function start()
		if reduced then
			finishSequence()
			return
		end
		trove:Connect(RunService.Heartbeat, function(dt: number)
			if finished then
				return
			end
			elapsed += dt
			if elapsed < openStart then
				local span = math.max(0.05, openStart - crackStart)
				local crackT = math.clamp((elapsed - crackStart) / span, 0, 1)
				local gap = (if rank >= 6 then 0.05 elseif rank == 5 then 0.035 else 0.018) * easeInOutQuad(crackT)
				leftDoor.Position = UDim2.fromScale(0.50 - gap, 0.5)
				rightDoor.Position = UDim2.fromScale(0.50 + gap, 0.5)
				seamGlow.BackgroundTransparency = math.clamp(0.45 - 0.42 * crackT, 0.02, 0.85)
				lightPillar.Size = UDim2.new(0, math.round(8 + 86 * crackT), 1.04, 0)
				lightPillar.BackgroundTransparency = math.clamp(0.85 - 0.70 * crackT, 0.12, 0.92)
			elseif elapsed < openEnd then
				if not gateOpenedFired then
					gateOpenedFired = true
					if opts.onGateOpen then
						opts.onGateOpen()
					end
				end
				local span = math.max(0.08, openEnd - openStart)
				local openT = easeOutCubic((elapsed - openStart) / span)
				local startGap = if rank >= 6 then 0.05 elseif rank == 5 then 0.035 else 0.018
				leftDoor.Position = UDim2.fromScale((0.50 - startGap) + (-0.20 - (0.50 - startGap)) * openT, 0.5)
				rightDoor.Position = UDim2.fromScale((0.50 + startGap) + (1.20 - (0.50 + startGap)) * openT, 0.5)
				seamGlow.BackgroundTransparency = math.clamp(openT * 1.35, 0, 1)
				lightPillar.Size = UDim2.new(0, math.round(94 + 140 * openT), 1.04, 0)
				lightPillar.BackgroundTransparency = math.clamp(0.15 + 0.85 * openT, 0.1, 1)
			else
				leftDoor.Visible = false
				rightDoor.Visible = false
				seamGlow.Visible = false
				lightPillar.Visible = false
			end

			if introSpec ~= nil and introOverlay ~= nil then
				if elapsed >= introStart and elapsed < introEnd then
					if not introImpactFired then
						introImpactFired = true
						if introSpec.impactFrames and #introSpec.impactFrames > 0 then
							local impactOpts: SakugaImpactOptions = {
								frameMs = introSpec.impactFrameMs or 45,
								zIndex = (opts.zIndex or 40) + 14,
								reducedMotion = reduced,
								onHitStop = introSpec.onHitStop,
								onStageShake = introSpec.onStageShake,
							}
							AnimeUiKit.PlaySakugaImpactFrames(stage, introSpec.impactFrames, impactOpts)
						end
					end
					introOverlay.Visible = true
					local p = math.clamp((elapsed - introStart) / math.max(0.1, introDur), 0, 1)
					if introArtImg ~= nil and introSpec.cinematicFrames and #introSpec.cinematicFrames > 0 then
						local totalF = #introSpec.cinematicFrames
						local idx = math.clamp(math.floor(p * totalF) + 1, 1, totalF)
						introArtImg.Image = introSpec.cinematicFrames[idx]
					elseif introDashFrame ~= nil then
						local dashT = easeOutCubic(math.clamp(p / 0.36, 0, 1))
						introDashFrame.Position = UDim2.fromScale(-0.10 + 0.32 * dashT, 0.46)
					end
				elseif elapsed >= introEnd then
					introOverlay.Visible = false
				end
			end

			if elapsed >= introEnd then
				finishSequence()
			end
		end)
	end

	stage.Parent = opts.parent
	return {
		Root = trove:Add(stage),
		Start = start,
		Skip = finishSequence,
		Destroy = function()
			finished = true
			trove:Clean()
		end,
		Trove = trove,
	}
end

-- Backwards-compatible matte obsidian glass panel (pure Frame + ClipsDescendants, never persistent CanvasGroup).
function AnimeUiKit.CreateGlassPanel(opts: Dict)
	local trove = AnimeUiKit.CreateTrove()
	local hasTitle = type(opts.title) == "string"
	local root = Instance.new("Frame")
	root.Name = opts.name or "ObsidianPanel"
	root.Size = opts.size or UDim2.fromOffset(420, 300)
	root.Position = opts.position or UDim2.fromScale(0.5, 0.5)
	root.AnchorPoint = opts.anchorPoint or Vector2.new(0.5, 0.5)
	root.ClipsDescendants = true
	AnimeUiKit.ApplyGlass(root, opts)

	local pad = add("UIPadding", root) :: UIPadding
	local p = UDim.new(0, 16)
	pad.PaddingTop, pad.PaddingBottom, pad.PaddingLeft, pad.PaddingRight = p, p, p, p

	if hasTitle then
		local h = add("TextLabel", root) :: TextLabel
		h.Name = "Header"
		h.BackgroundTransparency = 1
		h.Size = UDim2.new(1, 0, 0, 28)
		h.Font = AnimeUiKit.Fonts.Display
		h.TextSize = 20
		h.TextXAlignment = Enum.TextXAlignment.Left
		h.TextColor3 = C.Ink
		h.TextStrokeTransparency = 0.55
		h.Text = string.upper(opts.title)
	end

	local content = add("Frame", root) :: Frame
	content.Name = "Content"
	content.BackgroundTransparency = 1
	content.Size = if hasTitle then UDim2.new(1, 0, 1, -36) else UDim2.fromScale(1, 1)
	content.Position = if hasTitle then UDim2.fromOffset(0, 36) else UDim2.new()
	root.Parent = opts.parent
	return { Root = trove:Add(root), Content = content, Trove = trove }
end

-- Backwards-compatible CTA button delegating to True Dark ACX flat-bevel styling.
function AnimeUiKit.CreateButton(opts: Dict)
	local res = AnimeUiKit.CreateActionButton({
		name = opts.name or "AcxButton",
		text = opts.text or "CONFIRM",
		variant = if opts.accent then "success" else (opts.variant or "neutral"),
		size = opts.size or UDim2.fromOffset(168, 48),
		position = opts.position or UDim2.new(),
		costPillText = opts.costPillText,
		costPillIcon = opts.costPillIcon,
		hero = opts.hero,
		icon = opts.icon,
		iconSlot = opts.iconSlot,
		iconPopout = opts.iconPopout,
		iconGapPx = opts.iconGapPx,
		lipPx = opts.lipPx or 0,
		onClick = opts.onClick,
		parent = opts.parent,
	})
	return { Button = res.Button, Root = res.Root, Trove = res.Trove }
end

function AnimeUiKit.CreateStudioViewport(opts: Dict)
	local trove = AnimeUiKit.CreateTrove()
	local rarity = AnimeUiKit.RarityColors[opts.rarity or "Common"] or AnimeUiKit.RarityColors.Common
	local fill = math.clamp(opts.targetFill or 0.70, 0.65, 0.75)
	local fov = (opts.fov or 34) :: number

	local holder = Instance.new("Frame")
	holder.Name = "StudioViewportHolder"
	holder.BackgroundTransparency = 1
	holder.Size = opts.size or UDim2.fromScale(1, 1)

	local sb = add("Frame", holder) :: Frame
	sb.Name = "RaritySunburst"
	sb.Size = UDim2.fromScale(0.92, 0.92)
	sb.Position = UDim2.fromScale(0.5, 0.5)
	sb.AnchorPoint = Vector2.new(0.5, 0.5)
	sb.BackgroundColor3 = rarity
	sb.BackgroundTransparency = 0.68
	addCorner(sb, 999)
	local sbGrad = add("UIGradient", sb) :: UIGradient
	sbGrad.Transparency = NumberSequence.new(0.15, 1)

	local vp = add("ViewportFrame", holder) :: ViewportFrame
	vp.Name = "StudioViewport"
	vp.Size = UDim2.fromScale(1, 1)
	vp.BackgroundTransparency = 1
	vp.Ambient = Color3.fromRGB(205, 215, 235)
	vp.LightColor = Color3.fromRGB(255, 246, 224)
	vp.LightDirection = Vector3.new(-1, -1.2, -0.8)

	local clone = (opts.subject :: Instance):Clone()
	clone.Parent = add("WorldModel", vp)
	local size = Vector3.new(2, 2, 2)
	if clone:IsA("Model") then
		clone:PivotTo(CFrame.new())
		local _, bs = clone:GetBoundingBox()
		size = bs
	elseif clone:IsA("BasePart") then
		clone.CFrame = CFrame.new()
		size = clone.Size
	end

	local dist = (math.max(size.X, size.Y, 0.1) * 0.5 / (fill * math.tan(math.rad(fov * 0.5)))) + size.Z * 0.5
	local cam = add("Camera", vp) :: Camera
	local angle = 0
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
