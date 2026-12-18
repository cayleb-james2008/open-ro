--!nocheck
--[[ verify_templates.luau — deterministic check of every ui-systems template.

     lune run verify_templates.luau                 build + check all pages (16 x 5 layouts x 5 styles = 400 builds)
     lune run verify_templates.luau -- --previews   also render the 5x contact sheets into previews/
     flags: --no-textfit  skip the font-measured text-fit pass (needs python3 + Pillow)
            --out DIR     JSON export dir (default ~/Work/scratch/ui-systems-preview/json)
            --only PAGE   limit to one page key

     Checks (exit 1 on any failure):
       builds      every page x layout x style builds with 0 errors
       text        every text element TextSize >= 12, no default "Label"/"Button" text
       boxes       every visible GuiObject has a positive width and height
       chrome      BorderSizePixel 0, no default grey fill, Rotation 0
       motion      every button has PressScale and hover/press tweens only touch Scale
                   (1.04 hover, 0.95 press, 1 rest); every button has an Activated handler
       zones       zones sit inside the body and never overlap each other
       contain     children stay inside their parent unless marked AllowOverflow
       distinct    L1..L5 of every page differ in pane geometry (labeled 1-IoU >= 0.30,
                   L1-L2 >= 0.45) AND zero mirror-only pairs (unlabeled horizontal-mirror
                   partition distance >= 0.28 for every pair Li vs Lj)
       styles      T1..T5 each own a unique headerPlaque, closeBadge, backdropKind,
                   frameTrim, cornerRadius, and panelBg; all 10 PNGs exist with 5 distinct
                   SHA-256 hashes & distinct silhouettes (not one tinted ribbon)
       textfit     (python) every string fits its box with the real fonts ]]

local fs = require("@lune/fs")
local process = require("@lune/process")
local serde = require("@lune/serde")

local HERE = string.match(debug.info(1, "s"), "^(.*)/[^/]+$")
local Shim = require("./tools/RobloxShim")
local Resolve = require("./tools/GuiResolve")

local args = process.args
local function flag(name)
	return table.find(args, name) ~= nil
end
local function opt(name)
	local i = table.find(args, name)
	return i and args[i + 1]
end

local OUT = opt("--out") or (process.env.HOME .. "/Work/scratch/ui-systems-preview/json")
local ONLY = opt("--only")
local THEMES = {
	"T1_TacticalSniperCrest",
	"T2_ImperialForgeCrest",
	"T3_CyberHoloBracket",
	"T4_ArcadeCelTag",
	"T5_ArcaneRelicBanner",
}
local MIN_TEXT = 12
local DISTINCT_MIN = 0.30
local L1L2_MIN = 0.45
local MIRROR_MIN = 0.28

Shim.mount(HERE)
local Catalog = Shim.requireAt(HERE, "LayoutCatalog")
local Kit = Shim.requireAt(HERE, "TemplateKit")
local Instance, UDim2 = Shim.Instance, Shim.UDim2

local pageKeys = {}
for key in Catalog.PAGES do
	if not ONLY or key == ONLY then
		table.insert(pageKeys, key)
	end
end
table.sort(pageKeys)

local failures = {}
local counts = { builds = 0, nodes = 0, text = 0, buttons = 0, zones = 0 }
local function fail(kind, msg)
	table.insert(failures, `[{kind}] {msg}`)
end

local stubCallbacks = setmetatable({}, {
	__index = function(t, k)
		local fn = function() end
		rawset(t, k, fn)
		return fn
	end,
})

local function isAllowedOverflow(inst)
	local n = inst
	while n do
		if n:GetAttribute("AllowOverflow") then
			return true
		end
		n = n.Parent
	end
	return false
end

local function inside(a, b, tol)
	return a[1] >= b[1] - tol and a[2] >= b[2] - tol and a[1] + a[3] <= b[1] + b[3] + tol and a[2] + a[4] <= b[2] + b[4] + tol
end

local function iou(a, b)
	local x0, y0 = math.max(a[1], b[1]), math.max(a[2], b[2])
	local x1, y1 = math.min(a[1] + a[3], b[1] + b[3]), math.min(a[2] + a[4], b[2] + b[4])
	local inter = math.max(0, x1 - x0) * math.max(0, y1 - y0)
	local union = a[3] * a[4] + b[3] * b[4] - inter
	return if union > 0 then inter / union else 0
end

local function zoneDistance(za, zb)
	local keys, seen = {}, {}
	for k in za do
		if not seen[k] then
			seen[k] = true
			table.insert(keys, k)
		end
	end
	for k in zb do
		if not seen[k] then
			seen[k] = true
			table.insert(keys, k)
		end
	end
	local total = 0
	for _, k in keys do
		if za[k] and zb[k] then
			total += 1 - iou(za[k], zb[k])
		else
			total += 1
		end
	end
	return total / #keys
end

--- Unlabeled symmetric box-partition distance after horizontally mirroring `zb`.
--- Catches left/right mirror copies even if zone keys differ.
local function mirrorPartitionDistance(za, zb)
	local aList, bList = {}, {}
	for _, r in za do
		table.insert(aList, r)
	end
	for _, r in zb do
		table.insert(bList, { 1 - r[1] - r[3], r[2], r[3], r[4] })
	end
	local function avgBest(src, dst)
		local sum = 0
		for _, r in src do
			local best = 0
			for _, q in dst do
				best = math.max(best, iou(r, q))
			end
			sum += (1 - best)
		end
		return sum / math.max(1, #src)
	end
	return (avgBest(aList, bList) + avgBest(bList, aList)) / 2
end

local function canvasFor(layout)
	local W, H = Catalog.shellSize(layout)
	return W + 100, H + 116
end

local GREY = Shim.Color3.fromRGB(163, 162, 165)
local MOTION_OK = { [1] = true, [Kit.MOTION.hover] = true, [Kit.MOTION.press] = true }

-- Verify all 5 visual styles are genuinely distinct (never color swaps or uniform button chrome)
local seenProp = { headerPlaque = {}, closeBadge = {}, hexNode = {}, backdropKind = {}, frameTrim = {}, buttonStyle = {}, cornerRadius = {}, panelBg = {} }
local loadedThemes = {}
local nodeFiles = {}
for _, themeId in THEMES do
	local th = Shim.requireAt(HERE, "themes/" .. themeId)
	loadedThemes[themeId] = th
	table.insert(nodeFiles, th.hexNode or "")
	local vals = {
		headerPlaque = th.headerPlaque,
		closeBadge = th.closeBadge,
		hexNode = th.hexNode,
		backdropKind = th.backdropKind,
		frameTrim = th.frameTrim,
		buttonStyle = th.buttonStyle,
		cornerRadius = tostring(th.cornerRadius),
		panelBg = th.panelBg:ToHex(),
	}
	for prop, val in vals do
		if not val then
			fail("styles", `{themeId} missing required distinct property {prop}`)
		elseif seenProp[prop][val] then
			fail("styles", `{themeId} shares {prop}={val} with {seenProp[prop][val]}`)
		else
			seenProp[prop][val] = themeId
		end
	end
end

-- Check all 5 plaques + 5 close badges exist on disk with 5 unique SHA-256 hashes & silhouettes
local assetCheck = process.exec("python3", {
	"-c",
	[[
import hashlib, os, sys
import numpy as np
from PIL import Image
root = sys.argv[1]
node_names = sys.argv[2].split(",")
groups = [
    ("plaques", [f"t{i}_header_plaque" for i in range(1, 6)]),
    ("badges", [f"t{i}_close_badge" for i in range(1, 6)]),
    ("poly_nodes", node_names),
]
for group, names in groups:
    hashes, vecs = {}, {}
    for idx, stem in enumerate(names, 1):
        path = os.path.join(root, "assets", "ui", f"{stem}.png")
        if not os.path.isfile(path):
            print(f"MISSING {path}"); sys.exit(2)
        h = hashlib.sha256(open(path, "rb").read()).hexdigest()
        if h in hashes:
            print(f"DUPLICATE_SHA {path} == {hashes[h]}"); sys.exit(2)
        hashes[h] = path
        im = Image.open(path).convert("RGBA")
        a = np.asarray(im.getchannel("A"))
        if int(a.min()) > 16 or int(a.max()) < 200:
            print(f"NO_TRANSPARENCY {path} alpha=({int(a.min())},{int(a.max())})"); sys.exit(2)
        arr = np.asarray(im.resize((96, 48), Image.BILINEAR), dtype=np.float32)
        luma = (0.299 * arr[..., 0] + 0.587 * arr[..., 1] + 0.114 * arr[..., 2]) * (arr[..., 3] / 255.0)
        v = luma.ravel()
        v = v - v.mean()
        n = float(np.linalg.norm(v))
        vecs[idx] = v / n if n > 1e-6 else v
    for i in range(1, len(names) + 1):
        for j in range(i + 1, len(names) + 1):
            corr = float(np.dot(vecs[i], vecs[j]))
            if corr > 0.90:
                print(f"CLONED_ART {group} {names[i-1]} vs {names[j-1]} luma_corr={corr:.3f}"); sys.exit(2)
print("UI_ASSETS_OK: 5 unique plaques + 5 unique close badges + 5 unique polygonal skill sockets verified")
]],
	HERE,
	table.concat(nodeFiles, ","),
})
if not assetCheck.ok then
	fail("styles", "asset uniqueness check failed: " .. (assetCheck.stdout .. " " .. assetCheck.stderr))
end

local zoneGeometry = {} -- page -> slot -> theme -> {key -> normalized rect}
local exported = {}

if not flag("--no-export") then
	fs.writeDir(OUT)
end

local t0 = os.clock()
for _, pageKey in pageKeys do
	local builder = Shim.requireAt(HERE, "pages/" .. pageKey)
	zoneGeometry[pageKey] = {}
	for _, themeId in THEMES do
		local theme = loadedThemes[themeId]
		for _, slot in Catalog.SLOTS do
			local layout = Catalog.resolve(pageKey, slot)
			local tag = `{pageKey}/{layout.id}/{themeId}`
			local cw, ch = canvasFor(layout)
			local root = Instance.new("Frame")
			root.Name = "Viewport"
			root.Size = UDim2.fromOffset(cw, ch)
			root.BackgroundTransparency = 1
			root.BorderSizePixel = 0
			table.clear(Shim.tweenLog)
			local ok, err = pcall(builder, root, theme, nil, stubCallbacks, slot)
			if not ok then
				fail("builds", `{tag}: {err}`)
				continue
			end
			counts.builds += 1
			local shell = root:GetChildren()[1]
			if not shell or shell:GetAttribute("TemplateLayout") ~= layout.id then
				fail("builds", `{tag}: shell missing or wrong TemplateLayout attribute`)
				continue
			end

			local entries = Resolve.flatten(root, { 0, 0, cw, ch })
			local byInst = {}
			for _, e in entries do
				byInst[e.inst] = e
			end

			-- per-node checks
			for _, e in entries do
				local inst = e.inst
				if inst == root then
					continue
				end
				counts.nodes += 1
				if e.w < 1 or e.h < 1 then
					fail("boxes", `{tag}: {e.path} is {e.w}x{e.h}`)
				end
				if inst.BorderSizePixel ~= 0 then
					fail("chrome", `{tag}: {e.path} BorderSizePixel {inst.BorderSizePixel}`)
				end
				if inst.Rotation ~= 0 and not inst:GetAttribute("AllowRotation") then
					fail("chrome", `{tag}: {e.path} Rotation {inst.Rotation}`)
				end
				if inst.BackgroundTransparency < 1 and inst.BackgroundColor3 == GREY then
					fail("chrome", `{tag}: {e.path} default grey background`)
				end
				local cls = inst.ClassName
				if cls == "TextLabel" or cls == "TextButton" or cls == "TextBox" then
					local shown = inst.Text ~= "" or (cls == "TextBox" and inst.PlaceholderText ~= "")
					if shown then
						counts.text += 1
						if inst.TextSize < MIN_TEXT then
							fail("text", `{tag}: {e.path} TextSize {inst.TextSize} "{inst.Text}"`)
						end
						if (cls == "TextLabel" and inst.Text == "Label") or (cls == "TextButton" and inst.Text == "Button") then
							fail("text", `{tag}: {e.path} default text left in`)
						end
					end
				end
				if inst:IsA("GuiButton") then
					counts.buttons += 1
					local ps = inst:FindFirstChild("PressScale")
					if not ps or ps.ClassName ~= "UIScale" then
						fail("motion", `{tag}: {e.path} has no PressScale motion`)
					end
					local handlers = rawget(inst, "_props").Activated
					if not handlers or #handlers._handlers == 0 then
						fail("motion", `{tag}: {e.path} has no Activated handler (dead button)`)
					else
						local okFire, fireErr = pcall(function()
							handlers:Fire()
						end)
						if not okFire then
							fail("motion", `{tag}: {e.path} Activated handler errored: {fireErr}`)
						end
					end
					for _, ev in { "MouseEnter", "MouseButton1Down", "MouseButton1Up", "MouseLeave" } do
						local sig = rawget(inst, "_props")[ev]
						if sig then
							sig:Fire()
						end
					end
				end
				-- containment
				if e.parentFull and not isAllowedOverflow(inst) and e.parentInst ~= root then
					local r = { e.x, e.y, e.w, e.h }
					local p = e.parentFull
					local parentIsScroll = e.parentInst and e.parentInst.ClassName == "ScrollingFrame"
					local okBox
					if parentIsScroll then
						local axis = e.parentInst.ScrollingDirection.Name
						okBox = true
						if axis ~= "X" and axis ~= "XY" then
							okBox = okBox and r[1] >= p[1] - 1 and r[1] + r[3] <= p[1] + p[3] + 1
						end
						if axis ~= "Y" and axis ~= "XY" then
							okBox = okBox and r[2] >= p[2] - 1 and r[2] + r[4] <= p[2] + p[4] + 1
						end
					else
						okBox = inside(r, p, 1)
					end
					if not okBox then
						fail("contain", string.format("%s: %s (%.0f,%.0f %.0fx%.0f) leaves parent (%.0f,%.0f %.0fx%.0f)", tag, e.path, r[1], r[2], r[3], r[4], p[1], p[2], p[3], p[4]))
					end
				end
			end

			-- motion goals
			for _, tw in Shim.tweenLog do
				for prop, value in tw.goals do
					if prop ~= "Scale" then
						fail("motion", `{tag}: tween animates {prop} (only Scale allowed)`)
					elseif not MOTION_OK[value] then
						fail("motion", `{tag}: tween Scale {value} (allowed 1, {Kit.MOTION.hover}, {Kit.MOTION.press})`)
					end
				end
			end

			-- skill-tree unique icon + flush edge-to-edge connection gate
			for _, e in entries do
				if e.inst.Name == "HexSkillTree" then
					local seenIcons = {}
					local nodesById = {}
					for _, child in e.inst:GetChildren() do
						if string.sub(child.Name, 1, 8) == "HexNode_" then
							local ico = child:FindFirstChild("SkillIcon")
							local kind = ico and ico:GetAttribute("ArtKind")
							if not kind then
								fail("skillicons", `{tag}: {child.Name} missing SkillIcon ArtKind`)
							elseif seenIcons[kind] then
								fail("skillicons", `{tag}: duplicate skill icon "{kind}" on {child.Name} and {seenIcons[kind]}`)
							else
								seenIcons[kind] = child.Name
							end
							if not child:GetAttribute("FlushTile") then
								fail("hexflush", `{tag}: {child.Name} missing FlushTile attribute`)
							end
							local id = child:GetAttribute("HexId")
							if id and byInst[child] then
								nodesById[id] = { inst = child, entry = byInst[child], q = child:GetAttribute("HexQ"), r = child:GetAttribute("HexR") }
							end
						end
					end
					local edgeCount = e.inst:GetAttribute("HexEdgeCount") or 0
					for idx = 1, edgeCount do
						local pair = e.inst:GetAttribute("HexEdge_" .. idx)
						if type(pair) == "string" then
							local idA, idB = string.match(pair, "^([^:]+):(.+)$")
							local a, b = nodesById[idA], nodesById[idB]
							if not a or not b then
								fail("hexflush", `{tag}: edge {pair} references missing node`)
							else
								local dq = (b.q or 0) - (a.q or 0)
								local dr = (b.r or 0) - (a.r or 0)
								local axialDist = (math.abs(dq) + math.abs(dr) + math.abs(dq + dr)) / 2
								if axialDist ~= 1 then
									fail("hexflush", `{tag}: edge {pair} has axialDist={axialDist} (must be 1 for flush tiles)`)
								end
								local ae, be = a.entry, b.entry
								local gx = math.max(ae.x - (be.x + be.w), be.x - (ae.x + ae.w))
								local gy = math.max(ae.y - (be.y + be.h), be.y - (ae.y + ae.h))
								local boxGap = math.max(gx, gy)
								if boxGap > 4 then
									fail("hexflush", string.format("%s: edge %s tiles have %.1fpx gap (> 4px flush limit)", tag, pair, boxGap))
								end
							end
						end
					end
				end
			end

			-- plaque titleSafeRect check (every title strictly inside its theme's pixel-measured titleSafeRect)
			local hdr = shell:FindFirstChild("HeaderRibbon")
			local ttl = shell:FindFirstChild("Title")
			if hdr and ttl and byInst[hdr] and byInst[ttl] then
				local he, te = byInst[hdr], byInst[ttl]
				local sr = theme.titleSafeRect
				if not sr then
					fail("plaque", `{tag}: theme missing titleSafeRect`)
				else
					local sx0 = he.x + he.w * sr.x0
					local sy0 = he.y + he.h * sr.y0
					local sx1 = he.x + he.w * sr.x1
					local sy1 = he.y + he.h * sr.y1
					if te.x < sx0 - 1 or te.y < sy0 - 1 or te.x + te.w > sx1 + 1 or te.y + te.h > sy1 + 1 then
						fail("plaque", string.format("%s: Title (%.0f,%.0f %.0fx%.0f) leaves titleSafeRect (%.0f,%.0f..%.0f,%.0f)", tag, te.x, te.y, te.w, te.h, sx0, sy0, sx1, sy1))
					end
				end
			else
				fail("plaque", `{tag}: missing HeaderRibbon or Title`)
			end

			-- button clearance (>= 8px gap between sibling buttons, >= 8px inset inside framed parent)
			local btnsByParent = {}
			for _, e in entries do
				local inst = e.inst
				if inst:IsA("GuiButton") and inst:FindFirstChild("Face") and inst.Name ~= "CloseBadge" and not inst:GetAttribute("FlushTile") then
					local p = inst.Parent
					btnsByParent[p] = btnsByParent[p] or {}
					table.insert(btnsByParent[p], e)
					if e.parentFull and p and p:IsA("GuiObject") and p.BackgroundTransparency < 1 then
						local pf = e.parentFull
						local mL, mT = e.x - pf[1], e.y - pf[2]
						local mR, mB = (pf[1] + pf[3]) - (e.x + e.w), (pf[2] + pf[4]) - (e.y + e.h)
						if math.min(mL, mT, mR, mB) < 7.5 then
							fail("spacing", string.format("%s: %s too tight to parent border (L=%.0f T=%.0f R=%.0f B=%.0f < 8)", tag, e.path, mL, mT, mR, mB))
						end
					end
				end
			end
			for _, list in btnsByParent do
				for i = 1, #list do
					for j = i + 1, #list do
						local a, b = list[i], list[j]
						local gx = math.max(a.x - (b.x + b.w), b.x - (a.x + a.w))
						local gy = math.max(a.y - (b.y + b.h), b.y - (a.y + a.h))
						local gap = math.max(gx, gy)
						if gap < 9.5 then
							fail("spacing", string.format("%s: buttons %s and %s only %.1fpx apart (< 10px)", tag, a.inst.Name, b.inst.Name, gap))
						end
					end
				end
			end

			-- zones + body coverage check (zero large dead voids)
			local body = shell:FindFirstChild("Body")
			local be = byInst[body]
			local zrects = {}
			local zlist = {}
			local zArea = 0
			for _, z in body:GetChildren() do
				local key = z:GetAttribute("ZoneKey")
				if key then
					local e = byInst[z]
					local r = { e.x, e.y, e.w, e.h }
					counts.zones += 1
					zArea += e.w * e.h
					if not inside(r, { be.x, be.y, be.w, be.h }, 0.5) then
						fail("zones", `{tag}: zone {key} leaves the body`)
					end
					zrects[key] = { (e.x - be.x) / be.w, (e.y - be.y) / be.h, e.w / be.w, e.h / be.h }
					table.insert(zlist, { key = key, r = r })
				end
			end
			if zArea / math.max(1, be.w * be.h) < 0.85 then
				fail("void", string.format("%s: zones cover only %.0f%% of body (< 85%%)", tag, 100 * zArea / (be.w * be.h)))
			end
			for i = 1, #zlist do
				for j = i + 1, #zlist do
					local a, b = zlist[i].r, zlist[j].r
					local ox = math.min(a[1] + a[3], b[1] + b[3]) - math.max(a[1], b[1])
					local oy = math.min(a[2] + a[4], b[2] + b[4]) - math.max(a[2], b[2])
					if ox > 0.5 and oy > 0.5 then
						fail("zones", `{tag}: zones {zlist[i].key} and {zlist[j].key} overlap`)
					end
				end
			end
			zoneGeometry[pageKey][slot] = zoneGeometry[pageKey][slot] or {}
			zoneGeometry[pageKey][slot][themeId] = zrects

			-- export for the renderer / text-fit check
			if not flag("--no-export") then
				local bd = theme.panelBg:Lerp(theme.bokehColor, 0.14)
				local doc = {
					page = pageKey,
					layout = layout.id,
					theme = themeId,
					canvas = { w = cw, h = ch },
					backdrop = { rgba = { math.round(bd.R * 255), math.round(bd.G * 255), math.round(bd.B * 255), 255 } },
					nodes = Resolve.export(entries),
				}
				local file = `{OUT}/{pageKey}__{layout.slot}__{themeId}.json`
				fs.writeFile(file, serde.encode("json", doc))
				table.insert(exported, file)
			end
		end
	end
end

-- distinctness + anti-mirror + theme invariance
local distinctReport = {}
for _, pageKey in pageKeys do
	local geo = zoneGeometry[pageKey]
	local base = {}
	for _, slot in Catalog.SLOTS do
		base[slot] = geo[slot] and geo[slot][THEMES[1]]
	end
	local minD, minPair = math.huge, ""
	local minM, minMPair = math.huge, ""
	for i = 1, 5 do
		for j = i + 1, 5 do
			local a, b = base[Catalog.SLOTS[i]], base[Catalog.SLOTS[j]]
			if a and b then
				local d = zoneDistance(a, b)
				if d < minD then
					minD, minPair = d, `{Catalog.SLOTS[i]}-{Catalog.SLOTS[j]}`
				end
				if d < DISTINCT_MIN then
					fail("distinct", string.format("%s %s vs %s geometry distance %.2f < %.2f", pageKey, Catalog.SLOTS[i], Catalog.SLOTS[j], d, DISTINCT_MIN))
				end
				local md = mirrorPartitionDistance(a, b)
				if md < minM then
					minM, minMPair = md, `{Catalog.SLOTS[i]}-{Catalog.SLOTS[j]}`
				end
				if md < MIRROR_MIN then
					fail("mirror", string.format("%s %s vs %s is too close to a horizontal mirror (mirror dist %.2f < %.2f)", pageKey, Catalog.SLOTS[i], Catalog.SLOTS[j], md, MIRROR_MIN))
				end
			end
		end
	end
	if base.L1 and base.L2 then
		local d12 = zoneDistance(base.L1, base.L2)
		if d12 < L1L2_MIN then
			fail("distinct", string.format("%s L1 (Snipe For Packs) vs L2 (UACG) distance %.2f < %.2f", pageKey, d12, L1L2_MIN))
		end
		table.insert(distinctReport, string.format("  %-18s min %s %.2f | mirror %s %.2f | L1-L2 %.2f", pageKey, minPair, minD, minMPair, minM, d12))
	end
	for _, slot in Catalog.SLOTS do
		local g = geo[slot]
		if g then
			local ref = serde.encode("json", g[THEMES[1]] or {})
			for _, themeId in THEMES do
				if g[themeId] and serde.encode("json", g[themeId]) ~= ref then
					fail("styles", `{pageKey} {slot}: zone geometry changes with style {themeId}`)
				end
			end
		end
	end
end

-- phone fit (844 x 390 logical px)
local minFit = math.huge
for _, pageKey in pageKeys do
	for _, layout in Catalog.PAGES[pageKey].layouts do
		local W, H = Catalog.shellSize(layout)
		minFit = math.min(minFit, math.min(1, (844 - 16) / W, (390 - 16) / H))
	end
end

local elapsed = os.clock() - t0
local expected = #pageKeys * #THEMES * #Catalog.SLOTS
print(string.format("ui-systems verify: %d pages x %d layouts x %d styles", #pageKeys, #Catalog.SLOTS, #THEMES))
print(string.format("  builds   %d/%d", counts.builds, expected))
print(string.format("  nodes    %d GuiObjects, %d text elements, %d buttons, %d zones", counts.nodes, counts.text, counts.buttons, counts.zones))
if assetCheck.ok then
	print("  assets   " .. string.gsub(assetCheck.stdout, "\n$", ""))
end
print("  distinct & anti-mirror (mean 1-IoU):")
for _, line in distinctReport do
	print(line)
end
print(string.format("  phone    844x390 FitScale >= %.2f on every layout", minFit))
print(string.format("  time     %.1fs", elapsed))

-- font-measured text fit
local renderer = HERE .. "/previews/render_previews.py"
if not flag("--no-textfit") and not flag("--no-export") and #exported > 0 and fs.isFile(renderer) then
	local res = process.exec("python3", { renderer, "check", table.unpack(exported) })
	local lines = string.split(res.stdout, "\n")
	local summary = ""
	for _, line in lines do
		if string.find(line, "^OVERFLOW") then
			fail("textfit", line)
		elseif string.find(line, "^TEXT%-FIT") then
			summary = line
		end
	end
	if not res.ok and summary == "" then
		fail("textfit", "renderer check failed: " .. res.stderr)
	end
	print("  " .. summary)
end

if flag("--previews") then
	local manifestPath = OUT .. "/manifest.json"
	local function cell(page, idx, prefix)
		local slot = Catalog.SLOTS[idx]
		local themeId = THEMES[idx]
		local th = loadedThemes[themeId]
		local layout = Catalog.resolve(page, slot)
		return {
			json = `{OUT}/{page}__{slot}__{themeId}.json`,
			caption = `{prefix or ""}{th.slot} {th.name}  +  {layout.id}`,
			sub = `{th.game} · {th.backdropKind} · {layout.ref}`,
		}
	end
	local function fivePaired(page, prefix)
		local cells = {}
		for i = 1, 5 do
			table.insert(cells, cell(page, i, prefix))
		end
		return cells
	end
	local idxUp = {}
	for i = 1, 5 do
		table.insert(idxUp, cell("IndexPage", i, "Index · "))
		table.insert(idxUp, cell("UpgradesPage", i, "Upgrades · "))
	end
	local showcase = {
		cell("MerchantShopPage", 1, "Shop · "),
		cell("EvolvePage", 2, "Craft/Evolve · "),
		cell("SellPage", 3, "Sell/Inventory · "),
		cell("QuestsPage", 4, "Quests · "),
		cell("SkillTreePage", 5, "Skill Tree · "),
	}
	local manifest = {
		sheets = {
			{
				file = "templates_5x_showcase.png",
				title = "Open-Ro UI Templates — 5 Distinct Styles × 5 Distinct Layouts",
				subtitle = "Every template pairs its own custom top-left plaque, close badge, backdrop texture, frame geometry, and non-mirrored structural layout",
				columns = 2,
				cells = showcase,
			},
			{
				file = "skill_tree_hex_5x.png",
				title = "Polygonal Skill Tree — 5 Styles × 5 Layouts (T1+L1 .. T5+L5)",
				subtitle = "SkillTreePage · Connected Hexagon / Pentagon / Octagon sockets + 60° lit bridges + unique bespoke icon per node",
				columns = 2,
				cells = fivePaired("SkillTreePage"),
			},
			{
				file = "shop_layouts_5x.png",
				title = "Shop — 5 Styles × 5 Layouts (T1+L1 .. T5+L5)",
				subtitle = "MerchantShopPage · T1+L1 Snipe For Packs · T2+L2 Untitled Anime Card Game · 5 unique plaques & close badges",
				columns = 2,
				cells = fivePaired("MerchantShopPage"),
			},
			{
				file = "craft_evolve_layouts_5x.png",
				title = "Craft / Evolve — 5 Styles × 5 Layouts (T1+L1 .. T5+L5)",
				subtitle = "EvolvePage · 5 distinct layouts & custom styles — zero mirror swaps",
				columns = 2,
				cells = fivePaired("EvolvePage"),
			},
			{
				file = "sell_inventory_layouts_5x.png",
				title = "Sell / Inventory — 5 Styles × 5 Layouts (T1+L1 .. T5+L5)",
				subtitle = "SellPage (shared with UnitsBinderPage & ItemsPage) · 5 non-mirrored structural hierarchies",
				columns = 2,
				cells = fivePaired("SellPage"),
			},
			{
				file = "index_upgrades_layouts_5x.png",
				title = "Index + Upgrades — 5 Styles × 5 Layouts Each (T1+L1 .. T5+L5)",
				subtitle = "IndexPage (left) · UpgradesPage (right) · 5 unique styles, plaques, and layouts",
				columns = 2,
				cells = idxUp,
			},
		},
	}
	fs.writeFile(manifestPath, serde.encode("json", manifest, true))
	local res = process.exec("python3", { renderer, "sheet", manifestPath, HERE .. "/previews" })
	print(res.stdout)
	if not res.ok then
		fail("previews", res.stderr)
	end

	-- Zoomed-in 2x plaque alignment proof sheet (all 5 styles x 5 title lengths)
	local sampleTitles = { "Shop", "Evolve", "Upgrades", "Battle Pass", "Rebirth" }
	local plaqueSpec = {}
	for _, themeId in THEMES do
		local th = loadedThemes[themeId]
		local row = { id = th.slot .. " " .. th.name, plaque = "assets/ui/" .. th.headerPlaque .. ".png", items = {} }
		for _, title in sampleTitles do
			local pr, tr, ts = Kit.plaqueGeometry(th, title, 1000)
			table.insert(row.items, {
				title = title,
				pw = pr[3],
				ph = pr[4],
				tx = tr[1] - pr[1],
				ty = tr[2] - pr[2],
				tw = tr[3],
				th = tr[4],
				size = ts,
				align = th.titleAlign or "Center",
			})
		end
		table.insert(plaqueSpec, row)
	end
	local specPath = OUT .. "/plaque_align.json"
	fs.writeFile(specPath, serde.encode("json", plaqueSpec, true))
	local pRes = process.exec("python3", {
		"-c",
		[[
import json, os, sys
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(sys.argv[1]))
import render_previews as rp

ui_root = sys.argv[2]
rows = json.load(open(sys.argv[3]))
out_path = sys.argv[4]

SCALE = 2
col_w = 400
row_h = 205
pad = 28
hdr_h = 92
W = pad * 2 + col_w * 5 + 16 * 4
H = hdr_h + pad + row_h * len(rows) + 14 * (len(rows) - 1) + pad

canvas = Image.new("RGBA", (W, H), (14, 17, 25, 255))
draw = ImageDraw.Draw(canvas)
f_title = rp.font_for("FredokaOne", 34)
f_sub = rp.font_for("GothamMedium", 16)
f_row = rp.font_for("FredokaOne", 20)
draw.text((pad, 18), "Header Plaque Alignment Proof (2x Zoom — T1..T5 × 5 Title Lengths)", font=f_title, fill=(246, 249, 255, 255))
draw.text((pad, 60), "Every title is centered inside its pixel-measured titleSafeRect — zero emblem overlap, zero clipping across short and long titles", font=f_sub, fill=(168, 180, 206, 255))
draw.rectangle([0, hdr_h - 4, W, hdr_h - 1], fill=(246, 178, 42, 255))

for ri, row in enumerate(rows):
    ry = hdr_h + pad + ri * (row_h + 14)
    draw.rounded_rectangle([pad - 8, ry, W - pad + 8, ry + row_h], radius=14, fill=(22, 26, 38, 255), outline=(56, 66, 92, 255), width=2)
    draw.text((pad + 6, ry + 10), row["id"], font=f_row, fill=(248, 210, 96, 255))
    pic = rp.load_png(os.path.join(ui_root, row["plaque"]))
    for ci, it in enumerate(row["items"]):
        cx = pad + ci * (col_w + 16)
        pw, ph = it["pw"], it["ph"]
        # fit plaque neatly into col_w - 12 at up to ~1.12x so zoomed text & emblems are super clear
        sc = min((col_w - 12) / pw, 140 / ph)
        dw, dh = int(round(pw * sc)), int(round(ph * sc))
        px = cx + (col_w - dw) // 2
        py = ry + 46 + (146 - dh) // 2
        canvas.alpha_composite(pic.resize((dw, dh), Image.LANCZOS), (px, py))
        # render title text at exact scaled coordinates with stroke
        ts = it["size"] * sc
        tf = rp.font_for("FredokaOne", ts)
        txt = it["title"]
        tw_px = tf.getlength(txt)
        tx0 = px + it["tx"] * sc
        ty0 = py + it["ty"] * sc
        tbw = it["tw"] * sc
        tbh = it["th"] * sc
        lx = tx0 + (tbw - tw_px) / 2 if it["align"] == "Center" else tx0
        asc, desc = tf.getmetrics()
        ly = ty0 + (tbh - (asc + desc)) / 2
        sw = max(2, int(round(2.4 * sc)))
        draw.text((lx, ly), txt, font=tf, fill=(255, 255, 255, 255), stroke_width=sw, stroke_fill=(8, 10, 16, 255))

canvas.save(out_path)
print(f"wrote {out_path} {W}x{H}")
]],
		renderer,
		HERE,
		specPath,
		HERE .. "/previews/plaque_alignment_5x.png",
	})
	print(pRes.stdout)
	if not pRes.ok then
		fail("previews", "plaque_alignment_5x failed: " .. pRes.stderr)
	end
end

if #failures > 0 then
	print(`\nFAIL: {#failures} problem(s)`)
	for i, f in failures do
		if i > 60 then
			print(`  ... {#failures - 60} more`)
			break
		end
		print("  " .. f)
	end
	process.exit(1)
end
print("\nPASS: 0 errors")
