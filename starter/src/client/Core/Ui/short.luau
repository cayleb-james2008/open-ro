-- 1250 becomes "1,250" and 1250000 becomes "1.25M". Rounded down, so nobody sees more than they have.
local UNITS = { "K", "M", "B", "T", "Qa", "Qi", "Sx", "Sp", "Oc", "No" }

return function(number)
	local size, minus = math.abs(number), if number <= -1 then "-" else ""
	if size ~= size or size == math.huge then
		return "?" -- not a number a player can have
	elseif size < 10000 then
		return minus .. string.gsub(tostring(math.floor(size)), "^(%d)(%d%d%d)$", "%1,%2")
	end
	local unit = math.min(#UNITS, math.floor(math.log10(size) / 3 + 1e-9))
	local part = size / 1000 ^ unit
	local digits = if part < 10 then 2 elseif part < 100 then 1 else 0
	local text = string.format(`%.{digits}f`, math.floor(part * 10 ^ digits + 1e-6) / 10 ^ digits)
	if digits > 0 then
		text = string.gsub(string.gsub(text, "0+$", ""), "%.$", "")
	end
	return minus .. text .. UNITS[unit]
end
