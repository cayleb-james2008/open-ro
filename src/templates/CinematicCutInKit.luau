--!strict
-- CinematicCutInKit: 24 FPS (0.50s / 12-frame) chained cut-in banner with transient CanvasGroup lifecycle and AFK bypass.
-- Mounts clean 640x360 impact sequences and hides immediately after the final frame (zero persistent CanvasGroup overhead).

export type CinematicSpec = {
	frames: { string },
	fps: number,
	impactFrame: number,
	title: string?,
}

local CinematicCutInKit = {}

function CinematicCutInKit.play(
	parent: GuiObject,
	spec: CinematicSpec,
	options: { skipForAfk: boolean?, onImpact: (() -> ())?, onSound: ((cue: string) -> ())? }?
)
	local opts = options or {}
	if opts.skipForAfk == true or #spec.frames == 0 then
		if opts.onImpact then
			opts.onImpact()
		end
		return
	end

	local holder = Instance.new("Frame")
	holder.Name = "CinematicCutInTransient"
	holder.BackgroundColor3 = Color3.fromRGB(6, 8, 14)
	holder.BackgroundTransparency = 0.25
	holder.AnchorPoint = Vector2.new(0.5, 0.5)
	holder.Position = UDim2.fromScale(0.5, 0.48)
	holder.Size = UDim2.fromOffset(640, 360)
	holder.ClipsDescendants = true
	holder.ZIndex = parent.ZIndex + 30
	holder.Parent = parent

	local corner = Instance.new("UICorner")
	corner.CornerRadius = UDim.new(0, 14)
	corner.Parent = holder

	local img = Instance.new("ImageLabel")
	img.Name = "CinematicFrame"
	img.BackgroundTransparency = 1
	img.Size = UDim2.fromScale(1, 1)
	img.ScaleType = Enum.ScaleType.Crop
	img.Parent = holder

	task.spawn(function()
		local dt = 1 / math.max(12, spec.fps)
		if opts.onSound then
			opts.onSound("cinematic_charge")
		end
		for i, frameUri in ipairs(spec.frames) do
			if not holder.Parent then
				return
			end
			img.Image = frameUri
			if i == spec.impactFrame then
				if opts.onSound then
					opts.onSound("cinematic_impact")
				end
				if opts.onImpact then
					opts.onImpact()
				end
			end
			task.wait(dt)
		end
		if holder.Parent then
			holder:Destroy()
		end
	end)
end

return CinematicCutInKit
