-- What a player reads for a reason such as "notEnough": the game's own words, the core's, or the word made readable.
local ReplicatedStorage = game:GetService("ReplicatedStorage")

local Defaults = require(ReplicatedStorage.Shared.Core.Defaults)
local GameConfig = require(ReplicatedStorage.Shared.GameConfig)

return function(reason)
	reason = tostring(reason)
	local known = GameConfig.messages and GameConfig.messages[reason] or Defaults.messages[reason]
	if known or string.find(reason, "[%s%p]") then
		return known or reason -- something with a space or a full stop is a sentence already
	end
	local words = string.gsub(string.gsub(reason, "(%l)(%u)", "%1 %2"), "(%u)(%u%l)", "%1 %2")
	words = string.lower(words)
	return string.upper(string.sub(words, 1, 1)) .. string.sub(words, 2)
end
