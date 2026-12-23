-- What the player holds, and how large things should be on it.
local GuiService = game:GetService("GuiService")
local UserInputService = game:GetService("UserInputService")

-- The short side of the screen at which everything has its own size, and how much larger it may get.
local FULL = { phone = 390, tablet = 700, computer = 800, tv = 675 }
local MOST = { phone = 1.2, tablet = 1.3, computer = 2, tv = 3 }

local Device = {}
local listeners = {}
local camera = workspace.CurrentCamera

local function short()
	return math.min(camera.ViewportSize.X, camera.ViewportSize.Y)
end

function Device.kind()
	if GuiService.ViewportDisplaySize == Enum.DisplaySize.Large then
		return "tv"
	elseif short() < 500 then
		return "phone"
	elseif UserInputService.PreferredInput == Enum.PreferredInput.Touch then
		return "tablet"
	end
	return "computer"
end

function Device.scale()
	local kind = Device.kind()
	return math.clamp(short() / FULL[kind], 1, MOST[kind])
end

function Device.touch()
	return UserInputService.PreferredInput == Enum.PreferredInput.Touch
end

function Device.gamepad()
	return UserInputService.PreferredInput == Enum.PreferredInput.Gamepad
end

-- Runs now, and again when the screen or the way of playing changes.
function Device.watch(run)
	table.insert(listeners, run)
	run()
end

local due = false
local function changed()
	if not due then
		due = true
		task.defer(function()
			due = false
			for _, run in listeners do
				run()
			end
		end)
	end
end
camera:GetPropertyChangedSignal("ViewportSize"):Connect(changed)
GuiService:GetPropertyChangedSignal("ViewportDisplaySize"):Connect(changed)
UserInputService:GetPropertyChangedSignal("PreferredInput"):Connect(changed)

return Device
