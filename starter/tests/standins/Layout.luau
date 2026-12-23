--!nonstrict
-- Works out where everything on a player's screen is, as Roblox does: sizes, lists, grids, padding, automatic sizes,
-- scales and words. Only what this game uses.
-- Automatic sizes, from Roblox's staff (devforum.roblox.com/t/790215 and /t/2951177) and measured in Studio: such an
-- object grows with what is in it, up to the room its nearest parent with a size of its own has. A share of a parent
-- that sizes itself is a share of that whole room, so both get as large as they can be. Never use that: Screen.luau
-- reports it.
local roblox = require("@lune/roblox")

local Letters = require("./Letters")
local Vector2 = roblox.Vector2
local INSIDE =
	{ UIPadding = true, UIListLayout = true, UIGridLayout = true, UISizeConstraint = true, UITextSizeConstraint = true }

-- Reading a UDim2 through Lune is slow, so each one is taken apart only once.
local flat = setmetatable({}, { __mode = "k" })
local function open(value)
	local found = flat[value]
	if not found then
		found = { value.X.Scale, value.X.Offset, value.Y.Scale, value.Y.Offset }
		flat[value] = found
	end
	return found[1], found[2], found[3], found[4]
end

-- How far from the start something begins.
local function lead(alignment, room, used)
	return if alignment == "Center"
		then (room - used) / 2
		elseif alignment == "Right" or alignment == "Bottom" then room - used
		else 0
end

return function(objects, areaOf)
	local data = objects.data
	local flow, news
	local known = {} -- what is in each object, and how wide words are: the same for the whole of one look

	local function get(object, key)
		local own = data(object)
		local value = own.values[key]
		return if value == nil then own.class.defaults[key] else value
	end

	local function read(object)
		if known[object] then
			return known[object]
		end
		local inside = { kids = {}, scale = 1 }
		known[object] = inside
		for index, child in data(object).children do
			local class = data(child).class
			if class.is.GuiObject then
				if get(child, "Visible") then
					table.insert(inside.kids, { object = child, order = get(child, "LayoutOrder") * 1000 + index })
				end
			elseif class.name == "UIScale" then
				inside.scale = get(child, "Scale")
			elseif INSIDE[class.name] then
				inside[class.name] = child
			end
		end
		if inside.UIListLayout or inside.UIGridLayout then
			table.sort(inside.kids, function(a, b)
				return a.order < b.order
			end)
		end
		return inside
	end

	-- The width and height of the words, how large they are drawn, and whether every word fits.
	local function words(object, inside, room, high, s)
		local text, font, size = get(object, "Text"), get(object, "FontFace"), get(object, "TextSize") * s
		local scaled = get(object, "TextScaled")
		local width = if scaled or get(object, "TextWrapped") then room else math.huge
		if text == "" then
			return 0, 0, size, true
		end
		if scaled then
			local limit = inside.UITextSizeConstraint
			size = math.floor(math.min(100, high, if limit then get(limit, "MaxTextSize") * s else 100))
			local least = if limit then get(limit, "MinTextSize") * s else 1
			while size > least do
				local wide, lines, whole = Letters.wrap(text, font, size, width)
				if whole and wide <= room and lines * size <= high then
					break
				end
				size -= 1
			end
		end
		local wide, lines, whole = Letters.wrap(text, font, size, width)
		return wide, lines * size, size, whole
	end

	-- How large an object is in a room of w by h. s: how much everything around it is scaled.
	local function sizeOf(object, w, h, s)
		local inside = read(object)
		local across, right, down, below = open(get(object, "Size"))
		local width, height = (across * w + right * s) * inside.scale, (down * h + below * s) * inside.scale
		local inner = s * inside.scale
		local auto, limit = get(object, "AutomaticSize").Name, inside.UISizeConstraint
		local most = if limit then get(limit, "MaxSize") else nil
		if auto ~= "None" then
			local roomX = if auto == "Y"
				then width
				else math.max(width, if most then math.min(w, most.X * inner) else w)
			local roomY = if auto == "X"
				then height
				else math.max(height, if most then math.min(h, most.Y * inner) else h)
			local wide, high = flow(object, inside, roomX, roomY, inner)
			width = if auto == "Y" then width else math.max(width, wide)
			height = if auto == "X" then height else math.max(height, high)
		end
		if limit then
			local least = get(limit, "MinSize")
			width = math.max(least.X * inner, math.min(width, most.X * inner))
			height = math.max(least.Y * inner, math.min(height, most.Y * inner))
		end
		return width, height
	end

	-- Lays out what is inside an object of this size. Returns how much room that takes. visit(kid, x, y, w, h).
	function flow(object, inside, width, height, s, visit)
		local left, right, top, bottom = 0, 0, 0, 0
		local padding = inside.UIPadding
		if padding then
			local function side(key, whole)
				local value = get(padding, key)
				return value.Scale * whole + value.Offset * s
			end
			left, right = side("PaddingLeft", width), side("PaddingRight", width)
			top, bottom = side("PaddingTop", height), side("PaddingBottom", height)
		end
		local w, h = math.max(0, width - left - right), math.max(0, height - top - bottom)
		local wide, high, kids = 0, 0, inside.kids
		if data(object).class.kinds.TextScaled then
			wide, high = words(object, inside, w, h, s)
			wide = math.min(wide, w)
		end
		local list, grid = inside.UIListLayout, inside.UIGridLayout
		if grid then
			local cx, cellWide, cy, cellHigh = open(get(grid, "CellSize"))
			local gx, gapWide, gy, gapHigh = open(get(grid, "CellPadding"))
			local cw, ch = cx * w + cellWide * s, cy * h + cellHigh * s
			gx, gy = gx * w + gapWide * s, gy * h + gapHigh * s
			local columns = math.max(1, math.floor((w + gx + 0.01) / (cw + gx)))
			local used = math.min(columns, #kids)
			local start = lead(get(grid, "HorizontalAlignment").Name, w, used * cw + (used - 1) * gx)
			for index, kid in if visit then kids else {} do
				local column, row = (index - 1) % columns, (index - 1) // columns
				visit(kid.object, left + start + column * (cw + gx), top + row * (ch + gy), cw, ch)
			end
			local rows = math.ceil(#kids / columns)
			wide, high =
				math.max(wide, used * cw + (used - 1) * gx), math.max(high, rows * ch + math.max(0, rows - 1) * gy)
		elseif list then
			local sideways, gap = get(list, "FillDirection").Name == "Horizontal", get(list, "Padding")
			local ha, va = get(list, "HorizontalAlignment").Name, get(list, "VerticalAlignment").Name
			local space, long, thick = gap.Scale * (if sideways then w else h) + gap.Offset * s, 0, 0
			for index, kid in kids do
				kid.w, kid.h = sizeOf(kid.object, w, h, s)
				long += (if sideways then kid.w else kid.h) + if index > 1 then space else 0
				thick = math.max(thick, if sideways then kid.h else kid.w)
			end
			local at = lead(if sideways then ha else va, if sideways then w else h, long)
			for _, kid in if visit then kids else {} do
				if sideways then
					visit(kid.object, left + at, top + lead(va, h, kid.h), kid.w, kid.h)
				else
					visit(kid.object, left + lead(ha, w, kid.w), top + at, kid.w, kid.h)
				end
				at += (if sideways then kid.w else kid.h) + space
			end
			if visit then
				news(list, "AbsoluteContentSize", if sideways then long else thick, if sideways then thick else long)
			end
			wide, high =
				math.max(wide, if sideways then long else thick), math.max(high, if sideways then thick else long)
		else
			for _, kid in kids do
				local kw, kh = sizeOf(kid.object, w, h, s)
				local px, ox, py, oy = open(get(kid.object, "Position"))
				local anchor = get(kid.object, "AnchorPoint")
				local x, y = px * w + ox * s - anchor.X * kw, py * h + oy * s - anchor.Y * kh
				if visit then
					visit(kid.object, left + x, top + y, kw, kh)
				end
				wide, high = math.max(wide, x + kw), math.max(high, y + kh)
			end
		end
		return wide + left + right, high + top + bottom
	end

	local function place(object, x, y, width, height, s)
		local inside, own = read(object), data(object)
		local inner = s * inside.scale
		news(object, "AbsolutePosition", x, y)
		news(object, "AbsoluteSize", width, height)
		if own.class.kinds.TextScaled then
			local wide, high, size, whole = words(object, inside, width, height, inner)
			news(object, "TextBounds", wide, high)
			own.values.TextFits, own.drawn = whole and wide <= width + 0.5 and high <= height + 0.5, size
		end
		local shift = 0
		if own.class.name == "ScrollingFrame" then
			local _, high = flow(object, inside, width, height, inner)
			if high > height + 0.5 then
				width -= get(object, "ScrollBarThickness") * inner
				_, high = flow(object, inside, width, height, inner)
			end
			news(object, "AbsoluteCanvasSize", width, math.max(high, height))
			local most = math.max(0, high - height)
			shift = math.clamp(get(object, "CanvasPosition").Y, 0, most)
		end
		flow(object, inside, width, height, inner, function(kid, kx, ky, kw, kh)
			place(kid, x + kx, y + ky - shift, kw, kh, inner)
		end)
	end

	-- Looks at every screen something was moved on. Tells the game which sizes and places are new.
	return function()
		local screens = {}
		for object in objects.touched do
			while object and not data(object).class.is.LayerCollector do
				object = data(object).parent
			end
			if object then
				screens[object] = true
			end
		end
		table.clear(objects.touched)
		table.clear(known)
		local changed = {}
		function news(object, key, a, b)
			local own = data(object)
			local before = own.values[key]
			if not before or before.X ~= a or before.Y ~= b then
				own.values[key] = Vector2.new(a, b)
				table.insert(changed, { object, `changed {key}` })
			end
		end
		for screen in screens do
			local x, y, width, height = areaOf(screen, get)
			if x then
				place(screen, x, y, width, height, 1)
			end
		end
		for _, one in changed do
			objects.fire(one[1], one[2])
		end
	end
end
