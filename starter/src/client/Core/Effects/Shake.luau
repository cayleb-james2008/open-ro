-- core.effects.shake(strength): a gentle shake of the camera that fades by itself, from 0 to 1.
local RunService = game:GetService("RunService")

local Settings = require(script.Parent.Parent.Settings)

local left = 0 -- how strong it still is
local still, shaken = nil, nil -- the camera without and with the shake, in the last frame

local function step(seconds)
	local camera = workspace.CurrentCamera
	-- When nobody moved the camera since the last frame, start from where it really stood.
	local from = if camera.CFrame == shaken then still else camera.CFrame
	left = math.max(0, left - seconds * 2)
	if left == 0 then
		RunService:UnbindFromRenderStep("Shake")
		camera.CFrame, still, shaken = from, nil, nil
		return
	end
	-- Only sideways and a little roll. Turning the camera would also turn where the player walks.
	local time, much = os.clock() * 17, left * left
	local across, up, roll = math.noise(time, 0), math.noise(time, 9), math.noise(time, 18)
	camera.CFrame = from * CFrame.new(across * much, up * much, 0) * CFrame.Angles(0, 0, roll * much * 0.05)
	still, shaken = from, camera.CFrame
end

return function(strength)
	if Settings.calm() then
		return
	end
	local running = left > 0
	left = math.max(left, math.clamp(strength or 0.5, 0, 1))
	if not running and left > 0 then
		RunService:BindToRenderStep("Shake", Enum.RenderPriority.Camera.Value + 1, step)
	end
end
