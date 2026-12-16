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

-- Shapes that lie on the floor at "feet" rather than facing the camera (facing it, a ring stands
-- up as a hoop that reaches into the next stand).
local FLOOR = { ring = true, crack = true, swirl = true, rune = true, rings = true, disc = true }
-- The widest one particle may be: stands are 7.6 studs apart.
local WIDEST = 7.2

local function sizeOf(layer)
    return math.min(layer.size, WIDEST)
end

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

local function emitterFor(layer, parent, color, rate, card)
    local asset
    if layer.sheet then
        asset = image(layer.sheet, layer.layer or "body")
    else
        asset = image(layer.texture)
    end
    if asset == "" then
        return nil
    end
    local size, life = sizeOf(layer), layer.life
    local flat = layer.flat or (layer.at == "feet" and FLOOR[layer.sheet or layer.texture]) or false
    -- Floor shapes keep to the pedestal, clear of the next stand.
    if flat and layer.at == "feet" then
        size = math.min(size, 5)
    end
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
    if card and layer.at ~= "front" then
        item.ZOffset = math.min(item.ZOffset, 0)
    end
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
    if flat then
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
    local function onCard(at, layer)
        local behind = 0.45
        if at == "body" and layer.sheet == "slash" then
            local side = Vector3.new(0.3, tall * 0.7, 0.2)
            return volume("slashL", side, Vector3.new(-size.X / 2 - 1, 0, 0)),
                volume("slashR", side, Vector3.new(size.X / 2 + 1, 0, 0))
        elseif at == "body" then
            return volume("body", Vector3.new(size.X + 1, tall, 0.2), Vector3.new(0, 0, behind))
        elseif at == "limbs" then
            local edge = Vector3.new(0.4, tall * 0.9, 0.2)
            return volume("edgeL", edge, Vector3.new(-size.X / 2 - 0.6, 0, behind)),
                volume("edgeR", edge, Vector3.new(size.X / 2 + 0.6, 0, behind))
        elseif at == "righthand" or at == "lefthand" then
            local side = if at == "righthand" then 1 else -1
            return volume(at, Vector3.new(0.6, tall, 0.2), Vector3.new(side * (size.X / 2 + 0.2), 0, behind))
        elseif at == "rise" then
            return volume("rise", Vector3.new(size.X + 1.2, 0.4, 0.2), Vector3.new(0, -half + 0.4, behind))
        elseif at == "fall" then
            return volume("fall", Vector3.new(size.X + 1.6, 0.4, 0.2), Vector3.new(0, half + 1.2, behind))
        elseif at == "righthand-point" or at == "lefthand-point" then
            local side = if at == "righthand-point" then 1 else -1
            return spot(at, Vector3.new(side * (size.X / 2 + 0.3), -size.Y * 0.15, 0))
        elseif at == "glow" then
            return spot("glow", Vector3.new(0, 0, behind + 0.2))
        end
        return nil
    end
    return function(layer)
        local at = layer.at
        if rig.card then
            if at == "eyes" then
                return -- the picture has its own
            end
            local placed = { onCard(at, layer) }
            if #placed > 0 then
                return table.unpack(placed)
            end
        end
        if at == "body" then
            return volume("body", Vector3.new(math.min(size.X * 1.1, 3.6), tall, size.Z * 1.5), Vector3.zero)
        elseif at == "limbs" then
            return volume("limbs", Vector3.new(size.X * 0.9, tall * 0.85, size.Z), Vector3.zero)
        elseif at == "righthand" or at == "lefthand" then
            -- The character's own right is +X here, since it looks toward -Z.
            local side = if at == "righthand" then 1 else -1
            return volume(at, Vector3.new(size.X * 0.55, tall, size.Z * 1.3), Vector3.new(side * size.X * 0.55, 0, 0))
        elseif at == "rise" then
            return volume(
                "rise",
                Vector3.new(math.min(size.X * 1.2, 3.2), 0.4, size.Z * 1.6),
                Vector3.new(0, -half + 0.4, 0)
            )
        elseif at == "fall" then
            return volume("fall", Vector3.new(size.X * 1.8, 0.4, size.Z * 2), Vector3.new(0, half + 1.6, 0))
        elseif at == "feet" then
            return spot("feet", Vector3.new(0, -half + 0.15, 0))
        elseif at == "back" then
            if layer.sheet == "kiflame" or layer.sheet == "flame" then
                -- The flame's foot sits at the figure's feet whatever its size.
                local foot = -half + sizeOf(layer) * 0.42
                if rig.card then
                    -- Two licks, one higher, so the fire stands past the card's top.
                    return spot("back" .. layer.size, Vector3.new(0, foot + 0.3, 0.3)),
                        spot("backhigh" .. layer.size, Vector3.new(0, foot + 2, 0.45))
                end
                return spot("back" .. layer.size, Vector3.new(0, foot, 0.3))
            end
            return spot("back", Vector3.new(0, 0.2, 0.4))
        elseif at == "arc" then
            -- A band arched behind the shoulders, billowing (Gear 5's cloud robe).
            if not made.arc then
                made.arc = {}
                local homes = {}
                local reach = if rig.card then size.X / 2 + 0.4 else math.min(3, size.X * 0.85)
                for index = 1, 9 do
                    local t = (index - 1) / 8
                    local up = size.Y * 0.02 + math.sin(math.pi * t) * (half + if rig.card then 0.7 else 0.2)
                    homes[index] = Vector3.new((t - 0.5) * 2 * reach, up, 0.8)
                    made.arc[index] = point(root, homes[index], "Vfx_arc")
                end
                table.insert(rig.motion, function(now)
                    if Kit.still then
                        return
                    end
                    for index, knot in made.arc do
                        knot.Position = homes[index] + Vector3.new(0, math.sin(now * 2.2 + index * 0.7) * 0.35, 0)
                    end
                end)
            end
            return table.unpack(made.arc)
        elseif at == "front" then
            return spot("front", Vector3.new(0, 0.6, -size.Z / 2 - 1.1))
        elseif at == "head" then
            return spot("head", Vector3.new(0, half + 0.5, 0))
        elseif at == "eyes" then
            -- The real face where the figure has one: its box also holds tall hair and raised arms.
            return spot("eyes", rig.face or Vector3.new(0, half - 0.75, -size.Z / 2 - 0.2))
        elseif at == "righthand-point" or at == "lefthand-point" then
            local side = if at == "righthand-point" then 1 else -1
            return spot(at, Vector3.new(side * size.X * 0.55, -size.Y * 0.05, -size.Z / 2 - 0.3))
        end
        return spot("glow", Vector3.zero)
    end
end

local function beam(parent, a0, a1, color, opts)
    local item = Instance.new("Beam")
    item.Name = opts.name or "VfxBeam"
    item.Attachment0, item.Attachment1 = a0, a1
    item.Color = ColorSequence.new(color)
    item.Texture = if opts.solid then "" else image(opts.texture or "shaft")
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
    local r = if rig.card then size.X / 2 + 0.9 else math.min(2.2, math.max(size.X, size.Z) * 0.7)
    local colors = palette(spec.c)
    for side = -1, if spec.one then -1 else 1, 2 do
        local shift = spec.shift or 0
        local low = point(spin, Vector3.new(side * r, -size.Y / 2 + shift, 0))
        local high = point(spin, Vector3.new(-side * r * 0.6, size.Y / 2 + 0.3 + shift, 0))
        beam(spin, low, high, colorOf(rig.recipe, colors[side < 0 and 1 or 2] or colors[1]), {
            texture = spec.texture or "shaft",
            solid = spec.solid,
            fade = if spec.solid then curve({ { 0, 1 }, { 0.2, 0.45 }, { 0.8, 0.45 }, { 1, 1 } }) else nil,
            wrap = spec.texture == "flow" and 4 or nil,
            flow = spec.flow,
            width = spec.width or 0.8,
            width1 = spec.width1 or (spec.width or 0.8) * 0.5,
            glow = spec.glow,
            curve0 = side * r * 1.5,
            curve1 = -side * r * 1.5,
            segments = 18,
        })
    end
    local speed = spec.turn or 1.6
    table.insert(rig.motion, function(now)
        if rig.card then
            local sway = if Kit.still then 0 else math.sin(now * speed) * 0.35
            spin.CFrame = rig.base * CFrame.new(0, 0, 0.9) * CFrame.Angles(0, 0, sway)
        else
            spin.CFrame = rig.base * CFrame.Angles(0, now * speed, 0)
        end
    end)
end

-- Tails of power fanned behind, waving.
function BEAMS.tails(rig, spec)
    local sway = math.pi * 2 / (spec.period or 2.9)
    local size = rig.size
    local root = rig.root
    local base = point(root, Vector3.new(0, -size.Y * 0.2, 0.7), "VfxTailBase")
    local count = spec.n or 5
    local tips = {}
    for index = 1, count do
        local angle = math.rad(-80 + 160 * (index - 0.5) / count)
        local reach = math.min(3.4, size.Y * (0.95 + 0.15 * (index % 2)))
        local at = Vector3.new(math.sin(angle) * reach, math.cos(angle) * reach - size.Y * 0.15, 1.4)
        local tip = point(root, at, "VfxTail")
        if spec.core then
            beam(root, base, tip, colorOf(rig.recipe, spec.core), {
                width = (spec.width or 0.4) * 0.35,
                width1 = (spec.width1 or 1.5) * 0.35,
                curve0 = math.sin(angle) * 1.5,
                curve1 = -math.sin(angle) * 2,
                glow = 0.5,
                z = 0.3,
            })
        end
        beam(root, base, tip, colorOf(rig.recipe, spec.c or "a"), {
            texture = spec.texture or "wisp",
            solid = spec.solid,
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
            local side = math.sin(now * sway + entry.phase) * 0.6
            entry.tip.Position = entry.at + Vector3.new(side, math.sin(now * sway * 0.7 + entry.phase) * 0.35, 0)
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
    local hand = Vector3.new(size.X * 0.55, -size.Y * 0.05, -size.Z / 2 - 0.3)
    table.insert(rig.motion, function(now)
        if now < nextAt then
            return
        end
        nextAt = now + (if Kit.still then 0.5 else 0.08)
        for index, bolt in bolts do
            if rig.card and spec.from ~= "hand" then
                local side = if math.random() < 0.5 then -1 else 1
                local from, to
                if index % 4 == 0 then
                    from = Vector3.new(any(-0.4, 0.4) * size.X, size.Y / 2 - 0.3, 0.35)
                    to = from + Vector3.new(any(-0.8, 0.8), any(0.6, 1.3), 0)
                else
                    from = Vector3.new(side * size.X * 0.48, any(-0.42, 0.42) * size.Y, 0.35)
                    to = from + Vector3.new(side * any(1.2, 2), any(-1.2, 1.2), 0)
                end
                bolt.a.Position, bolt.b.Position = from, to
            elseif spec.from == "hand" then
                bolt.a.Position = hand
                local angle = any(0, math.pi * 2)
                local out = any(1.2, size.Y * 0.8)
                bolt.b.Position = hand
                    + Vector3.new(math.clamp(math.cos(angle) * out, -2.4, 2.4), math.sin(angle) * out, any(-0.8, 0.8))
            elseif spec.hug or index % 3 == 0 then
                bolt.a.Position, bolt.b.Position = onBody(), onBody()
            else
                bolt.a.Position = onBody()
                local angle = any(0, math.pi * 2)
                local out = any(1.6, 3.2)
                bolt.b.Position = Vector3.new(math.cos(angle) * out, -size.Y / 2 + 0.2, math.sin(angle) * out)
            end
            local on = math.random() > 0.2
            bolt.outer.Enabled = on
            if bolt.inner then
                bolt.inner.Enabled = on
            end
            local bend = if rig.card then 0.4 else 1.4
            bolt.outer.CurveSize0 = any(-bend, bend)
            bolt.outer.CurveSize1 = any(-bend, bend)
            if bolt.inner then
                bolt.inner.CurveSize0, bolt.inner.CurveSize1 = bolt.outer.CurveSize0, bolt.outer.CurveSize1
            end
        end
    end)
end

-- Thick cuts flashing across the figure all at once, gone as fast as they came.
function BEAMS.cuts(rig, spec)
    local size = rig.size
    local root = rig.root
    local core = colorOf(rig.recipe, spec.c or "w")
    local edge = colorOf(rig.recipe, spec.edge or "a")
    local cuts = {}
    for index = 1, spec.n or 5 do
        local a = point(root, Vector3.zero, "VfxCutA")
        local b = point(root, Vector3.zero, "VfxCutB")
        local taper = curve({ { 0, 1 }, { 0.15, 0 }, { 0.85, 0 }, { 1, 1 } })
        cuts[index] = {
            a = a,
            b = b,
            beams = {
                beam(root, a, b, edge, { solid = true, width = 0.55, segments = 2, glow = 0.3, fade = taper }),
                beam(root, a, b, core, { solid = true, width = 0.2, segments = 2, glow = 1, fade = taper, z = 0.3 }),
            },
        }
    end
    local every = spec.every or 0.8
    local last = -1
    table.insert(rig.motion, function(now)
        local beat = math.floor(now / every)
        local shown = now % every < (if Kit.still then 0.3 else 0.14)
        if shown and beat ~= last then
            last = beat
            for _, cut in cuts do
                local centre = Vector3.new(
                    (math.random() - 0.5) * size.X * 0.9,
                    (math.random() - 0.45) * size.Y * 0.8,
                    -size.Z / 2 - 0.4
                )
                local angle = math.random() * math.pi
                local half = 1.2 + math.random() * 1.2
                local along = Vector3.new(math.cos(angle) * half, math.sin(angle) * half, 0)
                cut.a.Position, cut.b.Position = centre - along, centre + along
            end
        end
        for _, cut in cuts do
            for _, item in cut.beams do
                item.Enabled = shown
            end
        end
    end)
end

-- Two thick ribbons of fire behind the figure, crossing from its feet to over its head.
function BEAMS.pillar(rig, spec)
    local size = rig.size
    local root = rig.root
    local half = size.Y / 2
    local colors = palette(spec.c)
    local ribbons = {}
    for index, side in { -1, 1 } do
        local low = point(root, Vector3.new(side * 0.8, -half + 0.1, 0.9), "VfxPillarLow")
        local high = point(root, Vector3.new(-side * 0.8, half + 1.4, 0.9), "VfxPillarHigh")
        ribbons[index] = beam(root, low, high, colorOf(rig.recipe, colors[index] or colors[1]), {
            texture = "flow",
            wrap = 4,
            flow = spec.flow,
            width = spec.width or 2,
            width1 = 0.6,
            segments = 20,
            glow = 0.45,
            fade = curve({ { 0, 0.1 }, { 0.8, 0.1 }, { 1, 1 } }),
        })
    end
    table.insert(rig.motion, function(now)
        local bow = if Kit.still then 2.4 else 2.4 + math.sin(now * 3) * 0.9
        for index, ribbon in ribbons do
            local side = if index == 1 then -1 else 1
            ribbon.CurveSize0, ribbon.CurveSize1 = side * bow, -side * bow
        end
    end)
end

-- Two spheres drawn from the hands into one (Red and Blue into Hollow Purple), then gone.
function BEAMS.merge(rig, spec)
    local size = rig.size
    local root = rig.root
    local every = spec.every or 2
    local function sphere(name, color, at, scale)
        local holder = point(root, at, name)
        local parts = {}
        for _, layer in
            {
                { texture = "disc", size = scale, color = color, glow = 0.4, clear = 0.15 },
                { texture = "mote", size = scale * 0.55, color = WHITE, glow = 1, clear = 0 },
                { texture = "mote", size = scale * 2, color = color, glow = 0.8, clear = 0.45 },
            }
        do
            local item = emitterFor({
                at = "orb",
                texture = layer.texture,
                size = layer.size,
                life = 0.14,
                glow = layer.glow,
                clear = layer.clear,
            }, holder, layer.color, 16)
            table.insert(parts, item)
        end
        return { holder = holder, parts = parts }
    end
    local hands = Vector3.new(size.X * 0.7, -size.Y * 0.05, -size.Z / 2 - 0.4)
    local middle = Vector3.new(0, -size.Y * 0.02, -size.Z / 2 - 0.9)
    local small, big = 0.8, 1.8
    if rig.card then
        -- Beside the card, joining low on it, a third of its width.
        hands = Vector3.new(size.X / 2 + 0.4, -size.Y * 0.28, -0.3)
        middle = Vector3.new(0, -size.Y * 0.28, -size.Z / 2 - 0.4)
        small, big = 0.5, size.X / 3
    end
    local red = sphere("VfxMergeRed", colorOf(rig.recipe, spec.b or "b"), hands, small)
    local blue = sphere("VfxMergeBlue", colorOf(rig.recipe, spec.a or "a"), hands * Vector3.new(-1, 1, 1), small)
    local purple = sphere("VfxMergePurple", colorOf(rig.recipe, spec.c or { 165, 70, 255 }), middle, big)
    local function show(ball, on)
        for _, item in ball.parts do
            item.Enabled = on
        end
    end
    table.insert(rig.motion, function(now)
        local t = now % every
        local coming = t < every * 0.45
        local whole = t >= every * 0.45 and t < every * 0.9
        show(red, coming)
        show(blue, coming)
        show(purple, whole)
        if coming then
            local k = (t / (every * 0.45)) ^ 2
            red.holder.Position = hands:Lerp(middle, k)
            blue.holder.Position = (hands * Vector3.new(-1, 1, 1)):Lerp(middle, k)
        end
    end)
    return 6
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
                curve0 = side * reach * 1.1,
                curve1 = -side * reach * 0.8,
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
    -- A handful of orbs: thinned with the rest, their short-lived particles would flicker out.
    local steady = math.max(rate, 1)
    local ring = block(Vector3.new(0.2, 0.2, 0.2), rig.base)
    table.insert(rig.parts, ring)
    local count = spec.n or 2
    local radius = spec.radius or 2.6
    local colors = palette(spec.c)
    local orb = spec.orb or 0.8
    local sides = rig.card and (spec.tex == "sphere" or spec.tex == "orb")
    if sides then
        orb *= 0.6
    end
    local balls, pulls = {}, {}
    for index = 1, count do
        local color = colorOf(rig.recipe, colors[(index - 1) % #colors + 1])
        local angle = (index - 1) / count * math.pi * 2
        local at = Vector3.new(math.cos(angle) * radius, 0, math.sin(angle) * radius)
        if spec.behind then
            local arc = math.rad(-115 + 230 * (index - 0.5) / count)
            at = Vector3.new(math.sin(arc) * radius, math.cos(arc) * radius * 0.85, 0.9)
            if rig.card then
                arc = math.rad(-130 + 260 * (index - 0.5) / count)
                at = Vector3.new(
                    math.sin(arc) * (rig.size.X / 2 + orb * 0.6),
                    math.cos(arc) * (rig.size.Y / 2 + orb * 0.3),
                    0.5
                )
            end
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
        elseif spec.tex == "sphere" then
            layer.texture, layer.glow, layer.clear = "disc", 0.4, 0.1
        else
            layer.texture = spec.tex or "mote"
            if spec.tex == "shard" or spec.tex == "leaf" or spec.tex == "petal" or spec.tex == "rock" then
                layer.turn = 120
            end
            if spec.tex == "rock" then
                layer.glow = 0
            end
        end
        if spec.rim then
            emitterFor(
                { at = "orb", texture = "disc", size = orb * 1.35, life = 0.16, glow = 0.7, clear = 0.1 },
                holder,
                colorOf(rig.recipe, spec.rim),
                14 * steady
            )
            layer.z = 0.3
        end
        emitterFor(layer, holder, color, 14 * steady)
        if spec.tex == "sphere" then
            emitterFor(
                { at = "orb", texture = "mote", size = orb * 0.55, life = 0.16, glow = 1, clear = 0, z = 0.3 },
                holder,
                WHITE,
                14 * steady
            )
            emitterFor(
                { at = "orb", texture = "mote", size = orb * 2.1, life = 0.16, glow = 0.8, clear = 0.45 },
                holder,
                color,
                10 * steady
            )
        end
        if spec.pull then
            -- Thin streaks sucked into the sphere.
            for _ = 1, 4 do
                local out = point(ring, at, "VfxPullFrom")
                local thread = beam(ring, out, holder, color, {
                    width = 0.02,
                    width1 = 0.18,
                    segments = 2,
                    glow = 0.9,
                    fade = curve({ { 0, 1 }, { 1, 0.15 } }),
                })
                table.insert(pulls, { from = out, to = holder, thread = thread, reach = orb * 1.8 })
            end
        end
        if spec.rings then
            emitterFor(
                { at = "orb", texture = "rings", size = orb * 2.2, life = 0.6, clear = 0.45, glow = 0.8 },
                holder,
                color,
                3 * steady
            )
        end
        if not spec.behind and not spec.dark and spec.tex ~= "rock" and not spec.pull then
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
    local nextPull = 0
    table.insert(rig.motion, function(now)
        local turn = if Kit.still then 0 else now * speed
        if now >= nextPull then
            nextPull = now + 0.09
            for _, pull in pulls do
                local angle = math.random() * math.pi * 2
                local offset = Vector3.new(math.cos(angle), math.sin(angle), math.random() - 0.5) * pull.reach
                pull.from.Position = pull.to.Position + offset
            end
        end
        if sides then
            -- Left and right of the card, bobbing, never across it.
            ring.CFrame = rig.base
            for index, holder in balls do
                local side = if index % 2 == 1 then -1 else 1
                local bob = if Kit.still then 0 else math.sin(now * speed + index * math.pi)
                holder.Position = Vector3.new(side * (rig.size.X / 2 + orb * 0.6 + 0.3), bob * rig.size.Y * 0.28, -0.2)
            end
        elseif rig.card and not spec.behind then
            -- An upright ring behind the card.
            ring.CFrame = rig.base
            for index, holder in balls do
                local angle = turn + index / count * math.pi * 2
                holder.Position =
                    Vector3.new(math.cos(angle) * (rig.size.X / 2 + 0.7), math.sin(angle) * (rig.size.Y / 2 + 0.3), 0.5)
            end
        elseif spec.behind then
            -- A slow turn of the arc behind the back.
            ring.CFrame = rig.base
                * CFrame.new(0, math.sin(now * 1.3) * 0.25, 0)
                * CFrame.Angles(0, 0, if Kit.still then 0 else math.sin(now * speed) * 0.35)
        else
            ring.CFrame = rig.base
                * CFrame.new(0, lift + math.sin(now * 1.7) * 0.3, 0)
                * CFrame.Angles(0, turn, math.rad(14))
        end
    end)
    return count * 2
end

--[[ `recipe` from AuraWords.compose (or a game's own table), `frame` the figure's middle facing where it looks, `size`
     its box. Emitter rates follow the device's count; the live total is held in the particle
     budget until destroy(). ]]
--[[ `figure` (optional): { face = where the eyes are, in `frame`'s space; card = true for a card
     standee, which gets no eye glows and keeps "limbs" shapes to its edges, off the art }. ]]
function Kit.build(recipe, frame, size, figure)
    local rig = { recipe = recipe, base = frame, size = size, parts = {}, motion = {}, emitters = {} }
    rig.face, rig.card = figure and figure.face, figure and figure.card
    rig.root = block(Vector3.new(0.2, 0.2, 0.2), frame)
    table.insert(rig.parts, rig.root)
    local where = places(rig)
    local rate = Kit.rate * (recipe.scale or 1)
    local live = 0
    for _, layer in recipe.layers do
        local spots = { where(layer) }
        if layer.at == "hands" then
            spots = { where({ at = "righthand-point" }), where({ at = "lefthand-point" }) }
        end
        local each = layer.rate * rate / #spots
        -- The flame behind is the aura's body: never so few licks that it blinks out.
        if layer.sheet == "kiflame" and layer.at == "back" then
            each = math.max(each, 2 / layer.life)
        end
        for _, spot in spots do
            local item = emitterFor(layer, spot, colorOf(recipe, layer.c), each, rig.card)
            if item then
                table.insert(rig.emitters, item)
                live += each * layer.life
            end
        end
    end
    local beams = recipe.beams
    for _, spec in if beams and beams.kind then { beams } else beams or {} do
        if BEAMS[spec.kind] then
            live += BEAMS[spec.kind](rig, spec) or 0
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
