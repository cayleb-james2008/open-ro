local SoundService = game:GetService("SoundService")

local SoundManager = {}
local sounds = {}
local muted = false

function SoundManager.load(ids)
	for name, id in ids do
		if id ~= "" then
			local sound = Instance.new("Sound")
			sound.Name = name
			sound.SoundId = id
			sound.Volume = if name == "rain" then 0.25 else 0.5
			sound.Looped = name == "rain"
			sound.Parent = SoundService
			sounds[name] = sound
		end
	end
end

function SoundManager.play(name)
	local sound = sounds[name]
	if sound and not muted then
		sound:Play()
	end
end

function SoundManager.setRain(raining)
	local sound = sounds.rain
	if not sound then
		return
	end
	if raining and not muted and not sound.IsPlaying then
		sound:Play()
	elseif (not raining or muted) and sound.IsPlaying then
		sound:Stop()
	end
end

function SoundManager.toggleMute()
	muted = not muted
	if muted then
		for _, sound in sounds do
			sound:Stop()
		end
	end
	return muted
end

return SoundManager
