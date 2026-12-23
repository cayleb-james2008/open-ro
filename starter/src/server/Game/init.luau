-- This game's own rules. Only newSave is needed. README.md explains the rest.
return {
	newSave = function() -- a brand new player
		return { version = 1 }
	end,
	fixSave = function(save) -- an older save: repair it and return it, or nil when it cannot be read
		return save
	end,
	view = function(_session) -- what this player's own screen may know
		return {}
	end,
	start = function(_core) end, -- build the world in a model called Map
	joined = function(_session) end, -- their save has loaded
	left = function(_session) end, -- just before their save is written
	tick = function(_seconds) end, -- ten times a second
	requests = {}, -- the only things a client may ask for
	products = {}, -- can be bought again and again
	passes = {}, -- bought once
}
