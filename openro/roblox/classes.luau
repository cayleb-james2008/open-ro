-- Counts every kind of thing in a place file and says where the first of each is. Run by placefile.py.
local fs = require("@lune/fs")
local process = require("@lune/process")
local roblox = require("@lune/roblox")
local serde = require("@lune/serde")

local found = {}
for _, thing in roblox.deserializePlace(fs.readFile(process.args[1])):GetDescendants() do
	local one = found[thing.ClassName]
	if one then
		one.count += 1
	else
		found[thing.ClassName] = { count = 1, first = thing:GetFullName() }
	end
end
print(serde.encode("json", found))
