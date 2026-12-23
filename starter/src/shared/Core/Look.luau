-- The light and the sky. Look.set("night", 3) fades to a mood in 3 seconds: on the server for everybody,
-- on a client only for that player.
local Lighting = game:GetService("Lighting")
local RunService = game:GetService("RunService")
local TweenService = game:GetService("TweenService")

local Moods = require(script.Parent.Moods)

local CLASSES = {
	air = "Atmosphere",
	sky = "Sky",
	bloom = "BloomEffect",
	color = "ColorCorrectionEffect",
	rays = "SunRaysEffect",
	clouds = "Clouds",
}

local Look = { names = {}, now = nil }
local moods, fading = {}, {}
for _, mood in Moods do
	moods[mood.name] = mood
	table.insert(Look.names, mood.name)
end

-- A sky or fog kept from Studio is used, never doubled.
local function holder(part)
	local class = CLASSES[part]
	if not class then
		return Lighting
	end
	local home = if class == "Clouds" then workspace:WaitForChild("Terrain") else Lighting
	local found = home:FindFirstChildOfClass(class)
	if not found then
		found = Instance.new(class)
		found.Parent = home
	end
	return found
end

local function apply(name, seconds)
	for _, tween in fading do
		tween:Cancel()
	end
	fading = {}
	for part, goal in moods[name] do
		if part == "name" then
			continue
		end
		local target, smooth = holder(part), {}
		for key, value in goal do
			if seconds > 0 and type(value) ~= "boolean" then
				smooth[key] = value
			else
				target[key] = value
			end
		end
		if next(smooth) then
			local tween = TweenService:Create(
				target,
				TweenInfo.new(seconds, Enum.EasingStyle.Sine, Enum.EasingDirection.InOut),
				smooth
			)
			tween:Play()
			table.insert(fading, tween)
		end
	end
end

function Look.set(name, seconds)
	if not moods[name] then
		error(`There is no mood called "{name}". There is: {table.concat(Look.names, ", ")}`, 2)
	end
	Look.now = name
	if RunService:IsServer() then
		-- Every client fades by itself, which is smoother than sending each step.
		Lighting:SetAttribute("Mood", name)
		Lighting:SetAttribute("MoodSeconds", seconds or 0)
		Lighting:SetAttribute("MoodTurn", (Lighting:GetAttribute("MoodTurn") or 0) + 1)
	else
		apply(name, seconds or 0)
	end
end

-- Run once on each client: shows the server's mood now and follows it from then on.
function Look.follow()
	local function take(seconds)
		local name = Lighting:GetAttribute("Mood")
		if moods[name] then
			Look.now = name
			apply(name, seconds)
		end
	end
	Lighting:GetAttributeChangedSignal("MoodTurn"):Connect(function()
		take(Lighting:GetAttribute("MoodSeconds") or 0)
	end)
	take(0)
end

return Look
