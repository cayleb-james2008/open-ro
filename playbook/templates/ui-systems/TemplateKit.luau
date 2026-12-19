--[[ Open-Ro UI TemplateKit — shared primitives for the ui-systems templates.

     One kit, 4 themes (themes/*.luau) x 5 layouts (LayoutCatalog.luau).
     Every page builder is made with Kit.definePage and has the signature

         builder(parent, theme, data?, callbacks?, layoutId?) -> shell

     layoutId: "L1".."L5", a full id ("L2_HeroShowcaseLeft"), or a game name
     from LayoutCatalog.GAMES. Missing data falls back to the page's demo data.

     House rules enforced here (Anime Reborn bar, playbook/references/ui-bar-anime-reborn):
       - no text below Kit.MIN_TEXT (12) - Kit.make raises at build time;
       - buttons get exactly one motion: 1.04x hover, 0.95x press (Kit.bindMotion),
         no spin, wobble or bounce;
       - every item / unit / NPC slot is an art slot (ImageLabel or ViewportFrame
         with an ArtKind attribute) the game fills with real art or a live avatar.
     Requires the host ScreenGui to use ZIndexBehavior = Sibling. ]]

local Catalog = require(script.Parent.LayoutCatalog)
local Assets = require(script.Parent.AssetManifest)

local Kit = {}
Kit.Catalog = Catalog
Kit.Assets = Assets
Kit.MIN_TEXT = 12
Kit.MOTION = { hover = 1.04, press = 0.95, time = 0.08 }
-- Top-left header plaque geometry (shell px). Each theme provides exact pixel-measured titleSafeRect = { x0, y0, x1, y1 }.
Kit.RIBBON = { x = -16, y = -28, minW = 336, h = 76, charW = 15.5, padX = 28 }

--- Compute plaque rect {x,y,w,h} and inner title rect {x,y,w,h} + font size strictly inside theme.titleSafeRect.
function Kit.plaqueGeometry(theme: any, title: string, shellW: number?): ({ number }, { number }, number)
	local R = Kit.RIBBON
	local safe = theme.titleSafeRect or { x0 = 0.14, y0 = 0.24, x1 = 0.86, y1 = 0.76 }
	local safeWFrac = math.max(0.4, safe.x1 - safe.x0)
	local needTextW = #title * R.charW + R.padX
	local maxW = if shellW then math.max(R.minW, shellW - 140) else 520
	local w = math.clamp(math.ceil(needTextW / safeWFrac), R.minW, maxW)
	local h = R.h
	local plaque = { R.x, R.y, w, h }
	local tx = R.x + math.ceil(w * safe.x0)
	local ty = R.y + math.ceil(h * safe.y0)
	local tw = math.floor(w * safe.x1) - math.ceil(w * safe.x0)
	local th = math.floor(h * safe.y1) - math.ceil(h * safe.y0)
	local textSize = math.clamp(math.floor(th * 0.64), 19, 24)
	return plaque, { tx, ty, tw, th }, textSize
end

local rgb = Color3.fromRGB
local WHITE = Color3.new(1, 1, 1)
local BLACK = Color3.new(0, 0, 0)

Kit.RARITY = {
	Common = rgb(150, 160, 180),
	Uncommon = rgb(74, 196, 98),
	Rare = rgb(56, 144, 255),
	Epic = rgb(170, 78, 255),
	Legendary = rgb(255, 170, 30),
	Mythic = rgb(255, 64, 150),
	Secret = rgb(236, 44, 60),
}
Kit.RARITY_ORDER = { "Common", "Uncommon", "Rare", "Epic", "Legendary", "Mythic", "Secret" }

local TOKEN_DEFAULTS = {
	positive = rgb(92, 228, 120),
	negative = rgb(255, 86, 96),
	currency = rgb(255, 208, 72),
	speech = rgb(250, 250, 252),
	speechText = rgb(24, 26, 36),
}

function Kit.darker(c: Color3, k: number): Color3
	return c:Lerp(BLACK, k)
end

function Kit.lighter(c: Color3, k: number): Color3
	return c:Lerp(WHITE, k)
end

local darker, lighter = Kit.darker, Kit.lighter

function Kit.tok(theme: any, key: string): any
	local v = theme[key]
	if v ~= nil then
		return v
	end
	return TOKEN_DEFAULTS[key]
end

function Kit.rarity(theme: any, name: string?): Color3
	local r = theme.rarity
	return (r and name and r[name]) or Kit.RARITY[name or "Common"] or Kit.RARITY.Common
end

function Kit.accent(theme: any, key: string?): Color3
	return (key and theme.headerAccents and theme.headerAccents[key]) or theme.headerDefault
end

------------------------------------------------------------------------------
-- Instance factory
------------------------------------------------------------------------------

local TEXT_CLASSES = { TextLabel = true, TextButton = true, TextBox = true }
local GUI_CLASSES = {
	Frame = true,
	TextLabel = true,
	TextButton = true,
	TextBox = true,
	ImageLabel = true,
	ImageButton = true,
	ScrollingFrame = true,
	ViewportFrame = true,
	CanvasGroup = true,
}

function Kit.make(class: string, props: { [string]: any }, children: { Instance }?): any
	local inst = Instance.new(class)
	if GUI_CLASSES[class] and props.BorderSizePixel == nil then
		(inst :: any).BorderSizePixel = 0
	end
	if TEXT_CLASSES[class] then
		local size = props.TextSize or 14
		if size < Kit.MIN_TEXT then
			error(`TemplateKit: TextSize {size} below the {Kit.MIN_TEXT}px floor ("{props.Text or props.Name}")`, 2)
		end
	end
	for k, v in props do
		if k ~= "Parent" then
			(inst :: any)[k] = v
		end
	end
	for _, child in children or {} do
		child.Parent = inst
	end
	inst.Parent = props.Parent
	return inst
end

local make = Kit.make

function Kit.corner(px: number): UICorner
	return make("UICorner", { CornerRadius = UDim.new(0, px) })
end

function Kit.round(): UICorner
	return make("UICorner", { CornerRadius = UDim.new(1, 0) })
end

function Kit.stroke(color: Color3, thickness: number?, transparency: number?, border: boolean?): UIStroke
	return make("UIStroke", {
		Color = color,
		Thickness = thickness or 1.5,
		Transparency = transparency or 0,
		ApplyStrokeMode = if border then Enum.ApplyStrokeMode.Border else Enum.ApplyStrokeMode.Contextual,
	})
end

function Kit.vgradient(top: Color3, bottom: Color3, tTop: number?, tBottom: number?): UIGradient
	return make("UIGradient", {
		Color = ColorSequence.new(top, bottom),
		Transparency = NumberSequence.new(tTop or 0, tBottom or 0),
		Rotation = 90,
	})
end

function Kit.hgradient(left: Color3, right: Color3, tLeft: number?, tRight: number?): UIGradient
	return make("UIGradient", {
		Color = ColorSequence.new(left, right),
		Transparency = NumberSequence.new(tLeft or 0, tRight or 0),
		Rotation = 0,
	})
end

local function rectProps(r: { number }): (UDim2, UDim2)
	return UDim2.fromOffset(r[1], r[2]), UDim2.fromOffset(r[3], r[4])
end

--- Mark an element that intentionally pokes outside its parent (tags, ribbon, close badge).
function Kit.allowOverflow(inst: Instance): Instance
	inst:SetAttribute("AllowOverflow", true)
	return inst
end

--- Roblox asset id for an image piece: theme.assetIds override, else AssetManifest id, else "".
function Kit.assetId(theme: any, group: string, key: string): string
	local override = theme.assetIds and theme.assetIds[key]
	if override then
		return override
	end
	local e = Assets[group] and Assets[group][key]
	return if e then e.id else ""
end

--- Image piece from AssetManifest (ribbon, close badge...). Records the repo file for previews.
function Kit.imagePiece(parent: Instance, theme: any, class: string, key: string, r: { number }, props: { [string]: any }?): any
	local e = Assets.ui[key]
	assert(e, `Kit.imagePiece: {key} missing from AssetManifest.ui`)
	local p = props or {}
	local img = make(class, {
		Name = p.Name or key,
		Position = UDim2.fromOffset(r[1], r[2]),
		Size = UDim2.fromOffset(r[3], r[4]),
		BackgroundTransparency = 1,
		Image = Kit.assetId(theme, "ui", key),
		ImageColor3 = p.ImageColor3 or WHITE,
		ScaleType = Enum.ScaleType.Stretch,
		ZIndex = p.ZIndex or 20,
		Parent = parent,
	})
	if class == "ImageButton" then
		img.AutoButtonColor = false
	end
	img:SetAttribute("ImageSrc", e.src)
	return img
end

------------------------------------------------------------------------------
-- Text
------------------------------------------------------------------------------

--[[ opts: size, font ("head"|"body"|"medium"), color, x ("Left"|"Center"|"Right"),
     y ("Top"|"Center"|"Bottom"), wrap, stroke (number thickness | false), z, name ]]
function Kit.label(parent: Instance, theme: any, text: string, r: { number }, opts: { [string]: any }?): TextLabel
	local o = opts or {}
	local font = if o.font == "body" then theme.bodyFont elseif o.font == "medium" then Enum.Font.GothamMedium else theme.font
	local pos, size = rectProps(r)
	local strokeThickness = o.stroke
	if strokeThickness == nil then
		strokeThickness = if o.font == "body" or o.font == "medium" then false else math.clamp((o.size or 14) / 10, 1.2, 2.6)
	end
	local lbl = make("TextLabel", {
		Name = o.name or "Label",
		Position = pos,
		Size = size,
		BackgroundTransparency = 1,
		Font = font,
		Text = text,
		TextColor3 = o.color or theme.textPrimary,
		TextSize = o.size or 14,
		TextWrapped = o.wrap == true,
		TextXAlignment = Enum.TextXAlignment[o.x or "Left"],
		TextYAlignment = Enum.TextYAlignment[o.y or "Center"],
		ZIndex = o.z or 6,
		Parent = parent,
	})
	if strokeThickness then
		Kit.stroke(theme.strokeDark, strokeThickness).Parent = lbl
	end
	return lbl
end

------------------------------------------------------------------------------
-- Surfaces
------------------------------------------------------------------------------

--[[ Card surface. opts: accent (stroke + top tint), fill ("card"|"inset"|"panel"|Color3),
     radius, strokeT (thickness), glow (bool: stronger accent stroke), name, clip ]]
function Kit.panel(parent: Instance, theme: any, r: { number }, opts: { [string]: any }?): Frame
	local o = opts or {}
	local fill = o.fill
	local bg = if typeof(fill) == "Color3"
		then fill
		elseif fill == "inset" then theme.insetBg
		elseif fill == "panel" then theme.panelBg
		else theme.cardBg
	local accent = o.accent
	local pos, size = rectProps(r)
	-- UIGradient multiplies the fill, so the base is the light top colour and the
	-- gradient darkens towards the bottom.
	local top = if accent then bg:Lerp(accent, 0.16) else lighter(bg, 0.05)
	local baseStroke = theme.cardStrokeThickness or 1.4
	local frame = make("Frame", {
		Name = o.name or "Panel",
		Position = pos,
		Size = size,
		BackgroundColor3 = top,
		ClipsDescendants = o.clip == true,
		ZIndex = o.z or 4,
		Parent = parent,
	}, {
		Kit.corner(o.radius or theme.cardRadius),
		Kit.stroke(accent or theme.strokeHairline, o.strokeT or (if o.glow then baseStroke + 0.8 else baseStroke), if accent and not o.glow then 0.2 else 0, true),
	})
	Kit.vgradient(WHITE, if accent then rgb(150, 150, 158) else rgb(205, 205, 212)).Parent = frame
	return frame
end

--- Style-specific native backdrop texture: bokeh, forged_filigree, cyber_grid, comic_halftone, or stone_vignette.
function Kit.backdrop(parent: Instance, theme: any, w: number, h: number): Frame
	local kind = theme.backdropKind or "bokeh"
	local layer = make("Frame", {
		Name = "Backdrop_" .. kind,
		Size = UDim2.fromScale(1, 1),
		BackgroundTransparency = 1,
		ClipsDescendants = true,
		ZIndex = 1,
		Parent = parent,
	})
	if kind == "cyber_grid" then
		-- Crisp sci-fi orthogonal scanline + vertical tech grid
		local stepX, stepY = 64, 52
		local idx = 0
		for x = stepX, w - 16, stepX do
			idx += 1
			make("Frame", {
				Name = "GridV" .. idx,
				Position = UDim2.fromOffset(x, 0),
				Size = UDim2.fromOffset(1, h),
				BackgroundColor3 = theme.bokehColor,
				BackgroundTransparency = 0.90,
				ZIndex = 1,
				Parent = layer,
			})
		end
		for y = stepY, h - 16, stepY do
			idx += 1
			make("Frame", {
				Name = "GridH" .. idx,
				Position = UDim2.fromOffset(0, y),
				Size = UDim2.fromOffset(w, 1),
				BackgroundColor3 = theme.bokehColor,
				BackgroundTransparency = 0.90,
				ZIndex = 1,
				Parent = layer,
			})
		end
	elseif kind == "comic_halftone" then
		-- Diagonal corner halftone dot matrices for Arcade Cel Pop
		local idx = 0
		for row = 0, 5 do
			for col = 0, 7 - row do
				idx += 1
				local d = math.max(5, 13 - row - math.floor(col * 0.6))
				make("Frame", {
					Name = "DotTL" .. idx,
					Position = UDim2.fromOffset(14 + col * 24, 14 + row * 22),
					Size = UDim2.fromOffset(d, d),
					BackgroundColor3 = theme.bokehColor,
					BackgroundTransparency = 0.84,
					ZIndex = 1,
					Parent = layer,
				}, { Kit.round() })
				make("Frame", {
					Name = "DotBR" .. idx,
					Position = UDim2.fromOffset(w - 28 - col * 24, h - 28 - row * 22),
					Size = UDim2.fromOffset(d, d),
					BackgroundColor3 = theme.bokehColor,
					BackgroundTransparency = 0.84,
					ZIndex = 1,
					Parent = layer,
				}, { Kit.round() })
			end
		end
	elseif kind == "forged_filigree" then
		-- Warm imperial shrine filigree bands + glowing ember bars
		for i = 1, 6 do
			local y = math.floor(i * (h / 7))
			make("Frame", {
				Name = "FiligreeBand" .. i,
				Position = UDim2.fromOffset(16, y),
				Size = UDim2.fromOffset(w - 32, 2),
				BackgroundColor3 = theme.strokeHairline,
				BackgroundTransparency = 0.88,
				ZIndex = 1,
				Parent = layer,
			})
		end
		local rng = Random.new(theme.variantIndex * 409 + w)
		for i = 1, 14 do
			local d = rng:NextInteger(12, 34)
			make("Frame", {
				Name = "Ember" .. i,
				Position = UDim2.fromOffset(rng:NextInteger(18, math.max(20, w - d - 18)), rng:NextInteger(18, math.max(20, h - d - 18))),
				Size = UDim2.fromOffset(d, d),
				BackgroundColor3 = theme.bokehColor,
				BackgroundTransparency = 0.90,
				ZIndex = 1,
				Parent = layer,
			}, { Kit.corner(3), Kit.stroke(theme.strokeHairline, 1, 0.82, true) })
		end
	elseif kind == "stone_vignette" then
		-- Concentric arcane stone rings + subtle emerald corner medallions
		for i, sz in { 420, 300, 190 } do
			make("Frame", {
				Name = "ArcaneRing" .. i,
				Position = UDim2.fromOffset(math.floor((w - sz) / 2), math.floor((h - sz) / 2)),
				Size = UDim2.fromOffset(sz, sz),
				BackgroundTransparency = 1,
				ZIndex = 1,
				Parent = layer,
			}, { Kit.round(), Kit.stroke(theme.bokehColor, 2, 0.88, true) })
		end
		for i, c in { { 12, 12 }, { w - 52, 12 }, { 12, h - 52 }, { w - 52, h - 52 } } do
			make("Frame", {
				Name = "CornerRune" .. i,
				Position = UDim2.fromOffset(c[1], c[2]),
				Size = UDim2.fromOffset(40, 40),
				BackgroundColor3 = theme.bokehColor,
				BackgroundTransparency = 0.90,
				ZIndex = 1,
				Parent = layer,
			}, { Kit.corner(6), Kit.stroke(theme.strokeHairline, 1.5, 0.72, true) })
		end
	else
		-- Soft bokeh circles (T1)
		local rng = Random.new(theme.variantIndex * 1337 + w)
		for i = 1, 20 do
			local d = rng:NextInteger(14, 52)
			make("Frame", {
				Name = "Bokeh" .. i,
				Position = UDim2.fromOffset(rng:NextInteger(8, math.max(9, w - d - 8)), rng:NextInteger(8, math.max(9, h - d - 8))),
				Size = UDim2.fromOffset(d, d),
				BackgroundColor3 = theme.bokehColor,
				BackgroundTransparency = math.clamp(theme.bokehTransparency + rng:NextNumber(-0.03, 0.04), 0.84, 0.97),
				ZIndex = 1,
				Parent = layer,
			}, { Kit.round() })
		end
	end
	return layer
end

--- Style-specific shell outer frame trim (renders inside the panel border).
function Kit.frameTrim(panel: Frame, theme: any, accent: Color3, w: number, h: number)
	local trim = theme.frameTrim or "tactical_rails"
	if trim == "double_gold_inset" then
		make("Frame", {
			Name = "InnerGoldFrame",
			Position = UDim2.fromOffset(5, 5),
			Size = UDim2.fromOffset(w - 10, h - 10),
			BackgroundTransparency = 1,
			ZIndex = 3,
			Parent = panel,
		}, { Kit.corner(math.max(4, theme.cornerRadius - 4)), Kit.stroke(theme.strokeHairline, 1.5, 0.35, true) })
	elseif trim == "holo_brackets" then
		for i, pos in { { 0, 54, 4, h - 108 }, { w - 4, 54, 4, h - 108 }, { 40, h - 4, w - 80, 4 } } do
			make("Frame", {
				Name = "HoloRail" .. i,
				Position = UDim2.fromOffset(pos[1], pos[2]),
				Size = UDim2.fromOffset(pos[3], pos[4]),
				BackgroundColor3 = theme.strokeHairline,
				BackgroundTransparency = 0.25,
				ZIndex = 3,
				Parent = panel,
			})
		end
	elseif trim == "cel_ink_frame" then
		make("Frame", {
			Name = "CelGlossStrip",
			Position = UDim2.fromOffset(8, 5),
			Size = UDim2.fromOffset(w - 16, 8),
			BackgroundColor3 = WHITE,
			BackgroundTransparency = 0.82,
			ZIndex = 3,
			Parent = panel,
		}, { Kit.round() })
	elseif trim == "arcane_rivets" then
		for i, pos in { { 8, 8 }, { w - 18, 8 }, { 8, h - 18 }, { w - 18, h - 18 } } do
			make("Frame", {
				Name = "Rivet" .. i,
				Position = UDim2.fromOffset(pos[1], pos[2]),
				Size = UDim2.fromOffset(10, 10),
				BackgroundColor3 = theme.strokeHairline,
				ZIndex = 3,
				Parent = panel,
			}, { Kit.round(), Kit.stroke(theme.strokeDark, 1.4, 0, true) })
		end
	else
		-- T1 tactical_rails: top + bottom tactical amber bars
		make("Frame", {
			Name = "TopAccentLine",
			Position = UDim2.fromOffset(0, 0),
			Size = UDim2.new(1, 0, 0, 4),
			BackgroundColor3 = accent,
			ZIndex = 3,
			Parent = panel,
		}, { Kit.hgradient(WHITE, WHITE, 0, 0.8) })
		make("Frame", {
			Name = "BottomTacticalRail",
			Position = UDim2.fromOffset(24, h - 5),
			Size = UDim2.fromOffset(w - 48, 3),
			BackgroundColor3 = accent,
			BackgroundTransparency = 0.35,
			ZIndex = 3,
			Parent = panel,
		}, { Kit.round() })
	end
end

------------------------------------------------------------------------------
-- Art slots
------------------------------------------------------------------------------

local seedCounter = 0
local function nextSeed(): number
	seedCounter += 1
	return seedCounter
end

--[[ Art slot the game fills with a real image (opts.image = "rbxassetid://...").
     kind: item gem potion key scroll avatar unit creature currency coin goldbar
           pack card chest boss ticket trophy lock star ]]
function Kit.art(parent: Instance, theme: any, kind: string, r: { number }, accent: Color3?, opts: { [string]: any }?): ImageLabel
	local o = opts or {}
	local pos, size = rectProps(r)
	local img = make("ImageLabel", {
		Name = o.name or ("Art_" .. kind),
		Position = pos,
		Size = size,
		BackgroundTransparency = 1,
		Image = o.image or Kit.assetId(theme, "icons", kind),
		ScaleType = Enum.ScaleType.Fit,
		ZIndex = o.z or 6,
		Parent = parent,
	})
	img:SetAttribute("ArtKind", kind)
	img:SetAttribute("ArtColor", accent or theme.headerDefault)
	img:SetAttribute("ArtSeed", o.seed or nextSeed())
	return img
end

--[[ 3D slot: ViewportFrame for a live Roblox avatar NPC or a unit model.
     callbacks.mountViewport(viewport, kind, payload) lets the game insert
     Players:CreateHumanoidModelFromUserId(...) or a unit model + camera. ]]
function Kit.viewport(parent: Instance, theme: any, kind: string, r: { number }, accent: Color3?, opts: { [string]: any }?): ViewportFrame
	local o = opts or {}
	local pos, size = rectProps(r)
	local vf = make("ViewportFrame", {
		Name = o.name or "Viewport3D",
		Position = pos,
		Size = size,
		BackgroundTransparency = 1,
		Ambient = rgb(170, 170, 185),
		LightColor = rgb(255, 250, 240),
		ZIndex = o.z or 6,
		Parent = parent,
	})
	vf:SetAttribute("ArtKind", kind)
	vf:SetAttribute("ArtColor", accent or theme.headerDefault)
	vf:SetAttribute("ArtSeed", o.seed or nextSeed())
	if o.mount then
		o.mount(vf, kind, o.payload)
	end
	return vf
end

--[[ Flush edge-to-edge polygonal skill tree: tight-cropped image-generated
     hexagon / pentagon / octagon button sockets interlocked on an axial lattice
     with zero spacing gaps between connected nodes, subtle lit energy seams
     behind kissing bevels, unique bespoke skill icons, and tucked rank pills.
     opts = {
       nodes = { { id, q, r, name, art, state ("unlocked"|"available"|"locked"),
                   rank?, color?, keystone?, selected? } },
       edges = { { fromId, toId } },
       orientation = "pointy"?,
       maxRadius = number?,
       onSelect = ((node) -> ())?,
     } ]]
function Kit.hexSkillTree(parent: Instance, theme: any, r: { number }, opts: { [string]: any }): Frame
	local w, h = r[3], r[4]
	local canvas = Kit.panel(parent, theme, r, { fill = "inset", clip = true, name = opts.name or "HexSkillTree" })
	local nodes = opts.nodes or {}
	if #nodes == 0 then
		return canvas
	end

	local hexKey = theme.hexNode or "t1_hex_node"
	local isPentagon = string.find(hexKey, "pentagon", 1, true) ~= nil
	local isOctagon = string.find(hexKey, "octagon", 1, true) ~= nil

	-- Pointy-top axial lattice aligns every tight-cropped polygon (hex, pentagon, octagon) flush edge-to-edge
	local SQRT3 = math.sqrt(3)
	local posById: { [string]: { ux: number, uy: number, cx: number, cy: number, node: any } } = {}
	local minX, maxX, minY, maxY = math.huge, -math.huge, math.huge, -math.huge
	for _, n in nodes do
		local ux = SQRT3 * (n.q + n.r * 0.5)
		local uy = 1.5 * n.r
		posById[n.id] = { ux = ux, uy = uy, cx = 0, cy = 0, node = n }
		minX = math.min(minX, ux)
		maxX = math.max(maxX, ux)
		minY = math.min(minY, uy)
		maxY = math.max(maxY, uy)
	end

	local padX, padY = 18, 16
	local tileSpanX = if isPentagon then 2.18 elseif isOctagon then 1.92 else 1.88
	local tileSpanY = if isPentagon then 2.08 elseif isOctagon then 1.92 else 2.14
	local spanX = (maxX - minX) + tileSpanX
	local spanY = (maxY - minY) + tileSpanY
	local size = math.min(opts.maxRadius or 52, (w - padX * 2) / math.max(tileSpanX, spanX), (h - padY * 2) / math.max(tileSpanY, spanY))
	size = math.max(24, size)

	local tileW, tileH
	if isPentagon then
		tileW = math.ceil(size * 2.04) + 1
		tileH = math.ceil(tileW / 1.049)
	elseif isOctagon then
		tileW = math.ceil(size * SQRT3) + 4
		tileH = tileW
	else
		tileW = math.ceil(size * SQRT3) + 2
		tileH = math.ceil(size * 2.0) + 2
	end

	local midX, midY = (minX + maxX) * 0.5, (minY + maxY) * 0.5
	for _, p in posById do
		p.cx = w * 0.5 + (p.ux - midX) * size
		p.cy = h * 0.5 + (p.uy - midY) * size
	end

	-- 1. Lit energy seam glow directly behind flush-kissing polygon joints (no empty-void sticks)
	local litDefault = Kit.tok(theme, "currency")
	local availCol = Kit.tok(theme, "positive")
	local edges = opts.edges or {}
	canvas:SetAttribute("HexEdgeCount", #edges)
	for i, edge in edges do
		canvas:SetAttribute("HexEdge_" .. i, `{edge[1]}:{edge[2]}`)
		local a, b = posById[edge[1]], posById[edge[2]]
		if a and b then
			local dx, dy = b.cx - a.cx, b.cy - a.cy
			local len = math.sqrt(dx * dx + dy * dy)
			local deg = math.deg(math.atan2(dy, dx))
			local sa, sb = a.node.state, b.node.state
			local unlocked = (sa == "unlocked" and sb == "unlocked")
			local available = (sa == "unlocked" and sb == "available") or (sb == "unlocked" and sa == "available")
			local branchCol = b.node.color or a.node.color or litDefault
			local barH = if unlocked then 14 elseif available then 10 else 6
			local link = make("Frame", {
				Name = "HexLink_" .. i,
				AnchorPoint = Vector2.new(0.5, 0.5),
				Position = UDim2.fromOffset(math.round((a.cx + b.cx) * 0.5), math.round((a.cy + b.cy) * 0.5)),
				Size = UDim2.fromOffset(math.max(4, math.round(len * 0.72)), barH),
				Rotation = deg,
				BackgroundColor3 = if unlocked then branchCol elseif available then availCol else theme.strokeHairline,
				BackgroundTransparency = if unlocked then 0.05 elseif available then 0.22 else 0.65,
				ZIndex = 5,
				Parent = canvas,
			}, { Kit.round() })
			link:SetAttribute("AllowRotation", true)
			Kit.allowOverflow(link)
		end
	end

	-- 2. Flush edge-to-edge tight-cropped polygon buttons + bespoke skill icons + tucked rank pills
	for _, n in nodes do
		local p = posById[n.id]
		local x0 = math.round(p.cx - tileW * 0.5)
		local y0 = math.round(p.cy - tileH * 0.5)
		local col = n.color or litDefault
		local isLocked = n.state == "locked"
		local isAvail = n.state == "available"
		local nodeZ = if n.selected then 10 elseif n.keystone then 9 elseif n.state == "unlocked" then 8 else 7

		if n.selected then
			local halo = make("Frame", {
				Name = "HexSelectHalo",
				Position = UDim2.fromOffset(x0 - 4, y0 - 4),
				Size = UDim2.fromOffset(tileW + 8, tileH + 8),
				BackgroundColor3 = col,
				BackgroundTransparency = 0.74,
				ZIndex = 6,
				Parent = canvas,
			}, { Kit.round(), Kit.stroke(WHITE, 2.2, 0.12, true) })
			Kit.allowOverflow(halo)
		end

		local tintColor = if isLocked then rgb(118, 126, 146) elseif isAvail then lighter(col, 0.45) else WHITE
		local btn = Kit.imagePiece(canvas, theme, "ImageButton", hexKey, { x0, y0, tileW, tileH }, {
			Name = "HexNode_" .. n.id,
			ImageColor3 = tintColor,
			ZIndex = nodeZ,
		})
		btn.ScaleType = Enum.ScaleType.Stretch
		btn:SetAttribute("FlushTile", true)
		btn:SetAttribute("HexId", n.id)
		btn:SetAttribute("HexQ", n.q)
		btn:SetAttribute("HexR", n.r)
		Kit.bindMotion(btn)
		btn.Activated:Connect(function()
			if opts.onSelect then
				opts.onSelect(n)
			end
		end)

		local minDim = math.min(tileW, tileH)
		local iconS = math.max(18, math.floor(minDim * (if n.keystone then 0.50 else 0.44)))
		local icon = Kit.art(btn, theme, n.art or "skill_sword_strike", {
			math.floor((tileW - iconS) * 0.5),
			math.floor((tileH - iconS) * (if isPentagon then 0.44 else 0.39)),
			iconS,
			iconS,
		}, col, { z = nodeZ + 1, name = "SkillIcon" })
		if isLocked then
			icon.ImageTransparency = 0.40
		end

		if n.rank and minDim >= 52 then
			local pillW = math.min(tileW - 14, 44)
			local pillBg = if n.state == "unlocked" then darker(col, 0.35) elseif isAvail then theme.buttons.primary else theme.insetBg
			Kit.pill(btn, theme, n.rank, pillBg, { math.floor((tileW - pillW) * 0.5), tileH - 22, pillW, 17 }, {
				size = 12,
				overflow = true,
				strokeColor = if n.state == "unlocked" then col else theme.strokeDark,
				z = nodeZ + 2,
				name = "Rank",
			})
		end
	end

	return canvas
end

------------------------------------------------------------------------------
-- Motion + buttons
------------------------------------------------------------------------------

--- The only button motion in the kit: 1.04x hover glow, 0.95x press dip.
function Kit.bindMotion(btn: GuiButton): UIScale
	local scale = make("UIScale", { Name = "PressScale", Scale = 1, Parent = btn })
	local TweenService = game:GetService("TweenService")
	local info = TweenInfo.new(Kit.MOTION.time, Enum.EasingStyle.Quad, Enum.EasingDirection.Out)
	local function to(s: number)
		TweenService:Create(scale, info, { Scale = s }):Play()
	end
	btn.MouseEnter:Connect(function()
		to(Kit.MOTION.hover)
	end)
	btn.MouseLeave:Connect(function()
		to(1)
	end)
	btn.MouseButton1Down:Connect(function()
		to(Kit.MOTION.press)
	end)
	btn.MouseButton1Up:Connect(function()
		to(Kit.MOTION.hover)
	end)
	return scale
end

------------------------------------------------------------------------------
-- Layout-safe micro-motion helpers (value pops, bar fills, number roll-ups)
------------------------------------------------------------------------------

local activeMotion = setmetatable({}, { __mode = "k" }) :: { [Instance]: { [string]: any } }

local function motionChannel(target: Instance, channel: string): { [string]: any }
	local perInst = activeMotion[target]
	if not perInst then
		perInst = {}
		activeMotion[target] = perInst
	end
	local st = perInst[channel]
	if not st then
		st = { token = 0, tween = nil, conn = nil }
		perInst[channel] = st
	end
	return st
end

local function isReducedMotion(target: Instance?, opts: { [string]: any }?): boolean
	if opts and opts.reducedMotion ~= nil then
		return opts.reducedMotion == true
	end
	local node = target
	while node do
		local attr = node:GetAttribute("ReducedMotion")
		if attr ~= nil then
			return attr == true
		end
		node = node.Parent
	end
	local ok, players = pcall(function()
		return game:GetService("Players")
	end)
	if ok and players and players.LocalPlayer then
		local lpAttr = players.LocalPlayer:GetAttribute("ReducedMotion")
		if lpAttr ~= nil then
			return lpAttr == true
		end
	end
	return false
end

local function ensurePopScale(target: GuiObject): (UIScale, number)
	local existing = target:FindFirstChild("PopScale")
	local scale: UIScale
	if existing and existing:IsA("UIScale") then
		scale = existing
	else
		scale = make("UIScale", { Name = "PopScale", Scale = 1, Parent = target })
	end
	local base = scale:GetAttribute("Base")
	if type(base) ~= "number" or base ~= base or base <= 0 then
		base = if type(scale.Scale) == "number" and scale.Scale > 0 then scale.Scale else 1
		scale:SetAttribute("Base", base)
	end
	return scale, base
end

--[[ Crisp layout-safe elastic value pop on a UIScale child ("PopScale"):
     1.0 -> peak (1.16) in 0.045s -> 0.985 settle -> 1.0 exact by dur (0.20s).
     Preserves any pre-set Base attribute and cancels prior runs on the same
     (target, channel) so rapid consecutive increments never snap or drift. ]]
function Kit.valuePop(target: GuiObject, opts: { peak: number?, dur: number?, channel: string?, reducedMotion: boolean? }?): UIScale
	local o = opts or {}
	local rawPeak = if type(o.peak) == "number" and o.peak == o.peak then o.peak else 1.16
	local rawDur = if type(o.dur) == "number" and o.dur == o.dur then o.dur else 0.20
	local peak = math.clamp(rawPeak, 1.0, 1.35)
	local dur = math.clamp(rawDur, 0.06, 0.80)
	local channel = if type(o.channel) == "string" and #o.channel > 0 then o.channel else "pop"

	local scale, base = ensurePopScale(target)
	local st = motionChannel(target, channel)
	st.token += 1
	local myToken = st.token
	if st.tween then
		pcall(function()
			st.tween:Cancel()
		end)
		st.tween = nil
	end

	if isReducedMotion(target, o) or peak <= 1.0 then
		scale.Scale = base
		return scale
	end

	local TweenService = game:GetService("TweenService")
	local t1 = math.min(0.045, dur * 0.25)
	local t2 = math.max(0.02, dur * 0.45)
	local t3 = math.max(0.02, dur - t1 - t2)

	-- Phase 1: tween upward from current Scale (no snap-to-base on rapid re-triggers)
	local tw1 = TweenService:Create(
		scale,
		TweenInfo.new(t1, Enum.EasingStyle.Quad, Enum.EasingDirection.Out),
		{ Scale = base * peak }
	)
	st.tween = tw1
	tw1:Play()

	task.delay(t1, function()
		if st.token ~= myToken or not scale.Parent then
			return
		end
		-- Phase 2: brief 0.985 settle dip
		local tw2 = TweenService:Create(
			scale,
			TweenInfo.new(t2, Enum.EasingStyle.Quad, Enum.EasingDirection.InOut),
			{ Scale = base * 0.985 }
		)
		st.tween = tw2
		tw2:Play()
		task.delay(t2, function()
			if st.token ~= myToken or not scale.Parent then
				return
			end
			-- Phase 3: return smoothly to exact Base
			local tw3 = TweenService:Create(
				scale,
				TweenInfo.new(t3, Enum.EasingStyle.Quad, Enum.EasingDirection.Out),
				{ Scale = base }
			)
			st.tween = tw3
			tw3:Play()
			task.delay(t3, function()
				if st.token == myToken and scale.Parent then
					scale.Scale = base
					st.tween = nil
				end
			end)
		end)
	end)

	return scale
end

--[[ Smooth ease-out horizontal bar fill interpolation (default 0.22s).
     Clamps targetScaleX to [0, 1]; pulses optional popTarget at 1.06x when
     progress increases. Respects reduced motion by snapping immediately. ]]
function Kit.tweenBar(fill: GuiObject, targetScaleX: number, opts: { dur: number?, popTarget: GuiObject?, reducedMotion: boolean? }?): any
	local o = opts or {}
	local rawX = if type(targetScaleX) == "number" and targetScaleX == targetScaleX then targetScaleX else 0
	local rawDur = if type(o.dur) == "number" and o.dur == o.dur then o.dur else 0.22
	local clamped = math.clamp(rawX, 0, 1)
	local dur = math.clamp(rawDur, 0.04, 1.50)

	local curSize = fill.Size
	local prevX = curSize.X.Scale
	local goalSize = UDim2.new(clamped, curSize.X.Offset, curSize.Y.Scale, curSize.Y.Offset)

	local st = motionChannel(fill, "bar")
	st.token += 1
	if st.tween then
		pcall(function()
			st.tween:Cancel()
		end)
		st.tween = nil
	end

	if isReducedMotion(fill, o) then
		fill.Size = goalSize
		if o.popTarget then
			local popScale, base = ensurePopScale(o.popTarget)
			popScale.Scale = base
		end
		return nil
	end

	local TweenService = game:GetService("TweenService")
	local tw = TweenService:Create(
		fill,
		TweenInfo.new(dur, Enum.EasingStyle.Quad, Enum.EasingDirection.Out),
		{ Size = goalSize }
	)
	st.tween = tw
	tw:Play()

	if o.popTarget and clamped > prevX + 1e-4 then
		Kit.valuePop(o.popTarget, {
			peak = 1.06,
			dur = 0.18,
			channel = "barPop",
			reducedMotion = o.reducedMotion,
		})
	end

	return tw
end

--[[ Short ease-out numeric roll-up on a TextLabel with automatic Kit.valuePop
     when to > from. Respects reduced motion by snapping directly to formatted `to`. ]]
function Kit.animateNumber(
	label: TextLabel,
	from: number,
	to: number,
	fmt: ((number) -> string)?,
	opts: { dur: number?, popTarget: GuiObject?, peak: number?, reducedMotion: boolean? }?
): ()
	local o = opts or {}
	local startVal = if type(from) == "number" and from == from then from else 0
	local endVal = if type(to) == "number" and to == to then to else 0
	local rawDur = if type(o.dur) == "number" and o.dur == o.dur then o.dur else 0.22
	local dur = math.clamp(rawDur, 0.04, 1.50)
	local formatFn = fmt or function(n: number): string
		return tostring(math.floor(n + 0.5))
	end

	local st = motionChannel(label, "num")
	st.token += 1
	local myToken = st.token
	if st.conn then
		pcall(function()
			st.conn:Disconnect()
		end)
		st.conn = nil
	end

	if isReducedMotion(label, o) then
		label.Text = formatFn(endVal)
		return
	end

	if endVal > startVal then
		Kit.valuePop(o.popTarget or label, {
			peak = o.peak or 1.16,
			dur = 0.20,
			channel = "numPop",
			reducedMotion = o.reducedMotion,
		})
	end

	if endVal == startVal then
		label.Text = formatFn(endVal)
		return
	end

	label.Text = formatFn(startVal)
	local ok, rs = pcall(function()
		return game:GetService("RunService")
	end)
	if not ok or not rs or not rs.Heartbeat then
		label.Text = formatFn(endVal)
		return
	end

	local elapsed = 0
	local conn
	conn = rs.Heartbeat:Connect(function(dt: number)
		if st.token ~= myToken or not label.Parent then
			if conn then
				conn:Disconnect()
			end
			if st.conn == conn then
				st.conn = nil
			end
			return
		end
		elapsed += if type(dt) == "number" and dt > 0 then dt else 0
		local alpha = math.clamp(elapsed / dur, 0, 1)
		local eased = 1 - (1 - alpha) ^ 3
		if alpha >= 1 then
			label.Text = formatFn(endVal)
			if conn then
				conn:Disconnect()
			end
			if st.conn == conn then
				st.conn = nil
			end
		else
			label.Text = formatFn(startVal + (endVal - startVal) * eased)
		end
	end)
	st.conn = conn
end

local activeFlyers = 0
local MAX_ARRIVAL_FLYERS = 12

local FOIL_RARITY_COLORS: { [string]: Color3 } = {
	Common = rgb(226, 232, 240),
	Uncommon = rgb(134, 239, 172),
	Rare = rgb(220, 232, 248),
	Epic = rgb(192, 132, 252),
	Legendary = rgb(254, 224, 102),
	Mythic = rgb(254, 215, 102),
	Celestial = rgb(165, 243, 252),
	Secret = rgb(255, 255, 255),
}

--[[ Layered modal entrance: panel eases in (0.96 -> 1.0), then corner plaques
     and close X badges pop ~40ms later (0.90 -> 1.06 -> 1.0). Preserves every
     widget's UIScale Base attribute and honors ReducedMotion. ]]
function Kit.layeredModalEntrance(
	panel: GuiObject,
	cornerWidgets: { GuiObject },
	opts: { delay: number?, popDur: number?, startScale: number?, peak: number?, reducedMotion: boolean? }?
): ()
	local o = opts or {}
	local delaySec = math.clamp(if type(o.delay) == "number" and o.delay == o.delay then o.delay else 0.04, 0, 0.25)
	local popDur = math.clamp(if type(o.popDur) == "number" and o.popDur == o.popDur then o.popDur else 0.18, 0.06, 0.60)
	local startScale = math.clamp(if type(o.startScale) == "number" and o.startScale == o.startScale then o.startScale else 0.90, 0.70, 1.0)
	local peak = math.clamp(if type(o.peak) == "number" and o.peak == o.peak then o.peak else 1.06, 1.0, 1.25)

	local panelScale, panelBase = ensurePopScale(panel)
	local pst = motionChannel(panel, "modalEnter")
	pst.token += 1
	if pst.tween then
		pcall(function()
			pst.tween:Cancel()
		end)
		pst.tween = nil
	end

	if isReducedMotion(panel, o) then
		panelScale.Scale = panelBase
		for _, w in cornerWidgets do
			local ws, wb = ensurePopScale(w)
			ws.Scale = wb
		end
		return
	end

	local TweenService = game:GetService("TweenService")
	panelScale.Scale = panelBase * 0.96
	local pTw = TweenService:Create(
		panelScale,
		TweenInfo.new(popDur, Enum.EasingStyle.Quad, Enum.EasingDirection.Out),
		{ Scale = panelBase }
	)
	pst.tween = pTw
	pTw:Play()

	for _, w in cornerWidgets do
		local ws, wb = ensurePopScale(w)
		local wst = motionChannel(w, "cornerEnter")
		wst.token += 1
		local myToken = wst.token
		if wst.tween then
			pcall(function()
				wst.tween:Cancel()
			end)
			wst.tween = nil
		end
		ws.Scale = wb * startScale
		task.delay(delaySec, function()
			if wst.token ~= myToken or not ws.Parent then
				return
			end
			Kit.valuePop(w, {
				peak = peak,
				dur = popDur,
				channel = "cornerEnter",
				reducedMotion = o.reducedMotion,
			})
		end)
	end
end

--[[ Fighting-game ghost-drain bar: main fill drops immediately on damage while
     a trailing ghostFill eases down over 0.35s, with optional 2px horizontal
     micro-shake on shakeTarget. Upward gains snap ghostFill up and tween fill. ]]
function Kit.ghostDrainBar(
	fill: GuiObject,
	ghostFill: GuiObject,
	targetScaleX: number,
	opts: { dur: number?, ghostDur: number?, shakeTarget: GuiObject?, shakePx: number?, reducedMotion: boolean? }?
): ()
	local o = opts or {}
	local rawX = if type(targetScaleX) == "number" and targetScaleX == targetScaleX then targetScaleX else 0
	local clamped = math.clamp(rawX, 0, 1)
	local ghostDur = math.clamp(if type(o.ghostDur) == "number" and o.ghostDur == o.ghostDur then o.ghostDur else 0.35, 0.08, 1.50)
	local shakePx = math.clamp(if type(o.shakePx) == "number" and o.shakePx == o.shakePx then o.shakePx else 2, 0, 8)

	local curSize = fill.Size
	local prevX = curSize.X.Scale
	local goalSize = UDim2.new(clamped, curSize.X.Offset, curSize.Y.Scale, curSize.Y.Offset)
	local ghostGoal = UDim2.new(clamped, ghostFill.Size.X.Offset, ghostFill.Size.Y.Scale, ghostFill.Size.Y.Offset)

	local gst = motionChannel(ghostFill, "ghostBar")
	gst.token += 1
	if gst.tween then
		pcall(function()
			gst.tween:Cancel()
		end)
		gst.tween = nil
	end

	if isReducedMotion(fill, o) then
		fill.Size = goalSize
		ghostFill.Size = ghostGoal
		return
	end

	local isDrop = clamped < prevX - 1e-4
	if isDrop then
		-- Main fill snaps down immediately; ghost bar trails smoothly over ghostDur.
		fill.Size = goalSize
		local TweenService = game:GetService("TweenService")
		local tw = TweenService:Create(
			ghostFill,
			TweenInfo.new(ghostDur, Enum.EasingStyle.Quad, Enum.EasingDirection.Out),
			{ Size = ghostGoal }
		)
		gst.tween = tw
		tw:Play()

		local shakeTarget = o.shakeTarget
		if shakeTarget and shakePx > 0 then
			local sst = motionChannel(shakeTarget, "barShake")
			sst.token += 1
			local myToken = sst.token
			if sst.conn then
				pcall(function()
					sst.conn:Disconnect()
				end)
				sst.conn = nil
			end
			if sst.basePos == nil then
				sst.basePos = shakeTarget.Position
			end
			local basePos = sst.basePos
			local ok, rs = pcall(function()
				return game:GetService("RunService")
			end)
			if ok and rs and rs.Heartbeat then
				local elapsed = 0
				local shakeDur = 0.14
				local conn
				conn = rs.Heartbeat:Connect(function(dt: number)
					if sst.token ~= myToken or not shakeTarget.Parent then
						if conn then
							conn:Disconnect()
						end
						if sst.conn == conn then
							sst.conn = nil
						end
						return
					end
					elapsed += if type(dt) == "number" and dt > 0 then dt else 0
					local alpha = math.clamp(elapsed / shakeDur, 0, 1)
					if alpha >= 1 then
						shakeTarget.Position = basePos
						sst.basePos = nil
						if conn then
							conn:Disconnect()
						end
						if sst.conn == conn then
							sst.conn = nil
						end
					else
						local damp = 1 - alpha
						local ox = math.round(math.sin(alpha * math.pi * 6) * shakePx * damp)
						shakeTarget.Position = UDim2.new(basePos.X.Scale, basePos.X.Offset + ox, basePos.Y.Scale, basePos.Y.Offset)
					end
				end)
				sst.conn = conn
			end
		end
	else
		ghostFill.Size = ghostGoal
		Kit.tweenBar(fill, clamped, { dur = o.dur or 0.22, reducedMotion = o.reducedMotion })
	end
end

--[[ Anchored right-tip leading-edge flare inside a progress bar fill that pulses
     brightly when progress increases. Safe to call repeatedly (reuses EdgeFlare). ]]
function Kit.progressEdgeFlare(
	fill: GuiObject,
	opts: { width: number?, color: Color3?, peakTrans: number?, dur: number?, reducedMotion: boolean? }?
): Frame
	local o = opts or {}
	local width = math.clamp(if type(o.width) == "number" and o.width == o.width then o.width else 14, 4, 40)
	local col = if typeof(o.color) == "Color3" then o.color else WHITE
	local peakTrans = math.clamp(if type(o.peakTrans) == "number" and o.peakTrans == o.peakTrans then o.peakTrans else 0.08, 0, 0.9)
	local dur = math.clamp(if type(o.dur) == "number" and o.dur == o.dur then o.dur else 0.24, 0.06, 0.90)

	local existing = fill:FindFirstChild("EdgeFlare")
	local flare: Frame
	if existing and existing:IsA("Frame") then
		flare = existing
	else
		flare = make("Frame", {
			Name = "EdgeFlare",
			Active = false,
			AnchorPoint = Vector2.new(1, 0.5),
			Position = UDim2.fromScale(1, 0.5),
			Size = UDim2.new(0, width, 1, 0),
			BackgroundColor3 = col,
			BackgroundTransparency = 0.85,
			ZIndex = 6,
			Parent = fill,
		}, {
			make("UIGradient", {
				Rotation = 0,
				Transparency = NumberSequence.new({
					NumberSequenceKeypoint.new(0, 1),
					NumberSequenceKeypoint.new(1, 0),
				}),
			}),
		})
	end
	flare.BackgroundColor3 = col
	flare.Size = UDim2.new(0, width, 1, 0)

	local fst = motionChannel(flare, "flare")
	fst.token += 1
	if fst.tween then
		pcall(function()
			fst.tween:Cancel()
		end)
		fst.tween = nil
	end

	if isReducedMotion(fill, o) then
		flare.BackgroundTransparency = 0.85
		return flare
	end

	flare.BackgroundTransparency = peakTrans
	local TweenService = game:GetService("TweenService")
	local tw = TweenService:Create(
		flare,
		TweenInfo.new(dur, Enum.EasingStyle.Quad, Enum.EasingDirection.Out),
		{ BackgroundTransparency = 0.85 }
	)
	fst.tween = tw
	tw:Play()
	return flare
end

--[[ Lightweight flying icon/spark arcing from fromPos straight to toTarget and
     triggering Kit.valuePop(toTarget) on exact arrival. Capped at 12 active
     flyers; skips cleanly under ReducedMotion. ]]
function Kit.arrivalPop(
	screen: GuiBase2d,
	fromPos: UDim2,
	toTarget: GuiObject,
	opts: { color: Color3?, size: number?, dur: number?, peak: number?, arcHeight: number?, reducedMotion: boolean? }?
): Frame?
	local o = opts or {}
	if isReducedMotion(toTarget, o) or isReducedMotion(screen, o) then
		local sc, base = ensurePopScale(toTarget)
		sc.Scale = base
		return nil
	end
	if activeFlyers >= MAX_ARRIVAL_FLYERS then
		Kit.valuePop(toTarget, { peak = o.peak or 1.16, dur = 0.20, channel = "arrivalPop", reducedMotion = o.reducedMotion })
		return nil
	end

	local sizePx = math.clamp(if type(o.size) == "number" and o.size == o.size then o.size else 14, 6, 36)
	local dur = math.clamp(if type(o.dur) == "number" and o.dur == o.dur then o.dur else 0.34, 0.08, 1.20)
	local arcH = math.clamp(if type(o.arcHeight) == "number" and o.arcHeight == o.arcHeight then o.arcHeight else 36, 0, 140)
	local col = if typeof(o.color) == "Color3" then o.color else rgb(250, 204, 21)

	local flyer = make("Frame", {
		Name = "ArrivalFlyer",
		Active = false,
		AnchorPoint = Vector2.new(0.5, 0.5),
		Position = fromPos,
		Size = UDim2.fromOffset(sizePx, sizePx),
		BackgroundColor3 = col,
		ZIndex = 50,
		Parent = screen,
	}, {
		Kit.corner(999),
		Kit.stroke(BLACK, 1.5, 0, true),
	})
	activeFlyers += 1

	local endPos = toTarget.Position
	local okAbs, sSize, sPos, tSize, tPos = pcall(function()
		return screen.AbsoluteSize, screen.AbsolutePosition, toTarget.AbsoluteSize, toTarget.AbsolutePosition
	end)
	if okAbs and sSize and sSize.X > 0 and sSize.Y > 0 and tSize and (tSize.X > 0 or tSize.Y > 0) then
		endPos = UDim2.fromScale(
			((tPos.X + tSize.X * 0.5) - sPos.X) / sSize.X,
			((tPos.Y + tSize.Y * 0.5) - sPos.Y) / sSize.Y
		)
	end

	local okRs, rs = pcall(function()
		return game:GetService("RunService")
	end)
	if not okRs or not rs or not rs.Heartbeat then
		flyer:Destroy()
		activeFlyers = math.max(0, activeFlyers - 1)
		Kit.valuePop(toTarget, { peak = o.peak or 1.16, dur = 0.20, channel = "arrivalPop", reducedMotion = o.reducedMotion })
		return nil
	end

	local elapsed = 0
	local conn
	local finished = false
	local function finish(doPop: boolean)
		if finished then
			return
		end
		finished = true
		if conn then
			conn:Disconnect()
			conn = nil
		end
		if flyer.Parent then
			flyer:Destroy()
		end
		activeFlyers = math.max(0, activeFlyers - 1)
		if doPop and toTarget.Parent then
			Kit.valuePop(toTarget, {
				peak = o.peak or 1.16,
				dur = 0.20,
				channel = "arrivalPop",
				reducedMotion = o.reducedMotion,
			})
		end
	end

	conn = rs.Heartbeat:Connect(function(dt: number)
		if not flyer.Parent or not screen.Parent then
			finish(false)
			return
		end
		elapsed += if type(dt) == "number" and dt > 0 then dt else 0
		local alpha = math.clamp(elapsed / dur, 0, 1)
		if alpha >= 1 then
			finish(true)
			return
		end
		local eased = 1 - (1 - alpha) ^ 2
		local arcY = -4 * arcH * alpha * (1 - alpha)
		flyer.Position = UDim2.new(
			fromPos.X.Scale + (endPos.X.Scale - fromPos.X.Scale) * eased,
			math.round(fromPos.X.Offset + (endPos.X.Offset - fromPos.X.Offset) * eased),
			fromPos.Y.Scale + (endPos.Y.Scale - fromPos.Y.Scale) * eased,
			math.round(fromPos.Y.Offset + (endPos.Y.Offset - fromPos.Y.Offset) * eased + arcY)
		)
	end)
	return flyer
end

--[[ Subtle 1.04x card hover lift + 2deg tilt + rarity-scaled diagonal foil glint
     sweep (Rare silver, Epic violet, Mythic/Legendary gold, Secret prismatic).
     Preserves PopScale Base attribute and honors ReducedMotion. ]]
function Kit.cardHoverFoil(
	card: GuiObject,
	rarity: string?,
	opts: { hoverScale: number?, tiltDeg: number?, hitButton: GuiButton?, reducedMotion: boolean? }?
): Frame
	local o = opts or {}
	local rName = rarity or "Rare"
	local hoverScale = math.clamp(if type(o.hoverScale) == "number" and o.hoverScale == o.hoverScale then o.hoverScale else 1.04, 1.0, 1.15)
	local tiltDeg = math.clamp(if type(o.tiltDeg) == "number" and o.tiltDeg == o.tiltDeg then o.tiltDeg else 2, 0, 8)
	local glintCol = FOIL_RARITY_COLORS[rName] or FOIL_RARITY_COLORS.Rare
	local isPrismatic = rName == "Secret" or rName == "Celestial"

	local scale, base = ensurePopScale(card)
	card:SetAttribute("AllowRotation", true)

	local existingClip = card:FindFirstChild("FoilGlintClip")
	local clip: Frame
	if existingClip and existingClip:IsA("Frame") then
		clip = existingClip
	else
		clip = make("Frame", {
			Name = "FoilGlintClip",
			Active = false,
			BackgroundTransparency = 1,
			ClipsDescendants = true,
			Size = UDim2.fromScale(1, 1),
			ZIndex = 9,
			Parent = card,
		})
	end

	local existingGlint = clip:FindFirstChild("FoilGlint")
	local glint: Frame
	if existingGlint and existingGlint:IsA("Frame") then
		glint = existingGlint
	else
		local seq = if isPrismatic
			then ColorSequence.new({
				ColorSequenceKeypoint.new(0, rgb(103, 232, 249)),
				ColorSequenceKeypoint.new(0.35, WHITE),
				ColorSequenceKeypoint.new(0.68, rgb(253, 224, 71)),
				ColorSequenceKeypoint.new(1, rgb(251, 113, 133)),
			})
			else ColorSequence.new(glintCol, WHITE)
		glint = make("Frame", {
			Name = "FoilGlint",
			Active = false,
			AnchorPoint = Vector2.new(0.5, 0.5),
			Position = UDim2.fromScale(-0.45, 0.5),
			Size = UDim2.fromScale(0.45, 1.9),
			Rotation = 24,
			BackgroundColor3 = WHITE,
			BackgroundTransparency = 0.72,
			ZIndex = 9,
			Parent = clip,
		}, {
			make("UIGradient", {
				Color = seq,
				Rotation = 0,
				Transparency = NumberSequence.new({
					NumberSequenceKeypoint.new(0, 1),
					NumberSequenceKeypoint.new(0.5, 0.25),
					NumberSequenceKeypoint.new(1, 1),
				}),
			}),
		})
		glint:SetAttribute("AllowRotation", true)
	end
	glint:SetAttribute("FoilRarity", rName)

	local cst = motionChannel(card, "cardHover")
	local function setHover(on: boolean)
		cst.token += 1
		if cst.tween then
			pcall(function()
				cst.tween:Cancel()
			end)
			cst.tween = nil
		end
		if isReducedMotion(card, o) then
			scale.Scale = base
			card.Rotation = 0
			glint.Position = UDim2.fromScale(-0.45, 0.5)
			return
		end
		local TweenService = game:GetService("TweenService")
		local tw = TweenService:Create(
			scale,
			TweenInfo.new(0.14, Enum.EasingStyle.Quad, Enum.EasingDirection.Out),
			{ Scale = if on then base * hoverScale else base }
		)
		cst.tween = tw
		tw:Play()
		card.Rotation = if on then tiltDeg else 0
		if on then
			glint.Position = UDim2.fromScale(-0.45, 0.5)
			TweenService:Create(
				glint,
				TweenInfo.new(0.32, Enum.EasingStyle.Quad, Enum.EasingDirection.Out),
				{ Position = UDim2.fromScale(1.45, 0.5) }
			):Play()
		end
	end

	local hitTarget: Instance = o.hitButton or card
	if not cst.bound then
		cst.bound = true
		pcall(function()
			hitTarget.MouseEnter:Connect(function()
				setHover(true)
			end)
			hitTarget.MouseLeave:Connect(function()
				setHover(false)
			end)
		end)
	end

	return glint
end

--[[ Style-varied 6-layer stud-bevel CTA / action button (T1..T5 keep distinct
     silhouettes, corner radii, bevel depth, and ornaments while sharing the
     $40M stud-bevel tactile stack: outer black stroke + lip, vertical gradient
     face, lighter inner bevel rim, tiled 64x64 embossed StudPattern overlay over
     UICorner, soft upper gloss sheen, and bold black-outlined white text).
     opts: textSize, icon (art kind shown left of the text), iconColor, name, z ]]
function Kit.button(parent: Instance, theme: any, text: string, color: Color3, r: { number }, onClick: (() -> ())?, opts: { [string]: any }?): TextButton
	local o = opts or {}
	local bStyle = theme.buttonStyle or "tactical_chamfer"
	local depth = math.min(theme.bevelDepth or 4, math.floor(r[4] / 7))
	local radius = math.min(theme.buttonRadius or theme.cardRadius, math.floor(r[4] / 2))
	local gradRot = theme.buttonGradientRot or 90
	local faceH = math.max(12, r[4] - depth)
	local pos, size = rectProps(r)
	local btn = make("TextButton", {
		Name = o.name or "Button",
		Position = pos,
		Size = size,
		BackgroundTransparency = 1,
		Text = "",
		AutoButtonColor = false,
		ZIndex = o.z or 7,
		Parent = parent,
	})
	-- Layer 1: Outer thick dark/black outline + darker bottom bevel lip
	local outerStroke = if bStyle == "cel_comic_pill" then 3.2 elseif bStyle == "cyber_slice" then 1.8 else 2.4
	local outerStrokeCol = if bStyle == "cel_comic_pill" then BLACK else theme.strokeDark
	make("Frame", {
		Name = "Lip",
		Position = UDim2.fromOffset(0, 0),
		Size = UDim2.fromScale(1, 1),
		BackgroundColor3 = darker(color, 0.42),
		ZIndex = 7,
		Parent = btn,
	}, { Kit.corner(radius), Kit.stroke(outerStrokeCol, outerStroke, 0, true) })

	-- Layer 2: Saturated vertical gradient face (clipped cleanly to button corners)
	local faceColor = if bStyle == "cyber_slice" then color:Lerp(theme.panelBg, 0.34) else color
	local topStop = if bStyle == "cyber_slice" then lighter(faceColor, 0.24) else lighter(faceColor, 0.30)
	local botStop = if bStyle == "cyber_slice" then darker(faceColor, 0.16) else darker(faceColor, 0.08)
	local rimColor = if bStyle == "imperial_double_rim"
		then Color3.fromRGB(252, 222, 146)
		elseif bStyle == "cyber_slice" then lighter(color, 0.68)
		elseif bStyle == "cel_comic_pill" then lighter(color, 0.72)
		else lighter(color, 0.56)
	local face = make("Frame", {
		Name = "Face",
		Size = UDim2.new(1, 0, 1, -depth),
		BackgroundColor3 = WHITE,
		ClipsDescendants = true,
		ZIndex = 8,
		Parent = btn,
	}, {
		Kit.corner(radius),
		make("UIGradient", {
			Color = ColorSequence.new(topStop, botStop),
			Rotation = gradRot,
		}),
	})

	-- Layer 3: Subtle tiled 64x64 embossed square-stud texture overlay over UICorner
	local studTilePx = math.clamp(math.round(faceH * 0.44), 18, 40)
	local studTransp = if bStyle == "cel_comic_pill"
		then 0.82
		elseif bStyle == "cyber_slice" then 0.86
		elseif bStyle == "arcane_rivet_plate" then 0.85
		else 0.84
	local studImg = make("ImageLabel", {
		Name = "StudPattern",
		Size = UDim2.fromScale(1, 1),
		BackgroundTransparency = 1,
		Image = Kit.assetId(theme, "ui", "stud_button_tile"),
		ImageColor3 = WHITE,
		ImageTransparency = studTransp,
		ScaleType = Enum.ScaleType.Tile,
		TileSize = UDim2.fromOffset(studTilePx, studTilePx),
		ZIndex = 9,
		Parent = face,
	}, { Kit.corner(radius) })
	studImg:SetAttribute("ImageSrc", Assets.ui.stud_button_tile.src)

	-- Layer 4: Lighter tinted inner bevel rim frame (brighter on top, softer below)
	local bevelT = if bStyle == "cel_comic_pill" then 2.2 elseif bStyle == "imperial_double_rim" then 1.8 else 1.5
	local bevelStroke = Kit.stroke(rimColor, bevelT, if bStyle == "cel_comic_pill" then 0.12 else 0.22, true)
	make("UIGradient", {
		Rotation = 90,
		Transparency = NumberSequence.new({
			NumberSequenceKeypoint.new(0, 0.0),
			NumberSequenceKeypoint.new(0.55, 0.35),
			NumberSequenceKeypoint.new(1, 0.55),
		}),
		Parent = bevelStroke,
	})
	make("Frame", {
		Name = "InnerBevel",
		Position = UDim2.fromOffset(2, 2),
		Size = UDim2.new(1, -4, 1, -4),
		BackgroundTransparency = 1,
		ZIndex = 10,
		Parent = face,
	}, { Kit.corner(math.max(2, radius - 2)), bevelStroke })

	-- Layer 5: Soft upper gloss sheen + per-style silhouette accents
	local glossTopA = if bStyle == "cel_comic_pill"
		then 0.62
		elseif bStyle == "cyber_slice" then 0.78
		elseif bStyle == "imperial_double_rim" then 0.68
		else (theme.glossStrength or 0.72)
	make("Frame", {
		Name = "Gloss",
		Position = UDim2.fromOffset(3, 2),
		Size = UDim2.new(1, -6, 0.44, 0),
		BackgroundColor3 = WHITE,
		BackgroundTransparency = 0,
		ZIndex = 10,
		Parent = face,
	}, {
		Kit.corner(math.max(2, radius - 2)),
		make("UIGradient", {
			Rotation = 90,
			Transparency = NumberSequence.new({
				NumberSequenceKeypoint.new(0, glossTopA),
				NumberSequenceKeypoint.new(1, 1),
			}),
		}),
	})

	if bStyle == "cyber_slice" then
		-- Cyber tech top laser bar + side accent brackets
		make("Frame", {
			Name = "LaserTop",
			Position = UDim2.fromOffset(6, 2),
			Size = UDim2.new(1, -12, 0, 2),
			BackgroundColor3 = lighter(color, 0.68),
			ZIndex = 10,
			Parent = face,
		})
		make("Frame", {
			Name = "SideTickL",
			Position = UDim2.fromOffset(3, 6),
			Size = UDim2.new(0, 3, 1, -12),
			BackgroundColor3 = lighter(color, 0.52),
			ZIndex = 10,
			Parent = face,
		})
		make("Frame", {
			Name = "SideTickR",
			Position = UDim2.new(1, -6, 0, 6),
			Size = UDim2.new(0, 3, 1, -12),
			BackgroundColor3 = lighter(color, 0.52),
			ZIndex = 10,
			Parent = face,
		})
	elseif bStyle == "imperial_double_rim" then
		-- Forged inner gold double-inset hairline
		make("Frame", {
			Name = "InnerRim",
			Position = UDim2.fromOffset(5, 5),
			Size = UDim2.new(1, -10, 1, -10),
			BackgroundTransparency = 1,
			ZIndex = 10,
			Parent = face,
		}, { Kit.corner(math.max(2, radius - 4)), Kit.stroke(Color3.fromRGB(252, 224, 150), 1, 0.45, true) })
	elseif bStyle == "arcane_rivet_plate" then
		-- Metallic corner rivets on wide stone-plate buttons
		if r[3] >= 84 then
			for idx, rx in { 6, r[3] - 10 } do
				make("Frame", {
					Name = "BtnRivet" .. idx,
					Position = UDim2.fromOffset(rx, math.floor((faceH - 4) / 2)),
					Size = UDim2.fromOffset(4, 4),
					BackgroundColor3 = Color3.fromRGB(228, 218, 188),
					ZIndex = 10,
					Parent = face,
				}, { Kit.round(), Kit.stroke(theme.strokeDark, 1, 0.3, true) })
			end
		end
	elseif bStyle ~= "cel_comic_pill" then
		-- T1 tactical_chamfer: right corner notch indicator
		make("Frame", {
			Name = "TacNotch",
			Position = UDim2.new(1, -9, 1, -7),
			Size = UDim2.fromOffset(5, 3),
			BackgroundColor3 = lighter(color, 0.6),
			ZIndex = 10,
			Parent = face,
		})
	end

	-- Layer 6: Bold white display text with thick dark/black outline + optional icon
	local ts = o.textSize or math.clamp(math.floor(faceH * 0.44), 14, 23)
	local iconW = 0
	if o.icon then
		iconW = math.floor(faceH * 0.62)
	end
	local sidePad = if bStyle == "arcane_rivet_plate" and r[3] >= 84 then 11 else 6
	local textW = math.max(16, r[3] - sidePad * 2 - (if iconW > 0 then iconW + 4 else 0))
	if o.icon then
		Kit.art(face, theme, o.icon, { sidePad + 2, math.floor((faceH - iconW) / 2), iconW, iconW }, o.iconColor or Kit.tok(theme, "currency"), { z = 11, name = "Icon" })
	end
	local lbl = Kit.label(face, theme, text, { sidePad + (if iconW > 0 then iconW + 4 else 0), 0, textW, faceH }, {
		size = ts,
		color = WHITE,
		x = "Center",
		z = 11,
		name = "Label",
		stroke = math.clamp(ts / 7.5, 1.8, 3.4),
	})
	if bStyle == "cel_comic_pill" then
		local tStroke = lbl:FindFirstChildOfClass("UIStroke")
		if tStroke then
			tStroke.Color = BLACK
		end
	end
	Kit.bindMotion(btn)
	if onClick then
		btn.Activated:Connect(onClick)
	end
	return btn
end

--- Small rounded badge: counts, stock, tags ("x3", "10/10 left", "Best Value!").
function Kit.pill(parent: Instance, theme: any, text: string, color: Color3, r: { number }, opts: { [string]: any }?): Frame
	local o = opts or {}
	local pos, size = rectProps(r)
	local p = make("Frame", {
		Name = o.name or "Pill",
		Position = pos,
		Size = size,
		BackgroundColor3 = color,
		BackgroundTransparency = o.transparency or 0,
		ZIndex = o.z or 8,
		Parent = parent,
	}, { Kit.round(), Kit.stroke(o.strokeColor or theme.strokeDark, 1.4, 0, true) })
	Kit.label(p, theme, text, { 4, 0, r[3] - 8, r[4] }, {
		size = o.size or 12,
		x = "Center",
		z = (o.z or 8) + 1,
		color = o.textColor,
		stroke = o.textStroke,
		name = "Text",
	})
	if o.overflow then
		Kit.allowOverflow(p)
	end
	return p
end

------------------------------------------------------------------------------
-- Shell
------------------------------------------------------------------------------

--[[ Modal shell: glow halo, obsidian panel + bokeh, skewed-style header ribbon
     with slash accents, red close badge, and a Body frame sized to the layout.
     Returns (shell, body, closeButton). ]]
function Kit.shell(parent: Instance, theme: any, accentKey: string, title: string, layout: any): (Frame, Frame, TextButton)
	local accent = Kit.accent(theme, accentKey)
	local W, H = Catalog.shellSize(layout)
	local pad = Catalog.SHELL_PAD
	local shell = make("Frame", {
		Name = "TemplateShell",
		AnchorPoint = Vector2.new(0.5, 0.5),
		Position = UDim2.fromScale(0.5, 0.5),
		Size = UDim2.fromOffset(W, H),
		BackgroundTransparency = 1,
		ZIndex = 2,
		Parent = parent,
	})
	make("UIScale", { Name = "FitScale", Scale = 1, Parent = shell })

	local halo = make("Frame", {
		Name = "Halo",
		Position = UDim2.fromOffset(-6, -6),
		Size = UDim2.new(1, 12, 1, 12),
		BackgroundColor3 = accent,
		BackgroundTransparency = 0.8,
		ZIndex = 2,
		Parent = shell,
	}, { Kit.corner(theme.cornerRadius + 6) })
	Kit.allowOverflow(halo)

	local panel = make("Frame", {
		Name = "Panel",
		Size = UDim2.fromScale(1, 1),
		BackgroundColor3 = lighter(theme.panelBg, 0.06),
		Active = true,
		ClipsDescendants = true,
		ZIndex = 3,
		Parent = shell,
	}, {
		Kit.corner(theme.cornerRadius),
		Kit.stroke(lighter(accent, 0.12), theme.strokeThickness or 2.5, 0, true),
		Kit.vgradient(WHITE, rgb(190, 190, 198)),
	})
	Kit.backdrop(panel, theme, W, H)
	Kit.frameTrim(panel, theme, accent, W, H)

	-- Unique per-template image-generated top-left header plaque (full color, never a single tinted ribbon)
	local plaqueRect, titleRect, titleSize = Kit.plaqueGeometry(theme, title, W)
	local plaqueKey = theme.headerPlaque or "t1_header_plaque"
	local ribbon = Kit.imagePiece(shell, theme, "ImageLabel", plaqueKey, plaqueRect, {
		Name = "HeaderRibbon",
		ImageColor3 = WHITE,
		ZIndex = 20,
	})
	Kit.allowOverflow(ribbon)
	local titleLabel = Kit.label(shell, theme, title, titleRect, {
		size = titleSize,
		x = theme.titleAlign or "Center",
		y = "Center",
		z = 22,
		name = "Title",
		stroke = 2.6,
	})
	Kit.allowOverflow(titleLabel)

	-- Unique per-template image-generated close badge paired with "<" chevron
	local chevron = Kit.label(shell, theme, "<", { W - 92, -16, 26, 44 }, { size = 30, x = "Center", z = 20, name = "CloseChevron", stroke = 2.6 })
	Kit.allowOverflow(chevron)
	local closeKey = theme.closeBadge or "t1_close_badge"
	local close = Kit.imagePiece(shell, theme, "ImageButton", closeKey, { W - 66, -24, 60, 60 }, {
		Name = "CloseBadge",
		ZIndex = 21,
	})
	Kit.allowOverflow(close)
	Kit.bindMotion(close)

	local body = make("Frame", {
		Name = "Body",
		Position = UDim2.fromOffset(pad.left, pad.top),
		Size = UDim2.fromOffset(layout.body[1], layout.body[2]),
		BackgroundTransparency = 1,
		ZIndex = 4,
		Parent = shell,
	})
	return shell, body, close
end

--- Fit a shell to a viewport (phones): sets FitScale so the whole modal stays on screen.
function Kit.fitToViewport(shell: Frame, viewport: Vector2, margin: number?): number
	local m = margin or 16
	local s = math.min(1, (viewport.X - m) / shell.Size.X.Offset, (viewport.Y - m) / shell.Size.Y.Offset)
	local fit = shell:FindFirstChild("FitScale") :: UIScale
	fit.Scale = s
	return s
end

------------------------------------------------------------------------------
-- Composite widgets
------------------------------------------------------------------------------

--- "★ Requirements" style section header. Returns the label.
function Kit.section(parent: Instance, theme: any, text: string, r: { number }, opts: { [string]: any }?): TextLabel
	local o = opts or {}
	local h = r[4]
	Kit.art(parent, theme, o.icon or "star", { r[1], r[2] + math.floor((h - 20) / 2), 20, 20 }, o.iconColor or rgb(255, 214, 80), { name = "SectionIcon", z = 7 })
	return Kit.label(parent, theme, text, { r[1] + 26, r[2], r[3] - 26, h }, {
		size = o.size or 16,
		color = o.color or rgb(255, 214, 80),
		z = 7,
		name = "SectionTitle",
	})
end

--- Search field with a drawn magnifier.
function Kit.searchBox(parent: Instance, theme: any, r: { number }, placeholder: string?, onChanged: ((string) -> ())?): TextBox
	local frame = make("Frame", {
		Name = "Search",
		Position = UDim2.fromOffset(r[1], r[2]),
		Size = UDim2.fromOffset(r[3], r[4]),
		BackgroundColor3 = theme.insetBg,
		ZIndex = 6,
		Parent = parent,
	}, { Kit.corner(9), Kit.stroke(theme.strokeHairline, 1.4, 0, true) })
	local ring = math.floor(r[4] * 0.36)
	make("Frame", {
		Name = "LensRing",
		Position = UDim2.fromOffset(12, math.floor((r[4] - ring) / 2) - 2),
		Size = UDim2.fromOffset(ring, ring),
		BackgroundTransparency = 1,
		ZIndex = 7,
		Parent = frame,
	}, { Kit.round(), Kit.stroke(rgb(255, 206, 80), 2.4, 0, true) })
	make("Frame", {
		Name = "LensHandle",
		Position = UDim2.fromOffset(12 + ring - 2, math.floor((r[4] - ring) / 2) + ring - 3),
		Size = UDim2.fromOffset(6, 6),
		BackgroundColor3 = rgb(255, 206, 80),
		ZIndex = 7,
		Parent = frame,
	}, { Kit.corner(2) })
	local box = make("TextBox", {
		Name = "Query",
		Position = UDim2.fromOffset(20 + ring, 0),
		Size = UDim2.new(1, -(28 + ring), 1, 0),
		BackgroundTransparency = 1,
		Font = theme.font,
		PlaceholderText = placeholder or "Search...",
		PlaceholderColor3 = theme.textMuted,
		Text = "",
		TextColor3 = theme.textPrimary,
		TextSize = math.clamp(math.floor(r[4] * 0.38), 14, 18),
		TextXAlignment = Enum.TextXAlignment.Left,
		ClearTextOnFocus = false,
		ZIndex = 7,
		Parent = frame,
	})
	if onChanged then
		box.FocusLost:Connect(function()
			onChanged(box.Text)
		end)
	end
	return box
end

--[[ Tab strip. items = { "All", "Boosts", ... } or { {text=, count=} }.
     opts: vertical, rowH, textSize, onSelect(item) ]]
function Kit.tabs(parent: Instance, theme: any, r: { number }, items: { any }, active: string?, opts: { [string]: any }?): Frame
	local o = opts or {}
	local holder = make("Frame", {
		Name = "Tabs",
		Position = UDim2.fromOffset(r[1], r[2]),
		Size = UDim2.fromOffset(r[3], r[4]),
		BackgroundTransparency = 1,
		ZIndex = 6,
		Parent = parent,
	})
	local n = #items
	local gap = o.gap or 10
	for i, it in items do
		local text = if type(it) == "table" then it.text else it
		local isActive = text == active
		local color = if isActive then theme.buttons.cta else theme.buttons.secondary
		local cell
		if o.vertical then
			local maxRowH = math.floor((r[4] - gap * (n - 1)) / n)
			local rowH = math.min(o.rowH or 48, maxRowH)
			cell = { 0, (i - 1) * (rowH + gap), r[3], rowH }
		else
			local w = math.floor((r[3] - gap * (n - 1)) / n)
			cell = { (i - 1) * (w + gap), 0, w, r[4] }
		end
		local btn = Kit.button(holder, theme, text, color, cell, function()
			if o.onSelect then
				o.onSelect(text)
			end
		end, { textSize = o.textSize or math.clamp(math.floor(cell[4] * 0.36), 13, 16), name = "Tab_" .. i })
		if type(it) == "table" and it.count then
			local face = btn:FindFirstChild("Face")
			local lbl = face:FindFirstChild("Label")
			lbl.TextXAlignment = Enum.TextXAlignment.Left
			lbl.Position = UDim2.fromOffset(12, 0)
			lbl.Size = UDim2.new(1, -70, 1, 0)
			local depth = math.min(theme.bevelDepth or 4, math.floor(cell[4] / 7))
			Kit.label(face, theme, it.count, { cell[3] - 66, 0, 56, cell[4] - depth }, { size = 13, x = "Right", z = 11, name = "Count" })
		end
	end
	return holder
end

--- Progress bar with striped dark well, quilted diamond glossy fill, leading flare and centred label. opts: segments, textSize
function Kit.progress(parent: Instance, theme: any, r: { number }, frac: number, color: Color3, text: string?, opts: { [string]: any }?): Frame
	local o = opts or {}
	local track = make("Frame", {
		Name = o.name or "Progress",
		Position = UDim2.fromOffset(r[1], r[2]),
		Size = UDim2.fromOffset(r[3], r[4]),
		BackgroundColor3 = theme.insetBg,
		ClipsDescendants = true,
		ZIndex = 6,
		Parent = parent,
	}, { Kit.round(), Kit.stroke(theme.strokeDark, 1.8, 0, true) })
	local stripes = make("ImageLabel", {
		Name = "TrackStripes",
		Size = UDim2.fromScale(1, 1),
		BackgroundTransparency = 1,
		Image = Kit.assetId(theme, "ui", "bar_track_stripes"),
		ImageColor3 = WHITE,
		ImageTransparency = 0.90,
		ScaleType = Enum.ScaleType.Tile,
		TileSize = UDim2.fromOffset(22, 22),
		ZIndex = 6,
		Parent = track,
	}, { Kit.round() })
	stripes:SetAttribute("ImageSrc", Assets.ui.bar_track_stripes.src)
	local clamped = math.clamp(frac, 0, 1)
	local fw = math.max(math.min(r[4], r[3]), math.floor(r[3] * clamped))
	local fill = make("Frame", {
		Name = "Fill",
		Size = UDim2.fromOffset(fw, r[4]),
		BackgroundColor3 = WHITE,
		ClipsDescendants = true,
		ZIndex = 7,
		Parent = track,
	}, { Kit.round(), Kit.vgradient(lighter(color, 0.28), darker(color, 0.12)) })
	local diamond = make("ImageLabel", {
		Name = "FillDiamond",
		Size = UDim2.fromScale(1, 1),
		BackgroundTransparency = 1,
		Image = Kit.assetId(theme, "ui", "bar_fill_diamond"),
		ImageColor3 = WHITE,
		ImageTransparency = 0.81,
		ScaleType = Enum.ScaleType.Tile,
		TileSize = UDim2.fromOffset(20, 20),
		ZIndex = 7,
		Parent = fill,
	}, { Kit.round() })
	diamond:SetAttribute("ImageSrc", Assets.ui.bar_fill_diamond.src)
	make("Frame", {
		Name = "FillGloss",
		Position = UDim2.fromOffset(3, 1),
		Size = UDim2.fromOffset(math.max(2, fw - 6), math.max(2, math.floor(r[4] * 0.42))),
		BackgroundColor3 = WHITE,
		BackgroundTransparency = 0,
		ZIndex = 8,
		Parent = track,
	}, {
		Kit.round(),
		make("UIGradient", {
			Rotation = 90,
			Transparency = NumberSequence.new(0.68, 1),
		}),
	})
	if clamped >= 0.98 then
		make("Frame", {
			Name = "FullSheen",
			Size = UDim2.fromOffset(fw, r[4]),
			BackgroundColor3 = lighter(color, 0.82),
			BackgroundTransparency = 0.62,
			ZIndex = 8,
			Parent = track,
		}, { Kit.round() })
	elseif clamped > 0.04 and fw >= 14 then
		make("Frame", {
			Name = "LeadingFlare",
			Position = UDim2.fromOffset(math.max(0, fw - 10), 0),
			Size = UDim2.fromOffset(10, r[4]),
			BackgroundColor3 = WHITE,
			BackgroundTransparency = 0,
			ZIndex = 8,
			Parent = track,
		}, {
			Kit.round(),
			make("UIGradient", {
				Rotation = 0,
				Transparency = NumberSequence.new(1, 0.18),
			}),
		})
	end
	if o.segments and o.segments > 1 then
		for i = 1, o.segments - 1 do
			make("Frame", {
				Name = "Tick" .. i,
				Position = UDim2.fromOffset(math.floor(r[3] * i / o.segments), 0),
				Size = UDim2.fromOffset(2, r[4]),
				BackgroundColor3 = theme.strokeDark,
				BackgroundTransparency = 0.25,
				ZIndex = 9,
				Parent = track,
			})
		end
	end
	if text and r[4] >= 14 then
		Kit.label(track, theme, text, { 6, 0, r[3] - 12, r[4] }, { size = o.textSize or math.clamp(r[4] - 6, 12, 15), x = "Center", z = 10, name = "Text" })
	end
	return track
end

--[[ Templatized 4-variant textured progress bar (ref: progress-bar-capsule-breakout).
     Variants:
       - "capsule_breakout"    (T4): full pill, thick black outline, rotated diamond XP breakout left, split L/R text, right reward
       - "beveled_ribbon"      (T1/T2): chamfered bar, docked left crest plaque, inner bevel rim, centered outlined text
       - "segmented_milestone" (T5): pill bar w/ milestone notch ticks, docked circular left badge, split/centered text, right reward
       - "compact_rail"        (T3): sleek low-profile rail, thin glowing border, tiny docked tag, compact outlined ratio
     opts: variant, badgeText, badgeColor, leftText, rightText, rewardText, rewardIcon, segments, textSize, name ]]
function Kit.progressBar(parent: Instance, theme: any, r: { number }, frac: number, color: Color3, opts: { [string]: any }?): Frame
	local o = opts or {}
	local slotDefaults = {
		T1 = "beveled_ribbon",
		T2 = "beveled_ribbon",
		T3 = "compact_rail",
		T4 = "capsule_breakout",
		T5 = "segmented_milestone",
	}
	local variant = o.variant or theme.barStyle or slotDefaults[theme.slot or ""] or "capsule_breakout"
	local clamped = math.clamp(frac, 0, 1)
	local w, h = r[3], r[4]

	local holder = make("Frame", {
		Name = o.name or ("ProgressBar_" .. variant),
		Position = UDim2.fromOffset(r[1], r[2]),
		Size = UDim2.fromOffset(w, h),
		BackgroundTransparency = 1,
		ZIndex = o.z or 6,
		Parent = parent,
	})
	holder:SetAttribute("BarVariant", variant)

	local hasReward = o.rewardText ~= nil and o.rewardText ~= ""
	local rewardW = if hasReward then (if variant == "compact_rail" then 48 else math.max(58, math.floor(h * 1.45))) else 0
	local hasBadge = o.badgeText ~= nil and o.badgeText ~= ""
	-- Left image-generated breakout gem (owner 2026-12-18: never bare UICorner/rotated-frame badges)
	local gemKey = o.gemKey or (
		if variant == "capsule_breakout" then "bar_gem_xp"
		elseif variant == "beveled_ribbon" then "bar_gem_lv"
		elseif variant == "segmented_milestone" then "bar_gem_boss"
		else "bar_gem_range"
	)
	local hasGem = hasBadge or o.gemKey ~= nil
	local gemSize = if hasGem then (
		if variant == "compact_rail" then math.max(h + 10, 32)
		elseif variant == "capsule_breakout" then math.floor(h * 1.24)
		elseif variant == "segmented_milestone" then math.floor(h * 1.20)
		else math.floor(h * 1.16)
	) else 0
	local trackX = if hasGem then math.floor(gemSize * (if variant == "capsule_breakout" then 0.50 elseif variant == "compact_rail" then 0.58 else 0.52)) else 0
	local trackW = math.max(40, w - trackX - (if hasReward then rewardW + 6 else 0))
	local trackH = if variant == "compact_rail" then math.min(h, 22) else h
	local trackY = math.floor((h - trackH) / 2)
	local radius = if variant == "beveled_ribbon" then math.min(10, math.floor(trackH / 3)) elseif variant == "compact_rail" then 5 else math.floor(trackH / 2)
	local strokeT = if variant == "capsule_breakout" then 3.2 elseif variant == "compact_rail" then 1.6 else 2.4
	local strokeCol = if variant == "capsule_breakout" then BLACK else theme.strokeDark

	local track = make("Frame", {
		Name = "Track",
		Position = UDim2.fromOffset(trackX, trackY),
		Size = UDim2.fromOffset(trackW, trackH),
		BackgroundColor3 = if variant == "capsule_breakout" then rgb(20, 29, 42) else theme.insetBg,
		ClipsDescendants = true,
		ZIndex = 7,
		Parent = holder,
	}, {
		Kit.corner(radius),
		Kit.stroke(strokeCol, strokeT, 0, true),
	})
	local stripes = make("ImageLabel", {
		Name = "TrackStripes",
		Size = UDim2.fromScale(1, 1),
		BackgroundTransparency = 1,
		Image = Kit.assetId(theme, "ui", "bar_track_stripes"),
		ImageColor3 = WHITE,
		ImageTransparency = if variant == "compact_rail" then 0.91 else 0.88,
		ScaleType = Enum.ScaleType.Tile,
		TileSize = UDim2.fromOffset(if variant == "compact_rail" then 18 else 28, if variant == "compact_rail" then 18 else 28),
		ZIndex = 7,
		Parent = track,
	}, { Kit.corner(radius) })
	stripes:SetAttribute("ImageSrc", Assets.ui.bar_track_stripes.src)

	local fw = if clamped <= 0 then 0 else math.max(math.min(trackH, trackW), math.floor(trackW * clamped))
	if fw > 0 then
		local fillTop = if clamped >= 0.98 then lighter(color, 0.72) else lighter(color, 0.34)
		local fillBot = if clamped >= 0.98 then lighter(color, 0.25) else darker(color, 0.14)
		local fill = make("Frame", {
			Name = "Fill",
			Size = UDim2.fromOffset(fw, trackH),
			BackgroundColor3 = WHITE,
			ClipsDescendants = true,
			ZIndex = 8,
			Parent = track,
		}, {
			Kit.corner(radius),
			Kit.vgradient(fillTop, fillBot),
		})
		local diamond = make("ImageLabel", {
			Name = "FillDiamond",
			Size = UDim2.fromScale(1, 1),
			BackgroundTransparency = 1,
			Image = Kit.assetId(theme, "ui", "bar_fill_diamond"),
			ImageColor3 = WHITE,
			ImageTransparency = if clamped >= 0.98 then 0.76 else 0.80,
			ScaleType = Enum.ScaleType.Tile,
			TileSize = UDim2.fromOffset(if variant == "compact_rail" then 16 else 24, if variant == "compact_rail" then 16 else 24),
			ZIndex = 8,
			Parent = fill,
		}, { Kit.corner(radius) })
		diamond:SetAttribute("ImageSrc", Assets.ui.bar_fill_diamond.src)
		make("Frame", {
			Name = "FillGloss",
			Position = UDim2.fromOffset(2, 1),
			Size = UDim2.new(1, -4, 0.44, 0),
			BackgroundColor3 = WHITE,
			BackgroundTransparency = 0,
			ZIndex = 9,
			Parent = fill,
		}, {
			Kit.corner(math.max(2, radius - 2)),
			make("UIGradient", {
				Rotation = 90,
				Transparency = NumberSequence.new(if clamped >= 0.98 then 0.38 else 0.56, 1),
			}),
		})
		if clamped >= 0.98 then
			make("Frame", {
				Name = "FullGlow",
				Size = UDim2.fromScale(1, 1),
				BackgroundColor3 = WHITE,
				BackgroundTransparency = 0.68,
				ZIndex = 9,
				Parent = fill,
			}, { Kit.corner(radius) })
		elseif clamped > 0.04 and fw >= 18 then
			make("Frame", {
				Name = "LeadingFlare",
				Position = UDim2.fromOffset(math.max(0, fw - 16), 0),
				Size = UDim2.fromOffset(16, trackH),
				BackgroundColor3 = WHITE,
				BackgroundTransparency = 0,
				ZIndex = 9,
				Parent = fill,
			}, {
				Kit.corner(radius),
				make("UIGradient", {
					Rotation = 0,
					Transparency = NumberSequence.new(1, 0.08),
				}),
			})
		end
	end

	if variant == "beveled_ribbon" then
		make("Frame", {
			Name = "InnerBevel",
			Position = UDim2.fromOffset(2, 2),
			Size = UDim2.new(1, -4, 1, -4),
			BackgroundTransparency = 1,
			ZIndex = 9,
			Parent = track,
		}, { Kit.corner(math.max(2, radius - 2)), Kit.stroke(lighter(color, 0.5), 1.2, 0.55, true) })
	end

	local segCount = o.segments or (if variant == "segmented_milestone" then 4 else 0)
	if segCount > 1 then
		for i = 1, segCount - 1 do
			make("Frame", {
				Name = "Tick" .. i,
				Position = UDim2.fromOffset(math.floor(trackW * i / segCount), 0),
				Size = UDim2.fromOffset(2, trackH),
				BackgroundColor3 = BLACK,
				BackgroundTransparency = 0.22,
				ZIndex = 10,
				Parent = track,
			})
		end
	end

	-- Outlined typography inside track (clear of breakout gem right overhang)
	local gemOverhang = if hasGem then math.max(0, gemSize - trackX) else 0
	local textPadL = if not hasGem then 10 else gemOverhang + 8
	local textPadR = 12
	local ts = o.textSize or math.clamp(math.floor(trackH * 0.48), 12, 20)
	if o.leftText and o.rightText then
		local innerW = math.max(24, trackW - textPadL - textPadR)
		Kit.label(track, theme, o.leftText, { textPadL, 0, math.floor(innerW * 0.54), trackH }, {
			size = ts,
			color = WHITE,
			x = "Left",
			z = 11,
			name = "LeftText",
			stroke = math.clamp(ts / 7.5, 1.8, 3.0),
		})
		Kit.label(track, theme, o.rightText, { textPadL + math.floor(innerW * 0.50), 0, math.floor(innerW * 0.50), trackH }, {
			size = ts,
			color = WHITE,
			x = "Right",
			z = 11,
			name = "RightText",
			stroke = math.clamp(ts / 7.5, 1.8, 3.0),
		})
	elseif o.leftText or o.rightText then
		Kit.label(track, theme, o.leftText or o.rightText, { textPadL, 0, math.max(16, trackW - textPadL - textPadR), trackH }, {
			size = ts,
			color = WHITE,
			x = "Center",
			z = 11,
			name = "CenterText",
			stroke = math.clamp(ts / 7.5, 1.8, 3.0),
		})
	end

	-- Left image-generated breakout gem (baked XP/LV/BP art; no duplicate TextLabel overlay on baked gems)
	local BAKED_TEXT_GEMS = { bar_gem_xp = true, bar_gem_lv = true, bar_gem_boss = true }
	if hasGem then
		local gemEntry = Assets.ui[gemKey]
		local isBakedGem = BAKED_TEXT_GEMS[gemKey] == true
		local gem = make("ImageLabel", {
			Name = "BreakoutGem",
			AnchorPoint = Vector2.new(0, 0.5),
			Position = UDim2.fromOffset(0, math.floor(h * 0.5)),
			Size = UDim2.fromOffset(gemSize, gemSize),
			BackgroundTransparency = 1,
			Image = Kit.assetId(theme, "ui", gemKey),
			ImageColor3 = WHITE,
			ScaleType = Enum.ScaleType.Fit,
			ZIndex = 12,
			Parent = holder,
		})
		if gemEntry then
			gem:SetAttribute("ImageSrc", gemEntry.src)
		end
		if isBakedGem then
			gem:SetAttribute("BakedText", true)
		end
		Kit.allowOverflow(gem)
		if hasBadge and not isBakedGem then
			local bts = math.clamp(math.floor(gemSize * (if variant == "compact_rail" then 0.28 else 0.31)), 12, 18)
			Kit.label(gem, theme, o.badgeText, { math.floor(gemSize * 0.14), 0, math.floor(gemSize * 0.72), gemSize }, {
				size = bts,
				color = WHITE,
				x = "Center",
				y = "Center",
				z = 13,
				name = "BadgeLabel",
				stroke = math.clamp(bts / 6.5, 2.0, 2.8),
			})
		end
	end

	-- Optional right-side reward readout ("+5" + icon)
	if hasReward then
		local rx = trackX + trackW + 6
		local rCol = o.rewardColor or rgb(255, 168, 42)
		if o.rewardIcon then
			local icoS = math.min(h - 4, 26)
			Kit.label(holder, theme, o.rewardText, { rx, 0, rewardW - icoS - 2, h }, {
				size = math.clamp(math.floor(h * 0.44), 12, 18),
				color = rCol,
				x = "Right",
				z = 12,
				name = "RewardText",
				stroke = 2.2,
			})
			Kit.art(holder, theme, o.rewardIcon, { rx + rewardW - icoS, math.floor((h - icoS) / 2), icoS, icoS }, rCol, { z = 12, name = "RewardIcon" })
		else
			Kit.label(holder, theme, o.rewardText, { rx, 0, rewardW, h }, {
				size = math.clamp(math.floor(h * 0.44), 12, 18),
				color = rCol,
				x = "Center",
				z = 12,
				name = "RewardText",
				stroke = 2.2,
			})
		end
	end

	return holder
end

--[[ Rarity item tile (Ref 10/11): rarity gradient, art, count pill, NEW tag, name.
     item = { name, rarity, count, art, new, locked, price } ; opts: selected, showName ]]
function Kit.itemTile(parent: Instance, theme: any, item: any, r: { number }, opts: { [string]: any }?): Frame
	local o = opts or {}
	local col = Kit.rarity(theme, item.rarity)
	local tile = make("Frame", {
		Name = o.name or "ItemTile",
		Position = UDim2.fromOffset(r[1], r[2]),
		Size = UDim2.fromOffset(r[3], r[4]),
		BackgroundColor3 = col,
		ZIndex = 6,
		Parent = parent,
	}, {
		Kit.corner(math.max(6, theme.cardRadius - 2)),
		Kit.stroke(if o.selected then WHITE else lighter(col, 0.25), if o.selected then 3 else 2, 0, true),
		Kit.vgradient(rgb(235, 235, 235), rgb(70, 70, 86)),
	})
	local showName = o.showName ~= false and r[4] >= 70
	local nameH = if showName then (if r[3] >= 96 then 34 else 18) else 0
	local artSize = math.floor(math.min(r[3] - 16, r[4] - nameH - 12))
	Kit.art(tile, theme, if item.locked then "lock" else (item.art or "item"), {
		math.floor((r[3] - artSize) / 2),
		math.floor((r[4] - nameH - artSize) / 2) + 2,
		artSize,
		artSize,
	}, col, { z = 7, name = "Icon", image = item.image })
	local countText = item.countText or (item.count and "x" .. tostring(item.count))
	if countText and r[3] >= 56 then
		Kit.label(tile, theme, countText, { 6, 3, r[3] - 12, 18 }, {
			size = 13,
			z = 9,
			name = "Count",
			color = if item.short then Kit.tok(theme, "negative") else nil,
		})
	end
	if item.new and r[3] >= 72 then
		Kit.pill(tile, theme, "NEW!", rgb(255, 72, 120), { r[3] - 46, -8, 50, 20 }, { size = 12, overflow = true, z = 10, name = "NewTag" })
	elseif item.badge and r[3] >= 84 then
		local bw = math.min(r[3] - 12, #item.badge * 8 + 16)
		Kit.pill(tile, theme, item.badge, item.badgeColor or theme.insetBg, { r[3] - bw - 5, 4, bw, 20 }, { size = 12, z = 10, name = "Badge" })
	end
	if showName then
		Kit.label(tile, theme, item.name or "Item", { 4, r[4] - nameH - 3, r[3] - 8, nameH }, {
			size = if nameH >= 30 then 13 else 12,
			x = "Center",
			wrap = nameH >= 30,
			z = 9,
			name = "Name",
		})
	end
	return tile
end

--[[ Merchant item card (Ref 21/22): name tab, art box, stock pill, description,
     green price button. item = { name, rarity, art, stock, desc, price, currency } ]]
function Kit.shopCard(parent: Instance, theme: any, item: any, r: { number }, onBuy: (() -> ())?): Frame
	local col = Kit.rarity(theme, item.rarity)
	local w, h = r[3], r[4]
	local card = make("Frame", {
		Name = "ShopCard",
		Position = UDim2.fromOffset(r[1], r[2]),
		Size = UDim2.fromOffset(w, h),
		BackgroundColor3 = col,
		ZIndex = 6,
		Parent = parent,
	}, {
		Kit.corner(theme.cardRadius),
		Kit.stroke(lighter(col, 0.2), 2, 0, true),
		Kit.vgradient(rgb(150, 150, 160), rgb(40, 40, 52)),
	})
	Kit.pill(card, theme, item.name, theme.insetBg, { 10, 6, w - 20, 22 }, { size = 13, strokeColor = lighter(col, 0.1), z = 9, name = "NameTab" })
	local btnH = math.clamp(math.floor(h * 0.17), 30, 40)
	local descH = if h >= 200 then 32 else 0
	local artBox = math.min(w - 40, h - 22 - 12 - descH - btnH - 18)
	local box = make("Frame", {
		Name = "ArtBox",
		Position = UDim2.fromOffset(math.floor((w - artBox) / 2), 34),
		Size = UDim2.fromOffset(artBox, artBox),
		BackgroundColor3 = darker(col, 0.55),
		ZIndex = 7,
		Parent = card,
	}, { Kit.corner(8), Kit.stroke(lighter(col, 0.35), 1.5, 0.2, true) })
	Kit.art(box, theme, item.art or "item", { 8, 6, artBox - 16, artBox - 22 }, col, { z = 8, name = "Icon", image = item.image })
	if item.stock then
		Kit.pill(box, theme, item.stock, theme.insetBg, { math.floor(artBox / 2) - 40, artBox - 24, 80, 20 }, { size = 12, z = 9, name = "Stock" })
	end
	if descH > 0 then
		Kit.label(card, theme, item.desc or "", { 8, 34 + artBox + 4, w - 16, descH }, {
			size = 12,
			font = "medium",
			color = theme.textMuted,
			x = "Center",
			wrap = true,
			name = "Desc",
		})
	end
	Kit.button(card, theme, item.price or "100", theme.buttons.primary, { 10, h - btnH - 10, w - 20, btnH }, onBuy, {
		icon = item.currency or "goldbar",
		name = "Buy",
	})
	return card
end

--[[ Contextual deal card (Ref 21 right rail, Ref 12/13 left rail).
     deal = { tag, amount, bonus, price, art } ]]
function Kit.dealCard(parent: Instance, theme: any, deal: any, r: { number }, onBuy: (() -> ())?): Frame
	local gold = Kit.tok(theme, "currency")
	local w, h = r[3], r[4]
	local card = make("Frame", {
		Name = "DealCard",
		Position = UDim2.fromOffset(r[1], r[2]),
		Size = UDim2.fromOffset(w, h),
		BackgroundColor3 = darker(gold, 0.55),
		ZIndex = 6,
		Parent = parent,
	}, {
		Kit.corner(theme.cardRadius),
		Kit.stroke(gold, 2.2, 0, true),
		Kit.vgradient(rgb(255, 255, 255), rgb(90, 80, 70)),
	})
	if deal.tag then
		local tw = math.min(w - 8, #deal.tag * 9 + 22)
		Kit.label(card, theme, deal.tag, { 4, -12, tw, 22 }, { size = 14, color = rgb(255, 88, 88), z = 10, name = "Tag" })
		Kit.allowOverflow(card:FindFirstChild("Tag"))
	end
	local artS = math.min(h - 20, math.floor(w * 0.36))
	Kit.art(card, theme, deal.art or "goldbar", { 8, math.floor((h - artS) / 2), artS, artS }, gold, { z = 7, name = "Icon" })
	local tx = artS + 14
	local tw = w - tx - 8
	local btnH = math.clamp(math.floor(h * 0.28), 24, 32)
	Kit.label(card, theme, deal.amount, { tx, 8, tw, 22 }, { size = if tw >= 120 then 16 else 13, color = gold, z = 8, name = "Amount" })
	if deal.bonus and deal.bonus ~= "" then
		Kit.label(card, theme, deal.bonus, { tx, 30, tw, 16 }, { size = 12, z = 8, name = "Bonus" })
	end
	Kit.button(card, theme, deal.price, theme.buttons.primary, { tx, h - btnH - 10, math.min(tw, 110), btnH }, onBuy, {
		textSize = 14,
		name = "Buy",
	})
	return card
end

--- White speech bubble (Ref 22 "NAH, I'D WIN.").
function Kit.speech(parent: Instance, theme: any, text: string, r: { number }): Frame
	local bubble = make("Frame", {
		Name = "SpeechBubble",
		Position = UDim2.fromOffset(r[1], r[2]),
		Size = UDim2.fromOffset(r[3], r[4]),
		BackgroundColor3 = Kit.tok(theme, "speech"),
		ZIndex = 9,
		Parent = parent,
	}, { Kit.corner(14), Kit.stroke(theme.strokeDark, 2.2, 0, true) })
	make("Frame", {
		Name = "Tail",
		Position = UDim2.fromOffset(10, r[4] - 6),
		Size = UDim2.fromOffset(14, 12),
		BackgroundColor3 = Kit.tok(theme, "speech"),
		ZIndex = 9,
		Parent = bubble,
	}, { Kit.corner(3) })
	Kit.allowOverflow(bubble:FindFirstChild("Tail"))
	Kit.label(bubble, theme, text, { 8, 4, r[3] - 16, r[4] - 8 }, {
		size = 14,
		color = Kit.tok(theme, "speechText"),
		x = "Center",
		wrap = true,
		stroke = false,
		z = 10,
		name = "Line",
	})
	return bubble
end

--[[ Live Roblox avatar NPC stage (Ref 22): Switch button, avatar viewport,
     speech bubble, Owned + Restock footer. npc = { name, line, owned, restock, restockFrac } ]]
function Kit.npcStage(parent: Instance, theme: any, r: { number }, npc: any, callbacks: any): Frame
	local cb = callbacks or {}
	local w, h = r[3], r[4]
	local warm = Kit.tok(theme, "currency")
	local stage = Kit.panel(parent, theme, r, { accent = warm, name = "NpcStage", clip = true })
	local footH = if h >= 360 then 120 else 84
	local switchW = math.min(150, w - 24)
	Kit.button(stage, theme, "Switch", theme.buttons.cta, { math.floor((w - switchW) / 2), 10, switchW, 36 }, cb.onSwitchNpc, { name = "Switch" })
	local vpTop = 52
	local vpH = h - vpTop - footH - 8
	Kit.viewport(stage, theme, "avatar", { 10, vpTop, w - 20, vpH }, warm, {
		name = "AvatarViewport",
		mount = cb.mountViewport,
		payload = npc,
		seed = npc.seed,
	})
	local bw = math.min(150, math.floor(w * 0.45))
	Kit.speech(stage, theme, npc.line or "Welcome!", { w - bw - 10, vpTop + 8, bw, 54 })
	local foot = Kit.panel(stage, theme, { 8, h - footH - 8, w - 16, footH }, { fill = "inset", name = "StockFooter" })
	local fw = w - 16
	if footH >= 100 then
		Kit.label(foot, theme, "Owned", { 12, 8, 100, 20 }, { size = 14, color = theme.textMuted })
		Kit.label(foot, theme, npc.rightLabel or "Restock in", { fw - 132, 8, 120, 20 }, { size = 14, color = theme.textMuted, x = "Right" })
		Kit.art(foot, theme, "goldbar", { 10, 34, 34, 34 }, warm, { name = "OwnedIcon" })
		Kit.label(foot, theme, npc.owned or "0", { 50, 34, fw / 2 - 50, 34 }, { size = 20, name = "Owned" })
		Kit.label(foot, theme, npc.restock or "00:00", { fw / 2, 34, fw / 2 - 12, 34 }, { size = 20, color = Kit.tok(theme, "negative"), x = "Right", name = "Restock" })
		Kit.progress(foot, theme, { 12, footH - 26, fw - 24, 14 }, npc.restockFrac or 0.6, warm, nil, { name = "RestockBar" })
	else
		Kit.art(foot, theme, "goldbar", { 10, 10, 28, 28 }, warm, { name = "OwnedIcon" })
		Kit.label(foot, theme, npc.owned or "0", { 44, 10, fw / 2 - 44, 28 }, { size = 17, name = "Owned" })
		Kit.label(foot, theme, npc.restock or "00:00", { fw / 2, 10, fw / 2 - 10, 28 }, { size = 17, color = Kit.tok(theme, "negative"), x = "Right", name = "Restock" })
		Kit.progress(foot, theme, { 10, footH - 26, fw - 20, 14 }, npc.restockFrac or 0.6, warm, nil, { name = "RestockBar" })
	end
	return stage
end

--[[ Before >> After stat row (Ref 04). stat = { label, before, after, delta, icon } ;
     if `after` is nil, renders a single value row. ]]
function Kit.statRow(parent: Instance, theme: any, r: { number }, stat: any): Frame
	local w, h = r[3], r[4]
	local col = stat.color or theme.headerDefault
	local row = make("Frame", {
		Name = "StatRow",
		Position = UDim2.fromOffset(r[1], r[2]),
		Size = UDim2.fromOffset(w, h),
		BackgroundTransparency = 1,
		ZIndex = 6,
		Parent = parent,
	})
	local function cell(x: number, cw: number, value: string, highlight: boolean)
		local c = make("Frame", {
			Name = if highlight then "After" else "Before",
			Position = UDim2.fromOffset(x, 0),
			Size = UDim2.fromOffset(cw, h),
			BackgroundColor3 = if highlight then darker(col, 0.55) else theme.insetBg,
			ZIndex = 6,
			Parent = row,
		}, { Kit.corner(8), Kit.stroke(if highlight then col else theme.strokeHairline, 1.6, 0, true) })
		local icon = math.min(h - 10, 28)
		Kit.art(c, theme, stat.icon or "star", { 6, math.floor((h - icon) / 2), icon, icon }, col, { z = 7, name = "Icon" })
		local tx = icon + 12
		if h >= 38 then
			Kit.label(c, theme, stat.label, { tx, 2, cw - tx - 6, math.floor(h / 2) - 1 }, { size = 12, color = theme.textMuted, font = "body", name = "StatName" })
			Kit.label(c, theme, value, { tx, math.floor(h / 2) - 2, cw - tx - 6, math.floor(h / 2) }, { size = 15, name = "Value" })
		else
			-- compact: name left, value right on one line
			Kit.label(c, theme, stat.label, { tx, 0, 46, h }, { size = 12, color = theme.textMuted, font = "body", name = "StatName" })
			Kit.label(c, theme, value, { tx + 46, 0, cw - tx - 52, h }, { size = 15, name = "Value" })
		end
		return c
	end
	if stat.after then
		local arrowW = 26
		local cw = math.floor((w - arrowW) / 2)
		cell(0, cw, stat.before, false)
		Kit.label(row, theme, ">>", { cw, 0, arrowW, h }, { size = 15, x = "Center", color = rgb(255, 190, 60), name = "Arrow" })
		local after = cell(cw + arrowW, cw, stat.after, true)
		if stat.delta and ((h >= 38 and cw >= 160) or cw >= 210) then
			Kit.pill(after, theme, stat.delta, Kit.tok(theme, "positive"), { cw - 60, math.floor((h - 20) / 2), 54, 20 }, { size = 12, name = "Delta" })
		end
	else
		cell(0, w, stat.before or stat.value or "", false)
	end
	return row
end

------------------------------------------------------------------------------
-- Collections
------------------------------------------------------------------------------

--[[ Scrolling grid that exactly fills its width.
     opts: minW (min cell width), aspect (h / w) or cellH, gap, count, rows (visible
     rows to fill when count is nil), build(cell, index, cw, ch), name, pad ]]
function Kit.grid(parent: Instance, theme: any, r: { number }, opts: { [string]: any }): ScrollingFrame
	local gap = opts.gap or 10
	local pad = opts.pad or 6
	local bar = 6
	local innerW = r[3] - pad * 2 - bar
	local cols = math.max(1, math.floor((innerW + gap) / (opts.minW + gap)))
	local cw = math.floor((innerW - gap * (cols - 1)) / cols)
	local ch = opts.cellH or math.floor(cw * (opts.aspect or 1))
	local visibleRows = math.max(1, math.ceil((r[4] - pad) / (ch + gap)))
	local count = opts.count or cols * (visibleRows + 1)
	local scroller = make("ScrollingFrame", {
		Name = opts.name or "Grid",
		Position = UDim2.fromOffset(r[1], r[2]),
		Size = UDim2.fromOffset(r[3], r[4]),
		BackgroundTransparency = 1,
		ScrollBarThickness = bar,
		ScrollBarImageColor3 = theme.strokeHairline,
		ScrollingDirection = Enum.ScrollingDirection.Y,
		AutomaticCanvasSize = Enum.AutomaticSize.Y,
		CanvasSize = UDim2.new(),
		ZIndex = 5,
		Parent = parent,
	}, {
		make("UIPadding", {
			PaddingLeft = UDim.new(0, pad),
			PaddingTop = UDim.new(0, pad + 2),
			PaddingRight = UDim.new(0, pad + bar),
			PaddingBottom = UDim.new(0, pad),
		}),
		make("UIGridLayout", {
			CellSize = UDim2.fromOffset(cw, ch),
			CellPadding = UDim2.fromOffset(gap, gap),
			SortOrder = Enum.SortOrder.LayoutOrder,
		}),
	})
	for i = 1, count do
		local cell = make("Frame", {
			Name = "Cell" .. i,
			LayoutOrder = i,
			Size = UDim2.fromOffset(cw, ch),
			BackgroundTransparency = 1,
			ZIndex = 5,
			Parent = scroller,
		})
		opts.build(cell, i, cw, ch)
	end
	return scroller
end

--[[ Scrolling list (vertical by default). opts: itemW / itemH, gap, count,
     horizontal, build(cell, index, w, h), name, pad ]]
function Kit.list(parent: Instance, theme: any, r: { number }, opts: { [string]: any }): ScrollingFrame
	local gap = opts.gap or 8
	local pad = opts.pad or 4
	local horiz = opts.horizontal == true
	local bar = 6
	local scroller = make("ScrollingFrame", {
		Name = opts.name or "List",
		Position = UDim2.fromOffset(r[1], r[2]),
		Size = UDim2.fromOffset(r[3], r[4]),
		BackgroundTransparency = 1,
		ScrollBarThickness = bar,
		ScrollBarImageColor3 = theme.strokeHairline,
		ScrollingDirection = if horiz then Enum.ScrollingDirection.X else Enum.ScrollingDirection.Y,
		AutomaticCanvasSize = if horiz then Enum.AutomaticSize.X else Enum.AutomaticSize.Y,
		CanvasSize = UDim2.new(),
		ZIndex = 5,
		Parent = parent,
	}, {
		make("UIPadding", {
			PaddingLeft = UDim.new(0, pad),
			PaddingTop = UDim.new(0, pad + (if horiz then 0 else 2)),
			PaddingRight = UDim.new(0, pad + (if horiz then 0 else bar)),
			PaddingBottom = UDim.new(0, pad + (if horiz then bar else 0)),
		}),
		make("UIListLayout", {
			FillDirection = if horiz then Enum.FillDirection.Horizontal else Enum.FillDirection.Vertical,
			Padding = UDim.new(0, gap),
			SortOrder = Enum.SortOrder.LayoutOrder,
		}),
	})
	local itemW = if horiz then opts.itemW else r[3] - pad * 2 - bar
	local itemH = if horiz then r[4] - pad * 2 - bar else opts.itemH
	local count = opts.count
	if not count then
		local span = if horiz then r[3] else r[4]
		local step = (if horiz then itemW else itemH) + gap
		count = math.ceil(span / step) + 1
	end
	for i = 1, count do
		local cell = make("Frame", {
			Name = "Item" .. i,
			LayoutOrder = i,
			Size = UDim2.fromOffset(itemW, itemH),
			BackgroundTransparency = 1,
			ZIndex = 5,
			Parent = scroller,
		})
		opts.build(cell, i, itemW, itemH)
	end
	return scroller
end

--- Row of currency pills (Ref 22 Owned / top currency bar). entries = { {art, value, color?} }
function Kit.wallet(parent: Instance, theme: any, r: { number }, entries: { any }): Frame
	local holder = make("Frame", {
		Name = "Wallet",
		Position = UDim2.fromOffset(r[1], r[2]),
		Size = UDim2.fromOffset(r[3], r[4]),
		BackgroundTransparency = 1,
		ZIndex = 6,
		Parent = parent,
	})
	local n = #entries
	local gap = 8
	local w = math.floor((r[3] - gap * (n - 1)) / n)
	for i, e in entries do
		local pill = make("Frame", {
			Name = "Currency" .. i,
			Position = UDim2.fromOffset((i - 1) * (w + gap), 0),
			Size = UDim2.fromOffset(w, r[4]),
			BackgroundColor3 = theme.insetBg,
			ZIndex = 6,
			Parent = holder,
		}, { Kit.round(), Kit.stroke(e.color or theme.strokeHairline, 1.6, 0, true) })
		local icon = r[4] - 8
		Kit.art(pill, theme, e.art or "coin", { 6, 4, icon, icon }, e.color or Kit.tok(theme, "currency"), { z = 7, name = "Icon" })
		Kit.label(pill, theme, e.value, { icon + 12, 0, w - icon - 18, r[4] }, { size = math.clamp(r[4] - 14, 13, 18), z = 7, name = "Value" })
	end
	return holder
end

------------------------------------------------------------------------------
-- Page definition
------------------------------------------------------------------------------

local function mergeData(defaults: { [string]: any }, data: { [string]: any }?): { [string]: any }
	local out = table.clone(defaults)
	for k, v in data or {} do
		out[k] = v
	end
	return out
end

--[[ def = {
       key      = "MerchantShopPage",   -- LayoutCatalog.PAGES key
       title    = "Shop",               -- ribbon text (data.title overrides)
       accent   = "shop",               -- theme.headerAccents key
       defaults = { ... },              -- demo data, used for previews and fallbacks
       fill     = { [fillerName] = function(zone, ctx) end },
     }
     ctx = { theme, data, cb, w, h, variant, layout, zone, tall, wide, Kit } ]]
function Kit.definePage(def: { [string]: any })
	assert(Catalog.PAGES[def.key], `definePage: {def.key} missing from LayoutCatalog.PAGES`)
	return function(parent: Instance, theme: any, data: { [string]: any }?, callbacks: { [string]: any }?, layoutId: string?)
		local d = mergeData(def.defaults or {}, data)
		local cb = callbacks or {}
		local layout = Catalog.resolve(def.key, layoutId or d.layout)
		local shell, body, close = Kit.shell(parent, theme, def.accent, d.title or def.title, layout)
		close.Activated:Connect(function()
			if cb.onClose then
				cb.onClose()
			end
		end)
		shell.Name = "Template_" .. def.key
		shell:SetAttribute("TemplatePage", def.key)
		shell:SetAttribute("TemplateLayout", layout.id)
		shell:SetAttribute("TemplateTheme", theme.id)
		local bw, bh = layout.body[1], layout.body[2]
		for _, zspec in layout.zones do
			local zone = make("Frame", {
				Name = "Zone_" .. zspec.key,
				Position = UDim2.fromScale(zspec.x / bw, zspec.y / bh),
				Size = UDim2.fromScale(zspec.w / bw, zspec.h / bh),
				BackgroundTransparency = 1,
				ZIndex = 4,
				Parent = body,
			})
			zone:SetAttribute("ZoneKey", zspec.key)
			local fillerName = zspec.fill or zspec.key
			local filler = def.fill[fillerName]
			if not filler then
				error(`{def.key}: no filler "{fillerName}" for zone {zspec.key} in {layout.id}`)
			end
			filler(zone, {
				theme = theme,
				data = d,
				cb = cb,
				w = zspec.w,
				h = zspec.h,
				variant = zspec.variant,
				layout = layout,
				zone = zspec,
				tall = zspec.h > zspec.w * 1.15,
				wide = zspec.w > zspec.h * 2.2,
				Kit = Kit,
			})
		end
		return shell
	end
end

return Kit
