-- "red", "#c42830" or nothing at all: what an agent writes, as a color.
local NAMES = {
	red = "#d8383e",
	orange = "#f08a3c",
	yellow = "#ffcf4a",
	gold = "#ffc83c",
	green = "#4aa85c",
	lime = "#9cd64c",
	teal = "#2fb3a4",
	cyan = "#5ff0ff",
	blue = "#3f7de0",
	navy = "#24345f",
	purple = "#8656d6",
	pink = "#ff8fc4",
	brown = "#8a5a3a",
	black = "#22232c",
	grey = "#8b92a6",
	gray = "#8b92a6",
	white = "#f6f4ee",
}

return function(said)
	local fine, found = pcall(Color3.fromHex, NAMES[said] or said or "")
	if not fine then
		error(`"{said}" is not a color. Write a name such as red, gold or navy, or a code such as #c42830`, 0)
	end
	return found
end
