--[[ AURA KIT (game-agnostic, client): builds one character's aura round a figure from a recipe
     (AuraWords.compose, or a table of your own): particle layers on invisible anchors, beams
     (spiral wraps, tails, zaps, cuts, ribs, threads) and circling spheres with trails.

       local Kit = require(path.AuraKit)
       Kit.textures = { mote = "rbxassetid://..", flame = { body = .., glow = .. }, ... }
       Kit.rate = 0.6                               -- fewer particles on phones
       local rig = Kit.build(recipe, frame, size)   -- frame: the figure's middle, facing where
       RunService.Heartbeat:Connect(function()      -- it looks; size: its bounding box
           rig.frame(os.clock())
       end)
       rig.destroy()                                -- rig.live = particles it holds

     Textures are drawn by open-ro/scripts/aura_textures.py. Method and judge step:
     open-ro/playbook/workflows/46-character-auras.md. ]]
local Kit = {}

Kit.textures = {} -- [name] = id, or for flipbooks [name] = { body = id, glow = id }
Kit.rate = 1
Kit.still = false -- true with reduced motion: nothing spins or jumps fast
Kit.hold = function() -- override to count particles against a budget; returns a release function
    return function() end
end

local function image(name, layer)
    local found = Kit.textures[name]
    if type(found) == "table" then
        return found[layer or "body"] or ""
    end
    return found or ""
end

local function curve(points)
    local keys = {}
    for index, point in points do
        keys[index] = NumberSequenceKeypoint.new(point[1], point[2])
    end
    return NumberSequence.new(keys)
end

local WHITE = Color3.new(1, 1, 1)
local BLACK = Color3.new(0, 0, 0)

local function colorOf(recipe, c)
    if c == "a" then
        return Color3.fromRGB(recipe.a[1], recipe.a[2], recipe.a[3])
    elseif c == "b" then
        return Color3.fromRGB(recipe.b[1], recipe.b[2], recipe.b[3])
    elseif c == "w" then
        return WHITE
    elseif c == "d" then
        return colorOf(recipe, "a"):Lerp(BLACK, 0.85)
    end
    return Color3.fromRGB(c[1], c[2], c[3])
end
Kit.colorOf = colorOf

-- A spec's colour as a list: one colour (a slot letter or {r,g,b}) or a list of them.
local function palette(c)
    if type(c) == "table" and type(c[1]) ~= "number" then
        return c
    end
    return { c or "a" }
end
Kit.palette = palette

local function block(size, cframe)
    local part = Instance.new("Part")
    part.Name = "VfxAura"
    part.Size = size
    part.CFrame = cframe
    part.Transparency = 1
    part.Anchored = true
    part.CanCollide = false
    part.CanQuery = false
    part.CanTouch = false
    part.CastShadow = false
    part.Parent = workspace
    return part
end

local function point(parent, position, name)
    local item = Instance.new("Attachment")
    item.Name = name or "VfxPoint"
    item.Position = position
    item.Parent = parent
    return item
end

local function range(value, spread)
    return NumberRange.new(value * (1 - spread), value * (1 + spread))
end

-- Fade in, hold, fade out. Arcs snap on; the steady glow swells and ebbs.
local function fade(layer)
    local clear = layer.clear or 0.1
    if layer.at == "glow" then
        return curve({ { 0, 1 }, { 0.5, clear }, { 1, 1 } })
    elseif layer.sheet == "bolt" then
        return curve({ { 0, clear }, { 0.75, clear }, { 1, 1 } })
    end
    return curve({ { 0, 1 }, { 0.14, clear }, { 0.7, clear }, { 1, 1 } })
end

local function emitterFor(layer, parent, color, rate)
    local asset
    if layer.sheet then
        asset = image(layer.sheet, layer.layer or "body")
    else
        asset = image(layer.texture)
    end
    if asset == "" then
        return nil
    end
    local size, life = layer.size, layer.life
    local item = Instance.new("ParticleEmitter")
    item.Name = layer.sheet or layer.texture
    item.Texture = asset
    item.Color = ColorSequence.new(color)
    item.LightInfluence = 0
    item.LightEmission = layer.glow or 0.75
    item.Lifetime = range(life, 0.15)
    item.Rate = rate
    item.Speed = range(layer.speed or 0, 0.25)
    item.SpreadAngle = Vector2.new(layer.spread or 0, layer.spread or 0)
    item.Drag = layer.drag or 0
    item.Acceleration = Vector3.new(0, layer.lift or 0, 0)
    -- A stand's card is right behind the figure: "behind" must not go behind that too.
    item.ZOffset = if layer.at == "back" then math.max(layer.z or 0, -1.1) else layer.z or 0
    item.Transparency = fade(layer)
    local licking = layer.sheet == "flame" and layer.at == "rise"
    item.Size = curve({
        { 0, size * (layer.at == "glow" and 0.9 or 0.6) },
        { 0.3, size },
        { 1, size * (licking and 0.35 or 0.85) },
    })
    if layer.squash then
        item.Squash = NumberSequence.new(layer.squash)
    end
    if layer.sheet then
        item.FlipbookLayout = Enum.ParticleFlipbookLayout.Grid4x4
        if layer.sheet == "orb" then
            item.FlipbookMode = Enum.ParticleFlipbookMode.Loop
            item.FlipbookFramerate = NumberRange.new(24)
        else
            item.FlipbookMode = Enum.ParticleFlipbookMode.OneShot
        end
    elseif layer.texture == "flake" then
        item.FlipbookLayout = Enum.ParticleFlipbookLayout.Grid2x2
        item.FlipbookMode = Enum.ParticleFlipbookMode.Loop
        item.FlipbookFramerate = NumberRange.new(0.01)
        item.FlipbookStartRandom = true
    end
    if layer.turn then
        item.Rotation = NumberRange.new(-180, 180)
        item.RotSpeed = NumberRange.new(-layer.turn, layer.turn)
    elseif layer.sheet == "bolt" then
        item.Rotation = NumberRange.new(-35, 35)
    end
    if layer.flat then
        item.Orientation = Enum.ParticleOrientation.VelocityPerpendicular
        if (layer.speed or 0) == 0 then
            item.Speed = NumberRange.new(0.001)
        end
    end
    if layer.at == "fall" then
        item.EmissionDirection = Enum.NormalId.Bottom
    end
    item.LockedToPart = layer.at ~= "rise" and layer.at ~= "fall"
    item.Parent = parent
    return item
end

-- Where each kind of layer sits. Volumes are invisible blocks; points are attachments.
local function places(rig)
    local root, size = rig.root, rig.size
    local half, tall = size.Y / 2, size.Y
    local made = {}
    local function volume(key, extent, offset)
        if not made[key] then
            made[key] = block(extent, rig.base * CFrame.new(offset))
            table.insert(rig.parts, made[key])
        end
        return made[key]
    end
    local function spot(key, offset)
        if not made[key] then
            made[key] = point(root, offset, "Vfx_" .. key)
        end
        return made[key]
    end
    -- In the root's space the figure looks toward -Z.
    return function(layer)
        local at = layer.at
        if at == "body" then
            return volume("body", Vector3.new(size.X * 1.1, tall, size.Z * 1.5), Vector3.zero)
        elseif at == "limbs" then
            return volume("limbs", Vector3.new(size.X * 0.9, tall * 0.85, size.Z), Vector3.zero)
        elseif at == "righthand" or at == "lefthand" then
            -- The character's own right is +X here, since it looks toward -Z.
            local side = if at == "righthand" then 1 else -1
            return volume(at, Vector3.new(size.X * 0.55, tall, size.Z * 1.3), Vector3.new(side * size.X * 0.55, 0, 0))
        elseif at == "rise" then
            return volume("rise", Vector3.new(size.X * 1.2, 0.4, size.Z * 1.6), Vector3.new(0, -half + 0.4, 0))
        elseif at == "fall" then
            return volume("fall", Vector3.new(size.X * 1.8, 0.4, size.Z * 2), Vector3.new(0, half + 1.6, 0))
        elseif at == "feet" then
            return spot("feet", Vector3.new(0, -half + 0.15, 0))
        elseif at == "back" then
            if layer.sheet == "kiflame" or layer.sheet == "flame" then
                -- The flame's foot sits at the figure's feet whatever its size.
                return spot("back" .. layer.size, Vector3.new(0, -half + layer.size * 0.42, 0.3))
            end
            return spot("back", Vector3.new(0, 0.2, 0.4))
        elseif at == "front" then
            return spot("front", Vector3.new(0, 0.6, -size.Z / 2 - 1.1))
        elseif at == "head" then
            return spot("head", Vector3.new(0, half + 0.5, 0))
        elseif at == "eyes" then
            return spot("eyes", Vector3.new(0, half - 0.75, -size.Z / 2 - 0.2))
        end
        return spot("glow", Vector3.zero)
    end
end

local function beam(parent, a0, a1, color, opts)
    local item = Instance.new("Beam")
    item.Name = opts.name or "VfxBeam"
    item.Attachment0, item.Attachment1 = a0, a1
    item.Color = ColorSequence.new(color)
    item.Texture = image(opts.texture or "shaft")
    item.TextureMode = if opts.wrap then Enum.TextureMode.Wrap else Enum.TextureMode.Stretch
    item.TextureLength = opts.wrap or 1
    item.TextureSpeed = opts.flow or 0
    item.Width0 = opts.width or 0.6
    item.Width1 = opts.width1 or opts.width or 0.6
    item.LightEmission = opts.glow or 0.8
    item.LightInfluence = 0
    item.FaceCamera = true
    item.Segments = opts.segments or 14
    item.CurveSize0 = opts.curve0 or 0
    item.CurveSize1 = opts.curve1 or 0
    item.Transparency = opts.fade or curve({ { 0, 1 }, { 0.2, 0.15 }, { 0.8, 0.15 }, { 1, 1 } })
    item.ZOffset = opts.z or 0
    item.Parent = parent
    return item
end

local BEAMS = {}

-- Two ribbons wound round the body, turning.
function BEAMS.spiral(rig, spec)
    local size = rig.size
    local spin = block(Vector3.new(0.2, 0.2, 0.2), rig.base)
    table.insert(rig.parts, spin)
    local r = math.max(size.X, size.Z) * 0.75
    local colors = palette(spec.c)
    for side = -1, 1, 2 do
        local low = point(spin, Vector3.new(side * r, -size.Y / 2, 0))
        local high = point(spin, Vector3.new(-side * r * 0.6, size.Y / 2 + 0.3, 0))
        beam(spin, low, high, colorOf(rig.recipe, colors[side < 0 and 1 or 2] or colors[1]), {
            texture = spec.texture or "shaft",
            wrap = spec.texture == "flow" and 4 or nil,
            flow = spec.flow,
            width = spec.width or 0.8,
            width1 = (spec.width or 0.8) * 0.5,
            glow = spec.glow,
            curve0 = side * r * 2.2,
            curve1 = -side * r * 2.2,
            segments = 18,
        })
    end
    local speed = spec.turn or 1.6
    table.insert(rig.motion, function(now)
        spin.CFrame = rig.base * CFrame.Angles(0, now * speed, 0)
    end)
end

-- Tails of power fanned behind, waving.
function BEAMS.tails(rig, spec)
    local size = rig.size
    local root = rig.root
    local base = point(root, Vector3.new(0, -size.Y * 0.2, 0.7), "VfxTailBase")
    local count = spec.n or 5
    local tips = {}
    for index = 1, count do
        local angle = math.rad(-80 + 160 * (index - 0.5) / count)
        local reach = size.Y * (0.95 + 0.15 * (index % 2))
        local at = Vector3.new(math.sin(angle) * reach, math.cos(angle) * reach - size.Y * 0.15, 1.4)
        local tip = point(root, at, "VfxTail")
        beam(root, base, tip, colorOf(rig.recipe, spec.c or "a"), {
            texture = spec.texture or "wisp",
            wrap = spec.texture == "flow" and 3 or nil,
            flow = spec.texture == "flow" and 0.8 or nil,
            width = spec.width or 0.4,
            width1 = spec.width1 or 1.5,
            curve0 = math.sin(angle) * 1.5,
            curve1 = -math.sin(angle) * 2,
            glow = spec.glow or 0.6,
            fade = curve({ { 0, 0.2 }, { 0.3, 0.02 }, { 0.85, 0.05 }, { 1, 0.6 } }),
        })
        tips[index] = { tip = tip, at = at, phase = index * 1.7 }
    end
    table.insert(rig.motion, function(now)
        for _, entry in tips do
            local sway = math.sin(now * 2.2 + entry.phase) * 0.55
            entry.tip.Position = entry.at + Vector3.new(sway, math.sin(now * 1.6 + entry.phase) * 0.3, 0)
        end
    end)
end

-- Lightning that snaps between the body and the floor, a white core inside the colour.
function BEAMS.zaps(rig, spec)
    local size = rig.size
    local root = rig.root
    local color = colorOf(rig.recipe, spec.c or "a")
    local function any(from, to)
        return from + (to - from) * math.random()
    end
    local bolts = {}
    for index = 1, spec.n or 3 do
        local a = point(root, Vector3.zero, "VfxZapA")
        local b = point(root, Vector3.zero, "VfxZapB")
        local opts = {
            texture = "zap",
            width = spec.width or 0.6,
            width1 = (spec.width or 0.6) * 0.7,
            segments = 6,
            glow = 0.6,
            fade = curve({ { 0, 0 }, { 0.8, 0.1 }, { 1, 1 } }),
        }
        local outer = beam(root, a, b, color, opts)
        local inner = nil
        if spec.core then
            opts.width, opts.width1, opts.glow = opts.width * 0.35, opts.width1 * 0.35, 1
            inner = beam(root, a, b, WHITE, opts)
        end
        bolts[index] = { a = a, b = b, outer = outer, inner = inner }
    end
    local nextAt = 0
    local function onBody()
        return Vector3.new(any(-0.5, 0.5) * size.X, any(-0.35, 0.5) * size.Y, any(-0.6, 0.6) * size.Z)
    end
    table.insert(rig.motion, function(now)
        if now < nextAt then
            return
        end
        nextAt = now + (if Kit.still then 0.5 else 0.08)
        for index, bolt in bolts do
            bolt.a.Position = onBody()
            if index % 3 == 0 then
                bolt.b.Position = onBody()
            else
                local angle = any(0, math.pi * 2)
                local out = any(1.8, 3.4)
                bolt.b.Position = Vector3.new(math.cos(angle) * out, -size.Y / 2 + 0.2, math.sin(angle) * out)
            end
            local on = math.random() > 0.2
            bolt.outer.Enabled = on
            if bolt.inner then
                bolt.inner.Enabled = on
            end
            bolt.outer.CurveSize0 = any(-1.4, 1.4)
            bolt.outer.CurveSize1 = any(-1.4, 1.4)
            if bolt.inner then
                bolt.inner.CurveSize0, bolt.inner.CurveSize1 = bolt.outer.CurveSize0, bolt.outer.CurveSize1
            end
        end
    end)
end

-- Straight cuts flashing across the figure, gone as fast as they came.
function BEAMS.cuts(rig, spec)
    local size = rig.size
    local root = rig.root
    local core = colorOf(rig.recipe, spec.c or "w")
    local edge = colorOf(rig.recipe, spec.edge or "d")
    local cuts = {}
    for index = 1, spec.n or 4 do
        local a = point(root, Vector3.zero, "VfxCutA")
        local b = point(root, Vector3.zero, "VfxCutB")
        local flash = curve({ { 0, 1 }, { 0.5, 0 }, { 1, 1 } })
        cuts[index] = {
            a = a,
            b = b,
            beams = {
                beam(root, a, b, edge, { width = 0.45, segments = 2, glow = 0, fade = flash }),
                beam(root, a, b, core, { width = 0.14, segments = 2, glow = 1, fade = flash, z = 0.2 }),
            },
        }
    end
    local nextAt, turn = 0, 0
    table.insert(rig.motion, function(now)
        if now < nextAt then
            return
        end
        nextAt = now + (if Kit.still then 0.6 else 0.07)
        turn += 1
        for index, cut in cuts do
            local shown = (index + turn) % 3 ~= 0
            if shown then
                local centre = Vector3.new(
                    (math.random() - 0.5) * size.X * 2,
                    (math.random() - 0.4) * size.Y,
                    -size.Z * 0.5 - 0.3 + math.random() * size.Z
                )
                local angle = math.random() * math.pi
                local half = 1.4 + math.random() * 1.6
                local along = Vector3.new(math.cos(angle) * half, math.sin(angle) * half, 0)
                cut.a.Position, cut.b.Position = centre - along, centre + along
            end
            for _, item in cut.beams do
                item.Enabled = shown
            end
        end
    end)
end

-- A ribcage of light curving round the chest (the first stage of a Susanoo).
function BEAMS.ribs(rig, spec)
    local size = rig.size
    local root = rig.root
    local color = colorOf(rig.recipe, spec.c or "b")
    local reach = math.max(size.X, 3) * 0.85
    local count = spec.n or 4
    for row = 1, count do
        local y = size.Y * (0.32 - 0.16 * (row - 1))
        for side = -1, 1, 2 do
            local spine = point(root, Vector3.new(side * 0.25, y, 0.9), "VfxRibSpine")
            local tip = point(root, Vector3.new(side * 0.55, y - 0.5, -1.2), "VfxRibTip")
            beam(root, spine, tip, color, {
                texture = "shaft",
                width = 0.55,
                width1 = 0.2,
                segments = 16,
                curve0 = side * reach * 1.7,
                curve1 = -side * reach * 1.3,
                glow = 0.55,
                fade = curve({ { 0, 0.3 }, { 0.5, 0.15 }, { 1, 0.45 } }),
            })
        end
    end
end

-- Threads strung from the chest out to the floor.
function BEAMS.web(rig, spec)
    local size = rig.size
    local root = rig.root
    local color = colorOf(rig.recipe, spec.c or "b")
    local count = spec.n or 6
    local hub = point(root, Vector3.new(0, 0.3, 0), "VfxWebHub")
    for index = 1, count do
        local angle = index / count * math.pi * 2 + 0.3
        local out = 2.6 + (index % 3) * 0.5
        local y = if index % 3 == 0 then size.Y * 0.75 else -size.Y / 2 + 0.2
        local tip = point(root, Vector3.new(math.cos(angle) * out, y, math.sin(angle) * out), "VfxWebTip")
        beam(root, hub, tip, color, {
            width = 0.14,
            width1 = 0.1,
            segments = 8,
            curve0 = -0.4,
            curve1 = -0.6,
            glow = 0.9,
            fade = curve({ { 0, 0.4 }, { 0.5, 0.1 }, { 1, 0.25 } }),
        })
    end
end

-- Spheres circling (or hanging behind), each with a trail and, when asked, ripples round it.
local function orbit(rig, spec, rate)
    local ring = block(Vector3.new(0.2, 0.2, 0.2), rig.base)
    table.insert(rig.parts, ring)
    local count = spec.n or 2
    local radius = spec.radius or 2.6
    local colors = palette(spec.c)
    local orb = spec.orb or 0.8
    local balls = {}
    for index = 1, count do
        local color = colorOf(rig.recipe, colors[(index - 1) % #colors + 1])
        local angle = (index - 1) / count * math.pi * 2
        local at = Vector3.new(math.cos(angle) * radius, 0, math.sin(angle) * radius)
        if spec.behind then
            local arc = math.rad(-110 + 220 * (index - 0.5) / count)
            at = Vector3.new(math.sin(arc) * radius, math.cos(arc) * radius * 0.85, 1.1)
        end
        local holder = point(ring, at, "VfxOrb")
        local layer = {
            at = "orb",
            size = orb,
            life = 0.16,
            glow = if spec.dark then 0 else 0.7,
            clear = 0,
        }
        if spec.tex == "orb" or spec.tex == "puff" then
            layer.sheet = spec.tex
            if spec.tex == "puff" then
                layer.clear = 0.35
                layer.glow = 0.2
                layer.life = 0.5
            end
        else
            layer.texture = spec.tex or "mote"
            if spec.tex == "shard" or spec.tex == "leaf" or spec.tex == "petal" then
                layer.turn = 120
            end
        end
        emitterFor(layer, holder, color, 14 * rate)
        if spec.rings then
            emitterFor(
                { at = "orb", texture = "rings", size = orb * 2.2, life = 0.6, clear = 0.45, glow = 0.8 },
                holder,
                color,
                3 * rate
            )
        end
        if not spec.behind and not spec.dark then
            local top = point(ring, at + Vector3.new(0, orb * 0.28, 0), "VfxTrailTop")
            local foot = point(ring, at - Vector3.new(0, orb * 0.28, 0), "VfxTrailFoot")
            local trail = Instance.new("Trail")
            trail.Name = "VfxTrail"
            trail.Attachment0, trail.Attachment1 = top, foot
            trail.Color = ColorSequence.new(color)
            trail.Transparency = NumberSequence.new(0.25, 1)
            trail.WidthScale = NumberSequence.new(1, 0)
            trail.LightEmission = 0.8
            trail.LightInfluence = 0
            trail.Lifetime = 0.35
            trail.Parent = ring
        end
        balls[index] = holder
    end
    local speed = spec.speed or 2
    local lift = spec.lift or 0
    table.insert(rig.motion, function(now)
        local turn = if Kit.still then 0 else now * speed
        if spec.behind then
            ring.CFrame = rig.base * CFrame.new(0, math.sin(now * 1.3) * 0.25, 0)
        else
            ring.CFrame = rig.base
                * CFrame.new(0, lift + math.sin(now * 1.7) * 0.3, 0)
                * CFrame.Angles(0, turn, math.rad(14))
        end
    end)
    return count * 2
end

--[[ `recipe` from AuraWords.compose (or AuraKit's own format), `frame` the figure's middle facing where it looks, `size`
     its box. Emitter rates follow the device's count; the live total is held in the particle
     budget until destroy(). ]]
function Kit.build(recipe, frame, size)
    local rig = { recipe = recipe, base = frame, size = size, parts = {}, motion = {}, emitters = {} }
    rig.root = block(Vector3.new(0.2, 0.2, 0.2), frame)
    table.insert(rig.parts, rig.root)
    local where = places(rig)
    local rate = Kit.rate * (recipe.scale or 1)
    local live = 0
    for _, layer in recipe.layers do
        local item = emitterFor(layer, where(layer), colorOf(recipe, layer.c), layer.rate * rate)
        if item then
            table.insert(rig.emitters, item)
            live += layer.rate * rate * layer.life
        end
    end
    local beams = recipe.beams
    for _, spec in if beams and beams.kind then { beams } else beams or {} do
        if BEAMS[spec.kind] then
            BEAMS[spec.kind](rig, spec)
        end
    end
    local circling = recipe.orbit
    for _, spec in if circling and circling.n then { circling } else circling or {} do
        live += orbit(rig, spec, rate)
    end
    live = math.ceil(live)
    local release = Kit.hold(live)
    local gone = false
    local out = { live = live, emitters = rig.emitters, parts = rig.parts }
    function out.frame(now)
        for _, step in rig.motion do
            step(now)
        end
    end
    function out.destroy()
        if gone then
            return
        end
        gone = true
        release()
        for _, part in rig.parts do
            part:Destroy()
        end
    end
    out.frame(os.clock())
    return out
end

-- The particles a recipe would hold at the current rate.
function Kit.cost(recipe)
    local total = 0
    for _, layer in recipe.layers do
        total += layer.rate * layer.life
    end
    local circling = recipe.orbit
    for _, spec in if circling and circling.n then { circling } else circling or {} do
        total += spec.n * 2
    end
    return math.ceil(total * Kit.rate * (recipe.scale or 1))
end

-- The same aura at half the particles, for when the budget is nearly spent.
function Kit.thin(recipe)
    local thin = table.clone(recipe)
    thin.scale = 0.5
    return thin
end

return Kit
