-- core.effects.pop(thing): it jumps a little and swings back to its own size.
local Make = require(script.Parent.Parent.Ui.Make)
local Settings = require(script.Parent.Parent.Settings)

local LASTS = 0.32 -- seconds

local popping = {}

-- How this thing gets larger: returns set(1.1), or nil when it had better stay as it is.
local function grower(thing)
	if thing:IsA("GuiObject") then
		if thing.AutomaticSize ~= Enum.AutomaticSize.None or thing.Parent:FindFirstChildOfClass("UIListLayout") then
			local turn = thing.Rotation -- growing would push away what is next to it, so it wags instead
			return function(size)
				thing.Rotation = turn + (size - 1) * 55
			end
		end
		local scale = thing:FindFirstChildOfClass("UIScale") or Make.new("UIScale", {}, thing)
		local own = scale.Scale
		return function(size)
			scale.Scale = own * size
		end
	elseif thing:IsA("Model") and not thing:FindFirstChildOfClass("Humanoid") then
		local own = thing:GetScale()
		return function(size)
			thing:ScaleTo(own * size)
		end
	elseif thing:IsA("BasePart") then
		local own = thing.Size
		return function(size)
			thing.Size = own * size
		end
	end
	return nil
end

return function(thing)
	if not thing or not thing.Parent or popping[thing] or Settings.calm() then
		return
	end
	local set = grower(thing)
	if not set then
		return
	end
	popping[thing] = true
	task.spawn(function()
		local part = 0
		while part < 1 and thing.Parent do
			set(1 + 0.2 * math.sin(part * math.pi * 1.5) * (1 - part))
			part += task.wait() / LASTS
		end
		set(1)
		popping[thing] = nil
	end)
end
