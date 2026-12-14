--!strict
-- Plays a layered white flipbook (scripts/vfx_flipbook.py): one emitter per layer, tinted, all emitted on one frame.
-- textures maps glow/rim/body/core to the game's uploaded image ids. Client side only.

local Debris = game:GetService("Debris")

-- name, tint (above 1 whitens), LightEmission
local LAYERS = { { "glow", 0.55, 1 }, { "rim", 0.75, 0 }, { "body", 1, 0.15 }, { "core", 1.6, 0.6 } }

export type Options = { size: number?, life: number?, flat: boolean? }

local FlipbookVfx = {}

function FlipbookVfx.play(textures: { [string]: string }, at: CFrame, color: Color3, options: Options?): Attachment
	local opts: Options = options or {}
	local life = opts.life or 0.45

	local anchor = Instance.new("Attachment")
	anchor.WorldCFrame = at
	anchor.Parent = workspace.Terrain

	for order, layer in LAYERS do
		local name, tint, emission = layer[1] :: string, layer[2] :: number, layer[3] :: number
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
		emitter.ZOffset = order * 0.05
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

return FlipbookVfx
