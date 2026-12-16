-- Runs an unmodified game script with stand-in Roblox globals.
local fs = require("@lune/fs")
local luau = require("@lune/luau")

return function(path, environment)
	return luau.load(fs.readFile(path), { debugName = path, environment = environment })()
end
