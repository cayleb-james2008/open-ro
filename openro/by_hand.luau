-- What did somebody build, change or remove by hand in Studio?
-- usage: by_hand.luau SAVED MADE FRESH PROJECT CODE
--   SAVED: the place as Studio saved it. MADE: the same place as it came from the files. FRESH: what the files make now.
--   CODE: a folder for the text of every script that was written or changed there.
-- prints { new = {...}, changed = {...}, gone = {...}, settings = {...}, scripts = {...} } with names for `./ro studio keep`
local fs = require("@lune/fs")
local process = require("@lune/process")
local serde = require("@lune/serde")
local place = require("./place")

type Values = { [string]: string }
-- How the project makes what is inside something: its own code and settings, or a folder with model files.
type Way = { node: any?, folder: string?, own: boolean? }

local HOMES = {
	"Workspace", "Players", "Lighting", "MaterialService", "ReplicatedFirst", "ReplicatedStorage", "ServerScriptService",
	"ServerStorage", "StarterGui", "StarterPack", "StarterPlayer", "Teams", "SoundService", "TextChatService",
}
-- Studio adds these to every place by itself. They count once somebody changed them.
local STUDIOS = {
	Terrain = "Terrain", ColorGrading = "ColorGradingEffect",
	StarterPlayerScripts = "StarterPlayerScripts", StarterCharacterScripts = "StarterCharacterScripts",
	ChatWindowConfiguration = "ChatWindowConfiguration", ChatInputBarConfiguration = "ChatInputBarConfiguration",
	BubbleChatConfiguration = "BubbleChatConfiguration", ChannelTabsConfiguration = "ChannelTabsConfiguration",
}

local project, code = process.args[4], process.args[5]
local found = { new = {}, changed = {}, gone = {}, settings = {}, scripts = {} }

-- What Studio itself turns into something else when it saves a place that was made from files.
local function by_studio(name: string, is: Values, was: Values): boolean
	if name == "TonemapperPreset" then
		return (is[name] or ""):find("Retro") ~= nil
	elseif name == "LightingStyle" or name == "PrioritizeLightingQuality" then
		return is.LightingStyle ~= was.LightingStyle and is.PrioritizeLightingQuality ~= was.PrioritizeLightingQuality
	elseif name == "Brightness" then
		local new, old = tonumber(is[name]), tonumber(was[name])
		return if new and old then math.abs(new / old - 1.045) < 0.001 else new == 1
	end
	return false
end

local function settings(path: string, saved: any, made: any, fresh: any)
	local is, was, now = place.values(saved), place.values(made), place.values(fresh)
	local names: { [string]: any } = table.clone(is)
	for name in was do
		names[name] = true
	end
	for name in names do
		if is[name] ~= was[name] and is[name] ~= now[name] and not (path:find("^Lighting") and by_studio(name, is, was)) then
			table.insert(found.settings, `{path}.{name} = {(is[name] or place.first(saved, name)):sub(1, 80)}`)
		end
	end
end

local looks: { [any]: string } = {}
local function look(things: { any }): string
	local all = {}
	for _, thing in things do
		looks[thing] = looks[thing] or place.look(thing)
		table.insert(all, looks[thing])
	end
	table.sort(all)
	return table.concat(all, " ")
end

-- A folder with nothing but scripts in it. Those are told by themselves.
local function only_scripts(thing: any): boolean
	for _, inner in place.things(thing) do
		if inner.ClassName ~= "Folder" or #place.things(inner) > 0 and not only_scripts(inner) then
			return false
		end
	end
	return thing.ClassName == "Folder" and next(place.scripts(thing, "")) ~= nil
end

local function by_name(item: any): { [string]: { any } }
	local all = {}
	for _, thing in place.things(item) do
		-- Looking around already moves the camera, and Studio's own Bloom does nothing.
		if not (thing.ClassName == "Camera" and item.ClassName == "Workspace" or thing.ClassName == "BloomEffect" and thing.Intensity == 0) then
			all[thing.Name] = all[thing.Name] or {}
			table.insert(all[thing.Name], thing)
		end
	end
	return all
end

-- What the files make now for the thing at `spot`. Several with one name were kept under a number each.
local function kept_as(item: any, name: string, spot: string): { any }
	local all = {}
	for _, thing in place.things(item) do
		if (thing:GetAttribute(place.FROM) or `{spot:sub(1, -#name - 1)}{thing.Name}`) == spot then
			table.insert(all, thing)
		end
	end
	return all
end

-- A model that comes from a file counts as a whole. What the project itself makes is looked at value by value.
local function compare(path: string, saved: any, made: any, fresh: any, way: Way)
	settings(path, saved, made, fresh)
	local is, was, now = by_name(saved), by_name(made), by_name(fresh)
	for name, things in is do
		local spot, class = `{path}.{name}`, things[1].ClassName
		local before, after = was[name], kept_as(fresh, name, spot)
		local studios = not before and STUDIOS[name] == class
		if studios then
			before = { place.default(class) }
			after = if #after == 0 then before else after
		end
		if before and look(things) == look(before) or look(things) == look(after) or not studios and look(things) == look(now[name] or {}) then
			continue
		end
		local inner: Way? = nil
		local file, is_folder = nil, false
		if way.folder then
			file, is_folder = place.file(way.folder, name)
		end
		if way.own or way.node and way.node[name] or studios and class ~= "Terrain" then
			inner = { own = true }
		elseif is_folder then
			inner = { folder = `{way.folder}/{file}` }
		end
		if inner and #things == 1 and before and #before == 1 and before[1].ClassName == class then
			compare(spot, things[1], before[1], after[1] or before[1], inner)
		elseif not (#things == 1 and only_scripts(things[1])) then
			table.insert(if was[name] then found.changed else found.new, spot)
		end
	end
	for name in was do
		if not is[name] and now[name] then
			table.insert(found.gone, `{path}.{name}`)
		end
	end
end

local function says(all: { any }?): { [string]: boolean }
	local texts = {}
	for _, one in all or {} do
		texts[(one.Source:gsub("\r", ""))] = true
	end
	return texts
end

local function inside(path: string, all: { string }): boolean
	for _, one in all do
		if path:sub(1, #one + 1) == one .. "." then
			return true
		end
	end
	return false
end

local function sorted(all: { [string]: any }): { string }
	local names = {}
	for name in all do
		table.insert(names, name)
	end
	table.sort(names)
	return names
end

local function compare_scripts(home: string, saved: any, made: any, fresh: any)
	local is, was, now = place.scripts(saved, home), place.scripts(made, home), place.scripts(fresh, home)
	for _, path in sorted(is) do
		local all, before, after = is[path], says(was[path]), says(now[path])
		for _, one in all do
			local source = one.Source:gsub("\r", "")
			if not before[source] and not after[source] then
				place.write_code(code, path, one)
				table.insert(found.scripts, path)
			end
		end
		if #all == 1 and was[path] and #was[path] == 1 then
			settings(path, all[1], was[path][1], (now[path] or was[path])[1])
		end
	end
	for _, path in sorted(was) do -- what is around a script comes before it
		if not is[path] and now[path] and not inside(path, found.gone) then
			table.insert(found.gone, path)
		end
	end
end

local places = { place.load(process.args[1]), place.load(process.args[2]) }
-- Most of the time the files did not change since the last build.
places[3] = if fs.readFile(process.args[3]) == fs.readFile(process.args[2]) then places[2] else place.load(process.args[3])
for _, home in HOMES do
	local here = {}
	for number, one in places do
		here[number] = one:FindFirstChildOfClass(home) or place.default(home)
	end
	local node, folder = place.home(project, home)
	compare(home, here[1], here[2], here[3], { node = node, folder = folder })
	compare_scripts(home, here[1], here[2], here[3])
end
for _, names in found :: any do
	table.sort(names)
end
print(serde.encode("json", found))