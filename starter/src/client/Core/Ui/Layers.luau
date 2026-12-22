-- The layers everything on the screen lives in.
local Players = game:GetService("Players")

local Make = require(script.Parent.Make)

local Layers = { playerGui = Players.LocalPlayer:WaitForChild("PlayerGui") }

-- insets: CoreUISafeInsets is everything below Roblox's own strip, TopbarSafeInsets the free part of that strip.
function Layers.gui(name, order, insets)
	return Make.new("ScreenGui", {
		Name = name,
		DisplayOrder = order,
		ResetOnSpawn = false,
		ZIndexBehavior = Enum.ZIndexBehavior.Sibling,
		SafeAreaCompatibility = Enum.SafeAreaCompatibility.None,
		ScreenInsets = Enum.ScreenInsets[insets or "CoreUISafeInsets"],
	}, Layers.playerGui)
end

-- A box as large as its parent that counts in phone pixels on every device. Returns it and set(scale).
function Layers.scaled(parent, name)
	local box = Make.frame(parent, name)
	local scale = Make.new("UIScale", {}, box)
	return box, function(value)
		scale.Scale, box.Size = value, UDim2.fromScale(1 / value, 1 / value)
	end
end

return Layers
