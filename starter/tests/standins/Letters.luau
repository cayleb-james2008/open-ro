--!nonstrict
-- How wide text is, measured from the fonts that come with Roblox: hundredths of the text size for each letter
-- from the space to "~". Other letters count as wide ones.
local WIDTHS = {
	FredokaOne = "21 22 35 62 39 69 62 17 32 32 42 44 20 36 20 43 50 34 50 50 49 44 46 46 48 46 20 20 52 40 52 42 75 63 53 56 58 53 53 59 58 21 45 53 49 72 60 64 52 69 52 48 60 60 65 83 61 57 53 29 44 29 43 68 40 49 49 43 49 47 37 48 50 21 21 44 27 70 50 50 48 48 38 40 37 50 53 66 47 50 48 31 18 31 54",
	BuilderSans = "20 22 36 54 46 71 56 21 29 29 34 41 21 28 21 34 51 32 46 47 49 47 49 42 50 49 23 23 41 41 41 43 73 56 50 54 56 46 46 55 57 22 40 52 45 71 57 59 50 59 51 46 44 55 57 76 52 51 44 30 34 30 38 33 22 45 49 42 49 45 32 49 48 21 20 42 21 70 48 47 49 49 33 38 32 47 46 64 43 46 37 38 23 38 48",
	LuckiestGuy = "20 28 48 61 44 72 63 23 39 38 54 46 22 38 22 50 63 39 51 53 54 53 57 51 57 55 25 25 45 39 45 55 66 63 59 51 58 48 49 63 63 30 51 61 45 79 70 64 60 69 61 53 54 62 61 91 59 61 49 37 50 36 48 30 28 63 59 51 58 58 49 63 63 29 51 60 45 90 65 64 60 69 61 53 54 61 61 91 59 60 50 41 29 40 58",
	PatrickHand = "17 18 22 34 37 47 39 12 25 27 30 35 15 30 16 31 33 27 35 33 28 31 29 37 32 27 17 17 29 42 30 27 41 36 37 40 35 33 28 35 35 17 27 39 27 44 39 41 36 48 34 34 35 41 42 45 44 33 37 22 31 22 27 42 16 29 30 29 29 29 27 33 31 17 17 31 20 50 33 30 32 34 28 28 25 30 30 34 33 31 32 25 13 24 39",
	Michroma = "20 19 26 53 74 133 83 15 26 26 49 48 15 35 15 35 67 67 67 67 70 67 67 68 67 68 15 15 48 48 48 64 77 75 72 74 76 61 59 75 75 20 59 69 57 96 80 74 68 74 72 74 66 73 70 114 75 75 70 29 35 29 37 37 33 54 56 54 56 54 36 55 55 15 23 49 20 85 55 55 56 56 34 55 45 55 54 77 56 54 51 33 15 33 48",
	TitilliumWeb = "14 18 27 37 37 37 46 16 20 20 28 37 17 27 17 31 37 37 37 37 37 37 37 37 37 37 17 18 37 37 37 29 64 40 40 36 42 36 35 40 45 19 20 39 31 56 46 43 39 43 41 36 35 43 40 61 37 37 35 23 33 23 37 41 18 34 36 29 36 34 23 35 36 17 17 34 18 55 36 35 36 36 24 31 24 36 33 51 31 33 30 24 18 24 37",
	Creepster = "20 17 24 50 31 47 40 12 19 19 35 34 13 33 14 29 39 27 37 37 36 37 35 34 37 37 14 13 37 34 37 33 59 38 40 37 39 36 36 39 39 26 32 42 31 56 44 39 38 41 40 35 35 41 37 50 39 34 33 19 29 19 32 48 39 37 38 37 37 34 34 37 41 28 31 39 27 56 43 40 40 41 39 34 38 42 39 54 39 37 33 22 14 22 35",
	BuilderExtended = "20 21 36 63 53 86 64 21 35 35 42 46 20 36 20 42 59 39 52 53 58 54 55 48 57 55 22 22 48 48 48 48 79 62 60 58 61 54 53 59 65 21 48 57 52 78 64 65 58 65 58 53 53 63 63 85 58 60 53 36 42 36 45 42 29 51 55 49 55 52 39 55 54 20 23 50 20 76 54 53 55 55 39 45 39 53 54 71 52 52 44 42 21 42 55",
}
for family, widths in WIDTHS do
	WIDTHS[family] = string.split(widths, " ")
end

local Letters = {}

function Letters.width(text, font, size)
	local widths = WIDTHS[string.match(font.Family, "([^/]+)%.json$") or ""] or WIDTHS.BuilderExtended
	local total = 0
	for _, code in utf8.codes(text) do
		total += tonumber(widths[code - 31]) or 75
	end
	return total * size / 100
end

-- Breaks text into lines. Returns the width of the widest line, the number of lines and whether every word fits.
function Letters.wrap(text, font, size, room)
	local widest, lines, fits = 0, 0, true
	for _, paragraph in string.split(text, "\n") do
		local line = ""
		lines += 1
		for _, word in string.split(paragraph, " ") do
			local longer = if line == "" then word else `{line} {word}`
			if line ~= "" and Letters.width(longer, font, size) > room then
				widest, line = math.max(widest, Letters.width(line, font, size)), word
				lines += 1
			else
				line = longer
			end
			fits = fits and Letters.width(word, font, size) <= room
		end
		widest = math.max(widest, Letters.width(line, font, size))
	end
	return widest, lines, fits
end

return Letters
