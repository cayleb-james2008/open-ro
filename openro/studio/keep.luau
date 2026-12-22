-- Takes one thing out of a saved place file and writes it as a model file. Used by `./ro studio keep`.
-- usage: keep.luau REQUEST.json, with
--   home, rest: Workspace and Castle. project: the game's project folder. out: a folder for the new model files.
--   code: a folder for the text of the scripts in it. made: the place as it came from the files.
--   places: where to look, best first, each { file, what }. what is "window" for what Studio shows now. For a copy from
--   before a build it is "changed" when this thing was made or changed by hand in it, "unknown", or "other".
-- prints { place = 1, path = "Workspace.Castle", files = { { from, to, now, name, class, parts } }, scripts = {...} },
-- or what is in the way
local fs = require("@lune/fs")
local process = require("@lune/process")
local roblox = require("@lune/roblox")
local serde = require("@lune/serde")
local place = require("../place")

type Chain = { any } -- from the thing right under the service down to the one that is meant

local ask = serde.decode("json", fs.readFile(process.args[1]))
local home, path = ask.home, `{ask.home}.{ask.rest}`

local function answer(said: { [string]: any })
	print(serde.encode("json", said))
	process.exit(0)
end

-- Everything with this path. A name can have a dot in it, and several things can have the same name.
local function find(item: any, names: string, above: Chain, into: { Chain }): { Chain }
	for _, child in item:GetChildren() do
		local after = names:sub(#child.Name + 1)
		if #child.Name > 0 and names:sub(1, #child.Name) == child.Name then
			local chain = table.clone(above)
			table.insert(chain, child)
			if after == "" then
				table.insert(into, chain)
			elseif after:find("^[./]") then
				find(child, after:sub(2), chain, into)
			end
		end
	end
	return into
end

local function look(chains: { Chain }): string
	local all = {}
	for _, chain in chains do
		table.insert(all, place.look(chain[#chain]))
	end
	table.sort(all)
	return table.concat(all, " ")
end

-- Where to take it from: the window when it is different there from what the files made, else the copy in which it was.
local made: any = if fs.isFile(ask.made) then place.load(ask.made):FindFirstChildOfClass(home) else nil
local usual = if made then find(made, ask.rest, {}, {}) else {}
local chains: { Chain }, from, service = {}, 0, nil :: any
local there: { string } = {}
for number, one in ask.places do
	if #chains > 0 and one.what == "other" or not fs.isFile(one.file) then
		continue
	end
	local here: any = place.load(one.file):FindFirstChildOfClass(home)
	local all = if here then find(here, ask.rest, {}, {}) else {}
	for _, child in if here and one.what == "window" then here:GetChildren() else {} do
		table.insert(there, child.Name)
	end
	local different = #all > 0 and look(all) ~= look(usual)
	if different or #all > 0 and #chains == 0 then
		chains, from, service = all, number, here
	end
	if different or #all > 0 and one.what == "changed" then
		break
	end
end
if #chains == 0 then
	table.sort(there)
	answer({ missing = ask.rest, there = there })
end

-- Which folder it belongs in, and which part of it is one file.
local node, folder = place.home(ask.project, home)
local dir, spot, spot_made, where = folder or `{ask.project}/assets/{home}`, service, made, home
local depth, whole, own = 1, nil :: string?, false
for level, item in chains[1] do
	local file, is_folder = place.file(dir, item.Name)
	own = own or level == 1 and node[item.Name] ~= nil
	depth = level
	if own or not file then
		break
	elseif not is_folder then
		whole = file
		break
	elseif level == #chains[1] then
		answer({ folder = true })
	end
	dir, spot, where = `{dir}/{file}`, item, `{where}.{item.Name}`
	spot_made = spot_made and spot_made:FindFirstChild(item.Name)
end
local things, seen = {}, {}
for _, chain in chains do
	local thing = if whole then chain[depth] else chain[#chain]
	if not seen[thing] then
		seen[thing] = true
		table.insert(things, thing)
	end
end
if own and #usual > 0 then
	answer({ own = true })
elseif whole and whole:find("%.json$") then
	answer({ written = `{dir}/{whole}` })
elseif things[1]:IsA("LuaSourceContainer") then
	answer({ code = true })
elseif #usual > 0 and look(chains) == look(usual) then
	answer({ same = true })
end

-- Two things never share a file, and to Windows and a Mac castle and Castle are one. Only the thing itself keeps its name.
local direct = things[1].Parent == spot
local origin = if direct then `{where}.{things[1].Name}` else path
local taken: { [string]: boolean }, was: { [string]: boolean } = {}, {}
local function take(child: any, itself: boolean?)
	local name = child.Name:lower()
	taken[name] = taken[name] or not itself and child:GetAttribute(place.FROM) ~= origin
end
for _, child in spot:GetChildren() do
	take(child, seen[child])
end
for _, child in if spot_made then spot_made:GetChildren() else {} do
	take(child, direct and child.Name == things[1].Name)
	was[child.Name] = true
end

-- The first free name. A file is only replaced when this thing came from it, or was put in it by an earlier keep.
local function file_for(thing: any): (string, string)
	local before = if direct then thing:GetAttribute(place.FROM) else nil
	local stem, number = place.clean(thing.Name), 1
	while true do
		local name = if number == 1 then stem else `{stem}-{number}`
		local file = place.file(dir, name, true)
		local free = not taken[name:lower()]
		if free and file then
			free = file:find("%.rbxmx?$") ~= nil
			if free then
				local kept = roblox.deserializeModel(fs.readFile(`{dir}/{file}`))[1]:GetAttribute(place.FROM)
				free = kept == origin or number == 1 and kept == before and (kept ~= nil or was[name])
			end
		end
		if free then
			taken[name:lower()] = true
			return name, file or `{name}.rbxm`
		end
		number += 1
	end
end

local files, scripts = {}, {}
for number, thing in things do
	local name, file = file_for(thing)
	thing:SetAttribute(place.FROM, origin)

	-- Code belongs in src, where the checks can read it. A script hidden in a free model is how games get broken into.
	for script_path, all in place.scripts(thing, `{where}.{thing.Name}`) do
		for _, one in all do
			place.write_code(ask.code, script_path, one)
			table.insert(scripts, script_path)
		end
	end
	local parts = if thing:IsA("BasePart") then 1 else 0
	for _, inner in thing:GetDescendants() do
		if inner:IsA("BasePart") then
			parts += 1
		end
		if inner.Parent and inner:IsA("LuaSourceContainer") then
			for _, child in inner:GetChildren() do
				child.Parent = inner.Parent
			end
			inner:Destroy()
		end
	end
	fs.writeFile(`{ask.out}/{number}`, roblox.serializeModel({ thing }, file:find("%.rbxmx$") ~= nil))
	table.insert(files, {
		from = `{ask.out}/{number}`, to = `{dir}/{file}`, now = `{where}.{name}`, name = thing.Name, class = thing.ClassName, parts = parts,
	})
end
table.sort(scripts)
answer({
	files = files, scripts = scripts, place = from, unmapped = folder == nil,
	path = if whole and depth < #chains[1] then `{where}.{things[1].Name}` else path,
})