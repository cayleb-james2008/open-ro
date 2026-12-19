--!nocheck
--[[ Resolves an offline-shim GUI tree into absolute pixel rects, in Roblox
     draw order (ZIndexBehavior = Sibling), and flattens it for checks and for
     previews/render_previews.py.

     Implements the parts of Roblox layout the templates use: UDim2 Position /
     Size / AnchorPoint, UIPadding, UIListLayout (vertical or horizontal, with
     alignment), UIGridLayout, ScrollingFrame clipping, ClipsDescendants,
     UICorner, UIStroke (border vs text), UIGradient (multiplies the fill). ]]

local Shim = require("./RobloxShim")
local Color3 = Shim.Color3

local Resolve = {}

local function c255(c)
	return { math.round(c.R * 255), math.round(c.G * 255), math.round(c.B * 255) }
end

local function rectIntersect(a, b)
	if not a then
		return b
	end
	if not b then
		return a
	end
	local x0, y0 = math.max(a[1], b[1]), math.max(a[2], b[2])
	local x1, y1 = math.min(a[1] + a[3], b[1] + b[3]), math.min(a[2] + a[4], b[2] + b[4])
	return { x0, y0, math.max(0, x1 - x0), math.max(0, y1 - y0) }
end

local function child(inst, class)
	for _, c in inst:GetChildren() do
		if c.ClassName == class and (c.ClassName ~= "UIStroke" and c.ClassName ~= "UIGradient" or c.Enabled ~= false) then
			return c
		end
	end
	return nil
end

local function padding(inst, w, h)
	local p = child(inst, "UIPadding")
	if not p then
		return 0, 0, 0, 0
	end
	return p.PaddingLeft.Scale * w + p.PaddingLeft.Offset,
		p.PaddingTop.Scale * h + p.PaddingTop.Offset,
		p.PaddingRight.Scale * w + p.PaddingRight.Offset,
		p.PaddingBottom.Scale * h + p.PaddingBottom.Offset
end

local function guiChildren(inst)
	local out = {}
	for _, c in inst:GetChildren() do
		if c:IsA("GuiObject") then
			table.insert(out, c)
		end
	end
	return out
end

local function layoutSorted(list)
	local copy = table.clone(list)
	table.sort(copy, function(a, b)
		if a.LayoutOrder ~= b.LayoutOrder then
			return a.LayoutOrder < b.LayoutOrder
		end
		return rawget(a, "_created") < rawget(b, "_created")
	end)
	return copy
end

local function sampleNumberSeq(seq, t)
	local k = seq.Keypoints
	for i = 1, #k - 1 do
		if t >= k[i].Time and t <= k[i + 1].Time then
			local span = k[i + 1].Time - k[i].Time
			local a = if span > 0 then (t - k[i].Time) / span else 0
			return k[i].Value + (k[i + 1].Value - k[i].Value) * a
		end
	end
	return k[#k].Value
end

local function sampleColorSeq(seq, t)
	local k = seq.Keypoints
	for i = 1, #k - 1 do
		if t >= k[i].Time and t <= k[i + 1].Time then
			local span = k[i + 1].Time - k[i].Time
			local a = if span > 0 then (t - k[i].Time) / span else 0
			return k[i].Value:Lerp(k[i + 1].Value, a)
		end
	end
	return k[#k].Value
end

local function fillFor(inst)
	local bgT = inst.BackgroundTransparency
	if bgT >= 1 then
		return nil
	end
	local base = inst.BackgroundColor3
	local alpha = (1 - bgT) * 255
	local grad = child(inst, "UIGradient")
	if not grad then
		local c = c255(base)
		return { type = "solid", rgba = { c[1], c[2], c[3], math.round(alpha) } }
	end
	local times = {}
	local seen = {}
	for _, kp in grad.Color.Keypoints do
		if not seen[kp.Time] then
			seen[kp.Time] = true
			table.insert(times, kp.Time)
		end
	end
	for _, kp in grad.Transparency.Keypoints do
		if not seen[kp.Time] then
			seen[kp.Time] = true
			table.insert(times, kp.Time)
		end
	end
	table.sort(times)
	local stops = {}
	for _, t in times do
		local gc = sampleColorSeq(grad.Color, t)
		local gt = sampleNumberSeq(grad.Transparency, t)
		local mixed = Color3.new(base.R * gc.R, base.G * gc.G, base.B * gc.B)
		local c = c255(mixed)
		table.insert(stops, { t, { c[1], c[2], c[3], math.round(alpha * (1 - gt)) } })
	end
	return { type = "linear", rotation = grad.Rotation, stops = stops }
end

local TEXT_CLASSES = { TextLabel = true, TextButton = true, TextBox = true }

local function strokeOf(inst, isText)
	local s = child(inst, "UIStroke")
	if not s then
		return nil, nil
	end
	local c = c255(s.Color)
	local info = { rgba = { c[1], c[2], c[3], math.round((1 - s.Transparency) * 255) }, thickness = s.Thickness }
	local mode = s.ApplyStrokeMode
	local border = (not isText) or (mode and mode.Name == "Border")
	if border then
		return info, nil
	end
	return nil, info
end

local function textOf(inst, textStroke)
	if not TEXT_CLASSES[inst.ClassName] then
		return nil
	end
	local value = inst.Text
	local placeholder = false
	if value == "" and inst.ClassName == "TextBox" and inst.PlaceholderText ~= "" then
		value = inst.PlaceholderText
		placeholder = true
	end
	if value == "" then
		return nil
	end
	local color = if placeholder and inst.PlaceholderColor3 then inst.PlaceholderColor3 else inst.TextColor3
	local c = c255(color)
	local grad = child(inst, "UIGradient")
	if grad and inst.BackgroundTransparency >= 1 then
		local mid = sampleColorSeq(grad.Color, 0.5)
		c = c255(Color3.new(color.R * mid.R, color.G * mid.G, color.B * mid.B))
	end
	return {
		value = value,
		size = inst.TextSize,
		font = inst.Font.Name,
		rgba = { c[1], c[2], c[3], math.round((1 - inst.TextTransparency) * 255) },
		xAlign = inst.TextXAlignment.Name,
		yAlign = inst.TextYAlignment.Name,
		wrapped = inst.TextWrapped,
		placeholder = placeholder,
		stroke = textStroke,
	}
end

local function artOf(inst)
	local kind = inst:GetAttribute("ArtKind")
	if not kind then
		return nil
	end
	local col = inst:GetAttribute("ArtColor") or Color3.new(1, 1, 1)
	local c = c255(col)
	return { kind = kind, rgba = { c[1], c[2], c[3], 255 }, seed = inst:GetAttribute("ArtSeed") or 1, src = inst:GetAttribute("ArtSrc") }
end

local function imageOf(inst)
	local src = inst:GetAttribute("ImageSrc")
	if not src then
		return nil
	end
	local tint = inst.ImageColor3 or Color3.new(1, 1, 1)
	local c = c255(tint)
	local st = inst.ScaleType
	local tileSize = nil
	if st and st.Name == "Tile" and inst.TileSize then
		local ts = inst.TileSize
		if ts.X.Offset > 0 and ts.Y.Offset > 0 then
			tileSize = { ts.X.Offset, ts.Y.Offset }
		end
	end
	return {
		src = src,
		scaleType = if st then st.Name else "Stretch",
		tileSize = tileSize,
		rgba = { c[1], c[2], c[3], math.round((1 - (inst.ImageTransparency or 0)) * 255) },
	}
end

--[[ Walk the tree. Returns a flat list of entries in draw order:
     { inst, path, x, y, w, h, clip, inScroll = "X"|"Y"|"XY"|nil, parentRect } ]]
function Resolve.flatten(root, rootRect)
	local out = {}

	local function visit(inst, rect, clip, path, scrollAxis, parentRect, parentFull)
		if not inst.Visible then
			return
		end
		local entry = {
			inst = inst,
			path = path,
			x = rect[1],
			y = rect[2],
			w = rect[3],
			h = rect[4],
			clip = clip,
			scrollAxis = scrollAxis,
			parentRect = parentRect,
			parentFull = parentFull,
			parentInst = inst.Parent,
		}
		table.insert(out, entry)

		local childClip = clip
		local childScroll = scrollAxis
		if inst.ClassName == "ScrollingFrame" then
			childClip = rectIntersect(clip, rect)
			local dir = inst.ScrollingDirection and inst.ScrollingDirection.Name or "XY"
			childScroll = dir
		elseif inst.ClipsDescendants then
			childClip = rectIntersect(clip, rect)
		else
			childScroll = nil
		end

		local pl, pt, pr, pb = padding(inst, rect[3], rect[4])
		local cx, cy = rect[1] + pl, rect[2] + pt
		local cw, ch = math.max(0, rect[3] - pl - pr), math.max(0, rect[4] - pt - pb)

		local kids = guiChildren(inst)
		local placed = {}
		local list = child(inst, "UIListLayout")
		local grid = child(inst, "UIGridLayout")

		if grid then
			local sorted = layoutSorted(kids)
			local cell = grid.CellSize
			local pad = grid.CellPadding
			local cellW = cell.X.Scale * cw + cell.X.Offset
			local cellH = cell.Y.Scale * ch + cell.Y.Offset
			local gapX = pad.X.Scale * cw + pad.X.Offset
			local gapY = pad.Y.Scale * ch + pad.Y.Offset
			local cols = math.max(1, math.floor((cw + gapX) / (cellW + gapX)))
			if grid.FillDirectionMaxCells and grid.FillDirectionMaxCells > 0 then
				cols = math.min(cols, grid.FillDirectionMaxCells)
			end
			local rowW = cols * cellW + (cols - 1) * gapX
			local startX = cx
			local ha = grid.HorizontalAlignment and grid.HorizontalAlignment.Name or "Left"
			if ha == "Center" then
				startX = cx + (cw - rowW) / 2
			elseif ha == "Right" then
				startX = cx + cw - rowW
			end
			for i, k in sorted do
				local col = (i - 1) % cols
				local row = (i - 1) // cols
				placed[k] = { startX + col * (cellW + gapX), cy + row * (cellH + gapY), cellW, cellH }
			end
		elseif list then
			local sorted = layoutSorted(kids)
			local horiz = list.FillDirection.Name == "Horizontal"
			local gap = list.Padding.Scale * (if horiz then cw else ch) + list.Padding.Offset
			local sizes = {}
			local total = 0
			for i, k in sorted do
				local w = k.Size.X.Scale * cw + k.Size.X.Offset
				local h = k.Size.Y.Scale * ch + k.Size.Y.Offset
				sizes[i] = { w, h }
				total += (if horiz then w else h) + (if i > 1 then gap else 0)
			end
			local main = 0
			local va = list.VerticalAlignment and list.VerticalAlignment.Name or "Top"
			local ha = list.HorizontalAlignment and list.HorizontalAlignment.Name or "Left"
			if horiz then
				if ha == "Center" then
					main = (cw - total) / 2
				elseif ha == "Right" then
					main = cw - total
				end
			else
				if va == "Center" then
					main = (ch - total) / 2
				elseif va == "Bottom" then
					main = ch - total
				end
			end
			for i, k in sorted do
				local w, h = sizes[i][1], sizes[i][2]
				local x, y
				if horiz then
					x = cx + main
					y = cy
					if va == "Center" then
						y = cy + (ch - h) / 2
					elseif va == "Bottom" then
						y = cy + ch - h
					end
					main += w + gap
				else
					y = cy + main
					x = cx
					if ha == "Center" then
						x = cx + (cw - w) / 2
					elseif ha == "Right" then
						x = cx + cw - w
					end
					main += h + gap
				end
				placed[k] = { x, y, w, h }
			end
		end

		-- Sibling ZIndex behaviour: children after parent, sorted by ZIndex (stable)
		local order = table.clone(kids)
		table.sort(order, function(a, b)
			if a.ZIndex ~= b.ZIndex then
				return a.ZIndex < b.ZIndex
			end
			return rawget(a, "_created") < rawget(b, "_created")
		end)
		for _, k in order do
			local r = placed[k]
			if not r then
				local w = k.Size.X.Scale * cw + k.Size.X.Offset
				local h = k.Size.Y.Scale * ch + k.Size.Y.Offset
				local x = cx + k.Position.X.Scale * cw + k.Position.X.Offset - k.AnchorPoint.X * w
				local y = cy + k.Position.Y.Scale * ch + k.Position.Y.Offset - k.AnchorPoint.Y * h
				r = { x, y, w, h }
			end
			visit(k, r, childClip, path .. "/" .. k.Name, childScroll, { cx, cy, cw, ch }, rect)
		end
	end

	visit(root, rootRect, nil, root.Name, nil, nil, nil)
	return out
end

--- Convert flattened entries to the JSON node list consumed by render_previews.py.
function Resolve.export(entries)
	local nodes = {}
	for _, e in entries do
		local inst = e.inst
		local isText = TEXT_CLASSES[inst.ClassName] == true
		local borderStroke, textStroke = strokeOf(inst, isText)
		local corner = 0
		local uc = child(inst, "UICorner")
		if uc then
			corner = math.min(uc.CornerRadius.Scale * math.min(e.w, e.h) + uc.CornerRadius.Offset, math.min(e.w, e.h) / 2)
		end
		local fill = fillFor(inst)
		local text = textOf(inst, textStroke)
		local art = artOf(inst)
		local image = imageOf(inst)
		if fill or text or art or image or borderStroke then
			table.insert(nodes, {
				class = inst.ClassName,
				name = inst.Name,
				path = e.path,
				x = e.x,
				y = e.y,
				w = e.w,
				h = e.h,
				rotation = if inst.Rotation ~= 0 then inst.Rotation else nil,
				clip = e.clip,
				fill = fill,
				corner = corner,
				stroke = borderStroke,
				text = text,
				art = art,
				image = image,
			})
		end
	end
	return nodes
end

Resolve.rectIntersect = rectIntersect
return Resolve
