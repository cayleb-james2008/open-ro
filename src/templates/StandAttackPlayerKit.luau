--!strict
-- StandAttackPlayerKit: 3-slot concurrent non-blocking 24 FPS (0.50s / 12-frame) transparent Stop-Motion Stand Attack overlay.
-- Implements zero-slowdown combat pacing: FX modes FULL | FAST | OFF automatically switch to FAST during AutoRematch or >=2x speed.

export type FxMode = "FULL" | "FAST" | "OFF"

export type StandAttackSpec = {
	frames: { string },
	fps: number,
	impactFrame: number,
	accentHex: string?,
}

export type PlayOptions = {
	spec: StandAttackSpec,
	onImpact: (() -> ())?,
	speedMultiplier: number?,
	autoRematch: boolean?,
	fxMode: FxMode?,
}

local StandAttackPlayerKit = {}

function StandAttackPlayerKit.resolveEffectiveFxMode(requested: FxMode, autoRematch: boolean, speedMultiplier: number): FxMode
	if requested == "OFF" then
		return "OFF"
	end
	if requested == "FULL" and (autoRematch or speedMultiplier >= 2) then
		return "FAST"
	end
	return requested
end

function StandAttackPlayerKit.createPool(parent: GuiObject, maxSlots: number?)
	local poolSize = math.max(1, maxSlots or 3)
	local slots: { { img: ImageLabel, busy: boolean, gen: number } } = {}
	local nextIdx = 1

	for i = 1, poolSize do
		local img = Instance.new("ImageLabel")
		img.Name = "StandAttackSlot_" .. tostring(i)
		img.BackgroundTransparency = 1
		img.ScaleType = Enum.ScaleType.Fit
		img.AnchorPoint = Vector2.new(0.5, 0.5)
		img.Position = UDim2.fromScale(0.5, 0.5)
		img.Size = UDim2.fromOffset(320, 320)
		img.Visible = false
		img.ZIndex = parent.ZIndex + 10
		img.Parent = parent
		table.insert(slots, { img = img, busy = false, gen = 0 })
	end

	local function play(opts: PlayOptions)
		local fx = StandAttackPlayerKit.resolveEffectiveFxMode(
			opts.fxMode or "FULL",
			opts.autoRematch == true,
			opts.speedMultiplier or 1
		)
		local frames = opts.spec.frames
		if fx == "OFF" or #frames == 0 then
			if opts.onImpact then
				opts.onImpact()
			end
			return
		end

		-- Non-blocking Fire-and-Forget round-robin across 3 slots; FAST plays quick 3-keyframe burst in 0.14s
		local slot = slots[nextIdx]
		nextIdx = (nextIdx % poolSize) + 1
		slot.gen += 1
		local myGen = slot.gen
		slot.busy = true
		slot.img.Visible = true

		task.spawn(function()
			local seq: { number } = {}
			if fx == "FAST" and #frames >= 4 then
				local imp = math.clamp(opts.spec.impactFrame, 1, #frames)
				seq = { 1, imp, #frames }
			else
				for idx = 1, #frames do
					table.insert(seq, idx)
				end
			end

			local dt = if fx == "FAST" then 0.045 else (1 / math.max(12, opts.spec.fps))
			local impactTriggered = false
			for stepIdx, frameIdx in ipairs(seq) do
				if slot.gen ~= myGen or not slot.img.Parent then
					return
				end
				slot.img.Image = frames[frameIdx]
				if not impactTriggered and (frameIdx >= opts.spec.impactFrame or stepIdx == #seq) then
					impactTriggered = true
					if opts.onImpact then
						opts.onImpact()
					end
				end
				task.wait(dt)
			end
			if slot.gen == myGen then
				slot.img.Visible = false
				slot.busy = false
			end
		end)
	end

	local function destroy()
		for _, s in ipairs(slots) do
			s.gen += 1
			if s.img.Parent then
				s.img:Destroy()
			end
		end
	end

	return { Play = play, Destroy = destroy }
end

return StandAttackPlayerKit
