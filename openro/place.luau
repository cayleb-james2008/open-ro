-- Reads places and models the way a person sees them. Used by by_hand.luau and studio/keep.luau.
local fs = require("@lune/fs")
local roblox = require("@lune/roblox")
local serde = require("@lune/serde")

local place = {}
place.FROM = "KeptFrom" -- on something kept under another name or in another spot: where it was before

local database = roblox.getReflectionDatabase()
local UNSEEN = { Hidden = true, Deprecated = true, NotScriptable = true, ReadOnly = true, NotBrowsable = true }
-- A place has its time of day in one of two ways, and Studio writes the other one than a project does.
local SKIP = { Name = true, Parent = true, Source = true, WorldPivot = true, TimeOfDay = true, ClockTime = true }
local GROUND = "Asphalt Basalt Brick Cobblestone Concrete CrackedLava Glacier Grass Ground Ice LeafyGrass Limestone Mud "
	.. "Pavement Rock Salt Sand Sandstone Slate Snow WoodPlanks"
local KINDS = { ".rbxm", ".rbxmx", ".model.json" }

local function text(value: any): string
	if type(value) == "string" then
		return value
	end
	-- Three digits are enough to see a difference, and Studio does not write every number exactly as it read it.
	return (tostring(value):gsub("%-?%d+%.?%d*e?%-?%d*", function(found)
		local number = tonumber(found)
		local short = if number then string.format("%.3f", number):gsub("0+$", ""):gsub("%.$", "") else found
		return if short == "-0" then "0" else short
	end))
end

local function read(item: any, name: string): any
	return item[name]
end

local usual: { [string]: { [string]: any } } = {}

-- What the Properties window shows for a class, with the value everything has at first.
local function visible(class: string): { [string]: any }
	if not usual[class] then
		usual[class] = {}
		local fine, made = pcall(roblox.Instance.new, class)
		local at: any = fine and database:GetClass(class)
		while at do
			for name, property in at.Properties do
				local shown = (property.Scriptability == "ReadWrite" or name == "MeshId") and not SKIP[name]
				for _, tag in property.Tags do
					shown = shown and not UNSEEN[tag]
				end
				local known, first = pcall(read, made, name)
				if shown and known then
					usual[class][name] = if first == nil then "nil" else first
				end
			end
			at = at.Superclass and database:GetClass(at.Superclass)
		end
	end
	return usual[class]
end

-- Everything a person can see and set on one thing, as far as it is not the way it was at first.
function place.values(item: any): { [string]: string }
	local found = {}
	for name, first in visible(item.ClassName) do
		local value = item[name]
		if value ~= first and text(value) ~= text(first) then
			found[name] = text(value)
		end
	end
	if item.ClassName == "Lighting" then
		local set, clock = pcall(read, item, "ClockTime")
		local hour, minute = item.TimeOfDay:match("(%d+):(%d+)")
		found.ClockTime = text(if set then clock else tonumber(hour) + tonumber(minute) / 60)
	elseif item.ClassName == "Terrain" then
		found.SmoothGrid = if #item.SmoothGrid > 2 then item.SmoothGrid else nil -- two letters say that it is empty
		for _, name in GROUND:split(" ") do
			found[`color of {name}`] = text(item:GetMaterialColor((roblox.Enum.Material :: any)[name]))
		end
	end
	for name, value in item:GetAttributes() do -- those that begin with RBX are Studio's own
		found[`attribute {name}`] = if name ~= place.FROM and name:sub(1, 3) ~= "RBX" then text(value) else nil
	end
	for _, tag in item:GetTags() do
		found[`tag {tag}`] = "yes"
	end
	return found
end

-- The value something has when nobody touched it.
function place.first(item: any, name: string): string
	local first = visible(item.ClassName)[name]
	return if first == nil then "nothing" else text(first)
end

-- What is inside a thing, without its scripts. What is inside a script counts as beside it: that is where keep puts it.
function place.things(item: any, into: { any }?): { any }
	local found = into or {}
	for _, child in item:GetChildren() do
		if child:IsA("LuaSourceContainer") then
			place.things(child, found)
		else
			table.insert(found, child)
		end
	end
	return found
end

-- Every script inside, by where it is. Several can have the same name in the same spot.
function place.scripts(item: any, path: string, into: { [string]: { any } }?): { [string]: { any } }
	local found = into or {}
	for _, child in item:GetChildren() do
		local spot = `{path}.{child.Name}`
		if child:IsA("LuaSourceContainer") then
			found[spot] = found[spot] or {}
			table.insert(found[spot], child)
		end
		place.scripts(child, spot, found)
	end
	return found
end

-- The text of a script as a file in `folder`, named after where the script was.
function place.write_code(folder: string, path: string, one: any)
	if not fs.isDir(folder) then
		fs.writeDir(folder)
	end
	local stem, number = place.clean(path), 1
	local kind = if one.ClassName == "Script" then ".server.luau" elseif one.ClassName == "LocalScript" then ".client.luau" else ".luau"
	local name = stem .. kind
	while fs.isFile(`{folder}/{name}`) do
		number += 1
		name = `{stem}-{number}{kind}`
	end
	fs.writeFile(`{folder}/{name}`, one.Source)
end

-- A name every computer can give to a file.
function place.clean(name: string): string
	local stem = name:gsub('[<>:"/\\|?*%c]', "-"):gsub("^[%s.]+", ""):sub(1, 100):gsub("[%s.]+$", "")
	while not utf8.len(stem) do
		stem = stem:sub(1, -2) -- the cut went through a letter
	end
	local low = stem:lower()
	local windows = low == "con" or low == "prn" or low == "aux" or low == "nul" or low:find("^com%d$") or low:find("^lpt%d$")
	return if low == "" or windows then `{stem}-thing` else stem
end

-- Two things with the same look are the same to a person: every value of them and of everything in them.
function place.look(item: any): string
	local own, inside = { item.ClassName }, {}
	for name, value in place.values(item) do
		table.insert(own, `{name}={value}`)
	end
	for _, child in place.things(item) do
		table.insert(inside, `{child.Name}:{place.look(child)}`)
	end
	table.sort(own)
	table.sort(inside)
	return serde.hash("md5", `{table.concat(own, "\n")}\n\n{table.concat(inside, "\n")}`)
end

function place.load(path: string): any
	return roblox.deserializePlace(fs.readFile(path))
end

function place.default(class: string): any
	return roblox.Instance.new(class :: any)
end

-- The part of default.project.json for one service, and the folder its models come from.
function place.home(project: string, home: string): (any, string?)
	local node = serde.decode("json", fs.readFile(`{project}/default.project.json`)).tree[home]
	local path = node and node["$path"]
	path = if type(path) == "table" then path.optional else path
	return node or {}, if type(path) == "string" then `{project}/{path}` else nil
end

-- The model file or the folder in `folder` that makes the thing with this name. `loose`: Windows and Macs take castle and
-- Castle for one file.
function place.file(folder: string, name: string, loose: boolean?): (string?, boolean)
	local function fit(one: string): string
		return if loose then one:lower() else one
	end
	for _, entry in if fs.isDir(folder) then fs.readDir(folder) else {} do
		if fit(entry) == fit(name) and fs.isDir(`{folder}/{entry}`) then
			return entry, true
		end
		for _, kind in KINDS do
			if fit(entry) == fit(name .. kind) then
				return entry, false
			end
		end
	end
	return nil, false
end

return place