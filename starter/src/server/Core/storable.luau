-- A copy of a save that a data store can keep. What it cannot keep (a part, a position, a broken number)
-- stays as it was saved last, and is reported once with the place where it was found.
local complained = {}

local function complain(where, why)
	if not complained[where] then
		complained[where] = true
		warn(`{where} cannot be saved: {why}. Everything else is saved.`)
	end
end

local function storable(value, before, where)
	local kind = typeof(value)
	if kind == "string" or kind == "boolean" or (kind == "number" and value - value == 0) then
		return value
	elseif kind ~= "table" then
		complain(
			where,
			if kind == "number"
				then "it is not a real number any more"
				else `it is a {kind}. Save numbers, words and tables`
		)
		return before
	end
	local copy, list, old = {}, #value > 0, if type(before) == "table" then before else {}
	for key, inner in value do
		if list and type(key) == "number" and key <= #value then
			table.insert(copy, storable(inner, nil, `{where}[{key}]`))
		elseif not list and type(key) == "string" then
			copy[key] = storable(inner, old[key], `{where}.{key}`)
		else
			complain(`{where}[{key}]`, "use names only, or a list without gaps. For a number: tostring(number)")
		end
	end
	return copy
end

return storable
