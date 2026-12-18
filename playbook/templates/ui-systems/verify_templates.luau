--!nocheck
--[[ verify_templates.luau — deterministic check of every ui-systems template.

     lune run verify_templates.luau                 build + check all pages (16 x 5 layouts x 4 themes)
     lune run verify_templates.luau -- --previews   also render the contact sheets into previews/
     flags: --no-textfit  skip the font-measured text-fit pass (needs python3 + Pillow)
            --out DIR     JSON export dir (default ~/Work/scratch/ui-systems-preview/json)
            --only PAGE   limit to one page key

     Checks (exit 1 on any failure):
       builds      every page x layout x theme builds with 0 errors
       text        every text element TextSize >= 12, no default "Label"/"Button" text
       boxes       every visible GuiObject has a positive width and height
       chrome      BorderSizePixel 0, no default grey fill, Rotation 0
       motion      every button has PressScale and hover/press tweens only touch Scale
                   (1.04 hover, 0.95 press, 1 rest); every button has an Activated handler
       zones       zones sit inside the body and never overlap each other
       contain     children stay inside their parent unless marked AllowOverflow
                   (scrolling content may run past the fold on its scroll axis)
       distinct    L1..L5 of a page differ in pane geometry (mean 1-IoU >= 0.30,
                   L1 vs L2 >= 0.45, L1/L2 anchors on opposite halves)
       themes      geometry is identical across themes, colours are not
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
local THEMES = { "ObsidianNeonSlash", "RoyalEmberGuild", "CyberPrismHUD", "SakuraArcadePop" }
local MIN_TEXT = 12
local DISTINCT_MIN = 0.30
local L1L2_MIN = 0.45

Shim.mount(HERE)
local Catalog = Shim.requireAt(HERE, "LayoutCatalog")
local Kit = Shim.requireAt(HERE, "TemplateKit")
local Instance, UDim2, Vector2 = Shim.Instance, Shim.UDim2, Shim.Vector2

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

local function canvasFor(layout)
	local W, H = Catalog.shellSize(layout)
	return W + 100, H + 110
end

local GREY = Shim.Color3.fromRGB(163, 162, 165)
local MOTION_OK = { [1] = true, [Kit.MOTION.hover] = true, [Kit.MOTION.press] = true }

local zoneGeometry = {} -- page -> slot -> theme -> {key -> normalized rect}
local panelColor = {} -- page -> slot -> theme -> hex
local exported = {}

if not flag("--no-export") then
	fs.writeDir(OUT)
end

local t0 = os.clock()
for _, pageKey in pageKeys do
	local builder = Shim.requireAt(HERE, "pages/" .. pageKey)
	zoneGeometry[pageKey] = {}
	panelColor[pageKey] = {}
	for _, themeId in THEMES do
		local theme = Shim.requireAt(HERE, "themes/" .. themeId)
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
				if inst.Rotation ~= 0 then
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

			-- zones
			local body = shell:FindFirstChild("Body")
			local be = byInst[body]
			local zrects = {}
			local zlist = {}
			for _, z in body:GetChildren() do
				local key = z:GetAttribute("ZoneKey")
				if key then
					local e = byInst[z]
					local r = { e.x, e.y, e.w, e.h }
					counts.zones += 1
					if not inside(r, { be.x, be.y, be.w, be.h }, 0.5) then
						fail("zones", `{tag}: zone {key} leaves the body`)
					end
					zrects[key] = { (e.x - be.x) / be.w, (e.y - be.y) / be.h, e.w / be.w, e.h / be.h }
					table.insert(zlist, { key = key, r = r })
				end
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
			panelColor[pageKey][slot] = panelColor[pageKey][slot] or {}
			local panel = shell:FindFirstChild("Panel")
			panelColor[pageKey][slot][themeId] = panel.BackgroundColor3:ToHex()

			-- export for the renderer / text-fit check
			if not flag("--no-export") then
				local theme2 = theme
				local bd = theme2.panelBg:Lerp(theme2.bokehColor, 0.12)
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

-- distinctness + theme invariance
local distinctReport = {}
for _, pageKey in pageKeys do
	local geo = zoneGeometry[pageKey]
	local base = {}
	for _, slot in Catalog.SLOTS do
		base[slot] = geo[slot] and geo[slot][THEMES[1]]
	end
	local minD, minPair = math.huge, ""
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
			end
		end
	end
	if base.L1 and base.L2 then
		local d12 = zoneDistance(base.L1, base.L2)
		if d12 < L1L2_MIN then
			fail("distinct", string.format("%s L1 (Snipe For Packs) vs L2 (UACG) distance %.2f < %.2f", pageKey, d12, L1L2_MIN))
		end
		local l1, l2 = Catalog.resolve(pageKey, "L1"), Catalog.resolve(pageKey, "L2")
		local a1, a2 = l1.anchor and base.L1[l1.anchor], l2.anchor and base.L2[l2.anchor]
		if a1 and a2 then
			local c1, c2 = a1[1] + a1[3] / 2, a2[1] + a2[3] / 2
			if math.abs(c1 - 0.5) > 0.08 and math.abs(c2 - 0.5) > 0.08 then
				if (c1 < 0.5) == (c2 < 0.5) then
					fail("distinct", string.format("%s L1 anchor %s (x %.2f) and L2 anchor %s (x %.2f) are on the same side", pageKey, l1.anchor, c1, l2.anchor, c2))
				end
			elseif d12 < 0.5 then
				fail("distinct", string.format("%s centred L1/L2 anchors need distance >= 0.50, got %.2f", pageKey, d12))
			end
		end
		table.insert(distinctReport, string.format("  %-18s min pair %s %.2f | L1-L2 %.2f", pageKey, minPair, minD, d12))
	end
	for _, slot in Catalog.SLOTS do
		local g = geo[slot]
		if g then
			local ref = serde.encode("json", g[THEMES[1]] or {})
			local colors = {}
			for _, themeId in THEMES do
				if g[themeId] and serde.encode("json", g[themeId]) ~= ref then
					fail("themes", `{pageKey} {slot}: zone geometry changes with theme {themeId}`)
				end
				local c = panelColor[pageKey][slot][themeId]
				if c then
					if colors[c] then
						fail("themes", `{pageKey} {slot}: {themeId} panel colour equals {colors[c]}`)
					end
					colors[c] = themeId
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
print(string.format("ui-systems verify: %d pages x %d layouts x %d themes", #pageKeys, #Catalog.SLOTS, #THEMES))
print(string.format("  builds   %d/%d", counts.builds, expected))
print(string.format("  nodes    %d GuiObjects, %d text elements, %d buttons, %d zones", counts.nodes, counts.text, counts.buttons, counts.zones))
print("  distinct (mean 1-IoU of zones, ObsidianNeonSlash):")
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
	local function cell(page, slot, themeId, prefix)
		local layout = Catalog.resolve(page, slot)
		local game = ""
		for name, g in Catalog.GAMES do
			if g.slot == slot then
				game = name .. " · "
			end
		end
		return {
			json = `{OUT}/{page}__{slot}__{themeId}.json`,
			caption = (prefix or "") .. layout.id,
			sub = game .. layout.ref,
		}
	end
	local function five(page, themeId, prefix)
		local cells = {}
		for _, slot in Catalog.SLOTS do
			table.insert(cells, cell(page, slot, themeId, prefix))
		end
		return cells
	end
	local idxUp = {}
	for _, slot in Catalog.SLOTS do
		table.insert(idxUp, cell("IndexPage", slot, THEMES[1], "Index · "))
		table.insert(idxUp, cell("UpgradesPage", slot, THEMES[1], "Upgrades · "))
	end
	local themeCells = {}
	for _, themeId in THEMES do
		local c = cell("MerchantShopPage", "L1", themeId)
		c.caption = themeId
		c.sub = "MerchantShopPage L1_ClassicNpcRight — same layout, theme tokens only"
		table.insert(themeCells, c)
	end
	local manifest = {
		sheets = {
			{ file = "shop_layouts_5x.png", title = "Shop — 5 layouts", subtitle = "MerchantShopPage · ObsidianNeonSlash · L1 Snipe For Packs, L2 Untitled Anime Card Game", columns = 2, cells = five("MerchantShopPage", THEMES[1]) },
			{ file = "craft_evolve_layouts_5x.png", title = "Craft / Evolve — 5 layouts", subtitle = "EvolvePage · ObsidianNeonSlash", columns = 2, cells = five("EvolvePage", THEMES[1]) },
			{ file = "sell_inventory_layouts_5x.png", title = "Sell / Inventory — 5 layouts", subtitle = "SellPage · same layouts drive UnitsBinderPage and ItemsPage · ObsidianNeonSlash", columns = 2, cells = five("SellPage", THEMES[1]) },
			{ file = "index_upgrades_layouts_5x.png", title = "Index + Upgrades — 5 layouts each", subtitle = "IndexPage (left) · UpgradesPage (right) · ObsidianNeonSlash", columns = 2, cells = idxUp },
			{ file = "themes_4x.png", title = "4 themes on one layout", subtitle = "Layouts and themes are independent: 5 x 4 = 20 looks per page", columns = 2, cells = themeCells },
		},
	}
	fs.writeFile(manifestPath, serde.encode("json", manifest, true))
	local res = process.exec("python3", { renderer, "sheet", manifestPath, HERE .. "/previews" })
	print(res.stdout)
	if not res.ok then
		fail("previews", res.stderr)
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
