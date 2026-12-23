--!nonstrict
-- Plants the game's own files as Rojo does, by default.project.json, and runs them.
local fs = require("@lune/fs")
local luau = require("@lune/luau")
local roblox = require("@lune/roblox")
local serde = require("@lune/serde")

local HERE = string.gsub(debug.info(1, "s"), "\\", "/")
local ROOT = string.match(HERE, '^%[?s?t?r?i?n?g? ?"?(.*)/tests/standins/Project') or "."
local CLASSES = { server = "Script", client = "LocalScript" }

local Project = { root = ROOT }
local texts = {}

local function convert(kind, value)
	if string.sub(kind, 1, 5) == "Enum." then
		return roblox.Enum[string.sub(kind, 6)][value]
	elseif type(value) == "table" then
		return roblox[kind].new(table.unpack(value))
	end
	return value
end

-- A folder or a file of code, and everything in it.
local function plant(objects, path, name, parent)
	if fs.isDir(path) then
		local start = if fs.isFile(`{path}/init.luau`) then `{path}/init.luau` else nil
		local object = objects.new(if start then "ModuleScript" else "Folder", parent)
		object.Name, objects.data(object).source = name, start
		if start then
			texts[start] = texts[start] or fs.readFile(start)
		end
		local inside = fs.readDir(path)
		table.sort(inside)
		for _, entry in inside do
			if entry ~= "init.luau" then
				plant(objects, `{path}/{entry}`, entry, object)
			end
		end
		return object
	end
	local short, kind = string.match(name, "^(.-)%.?(%l*)%.luau$")
	if not short then
		return nil
	elseif not CLASSES[kind] then
		short, kind = string.match(name, "^(.*)%.luau$"), nil
	end
	local object = objects.new(CLASSES[kind] or "ModuleScript", parent)
	object.Name, objects.data(object).source = short, path
	texts[path] = texts[path] or fs.readFile(path) -- now, because reading later would leave our own clock
	return object
end
Project.plant = function(objects, path, name, parent)
	return plant(objects, `{ROOT}/{path}`, name, parent)
end

local function grow(objects, node, object)
	for key, value in node["$properties"] or {} do
		local kind = assert(objects.data(object).class.kinds[key], `{object.ClassName} has no property {key}`)
		objects.put(object, key, convert(kind, value))
	end
	for name, inner in node do
		if string.sub(name, 1, 1) == "$" then
			continue
		end
		local path, child = inner["$path"], nil
		if type(path) == "string" then
			child = Project.plant(objects, path, name, object)
		else
			local class = inner["$className"]
			child = if object.ClassName == "DataModel"
				then object:GetService(class)
				else objects.new(class, object, true)
			child.Name = name
		end
		grow(objects, inner, child)
	end
end

-- The whole game as it is before anybody plays.
function Project.build(objects, game)
	grow(objects, serde.decode("json", fs.readFile(`{ROOT}/default.project.json`)).tree, game)
end

-- "./Rules", "../basics/Rules" and "@self/Rules", as require() understands them.
local function find(script, path)
	local first, rest = string.match(path, "^([^/]+)/(.*)$")
	local at = if first == "@self"
		then script
		elseif first == "." then script.Parent
		elseif first == ".." then script.Parent.Parent
		else nil
	assert(at, `require("{path}") has to begin with ./ or ../ or @self/`)
	for _, name in string.split(rest, "/") do
		at = if name == ".."
			then at.Parent
			else assert(at:FindFirstChild(name), `require("{path}"): there is no {name}`)
	end
	return at
end

-- Returns load(object): runs a script or module once, in the world of this side. `instead` has a ready answer for
-- some modules, by their full name.
function Project.loader(objects, names, instead)
	local loaded, load = {}, nil
	function load(object)
		assert(objects.is(object) and object:IsA("LuaSourceContainer"), `require() needs a ModuleScript, not {object}`)
		if loaded[object] then
			assert(loaded[object] ~= "loading", `{object:GetFullName()} and another module require each other`)
			return loaded[object][1]
		end
		local ready = instead[object:GetFullName()]
		if ready then
			loaded[object] = { ready }
			return ready
		end
		loaded[object] = "loading"
		local path = objects.data(object).source
		local own = table.clone(names)
		own.script = object
		own.require = function(wanted)
			return load(if type(wanted) == "string" then find(object, wanted) else wanted)
		end
		local result = luau.load(texts[path], { debugName = string.sub(path, #ROOT + 2), environment = own })()
		loaded[object] = { result }
		return result
	end
	return load
end

return Project
