-- Reads what Python cannot: whether a code file is real Luau, and which scripts are hidden in a model file.
-- usage: look.luau LIST      LIST is a JSON file with { code = { paths }, models = { paths } }
local fs = require("@lune/fs")
local luau = require("@lune/luau")
local process = require("@lune/process")
local roblox = require("@lune/roblox")
local serde = require("@lune/serde")

local list = serde.decode("json", fs.readFile(process.args[1]))
local out = { wrong = {}, scripts = {}, unread = {} }

for _, path in list.code do
	local ran, problem = pcall(luau.compile, fs.readFile(path))
	if not ran then
		table.insert(out.wrong, { file = path, say = tostring(problem) })
	end
end

for _, path in list.models do
	local ran, items = pcall(function()
		return roblox.deserializeModel(fs.readFile(path))
	end)
	if not ran then
		table.insert(out.unread, path)
		continue
	end
	for _, item in items do
		local parts = item:GetDescendants()
		table.insert(parts, item)
		for _, part in parts do
			if part:IsA("LuaSourceContainer") then
				local _, source = pcall(function()
					return part.Source
				end)
				table.insert(out.scripts, { file = path, name = part:GetFullName(), code = tostring(source or "") })
			end
		end
	end
end

print(serde.encode("json", out))
