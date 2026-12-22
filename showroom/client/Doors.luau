-- The two props with something to open. It opens while somebody is close and closes again behind them.
local RunService = game:GetService("RunService")

local LASTS = 0.6 -- seconds

-- turns: { part, its angle when open }. The angle is around the hinge, which is where each of them has its pivot.
local function swing(turns)
	local homes, goal, now = {}, 1, 0
	for index, one in turns do
		homes[index] = one[1]:GetPivot()
	end
	local frames
	frames = RunService.PreRender:Connect(function(delta)
		now = math.clamp(now + delta / LASTS * (if goal == 1 then 1 else -1), 0, 1)
		local part = 1 - (1 - now) ^ 3
		for index, one in turns do
			one[1]:PivotTo(homes[index] * CFrame.new():Lerp(one[2], part))
		end
		if goal == 0 and now == 0 then
			frames:Disconnect()
		end
	end)
	return function()
		goal = 0
	end
end

return {
	chest = function(chest)
		return swing({ { chest.Lid, CFrame.Angles(math.rad(105), 0, 0) } })
	end,
	gate = function(gate)
		return swing({
			{ gate.LeftDoor, CFrame.Angles(0, math.rad(95), 0) },
			{ gate.RightDoor, CFrame.Angles(0, math.rad(-95), 0) },
		})
	end,
}
