--[[ AURA FROM WORDS: a sentence in, a particle-aura recipe out (the layer format of AuraKit).
     Game-agnostic: no game services, no asset ids. Shapes name textures ("flame", "bolt",
     "kiflame", "orb", ...) that a kit looks up in its own texture table.

       AuraWords.compose("a calm silver flame with a violet rim, stardust drifting up", level)
           -> { a = rgb, b = rgb, layers = {...}, beams = {...}, orbit = {...}, heard = {...} }

     How a sentence is read (workflow: open-ro/playbook/workflows/46-character-auras.md):
       1. Split into clauses at punctuation, "with", "while", "as" and "and".
       2. Per clause: COLOURS (with dark/pale/bright), SHAPES (what the power is), MOTIONS (how it
          moves), TEMPO (calm or fierce), SIZE (huge or faint), PLACE (hands, feet, behind, eyes).
       3. A colour with no shape waits for the next clause; "rim"/"edge"/"core" colour accents the
          shape before it; a shape with no colour takes its natural one, else the sentence's first.
     `heard` lists what each clause became, so a wrong reading is seen at once. ]]
local AuraWords = {}

AuraWords.colours = {
    red = { 230, 40, 40 },
    crimson = { 200, 20, 50 },
    scarlet = { 255, 50, 30 },
    orange = { 255, 130, 30 },
    amber = { 255, 170, 40 },
    gold = { 255, 200, 40 },
    golden = { 255, 200, 40 },
    yellow = { 255, 228, 60 },
    lime = { 150, 255, 60 },
    green = { 50, 220, 90 },
    emerald = { 20, 190, 110 },
    jade = { 80, 200, 140 },
    teal = { 40, 200, 180 },
    cyan = { 80, 230, 255 },
    aqua = { 80, 230, 230 },
    blue = { 50, 110, 255 },
    azure = { 70, 160, 255 },
    navy = { 30, 50, 140 },
    indigo = { 90, 60, 220 },
    purple = { 150, 60, 220 },
    violet = { 140, 90, 255 },
    lavender = { 190, 160, 255 },
    magenta = { 230, 40, 200 },
    pink = { 255, 110, 180 },
    rose = { 255, 80, 140 },
    white = { 250, 250, 255 },
    silver = { 215, 225, 245 },
    grey = { 140, 140, 150 },
    gray = { 140, 140, 150 },
    black = { 20, 14, 24 },
    brown = { 140, 100, 70 },
    tan = { 205, 170, 110 },
    bronze = { 190, 130, 70 },
}
local SHADE = { dark = -0.4, deep = -0.25, pale = 0.5, soft = 0.35, bright = 0.2, blazing = 0.15, neon = 0.1 }
local TEMPO = {
    calm = 0.65,
    slow = 0.65,
    slowly = 0.65,
    gentle = 0.7,
    gently = 0.7,
    serene = 0.6,
    quiet = 0.7,
    fierce = 1.4,
    fiercely = 1.4,
    violent = 1.5,
    violently = 1.5,
    fast = 1.4,
    wild = 1.4,
    wildly = 1.4,
    raging = 1.5,
    intense = 1.35,
    furious = 1.5,
    rapid = 1.45,
    roaring = 1.35,
    roar = 1.35,
    roars = 1.35,
}
local SIZE = {
    huge = 1.35,
    towering = 1.4,
    giant = 1.4,
    massive = 1.35,
    enormous = 1.4,
    tall = 1.2,
    big = 1.2,
    small = 0.75,
    faint = 0.75,
    subtle = 0.75,
    thin = 0.75,
    tiny = 0.65,
    little = 0.8,
}
local PLACE = {
    hand = "hands",
    hands = "hands",
    fist = "hands",
    fists = "hands",
    arm = "hands",
    arms = "hands",
    feet = "feet",
    foot = "feet",
    ground = "feet",
    floor = "feet",
    legs = "feet",
    behind = "back",
    back = "back",
    above = "head",
    overhead = "head",
    head = "head",
    eye = "eyes",
    eyes = "eyes",
}
-- Motions change how a shape lives.
local MOTION = {
    lick = "rise",
    licks = "rise",
    licking = "rise",
    rise = "rise",
    rises = "rise",
    rising = "rise",
    lift = "rise",
    lifts = "rise",
    lifting = "rise",
    fall = "fall",
    falls = "fall",
    falling = "fall",
    raining = "fall",
    rain = "fall",
    drip = "fall",
    orbit = "orbit",
    orbits = "orbit",
    orbiting = "orbit",
    circle = "orbit",
    circles = "orbit",
    circling = "orbit",
    swirl = "orbit",
    swirls = "orbit",
    swirling = "orbit",
    spin = "orbit",
    spins = "orbit",
    spinning = "orbit",
    whirl = "orbit",
    whirling = "orbit",
    revolving = "orbit",
    spiral = "spiral",
    spirals = "spiral",
    spiralling = "spiral",
    spiraling = "spiral",
    coil = "spiral",
    coils = "spiral",
    coiling = "spiral",
    wrap = "spiral",
    wraps = "spiral",
    wrapping = "spiral",
    twist = "spiral",
    twisting = "spiral",
    winds = "spiral",
    crackle = "crackle",
    crackles = "crackle",
    crackling = "crackle",
    snap = "crackle",
    snapping = "crackle",
    jagged = "crackle",
    drift = "drift",
    drifts = "drift",
    drifting = "drift",
    float = "drift",
    floats = "drift",
    floating = "drift",
    pulse = "pulse",
    pulses = "pulse",
    pulsing = "pulse",
    ripple = "pulse",
    ripples = "pulse",
    rippling = "pulse",
}

--[[ SHAPES. Each has the words that mean it, its natural colour (nil: take the sentence's), and
     build(c, accent, say): the layers, beams and circling things, in AuraKit's format. `say` holds
     { tempo, size, place, motion } for the clause. ]]
local shapes = {}

local function L(at, what, c, rate, life, size, more)
    local layer = { at = at, c = c, rate = rate, life = life, size = size }
    if string.sub(what, 1, 1) == "*" then
        layer.sheet = string.sub(what, 2)
    else
        layer.texture = what
    end
    for key, value in more or {} do
        layer[key] = value
    end
    return layer
end

local function shape(name, words, natural, build)
    shapes[name] = { words = string.split(words, " "), natural = natural, build = build }
end

local function lighter(c, amount)
    local out = {}
    for i = 1, 3 do
        out[i] = math.floor(if amount >= 0 then c[i] + (255 - c[i]) * amount else c[i] * (1 + amount))
    end
    return out
end

shape("flame", "flame flames fire fiery blaze burning burns ember embers", { 255, 110, 30 }, function(c, accent)
    return {
        L("rise", "*flame", c, 6, 0.8, 3.4, { speed = 2.2, z = -1.1, glow = 0.55 }),
        L("rise", "*flame", accent, 3, 0.7, 2.6, { speed = 2.8, z = -0.6, glow = 0.8 }),
        L("rise", "mote", accent, 4, 1.1, 0.32, { speed = 3, lift = 1 }),
        L("feet", "*ring", c, 0.8, 1.25, 6.5, { glow = 0.35 }),
    }
end)
shape("shell", "aura ki chakra power energy flare powerup", nil, function(c, accent)
    return {
        L("back", "*kiflame", c, 7, 0.45, 6.4, { z = -1.1, clear = 0.2, glow = 0.6 }),
        L("back", "*kiflame", accent, 3, 0.55, 7.6, { z = -1.1, layer = "glow", clear = 0.35 }),
        L("rise", "spark", accent, 6, 0.45, 0.75, { speed = 10, glow = 1 }),
        L("feet", "*ring", c, 1.3, 0.6, 7.2),
        L("glow", "mote", c, 2, 1, 6.5, { clear = 0.6 }),
    }
end)
shape(
    "lightning",
    "lightning electric electricity thunder arcs arc bolts bolt",
    { 130, 180, 255 },
    function(c, accent, say)
        local hands = say.place == "hands"
        return {
            L("limbs", "*bolt", c, 7, 0.15, hands and 1.6 or 2.3, { glow = 0.8, z = 0.8 }),
            L("limbs", "*bolt", accent, 3, 0.11, 1.5, { glow = 1, z = 1 }),
            L("body", "spark", accent, 5, 0.3, 0.55, { speed = 8, spread = 180, drag = 5, glow = 1 }),
        }, { kind = "zaps", c = c, n = 3, core = true }
    end
)
shape(
    "ribbons",
    "water wave waves stream streams river ribbon ribbons flow flows flowing liquid",
    { 50, 150, 255 },
    function(c, accent)
        return {
            L("rise", "drop", c, 4, 0.9, 0.42, { speed = 3.5, lift = -8, spread = 25, glow = 0.4 }),
            L("feet", "*ring", c, 1.3, 1.3, 6.8, { glow = 0.5 }),
            L("body", "mote", accent, 3, 1.1, 0.26, { speed = 0.8 }),
        }, { kind = "spiral", c = c, texture = "flow", flow = 1.8, width = 1.4 }
    end
)
shape("sand", "sand dust dunes", { 205, 170, 110 }, function(c, accent)
    return {
        L("feet", "mote", c, 9, 0.9, 0.24, { speed = 3, spread = 180, drag = 2, glow = 0.3 }),
        L("feet", "*puff", c, 1.6, 1.2, 3, { clear = 0.5, glow = 0.05 }),
        L("feet", "swirl", accent, 0.8, 1.5, 7, { turn = 140, glow = 0.3 }),
    }, { kind = "spiral", c = c, texture = "flow", flow = 2.4, width = 1, glow = 0.15 }
end)
shape("debris", "rocks rock stones stone rubble debris pebbles boulders", { 120, 105, 92 }, function(c, _, say)
    local circling = say.motion.orbit
    return {
        L("rise", "rock", c, 1.8, 1.2, 0.5, { speed = 1.8, lift = -1, spread = 35, turn = 90, glow = 0 }),
        L("feet", "*puff", lighter(c, 0.3), 1, 1, 2.6, { clear = 0.6, glow = 0 }),
        L("feet", "*crack", c, 0.6, 1.2, 5.5, { glow = 0 }),
    },
        nil,
        circling and { n = 10, radius = 2.6, speed = 2.1, c = c, tex = "rock", orb = 0.55, lift = -0.4 } or nil
end)
shape("wind", "wind gust tornado whirlwind air breeze gale", { 215, 240, 255 }, function(c, accent)
    return {
        L("body", "*slash", c, 2.4, 0.3, 4.4, { turn = 300, glow = 0.35, clear = 0.25 }),
        L("feet", "swirl", c, 0.9, 1.4, 6.8, { turn = 160, glow = 0.45 }),
        L("body", "wisp", accent, 2.5, 0.7, 1.8, { speed = 2.5, spread = 180, drag = 2, turn = 120 }),
    }, { kind = "spiral", c = c, texture = "wisp", flow = 3, width = 1.1, turn = 4 }
end)
shape("shadow", "shadow shadows darkness dark cursed void", { 90, 30, 140 }, function(c, accent)
    return {
        L("feet", "*puff", lighter(c, -0.8), 2.6, 1.3, 3.2, { glow = 0, clear = 0.2 }),
        L("rise", "*flame", lighter(c, -0.8), 4, 1, 3.2, { speed = 1.2, z = -1, glow = 0 }),
        L("rise", "*flame", c, 2.6, 0.9, 2.8, { speed = 1.6, z = -0.7, glow = 0.35 }),
        L("body", "wisp", accent, 2, 1.1, 1.8, { speed = 1, lift = 1.2, spread = 40 }),
    }, { kind = "spiral", c = c, texture = "wisp", flow = 1.2, width = 1.4, glow = 0.3 }
end)
shape(
    "spirit",
    "ghost ghosts ghostly spirit spirits soul souls wisp wisps phantom spectral",
    { 160, 220, 255 },
    function(c, accent)
        return {
            L("rise", "*flame", c, 3, 1.1, 2.8, { speed = 1.2, glow = 0.7, z = -0.8, clear = 0.25 }),
            L("body", "wisp", accent, 3, 1.3, 2.4, { speed = 0.9, lift = 0.8, turn = 40, clear = 0.2 }),
        }, { kind = "spiral", c = accent, texture = "wisp", flow = 0.9, width = 1.5 }
    end
)
shape("smoke", "smoke steam vapour vapor mist fog cloud clouds", { 225, 225, 235 }, function(c)
    return {
        L("rise", "*puff", c, 3.5, 1.8, 2.4, { speed = 1.2, clear = 0.35, glow = 0.1, z = -0.6 }),
        L("body", "wisp", c, 2.5, 1.4, 2.6, { speed = 0.8, lift = 1.2, turn = 30, clear = 0.3 }),
        L("feet", "*puff", c, 1.2, 1.6, 3.2, { clear = 0.45, glow = 0.1 }),
    }
end)
shape("orbs", "orb orbs sphere spheres ball balls", nil, function(c, accent, say)
    local at = say.place == "hands" and "hands" or nil
    if at then
        return {
            L("front", "*orb", c, 3, 0.45, 1.8, { glow = 0.7 }),
            L("front", "rings", accent, 1.2, 0.8, 3.4, { glow = 0.8 }),
        }
    end
    return { L("body", "mote", accent, 4, 1.1, 0.28, { speed = 1 }) },
        nil,
        { n = 3, radius = 2.6, speed = 2.6, c = { c, accent }, tex = "orb", orb = 1, rings = true }
end)
shape("rings", "ring rings ripple ripples shockwave shockwaves pulse pulses distortion", nil, function(c, _, say)
    if say.place == "hands" then
        return { L("hands", "rings", c, 3, 0.6, 2.6, { clear = 0.15, glow = 0.8 }) }
    end
    return {
        L("feet", "rings", c, 1.6, 0.8, 6.5, { flat = true, glow = 0.7 }),
        L("back", "rings", c, 1, 1.2, 6, { clear = 0.4, z = -1.1, glow = 0.7 }),
    }
end)
shape("slashes", "slash slashes blade blades sword swords claws slicing", { 230, 235, 255 }, function(c, accent)
    return {
        L("body", "*slash", c, 2.6, 0.22, 4.8, { turn = 90, glow = 0.6 }),
        L("body", "mote", accent, 2, 0.5, 0.42),
        L("feet", "*crack", c, 0.6, 1.2, 5.5),
    }
end)
shape("cuts", "cleave cuts razor", { 255, 255, 255 }, function(c)
    return { L("feet", "*ring", c, 0.8, 1.2, 6) }, { kind = "cuts", c = "w", edge = lighter(c, -0.8), n = 5 }
end)
shape("tails", "tail tails tentacle tentacles tendrils kagune", { 200, 30, 50 }, function(c, _, say)
    local count = say.many and 9 or 5
    return { L("body", "spark", c, 3, 0.3, 0.45, { speed = 4, spread = 180, drag = 4 }) }, {
        kind = "tails",
        n = count,
        c = c,
        texture = "flow",
        width = 0.9,
        width1 = 0.2,
        glow = 0.4,
    }
end)
shape("ribs", "ribs ribcage skeleton susanoo", { 140, 90, 255 }, function(c)
    return { L("feet", "*ring", c, 1, 1.2, 7, { glow = 0.5 }) }, { kind = "ribs", c = c, n = 4 }
end)
shape("threads", "thread threads string strings web webs webbing", { 240, 240, 255 }, function(c)
    return { L("body", "mote", c, 2.4, 0.6, 0.36) }, { kind = "web", c = c, n = 7 }
end)
shape(
    "light",
    "light rays holy divine radiant radiance halo sunlight glow telekinetic psychic",
    { 255, 235, 150 },
    function(c, _, say)
        local coiling = say.motion.spiral or say.motion.orbit
        local layers = {
            L("rise", "mote", c, 6, 1.3, 0.28, { speed = 1.5 }),
            L("feet", "*ring", c, 0.8, 1.25, 6, { glow = 0.6 }),
        }
        if not coiling then
            table.insert(layers, L("glow", "mote", c, 2, 1, 6, { clear = 0.55 }))
        end
        if say.rays then
            table.insert(layers, L("back", "rays", c, 0.6, 2.4, 7, { turn = 16, clear = 0.55 }))
        end
        if say.halo then
            table.insert(layers, L("head", "*ring", c, 1.2, 1, 2.4, { flat = true, glow = 0.8 }))
        end
        -- Two sets of coils turning against each other, so it reads as wound round, not two arcs.
        local beams = coiling
                and {
                    { kind = "spiral", c = c, texture = "wisp", flow = 1.6, width = 1.3 },
                    { kind = "spiral", c = c, texture = "wisp", flow = 2.2, width = 0.8, shift = 0.7, turn = -1.2 },
                }
            or nil
        return layers, beams
    end
)
shape("cosmic", "stars star cosmic galaxy space nebula universe", { 110, 80, 220 }, function(c, accent)
    return {
        L("body", "mote", { 255, 255, 255 }, 3.5, 0.8, 0.32),
        L("back", "*puff", c, 1.2, 2, 4.2, { clear = 0.5, z = -1.1, glow = 0.35 }),
        L("feet", "swirl", c, 0.7, 1.8, 6.5, { turn = 50, glow = 0.6 }),
    },
        nil,
        { n = 3, radius = 2.8, speed = 1.4, c = accent, tex = "orb", orb = 0.7 }
end)
shape("frost", "ice icy frost frozen snow snowflakes crystals shards cold", { 140, 215, 255 }, function(c)
    return {
        L("feet", "*puff", { 255, 255, 255 }, 2.2, 1.8, 3, { clear = 0.55, glow = 0.15 }),
        L("fall", "flake", { 255, 255, 255 }, 3, 1.8, 0.42, { speed = 1.4, turn = 40, glow = 0.3 }),
        L("feet", "*ring", c, 0.8, 1.25, 6.5, { glow = 0.4 }),
    },
        nil,
        { n = 4, radius = 2.7, speed = 1.4, c = c, tex = "shard", orb = 0.85 }
end)
local function swarm(name, words, natural, texture, size, speed)
    shape(name, words, natural, function(c, _, say)
        local at = say.motion.fall and "fall" or "body"
        local layers = {
            L(
                at,
                texture,
                c,
                4,
                1.6,
                size,
                { speed = 1.6, turn = 180, spread = say.motion.fall and 30 or 180, drag = 1.5, glow = 0.15 }
            ),
            L("feet", "*ring", c, 0.8, 1.25, 6, { glow = 0.3 }),
        }
        local orbit = say.motion.orbit
                and { n = 5, radius = 2.8, speed = speed, c = c, tex = texture, orb = size * 1.6 }
            or nil
        return layers, nil, orbit
    end)
end
swarm("petals", "petals petal blossoms blossom flowers sakura", { 255, 150, 200 }, "petal", 0.42, 2.4)
swarm("leaves", "leaves leaf nature forest", { 80, 180, 60 }, "leaf", 0.45, 2.4)
swarm("feathers", "feathers feather crows crow", { 30, 26, 34 }, "feather", 0.65, 2)
swarm("bats", "bats bat", { 40, 36, 60 }, "bat", 0.8, 4)
shape("bubbles", "bubbles bubble", { 160, 220, 255 }, function(c)
    return {
        L("rise", "bubble", c, 4.5, 1.7, 0.7, { speed = 1.8, spread = 14, glow = 0.45 }),
        L("body", "mote", { 255, 255, 255 }, 1.5, 0.7, 0.34),
        L("feet", "*ring", c, 0.8, 1.25, 6.5, { glow = 0.3 }),
    }
end)
shape("goo", "goo slime venom poison toxic acid ooze", { 110, 210, 60 }, function(c, accent)
    return {
        L("rise", "drop", c, 4.5, 1.1, 0.5, { speed = 2.8, lift = -7, spread = 30, glow = 0.3 }),
        L("feet", "disc", c, 0.8, 1.6, 4.2, { flat = true, clear = 0.4, glow = 0.1 }),
        L("body", "bubble", accent, 1.6, 1.3, 0.45, { speed = 0.8 }),
    }
end)
shape("runes", "rune runes sigil sigils seal spell magic", { 150, 110, 255 }, function(c, accent)
    return {
        L("feet", "rune", c, 0.55, 2.4, 7.2, { turn = 25, flat = true, glow = 0.8 }),
        L("back", "rune", c, 0.45, 2.4, 5.6, { turn = 40, clear = 0.45, z = -1.1 }),
        L("rise", "mote", accent, 4, 1.3, 0.3, { speed = 1.6 }),
    }
end)
shape("pixels", "pixel pixels digital glitch data tech hologram", { 60, 230, 220 }, function(c, accent)
    return {
        L("rise", "pixel", c, 6, 1, 0.26, { speed = 2.4, glow = 0.7 }),
        L("rise", "*ring", accent, 0.9, 1, 4.4, { flat = true, speed = 3, glow = 0.8 }),
        L("body", "pixel", accent, 2, 0.5, 0.4, { glow = 1 }),
    }
end)
shape("glints", "sparkle sparkles glitter stardust twinkles glints sparks shimmer", { 255, 255, 255 }, function(c)
    return { L("body", "mote", c, 3, 0.8, 0.40), L("body", "mote", c, 4, 1.3, 0.22, { speed = 0.7, lift = 0.8 }) }
end)
shape("eyes", "eye eyes", { 255, 60, 60 }, function(c)
    return { L("eyes", "mote", c, 2, 0.55, 0.42) }
end)
shape("blasts", "explosion explosions blast blasts exploding detonations", { 255, 150, 30 }, function(c, accent)
    return {
        L("limbs", "*burst", c, 3, 0.3, 2.8, { glow = 0.8, z = 0.8 }),
        L("body", "*puff", { 60, 50, 50 }, 2, 1.2, 2.2, { clear = 0.35, glow = 0, speed = 1, spread = 60 }),
        L("body", "spark", accent, 8, 0.3, 0.55, { speed = 12, spread = 180, drag = 5, glow = 1 }),
    }
end)

AuraWords.shapes = shapes

local wordShape = {}
for name, entry in shapes do
    for _, word in entry.words do
        wordShape[word] = name
    end
end

local function clauses(text)
    local out = {}
    text = " " .. string.lower(text) .. " "
    text = string.gsub(text, "[%.;:!%?]", ",")
    for _, joiner in { " with ", " while ", " as ", " and ", " then " } do
        text = string.gsub(text, joiner, " , ")
    end
    for _, piece in string.split(text, ",") do
        if string.match(piece, "%a") then
            table.insert(out, piece)
        end
    end
    return out
end

local function hear(clause)
    local found = {
        colours = {},
        accents = {},
        shapes = {},
        motion = {},
        tempo = 1,
        size = 1,
        place = nil,
        many = false,
        halo = false,
        rays = false,
    }
    local shade, pending = 0, {}
    local words = {}
    for word in string.gmatch(clause, "[%a%-]+") do
        table.insert(words, word)
    end
    for index, word in words do
        local parts = string.split(word, "-")
        local mixed, count = { 0, 0, 0 }, 0
        for _, part in parts do
            local colour = AuraWords.colours[part]
            if colour then
                local tinted = lighter(colour, shade)
                for i = 1, 3 do
                    mixed[i] += tinted[i]
                end
                count += 1
            end
        end
        if count > 0 then
            table.insert(
                pending,
                { math.floor(mixed[1] / count), math.floor(mixed[2] / count), math.floor(mixed[3] / count) }
            )
            shade = 0
        end
        for _, part in parts do
            if SHADE[part] and part ~= "dark" then
                shade = SHADE[part]
            elseif part == "dark" and AuraWords.colours[words[index + 1] or ""] then
                shade = SHADE.dark
            end
            if
                wordShape[part]
                and count == 0
                and not (part == "dark" and AuraWords.colours[words[index + 1] or ""])
            then
                table.insert(found.shapes, wordShape[part])
            end
            if part == "rays" then
                found.rays = true
            end
            if part == "halo" then
                found.halo = true
            end
            if MOTION[part] then
                found.motion[MOTION[part]] = true
            end
            found.tempo *= TEMPO[part] or 1
            found.size *= SIZE[part] or 1
            found.place = PLACE[part] or found.place
            if part == "nine" or part == "many" then
                found.many = true
            end
        end
        if
            (word == "rim" or word == "edge" or word == "edges" or word == "core" or word == "heart" or word == "tips")
            and #pending > 0
        then
            table.insert(found.accents, table.remove(pending))
        end
    end
    found.colours = pending
    return found
end

local function has(list, value)
    return table.find(list, value) ~= nil
end

--[[ The recipe for `sentence` at `level` 1..4 (lower levels keep the first shapes' layers only).
     Unknown words are ignored; a sentence with no shape at all gets a glow in its colour. ]]
function AuraWords.compose(sentence, level)
    level = math.clamp(level or 4, 1, 4)
    local plan, waiting = {}, {}
    for _, clause in clauses(sentence) do
        local found = hear(clause)
        if #found.shapes == 0 then
            -- Colours, accents and motions with no shape of their own go to a neighbour.
            local last = plan[#plan]
            if last and (#found.accents > 0 or next(found.motion) or found.halo) then
                for _, colour in found.accents do
                    table.insert(last.accents, colour)
                end
                for key in found.motion do
                    last.motion[key] = true
                end
                last.halo = last.halo or found.halo
                last.rays = last.rays or found.rays
            end
            for _, colour in found.colours do
                table.insert(waiting, colour)
            end
            continue
        end
        for index, colour in waiting do
            table.insert(found.colours, index, colour)
        end
        waiting = {}
        -- "flame aura" is one thing: fire in the shape of a power-up shell.
        if has(found.shapes, "shell") and has(found.shapes, "flame") then
            table.remove(found.shapes, table.find(found.shapes, "flame"))
        end
        -- "crackling" alone means lightning; "sparks" with it too.
        if found.motion.crackle and not has(found.shapes, "lightning") and #found.shapes == 0 then
            table.insert(found.shapes, "lightning")
        end
        table.insert(plan, found)
    end
    local first = nil
    for _, clause in plan do
        first = first or clause.colours[1]
    end
    first = first or waiting[1] or { 255, 255, 255 }
    local recipe = { motif = "words", a = first, b = lighter(first, 0.55), level = level, layers = {}, heard = {} }
    local beams, orbits, done = {}, {}, {}
    for order, clause in plan do
        for _, name in clause.shapes do
            if done[name] then
                continue
            end
            done[name] = true
            local entry = shapes[name]
            local colour = clause.colours[1] or entry.natural or first
            local accent = clause.accents[1] or clause.colours[2] or lighter(colour, 0.55)
            local layers, beam, orbit = entry.build(colour, accent, clause)
            local tempo = clause.tempo
            for _, layer in layers do
                if level >= 2 or order == 1 then
                    local tuned = table.clone(layer)
                    tuned.rate *= tempo
                    tuned.life /= math.sqrt(tempo)
                    tuned.size *= clause.size
                    if tuned.speed then
                        tuned.speed *= tempo
                    end
                    if clause.place == "feet" and (tuned.at == "body" or tuned.at == "limbs") then
                        tuned.at = "rise"
                    end
                    table.insert(recipe.layers, tuned)
                end
            end
            if beam and (level >= 2 or order == 1) then
                for _, spec in if beam.kind then { beam } else beam do
                    if tempo ~= 1 and spec.flow then
                        spec.flow *= tempo
                    end
                    table.insert(beams, spec)
                end
            end
            if orbit and (level >= 2 or order == 1) then
                orbit.speed *= tempo
                table.insert(orbits, orbit)
            end
            if clause.halo and name ~= "light" then
                table.insert(recipe.layers, L("head", "*ring", accent, 1.2, 1, 2.4, { flat = true, glow = 0.8 }))
            end
            table.insert(recipe.heard, `{name} ({table.concat(colour, ",")})`)
        end
    end
    if #recipe.layers == 0 and #beams == 0 then
        table.insert(recipe.layers, L("glow", "mote", first, 2, 1, 6.5, { clear = 0.5 }))
        table.insert(recipe.layers, L("body", "mote", first, 4, 1.2, 0.3, { speed = 0.8 }))
        table.insert(recipe.heard, "glow (no shape heard)")
    end
    recipe.beams = if #beams > 0 then beams else nil
    recipe.orbit = if #orbits > 0 then orbits else nil
    return recipe
end

return AuraWords
