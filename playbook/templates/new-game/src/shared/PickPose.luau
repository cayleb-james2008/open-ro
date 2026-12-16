-- Shoulder lift (radians) for the fruit-pick reach, `t` seconds after picking.
local PickPose = { duration = 0.35, peak = math.rad(105) }

function PickPose.angle(t)
	if t <= 0 or t >= PickPose.duration then
		return 0
	end
	return math.sin(math.pi * t / PickPose.duration) * PickPose.peak
end

-- R15 keeps the right shoulder Motor6D inside RightUpperArm. Other rigs are left alone.
-- `angles` is CFrame.Angles, passed in so specs can run this without the engine.
function PickPose.apply(character, t, angles)
	local angle = PickPose.angle(t)
	if angle == 0 or not character then
		return
	end
	local arm = character:FindFirstChild("RightUpperArm")
	local shoulder = arm and arm:FindFirstChild("RightShoulder")
	if shoulder then
		shoulder.Transform = shoulder.Transform * angles(angle, 0, 0)
	end
end

return PickPose
