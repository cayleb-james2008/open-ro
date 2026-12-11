--!strict
-- UiFlipbook: one shared clock that plays every animated UI image in a game
-- (looping card frames, an animated logo, menu transitions, button idles).
-- Clips come from open-ro `scripts/ui_motion_forge.py pack` as <name>.clip.luau.
--
-- Modes
--   "rect"   one ImageLabel; each frame is picked from a <=1024x1024 sheet with
--            ImageRectOffset / ImageRectSize. Fewest uploads, least memory.
--   "stack"  one child ImageLabel per frame (single-frame uploads), only one Visible at
--            a time. Uses no ImageRect at all. DevForum reports from Sep 2025 to Apr 2026
--            say some Android, iOS and PS5 clients slice sprite sheets wrongly, with no
--            fix posted, so "auto" uses stack on touch and console devices.
--   "static" the clip's still frame only (reduced motion, over the player cap).
--
-- Rules it keeps
--   * one Heartbeat connection for every clip and ticker, and none when nothing plays
--   * hidden clips (Visible false anywhere up the tree, or a disabled ScreenGui) do no work
--   * at most `maxActive` clips animate; the rest show their still frame, lowest priority first
--   * pixel clips get ResampleMode Pixelated; frames only change when the frame index does

local ContentProvider = game:GetService("ContentProvider")
local GuiService = game:GetService("GuiService")
local RunService = game:GetService("RunService")
local UserInputService = game:GetService("UserInputService")

export type Mode = "rect" | "stack" | "static"

export type Frame = { sheet: number, offset: Vector2 }

export type Clip = {
	name: string,
	fps: number,
	loop: boolean,
	still: number?,
	pixel: boolean?,
	frameSize: Vector2,
	sheets: { string },
	frames: { Frame },
	singles: { string }?,
}

export type Options = {
	autoplay: boolean?,
	priority: number?, -- higher keeps animating when the screen is over the cap
	speed: number?,
	mode: Mode?, -- force a mode for this clip
	onFinished: (() -> ())?, -- one-shot clips only
}

export type Handle = {
	play: (self: Handle) -> (),
	stop: (self: Handle) -> (),
	setClip: (self: Handle, clip: Clip, restart: boolean?) -> (),
	destroy: (self: Handle) -> (),
}

type Player = {
	image: ImageLabel | ImageButton,
	clip: Clip,
	mode: Mode,
	forcedMode: Mode?,
	frame: number,
	shown: number, -- frame index currently on screen (0 = none yet)
	elapsed: number,
	playing: boolean,
	priority: number,
	speed: number,
	onFinished: (() -> ())?,
	stack: { ImageLabel },
	visible: boolean,
	visibleCheck: number,
	conn: RBXScriptConnection?,
}

local UiFlipbook = {}

local config = {
	mode = "auto" :: Mode | "auto",
	maxActive = 16,
	reducedMotion = function(): boolean
		return false
	end,
}

local players: { Player } = {}
local tickers: { (dt: number) -> () } = {}
local heartbeat: RBXScriptConnection? = nil

local VISIBLE_RECHECK = 0.2

-- ------------------------------------------------------------------ mode
function UiFlipbook.autoMode(): Mode
	local ok, tenFoot = pcall(function()
		return GuiService:IsTenFootInterface()
	end)
	if ok and tenFoot then
		return "stack"
	end
	if UserInputService.TouchEnabled and not UserInputService.KeyboardEnabled then
		return "stack"
	end
	return "rect"
end

local function hasSingles(clip: Clip): boolean
	local singles = clip.singles
	if not singles or #singles ~= #clip.frames then
		return false
	end
	for _, id in singles do
		if id == "" then
			return false
		end
	end
	return true
end

local function resolveMode(p: Player): Mode
	local wanted: Mode = p.forcedMode or (if config.mode == "auto" then UiFlipbook.autoMode() else config.mode :: Mode)
	if wanted == "stack" and not hasSingles(p.clip) then
		return "rect"
	end
	return wanted
end

-- ------------------------------------------------------------------ drawing
local function clearStack(p: Player)
	for _, child in p.stack do
		child:Destroy()
	end
	table.clear(p.stack)
end

local function buildStack(p: Player)
	clearStack(p)
	local image = p.image
	local singles = p.clip.singles :: { string }
	for i, id in singles do
		local child = Instance.new("ImageLabel")
		child.Name = string.format("UiFlipbook_%02d", i)
		child.BackgroundTransparency = 1
		child.Size = UDim2.fromScale(1, 1)
		child.ZIndex = image.ZIndex
		child.Image = id
		child.ImageColor3 = image.ImageColor3
		child.ImageTransparency = image.ImageTransparency
		child.ScaleType = image.ScaleType
		child.ResampleMode = image.ResampleMode
		child.Visible = false
		child.Parent = image
		table.insert(p.stack, child)
	end
	image.Image = ""
end

local function setup(p: Player)
	p.mode = resolveMode(p)
	p.shown = 0
	clearStack(p)
	if p.clip.pixel then
		p.image.ResampleMode = Enum.ResamplerMode.Pixelated
	end
	if p.mode == "stack" then
		buildStack(p)
	else
		p.image.ImageRectSize = p.clip.frameSize
	end
end

local function show(p: Player, index: number)
	if p.shown == index then
		return
	end
	local clip = p.clip
	if p.mode == "stack" then
		if p.shown > 0 and p.stack[p.shown] then
			p.stack[p.shown].Visible = false
		end
		if p.stack[index] then
			p.stack[index].Visible = true
		end
	else
		local f = clip.frames[index]
		if not f then
			return
		end
		local sheet = clip.sheets[f.sheet] or ""
		if p.image.Image ~= sheet then
			p.image.Image = sheet
		end
		p.image.ImageRectOffset = f.offset
	end
	p.shown = index
end

local function stillIndex(clip: Clip): number
	return math.clamp(clip.still or 1, 1, math.max(1, #clip.frames))
end

-- ------------------------------------------------------------------ visibility
local function isOnScreen(gui: Instance): boolean
	local node: Instance? = gui
	while node do
		if node:IsA("GuiObject") then
			if not (node :: GuiObject).Visible then
				return false
			end
		elseif node:IsA("LayerCollector") then
			return (node :: LayerCollector).Enabled
		end
		node = node.Parent
	end
	return false
end

-- ------------------------------------------------------------------ clock
local function step(dt: number)
	dt = math.min(dt, 0.25)
	local reduced = config.reducedMotion()
	local active = 0
	for _, p in players do
		p.visibleCheck -= dt
		if p.visibleCheck <= 0 then
			p.visibleCheck = VISIBLE_RECHECK
			p.visible = isOnScreen(p.image)
		end
		if not p.visible then
			continue
		end
		local n = #p.clip.frames
		if reduced or not p.playing or n <= 1 or active >= config.maxActive then
			-- over the cap or reduced motion: the still frame; stopped: wherever it stopped
			show(p, if p.playing or reduced then stillIndex(p.clip) else math.clamp(p.frame, 1, math.max(1, n)))
			continue
		end
		active += 1
		local frameTime = 1 / math.max(1, p.clip.fps * p.speed)
		p.elapsed += dt
		while p.elapsed >= frameTime do
			p.elapsed -= frameTime
			if p.frame < n then
				p.frame += 1
			elseif p.clip.loop then
				p.frame = 1
			else
				p.playing = false
				p.elapsed = 0
				local done = p.onFinished
				if done then
					task.spawn(done)
				end
				break
			end
		end
		show(p, p.frame)
	end
	for _, tick in tickers do
		tick(dt)
	end
end

local function ensureClock()
	if heartbeat == nil and (#players > 0 or #tickers > 0) then
		heartbeat = RunService.Heartbeat:Connect(step)
	elseif heartbeat ~= nil and #players == 0 and #tickers == 0 then
		heartbeat:Disconnect()
		heartbeat = nil
	end
end

local function remove(p: Player)
	local i = table.find(players, p)
	if i then
		table.remove(players, i)
	end
	if p.conn then
		p.conn:Disconnect()
		p.conn = nil
	end
	clearStack(p)
	ensureClock()
end

-- ------------------------------------------------------------------ public
function UiFlipbook.configure(opts: { mode: (Mode | "auto")?, maxActive: number?, reducedMotion: (() -> boolean)? })
	if opts.mode then
		config.mode = opts.mode
	end
	if opts.maxActive then
		config.maxActive = opts.maxActive
	end
	if opts.reducedMotion then
		config.reducedMotion = opts.reducedMotion
	end
	for _, p in players do
		setup(p)
	end
end

function UiFlipbook.attach(image: ImageLabel | ImageButton, clip: Clip, opts: Options?): Handle
	local o: Options = opts or {}
	local p: Player = {
		image = image,
		clip = clip,
		mode = "rect",
		forcedMode = o.mode,
		frame = 1,
		shown = 0,
		elapsed = 0,
		playing = o.autoplay ~= false,
		priority = o.priority or 0,
		speed = o.speed or 1,
		onFinished = o.onFinished,
		stack = {},
		visible = false,
		visibleCheck = 0,
		conn = nil,
	}
	setup(p)
	show(p, stillIndex(clip))
	p.conn = image.Destroying:Connect(function()
		remove(p)
	end)
	-- keep players sorted by priority so the cap drops the least important first
	local at = #players + 1
	for i, other in players do
		if p.priority > other.priority then
			at = i
			break
		end
	end
	table.insert(players, at, p)
	ensureClock()

	local handle = {} :: any
	function handle.play(_self: Handle)
		p.frame, p.elapsed, p.playing = 1, 0, true
	end
	function handle.stop(_self: Handle)
		p.playing = false
		p.frame, p.elapsed = stillIndex(p.clip), 0
		show(p, p.frame)
	end
	function handle.setClip(_self: Handle, newClip: Clip, restart: boolean?)
		p.clip = newClip
		if restart ~= false then
			p.frame, p.elapsed = 1, 0
		end
		setup(p)
		show(p, math.clamp(p.frame, 1, math.max(1, #newClip.frames)))
	end
	function handle.destroy(_self: Handle)
		remove(p)
	end
	return handle :: Handle
end

-- Native motion (UIGradient shine, UIStroke sweeps, pulses) on the same clock: no
-- textures at all. Returns a function that removes the ticker.
function UiFlipbook.addTicker(fn: (dt: number) -> ()): () -> ()
	table.insert(tickers, fn)
	ensureClock()
	return function()
		local i = table.find(tickers, fn)
		if i then
			table.remove(tickers, i)
		end
		ensureClock()
	end
end

-- Foil / shine sweep across a card: a UIGradient whose Offset slides from -1 to 1 every
-- `period` seconds, with `pause` seconds of rest between sweeps.
function UiFlipbook.shine(gradient: UIGradient, period: number, pause: number?): () -> ()
	local t = 0
	local rest = pause or 1.5
	return UiFlipbook.addTicker(function(dt: number)
		if config.reducedMotion() then
			gradient.Offset = Vector2.new(-1, 0)
			return
		end
		t = (t + dt) % (period + rest)
		local u = math.clamp(t / period, 0, 1)
		gradient.Offset = Vector2.new(-1 + 2 * u, 0)
	end)
end

-- Rarity rim that slowly turns: spin a UIGradient (on a UIStroke or frame) at `degPerSec`.
function UiFlipbook.spin(gradient: UIGradient, degPerSec: number): () -> ()
	return UiFlipbook.addTicker(function(dt: number)
		if not config.reducedMotion() then
			gradient.Rotation = (gradient.Rotation + degPerSec * dt) % 360
		end
	end)
end

-- Largest whole-number size for a pixel clip inside `maxPx`. Fractional scales slice
-- sheets wrongly on some phones (DevForum, 2025) and blur pixel art everywhere.
function UiFlipbook.integerSize(frameSize: Vector2, maxPx: Vector2): UDim2
	local k = math.max(1, math.floor(math.min(maxPx.X / frameSize.X, maxPx.Y / frameSize.Y)))
	return UDim2.fromOffset(frameSize.X * k, frameSize.Y * k)
end

-- Load every texture a screen needs before it opens, so the first loop never flashes.
-- Yields.
function UiFlipbook.preload(clips: { Clip })
	local ids: { string } = {}
	for _, clip in clips do
		for _, id in clip.sheets do
			if id ~= "" then
				table.insert(ids, id)
			end
		end
		for _, id in clip.singles or {} do
			if id ~= "" then
				table.insert(ids, id)
			end
		end
	end
	if #ids > 0 then
		ContentProvider:PreloadAsync(ids)
	end
end

function UiFlipbook.activeCount(): number
	return #players
end

return UiFlipbook
