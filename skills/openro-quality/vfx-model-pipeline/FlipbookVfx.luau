--!strict
-- Plays a layered white flipbook (scripts/vfx_flipbook.py): one emitter per layer, tinted, all emitted on one frame.
-- SHEETS holds the shared uploads (sheets.json); a game can pass its own ids instead. Client side only.

local Debris = game:GetService("Debris")
local GuiService = game:GetService("GuiService")
local RunService = game:GetService("RunService")
local TweenService = game:GetService("TweenService")

-- name, tint (above 1 whitens), LightEmission
local LAYERS = {
	{ name = "glow", tint = 0.55, emission = 1 },
	{ name = "rim", tint = 0.75, emission = 0 },
	{ name = "body", tint = 1, emission = 0.15 },
	{ name = "core", tint = 1.6, emission = 0.6 },
}

export type Options = { size: number?, life: number?, flat: boolean?, z: number? }

local FlipbookVfx = {}

FlipbookVfx.SHEETS = {
	slash = { glow = "rbxassetid://137361367510031", rim = "rbxassetid://132627161268108", body = "rbxassetid://82787220384446", core = "rbxassetid://97004189512625" },
	burst = { glow = "rbxassetid://79223497260804", rim = "rbxassetid://136502212955739", body = "rbxassetid://91911340256725", core = "rbxassetid://75179001408060" },
	ring = { glow = "rbxassetid://123750254889621", rim = "rbxassetid://100243388435174", body = "rbxassetid://137669018902420", core = "rbxassetid://96286675977489" },
	puff = { glow = "rbxassetid://104506235578761", rim = "rbxassetid://117330970194867", body = "rbxassetid://136007633502341", core = "rbxassetid://138574117580829" },
}

function FlipbookVfx.play(textures: { [string]: string }, at: CFrame, color: Color3, options: Options?): Attachment
	local opts: Options = options or {}
	local life = opts.life or 0.45

	local anchor = Instance.new("Attachment")
	anchor.WorldCFrame = at
	anchor.Parent = workspace.Terrain

	for order, layer in LAYERS do
		local name, tint, emission = layer.name, layer.tint, layer.emission
		local emitter = Instance.new("ParticleEmitter")
		emitter.Name = name
		emitter.Texture = textures[name]
		emitter.Color = ColorSequence.new(
			if tint > 1 then color:Lerp(Color3.new(1, 1, 1), tint - 1) else Color3.new(color.R * tint, color.G * tint, color.B * tint)
		)
		emitter.LightEmission = emission
		emitter.LightInfluence = 0
		emitter.Size = NumberSequence.new(opts.size or 8)
		emitter.Transparency = NumberSequence.new(0)
		emitter.Lifetime = NumberRange.new(life)
		emitter.Rate = 0
		-- upright drawings sit toward the camera so the floor does not slice them
		emitter.ZOffset = (opts.z or if opts.flat then 0 else (opts.size or 8) * 0.6) + order * 0.05
		emitter.FlipbookLayout = Enum.ParticleFlipbookLayout.Grid4x4
		emitter.FlipbookMode = Enum.ParticleFlipbookMode.OneShot
		-- flat lies on the ground (shockwaves); otherwise the frame faces the camera
		emitter.Speed = NumberRange.new(if opts.flat then 0.001 else 0)
		if opts.flat then
			emitter.Orientation = Enum.ParticleOrientation.VelocityPerpendicular
		end
		emitter.Parent = anchor
		emitter:Emit(1)
	end

	Debris:AddItem(anchor, life + 0.2)
	return anchor
end

export type ImpactOptions = { size: number?, life: number?, floor: number?, shake: number? }

local function shakeCamera(strength: number, seconds: number)
	if GuiService.ReducedMotionEnabled then
		return
	end
	local started = os.clock()
	local name = "FlipbookShake" .. started
	RunService:BindToRenderStep(name, Enum.RenderPriority.Camera.Value + 1, function()
		local left = 1 - (os.clock() - started) / seconds
		local camera = workspace.CurrentCamera
		if left <= 0 or not camera then
			RunService:UnbindFromRenderStep(name)
			return
		end
		local power = strength * left * left
		camera.CFrame *= CFrame.new((math.random() - 0.5) * power, (math.random() - 0.5) * power, 0)
	end)
end

-- A whole hit: burst, ground ring, dust, sparks, light and a short camera shake. floor is the ground height.
function FlipbookVfx.impact(at: Vector3, color: Color3, options: ImpactOptions?)
	local opts: ImpactOptions = options or {}
	local size = opts.size or 10
	local life = opts.life or 0.45
	local ground = Vector3.new(at.X, opts.floor or at.Y - size * 0.3, at.Z)

	local burst = FlipbookVfx.play(FlipbookVfx.SHEETS.burst, CFrame.new(at), color, { size = size, life = life, z = size * 0.8 })
	FlipbookVfx.play(FlipbookVfx.SHEETS.ring, CFrame.new(ground + Vector3.new(0, 0.1, 0)), color, { size = size * 2, life = life * 1.3, flat = true })
	FlipbookVfx.play(FlipbookVfx.SHEETS.puff, CFrame.new(ground + Vector3.new(0, size * 0.45, 0)), color:Lerp(Color3.fromRGB(150, 155, 175), 0.8), { size = size, life = life * 1.6, z = size * 0.4 })

	local sparks = Instance.new("ParticleEmitter")
	sparks.Color = ColorSequence.new(Color3.new(1, 1, 1), color)
	sparks.LightEmission = 1
	sparks.LightInfluence = 0
	sparks.Size = NumberSequence.new(size * 0.09, 0)
	sparks.Lifetime = NumberRange.new(life * 0.7, life * 1.3)
	sparks.Speed = NumberRange.new(size * 2.5, size * 4.5)
	sparks.SpreadAngle = Vector2.new(180, 180)
	sparks.Drag = 5
	sparks.Acceleration = Vector3.new(0, -size * 3, 0)
	sparks.Rate = 0
	sparks.Parent = burst
	sparks:Emit(24)

	local light = Instance.new("PointLight")
	light.Color = color
	light.Range = size * 2
	light.Brightness = 6
	light.Parent = burst
	TweenService:Create(light, TweenInfo.new(life), { Brightness = 0 }):Play()

	shakeCamera(opts.shake or size * 0.05, 0.25)
end

return FlipbookVfx
