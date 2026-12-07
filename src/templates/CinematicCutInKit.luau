--!strict
-- CinematicCutInKit: 24 FPS (0.50s / 12-frame) chained cut-in banner with transient CanvasGroup lifecycle,
-- multi-frame Anime Sakuga Impact Frame bursts (~45ms/frame synced with HitStop & StageShake),
-- fixed CinematicTitleBanner (TitleContent wrapper preventing sibling layout collision),
-- strict portrait face clearance, and FX FULL / FAST / OFF + AFK bypass.
-- Sloppy generic spinning radial speed-line overlays are explicitly forbidden.

export type FxMode = "FULL" | "FAST" | "OFF"

export type CinematicSpec = {
	frames: { string },
	fps: number,
	impactFrame: number,
	title: string?,
	subtitle: string?,
	accentColor: Color3?,
	portraitUri: string?,
	-- 4-6 bespoke high-contrast Anime Sakuga Impact Frames (~45ms/frame).
	-- Replaces sloppy generic spinning radial speed lines.
	impactFrames: { string }?,
	impactFrameMs: number?,
}

export type PlayOptions = {
	skipForAfk: boolean?,
	reducedMotion: boolean?,
	fxMode: FxMode?,
	isMobile: boolean?,
	onImpact: (() -> ())?,
	onHitStop: (() -> ())?,
	onStageShake: ((trauma: number) -> ())?,
	onSound: ((cue: string) -> ())?,
}

local CinematicCutInKit = {}

local OBSIDIAN_BG = Color3.fromRGB(7, 9, 15) -- #07090F
local BANNER_BG = Color3.fromRGB(11, 14, 20) -- #0B0E14
local LETTERBOX_BG = Color3.fromRGB(5, 7, 11) -- #05070B
local INK_BLACK = Color3.fromRGB(5, 7, 11) -- #05070B

local function computeGradientPair(base: Color3): (Color3, Color3)
	local h, s, v = base:ToHSV()
	local topCol = Color3.fromHSV(h, math.clamp(s * 0.94, 0, 1), math.clamp(v * 1.10, 0, 1))
	local botCol = Color3.fromHSV(h, math.clamp(s * 1.04, 0, 1), math.clamp(v * 0.84, 0, 1))
	return topCol, botCol
end

-- Fixed CinematicTitleBanner: isolates UIListLayout + UIPadding inside a dedicated TitleContent
-- wrapper Frame so decorative sibling overlays (BannerRim / strokes) NEVER collide with title text.
function CinematicCutInKit.buildTitleBanner(
	parent: Instance,
	titleText: string,
	subtitleText: string?,
	accentColor: Color3,
	hasStoryboard: boolean,
	isMobile: boolean?
): Frame
	local mobile = isMobile == true
	local banner = Instance.new("Frame")
	banner.Name = "CinematicTitleBanner"
	banner.Active = false
	banner.BackgroundColor3 = BANNER_BG
	banner.BackgroundTransparency = 0.08
	banner.AnchorPoint = Vector2.new(0.5, 1)
	-- Positioned strictly clear of top/bottom letterbox bars and character portrait face
	banner.Position = if hasStoryboard
		then UDim2.fromScale(0.5, if mobile then 0.88 else 0.89)
		else UDim2.fromScale(0.56, if mobile then 0.66 else 0.62)
	banner.AutomaticSize = Enum.AutomaticSize.XY
	banner.Size = UDim2.fromOffset(0, 0)
	banner.ZIndex = 9
	banner.Parent = parent

	local bCorner = Instance.new("UICorner")
	bCorner.CornerRadius = UDim.new(0, 10)
	bCorner.Parent = banner

	local bMin = Instance.new("UISizeConstraint")
	bMin.MinSize = Vector2.new(220, 52)
	bMin.Parent = banner

	local bStroke = Instance.new("UIStroke")
	bStroke.Color = accentColor
	bStroke.Thickness = 2.4
	bStroke.ApplyStrokeMode = Enum.ApplyStrokeMode.Border
	bStroke.Parent = banner

	-- Decorative rim sits cleanly as a sibling of TitleContent (never affected by UIListLayout!)
	local rim = Instance.new("Frame")
	rim.Name = "BannerRim"
	rim.Active = false
	rim.BackgroundTransparency = 1
	rim.Size = UDim2.fromScale(1, 1)
	rim.ZIndex = 2
	rim.Parent = banner
	local rCorner = Instance.new("UICorner")
	rCorner.CornerRadius = UDim.new(0, 10)
	rCorner.Parent = rim
	local rStroke = Instance.new("UIStroke")
	rStroke.Color = Color3.new(1, 1, 1)
	rStroke.Thickness = 1.2
	rStroke.Transparency = 0.72
	rStroke.Parent = rim

	-- Dedicated TitleContent wrapper prevents sibling layout collision
	local content = Instance.new("Frame")
	content.Name = "TitleContent"
	content.Active = false
	content.BackgroundTransparency = 1
	content.AutomaticSize = Enum.AutomaticSize.XY
	content.Size = UDim2.fromOffset(0, 0)
	content.ZIndex = 3
	content.Parent = banner

	local cMin = Instance.new("UISizeConstraint")
	cMin.MinSize = Vector2.new(220, 52)
	cMin.Parent = content

	local cPad = Instance.new("UIPadding")
	cPad.PaddingTop = UDim.new(0, 6)
	cPad.PaddingBottom = UDim.new(0, 6)
	cPad.PaddingLeft = UDim.new(0, 24)
	cPad.PaddingRight = UDim.new(0, 24)
	cPad.Parent = content

	local cList = Instance.new("UIListLayout")
	cList.FillDirection = Enum.FillDirection.Vertical
	cList.Padding = UDim.new(0, 2)
	cList.HorizontalAlignment = Enum.HorizontalAlignment.Center
	cList.VerticalAlignment = Enum.VerticalAlignment.Center
	cList.SortOrder = Enum.SortOrder.LayoutOrder
	cList.Parent = content

	if type(subtitleText) == "string" and subtitleText ~= "" then
		local sub = Instance.new("TextLabel")
		sub.Name = "CutInSubtitle"
		sub.Active = false
		sub.BackgroundTransparency = 1
		sub.AutomaticSize = Enum.AutomaticSize.X
		sub.Size = UDim2.fromOffset(0, 16)
		sub.LayoutOrder = 1
		sub.Font = Enum.Font.GothamBold
		sub.Text = string.upper(subtitleText)
		sub.TextSize = 13
		sub.TextColor3 = accentColor
		sub.Parent = content
	end

	local title = Instance.new("TextLabel")
	title.Name = "CutInTitle"
	title.Active = false
	title.BackgroundTransparency = 1
	title.AutomaticSize = Enum.AutomaticSize.X
	title.Size = UDim2.fromOffset(0, if mobile then 24 else 32)
	title.LayoutOrder = 2
	title.Font = Enum.Font.GothamBold
	title.Text = string.upper(titleText)
	title.TextSize = if mobile then 20 else 28
	title.TextColor3 = Color3.fromRGB(255, 255, 255)
	title.Parent = content

	local tStroke = Instance.new("UIStroke")
	tStroke.Color = INK_BLACK
	tStroke.Thickness = 2.5
	tStroke.ApplyStrokeMode = Enum.ApplyStrokeMode.Contextual
	tStroke.Parent = title

	return banner
end

-- Plays a 4-6 frame high-contrast Anime Sakuga Impact Frame sequence (~45ms/frame) synced with
-- HitStop + StageShake. Zero sloppy generic spinning radial speed lines.
local function playSakugaBurst(
	holder: Instance,
	impactFrames: { string },
	frameMs: number,
	opts: PlayOptions
)
	if opts.reducedMotion == true or #impactFrames == 0 then
		return
	end
	local burstImg = Instance.new("ImageLabel")
	burstImg.Name = "SakugaImpactFrame"
	burstImg.Active = false
	burstImg.BackgroundTransparency = 1
	burstImg.Size = UDim2.fromScale(1, 1)
	burstImg.ImageColor3 = Color3.new(1, 1, 1)
	burstImg.ScaleType = Enum.ScaleType.Crop
	burstImg.ZIndex = 11
	burstImg.Parent = holder

	local stepSec = math.clamp(frameMs / 1000, 0.025, 0.08)
	for _, uri in ipairs(impactFrames) do
		if not holder.Parent then
			return
		end
		burstImg.Image = uri
		task.wait(stepSec)
	end
	if burstImg.Parent then
		burstImg:Destroy()
	end
end

local function buildLetterboxBar(
	parent: Instance,
	name: string,
	isTop: boolean,
	accentColor: Color3,
	isMobile: boolean
): Frame
	local topAcc, botAcc = computeGradientPair(accentColor)
	local bar = Instance.new("Frame")
	bar.Name = name
	bar.Active = false
	bar.AnchorPoint = Vector2.new(0.5, if isTop then 0 else 1)
	bar.Position = UDim2.new(0.5, 0, if isTop then 0 else 1, if isTop then -6 else 6)
	bar.Size = UDim2.new(1.12, 0, 0, if isMobile then 30 else 48)
	bar.Rotation = -1.8
	bar.BackgroundColor3 = LETTERBOX_BG
	bar.BorderSizePixel = 0
	bar.ClipsDescendants = true
	bar.ZIndex = 8
	bar.Parent = parent

	local rim = Instance.new("Frame")
	rim.Name = name .. "Rim"
	rim.Active = false
	rim.AnchorPoint = Vector2.new(0, if isTop then 1 else 0)
	rim.Position = UDim2.fromScale(0, if isTop then 1 else 0)
	rim.Size = UDim2.new(1, 0, 0, 3)
	rim.BackgroundColor3 = Color3.new(1, 1, 1)
	rim.BorderSizePixel = 0
	rim.Parent = bar

	local grad = Instance.new("UIGradient")
	grad.Color = ColorSequence.new({
		ColorSequenceKeypoint.new(0, botAcc),
		ColorSequenceKeypoint.new(0.5, topAcc),
		ColorSequenceKeypoint.new(1, botAcc),
	})
	grad.Parent = rim
	return bar
end

function CinematicCutInKit.play(
	parent: Instance,
	specOrSequenceId: CinematicSpec | string,
	optionsOrFrameMs: (PlayOptions | number)?,
	_legacyFrameCount: number?,
	legacyFxMode: FxMode?
): CanvasGroup?
	local spec: CinematicSpec
	local opts: PlayOptions
	if type(specOrSequenceId) == "table" then
		spec = specOrSequenceId :: CinematicSpec
		opts = (if type(optionsOrFrameMs) == "table" then optionsOrFrameMs else {}) :: PlayOptions
	else
		local frameMs = if type(optionsOrFrameMs) == "number" then optionsOrFrameMs else (1000 / 24)
		spec = {
			frames = {},
			fps = math.max(12, math.round(1000 / math.max(1, frameMs))),
			impactFrame = 6,
			title = tostring(specOrSequenceId),
		}
		opts = { fxMode = legacyFxMode }
	end

	local fxMode: FxMode = opts.fxMode or "FULL"
	if opts.skipForAfk == true or fxMode == "OFF" then
		if opts.onImpact then
			opts.onImpact()
		end
		return nil
	end

	local hasStoryboard = #spec.frames > 0
	if not hasStoryboard and (spec.portraitUri == nil or spec.portraitUri == "") then
		if opts.onImpact then
			opts.onImpact()
		end
		return nil
	end

	local accent = spec.accentColor or Color3.fromRGB(139, 92, 246)
	local mobile = opts.isMobile == true

	-- Transient CanvasGroup mounted ONLY during playback and destroyed immediately on completion.
	local holder = Instance.new("CanvasGroup")
	holder.Name = "CinematicCutInTransient"
	holder.BackgroundColor3 = OBSIDIAN_BG
	holder.BackgroundTransparency = 0.14
	holder.BorderSizePixel = 0
	holder.Size = UDim2.fromScale(1, 1)
	holder.ZIndex = 48
	holder.Parent = parent

	buildLetterboxBar(holder, "TopLetterboxBar", true, accent, mobile)
	buildLetterboxBar(holder, "BottomLetterboxBar", false, accent, mobile)

	local img: ImageLabel
	if hasStoryboard then
		local wrap = Instance.new("Frame")
		wrap.Name = "StoryboardFrameWrap"
		wrap.AnchorPoint = Vector2.new(0.5, 0.46)
		wrap.Position = UDim2.fromScale(0.5, 0.46)
		wrap.Size = if mobile then UDim2.fromOffset(448, 252) else UDim2.fromOffset(768, 432)
		wrap.BackgroundColor3 = BANNER_BG
		wrap.ClipsDescendants = true
		wrap.ZIndex = 4
		wrap.Parent = holder

		local wCorner = Instance.new("UICorner")
		wCorner.CornerRadius = UDim.new(0, 12)
		wCorner.Parent = wrap
		local wStroke = Instance.new("UIStroke")
		wStroke.Color = accent
		wStroke.Thickness = 3
		wStroke.Parent = wrap

		img = Instance.new("ImageLabel")
		img.Name = "StoryboardImage"
		img.BackgroundTransparency = 1
		img.Size = UDim2.fromScale(1, 1)
		img.ScaleType = Enum.ScaleType.Crop
		img.ZIndex = 1
		img.Parent = wrap
	else
		-- Diagonal manga portrait stage with strict face clearance:
		-- EnergySlashRibbon starts at X = 0.28 strictly BEHIND & RIGHT of MangaPortraitFrame (ZIndex 6).
		local band = Instance.new("Frame")
		band.Name = "DiagonalMangaBand"
		band.BackgroundColor3 = Color3.fromRGB(14, 18, 28)
		band.BackgroundTransparency = 0.06
		band.AnchorPoint = Vector2.new(0.5, 0.5)
		band.Position = UDim2.fromScale(0.5, 0.49)
		band.Rotation = -4
		band.Size = if mobile then UDim2.new(1.08, 0, 0, 132) else UDim2.new(1.08, 0, 0, 204)
		band.ClipsDescendants = true
		band.ZIndex = 4
		band.Parent = holder

		local bStroke = Instance.new("UIStroke")
		bStroke.Color = accent
		bStroke.Thickness = 3
		bStroke.Parent = band

		local topAcc, _ = computeGradientPair(accent)
		local ribbon = Instance.new("Frame")
		ribbon.Name = "EnergySlashRibbon"
		ribbon.Active = false
		ribbon.AnchorPoint = Vector2.new(0, 0.5)
		ribbon.Position = UDim2.fromScale(0.28, 0.5)
		ribbon.Size = UDim2.new(0.76, 0, 0, if mobile then 26 else 40)
		ribbon.BackgroundColor3 = Color3.new(1, 1, 1)
		ribbon.BackgroundTransparency = 0.42
		ribbon.BorderSizePixel = 0
		ribbon.ZIndex = 2
		ribbon.Parent = band

		local rGrad = Instance.new("UIGradient")
		rGrad.Color = ColorSequence.new({
			ColorSequenceKeypoint.new(0, accent),
			ColorSequenceKeypoint.new(0.55, topAcc),
			ColorSequenceKeypoint.new(1, Color3.fromRGB(255, 253, 249)),
		})
		rGrad.Transparency = NumberSequence.new({
			NumberSequenceKeypoint.new(0, 1),
			NumberSequenceKeypoint.new(0.18, 0.20),
			NumberSequenceKeypoint.new(0.85, 0.05),
			NumberSequenceKeypoint.new(1, 0.65),
		})
		rGrad.Parent = ribbon

		-- Portrait framed cleanly on left at top ZIndex with zero bright beams crossing face/eyes
		local pFrame = Instance.new("Frame")
		pFrame.Name = "MangaPortraitFrame"
		pFrame.BackgroundColor3 = BANNER_BG
		pFrame.AnchorPoint = Vector2.new(0, 0.5)
		pFrame.Position = UDim2.fromScale(0.06, 0.5)
		pFrame.Size = if mobile then UDim2.fromOffset(96, 124) else UDim2.fromOffset(152, 196)
		pFrame.ClipsDescendants = true
		pFrame.ZIndex = 6
		pFrame.Parent = band

		local pCorner = Instance.new("UICorner")
		pCorner.CornerRadius = UDim.new(0, 10)
		pCorner.Parent = pFrame
		local pStroke = Instance.new("UIStroke")
		pStroke.Color = accent
		pStroke.Thickness = 2.4
		pStroke.Parent = pFrame

		img = Instance.new("ImageLabel")
		img.Name = "MangaPortrait"
		img.BackgroundTransparency = 1
		img.Size = UDim2.fromScale(1, 1)
		img.Image = spec.portraitUri or ""
		img.ScaleType = Enum.ScaleType.Crop
		img.ZIndex = 1
		img.Parent = pFrame
	end

	if type(spec.title) == "string" and spec.title ~= "" then
		CinematicCutInKit.buildTitleBanner(holder, spec.title, spec.subtitle, accent, hasStoryboard, mobile)
	end

	-- Impact flash strictly capped <= 0.42 opacity so character face & impact art remain crystal clear.
	local flash = Instance.new("Frame")
	flash.Name = "ImpactFlashOverlay"
	flash.Active = false
	flash.BackgroundColor3 = Color3.fromRGB(255, 250, 242)
	flash.BackgroundTransparency = 1
	flash.BorderSizePixel = 0
	flash.Size = UDim2.fromScale(1, 1)
	flash.ZIndex = 10
	flash.Parent = holder

	task.spawn(function()
		local speedMult = if fxMode == "FAST" then 1.55 else 1.0
		local dt = (1 / math.max(12, spec.fps)) / speedMult
		if opts.onSound then
			opts.onSound("cinematic_charge")
		end

		if opts.reducedMotion == true then
			if hasStoryboard then
				local idx = math.clamp(spec.impactFrame, 1, #spec.frames)
				img.Image = spec.frames[idx]
			end
			if opts.onImpact then
				opts.onImpact()
			end
			task.wait(0.18 / speedMult)
		elseif hasStoryboard then
			for i, frameUri in ipairs(spec.frames) do
				if not holder.Parent then
					return
				end
				img.Image = frameUri
				if i == spec.impactFrame then
					flash.BackgroundTransparency = 0.58 -- capped <= 0.42 alpha for face clarity
					if opts.onHitStop then
						opts.onHitStop()
					end
					if opts.onStageShake then
						opts.onStageShake(0.48)
					end
					if opts.onSound then
						opts.onSound("cinematic_impact")
					end
					if opts.onImpact then
						opts.onImpact()
					end
					if spec.impactFrames and #spec.impactFrames > 0 then
						playSakugaBurst(holder, spec.impactFrames, spec.impactFrameMs or 45, opts)
					else
						task.wait(dt)
					end
					flash.BackgroundTransparency = 1
				else
					task.wait(dt)
				end
			end
		else
			task.wait(0.18 / speedMult)
			flash.BackgroundTransparency = 0.64
			if opts.onHitStop then
				opts.onHitStop()
			end
			if opts.onStageShake then
				opts.onStageShake(0.36)
			end
			if opts.onSound then
				opts.onSound("cinematic_impact")
			end
			if opts.onImpact then
				opts.onImpact()
			end
			if spec.impactFrames and #spec.impactFrames > 0 then
				playSakugaBurst(holder, spec.impactFrames, spec.impactFrameMs or 45, opts)
			else
				task.wait(0.10 / speedMult)
			end
			flash.BackgroundTransparency = 1
			task.wait(0.16 / speedMult)
		end

		if holder.Parent then
			holder:Destroy()
		end
	end)

	return holder
end

return CinematicCutInKit
