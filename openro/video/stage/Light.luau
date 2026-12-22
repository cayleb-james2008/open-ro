-- The light of a scene: one of the moods every new game starts with.
local Lighting = game:GetService("Lighting")
local Storage = game:GetService("ServerStorage")

local CLASSES = {
	air = "Atmosphere",
	sky = "Sky",
	bloom = "BloomEffect",
	color = "ColorCorrectionEffect",
	rays = "SunRaysEffect",
	clouds = "Clouds",
}
-- In daylight white walls and white shirts lose their folds, so a film gets less light than a game.
local LESS, ROOM = 0.18, 0.75

return function(name, inside)
	local mood
	for _, one in require(Storage.Moods) do
		mood = if one.name == name then one else mood
	end
	if not mood then
		error(`There is no light "{name}". There is: sunny, sunset, night, spooky, winter, candy, underwater, space`, 0)
	end
	for part, goal in mood do
		if part ~= "name" then
			local home = if part == "clouds" then workspace.Terrain else Lighting
			local target = if CLASSES[part]
				then home:FindFirstChildOfClass(CLASSES[part]) or Instance.new(CLASSES[part])
				else Lighting
			if CLASSES[part] then
				target.Parent = home
			end
			for key, value in goal do
				target[key] = value
			end
		end
	end
	if math.abs(Lighting.ClockTime - 12.5) < 6 then
		Lighting.ExposureCompensation -= if inside then ROOM else LESS
	end
end
