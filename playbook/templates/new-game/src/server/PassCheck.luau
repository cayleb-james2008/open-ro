-- Asks Roblox about one pass. Returns active (may use it now) and owned (bought, safe to
-- save), or nil when Roblox did not answer.
return function(marketplace, player, passId)
	local ok, info = pcall(function()
		return marketplace:GetPassOwnershipAsync(player, passId)
	end)
	if ok and type(info) == "table" then
		return info.Active == true, info.Owned == true
	end
	-- The older call is also true during a free trial, so it never counts as a purchase.
	local has
	ok, has = pcall(function()
		return marketplace:UserOwnsGamePassAsync(player.UserId, passId)
	end)
	if ok then
		return has == true, false
	end
	return nil
end
