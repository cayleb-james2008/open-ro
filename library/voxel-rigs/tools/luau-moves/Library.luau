--[[ Signature moves of the top cards, keyed by hand from their show (beats noted per move) and
     pushed into Roblox style: a short wind-up, a snap, a held pose, a small overshoot.
     A key is { time, ease into it, pose, shake = degrees }. A mark is an effect cue (MoveFx).
     Pose format: Moves/Pose. Run, walk and idle stay Roblox's own (playbook workflow 30). ]]
local Library = {}

local BLUE = { 70, 150, 255 }
local RED = { 255, 60, 70 }
local PURPLE = { 165, 70, 255 }
local GOLD = { 255, 214, 50 }
local WHITE = { 235, 240, 255 }
local SKY = { 120, 200, 255 }
local ORANGE = { 255, 140, 30 }
local DARK = { 60, 30, 70 }
local CRIMSON = { 190, 20, 40 }

local function K(t, ease, pose, shake)
    return { t = t, ease = ease, pose = pose or {}, shake = shake }
end

local function M(t, kind, fields)
    fields.t, fields.kind = t, kind
    return fields
end

local function aim(up, fore, stretch)
    return { up = up, fore = fore, stretch = stretch }
end

local function reach(hand, at, elbow)
    return { hand = hand, at = at, elbow = elbow }
end

-- Arms held loose and ready, the start of most wind-ups.
local LOOSE_R, LOOSE_L = aim({ 0.35, -1, -0.3 }, { 0.3, -1, 0.15 }), aim({ -0.35, -1, -0.3 }, { -0.3, -1, 0.15 })
local SPREAD_R, SPREAD_L = aim({ 1, -0.2, 0.2 }, { 0.75, 0.55, 0.35 }), aim({ -1, -0.2, 0.2 }, { -0.75, 0.55, 0.35 })
local CLAP_R, CLAP_L =
    reach({ 0.2, 0, 0.95 }, "chest", { 1, -0.3, -0.2 }), reach({ -0.2, 0, 0.95 }, "chest", { -1, -0.3, -0.2 })

-- Generic actions every rigged voxel character can play (Moves/Actions), and where they play
-- (Moves/ActionPlays). Loaded guarded: the offline pose evaluator has no require/script and
-- simply leaves both empty.
Library.actions = {}
Library.plays = nil
pcall(function()
    Library.actions = require(script.Parent.Actions)
end)
pcall(function()
    Library.plays = require(script.Parent.ActionPlays)
end)

Library.moves = {}

-- Gojo, "Hollow Purple" (vs Hanami): steepled hands, red and blue held apart, clapped into
-- purple, then one arm thrust out from a deep lunge.
do
    local sign = {
        root = { y = -0.1 },
        waist = { lean = 4 },
        head = { nod = 10, tilt = 7 },
        rArm = reach({ 0.16, 0.2, 0.85 }, "chest", { 1, -0.5, 0 }),
        lArm = reach({ -0.16, 0.2, 0.85 }, "chest", { -1, -0.5, 0 }),
    }
    local apart = { root = { y = -0.2 }, waist = { lean = -8 }, head = { nod = -4 }, rArm = SPREAD_R, lArm = SPREAD_L }
    local clap = { root = { y = -0.35, lean = 8 }, head = { nod = 8 }, rArm = CLAP_R, lArm = CLAP_L }
    local cocked = {
        root = { y = -0.3, f = -0.2, turn = 30 },
        waist = { turn = 15 },
        head = { turn = -35 },
        rArm = aim({ 0.7, 0.05, -0.6 }, { -0.1, 0.75, 0.55 }),
        lArm = aim({ -0.25, -0.05, 1 }, { 0, 0.15, 1 }),
    }
    local thrust = {
        root = { y = -0.45, f = 0.4, turn = -22, lean = 12 },
        waist = { turn = -10 },
        head = { turn = 24, nod = 4 },
        rArm = aim({ 0.05, 0.05, 1 }, { 0, 0.08, 1 }),
        lArm = reach({ 0.1, 0.55, 0.55 }, "chest", { -1, -0.6, 0 }),
        rFoot = { 0.15, 0, 0.75 },
        lFoot = { -0.35, 0, -0.65 },
    }
    Library.moves.hollowPurple = {
        keys = {
            K(0, "smooth"),
            K(0.18, "antic", { root = { y = -0.15, lean = 6 }, rArm = LOOSE_R, lArm = LOOSE_L }),
            K(0.3, "snap", sign),
            K(0.92, "smooth", sign, 0.5),
            K(1.1, "back", apart),
            K(1.45, "smooth", apart),
            K(1.54, "snap", clap),
            K(1.92, "smooth", clap, 1.6),
            K(2.06, "antic", cocked),
            K(2.16, "back", thrust),
            K(3.0, "smooth", thrust, 0.8),
            K(3.45, "smooth"),
        },
        marks = {
            M(1.1, "orb", { at = "lHand", color = BLUE, size = 1.3, life = 0.45 }),
            M(1.1, "orb", { at = "rHand", color = RED, size = 1.3, life = 0.45 }),
            M(1.55, "orb", { at = "hands", color = PURPLE, size = 1.8, life = 0.6 }),
            M(1.55, "ring", { at = "hands", color = PURPLE, size = 6 }),
            M(2.18, "shot", { at = "rHand", color = PURPLE, size = 2.6, range = 26, life = 0.55 }),
            M(2.18, "impact", { at = "rHand", color = PURPLE, size = 7, shake = 0.45 }),
        },
    }
end

-- Gojo at Shibuya / "the honored one": afloat, a knee tucked, one hand over his head; then the
-- Unlimited Void sign, a forearm raised beside his face, the other hand at his collar.
do
    local float = {
        root = { y = 1.5, lean = -10 },
        head = { nod = -12, tilt = 12 },
        rArm = aim({ 0.55, 0.83, 0.05 }, { -0.85, 0.52, 0.12 }),
        lArm = aim({ -1, -0.35, 0 }, { -0.9, -0.45, 0.2 }),
        rLeg = aim({ 0.08, -1, 0.05 }, { 0.08, -1, -0.1 }),
        lLeg = aim({ -0.15, -0.9, 0.35 }, { -0.1, -0.35, -0.95 }),
    }
    local void = {
        root = { y = -0.15 },
        head = { nod = 4, tilt = -5 },
        rArm = reach({ 0.4, -0.05, 0.7 }, "head", { 0.7, -1, 0.1 }),
        lArm = reach({ -0.05, 0.55, 0.7 }, "chest", { -0.8, -1, 0 }),
    }
    Library.moves.honoredOne = {
        keys = {
            K(0, "smooth"),
            K(0.2, "antic", { root = { y = -0.4, lean = 12 }, rArm = LOOSE_R, lArm = LOOSE_L }),
            K(0.46, "back", float),
            K(1.1, "smooth", {
                root = { y = 1.7, lean = -12 },
                head = float.head,
                rArm = float.rArm,
                lArm = float.lArm,
                rLeg = float.rLeg,
                lLeg = float.lLeg,
            }),
            K(1.75, "smooth", float),
            K(2.0, "drop", { root = { y = -0.35, lean = 8 }, rArm = LOOSE_R, lArm = LOOSE_L }),
            K(2.12, "back", void),
            K(3.2, "smooth", void, 0.4),
            K(3.6, "smooth"),
        },
        marks = {
            M(0.4, "column", { at = "feet", color = SKY, size = 6 }),
            M(0.4, "aura", { at = "chest", color = WHITE, life = 1.5 }),
            M(2.12, "impact", { at = "rHand", color = SKY, size = 6, shake = 0.35 }),
            M(2.12, "ring", { at = "feet", color = WHITE, size = 14 }),
        },
    }
end

-- Goku, Kamehameha: feet wide, hips twisted away, both hands cupped at one side while he
-- looks back over his shoulder; then both palms driven forward.
do
    local charge = {
        root = { y = -0.45, turn = 40, lean = 4 },
        waist = { turn = 30, lean = 8 },
        head = { turn = -62, nod = 4 },
        rArm = reach({ 0.8, 0.05, 0.0 }, "hips", { 1, -0.2, -1 }),
        lArm = reach({ 0.55, 0.05, 0.5 }, "hips", { -0.4, -0.5, 1 }),
        rFoot = { 0.45, 0, -0.55 },
        lFoot = { -0.25, 0, 0.45 },
    }
    local fire = {
        -- Turned a touch so both arms show head-on.
        root = { y = -0.45, f = 0.3, lean = 8, turn = -30 },
        waist = { lean = 6, turn = -6 },
        head = { nod = 2, turn = 32 },
        rArm = reach({ 0.22, 0.05, 1.3 }, "chest", { 1, -1, 0 }),
        lArm = reach({ -0.22, -0.2, 1.3 }, "chest", { -1, -1, 0 }),
        rFoot = { 0.45, 0, -0.5 },
        lFoot = { -0.35, 0, 0.55 },
    }
    Library.moves.kamehameha = {
        keys = {
            K(0, "smooth"),
            K(0.2, "antic", {
                root = { y = -0.25, lean = 10 },
                rArm = LOOSE_R,
                lArm = LOOSE_L,
                rFoot = { 0.3, 0, 0 },
                lFoot = { -0.3, 0, 0 },
            }),
            K(0.42, "back", charge),
            K(1.4, "smooth", charge, 2.2),
            K(1.52, "snap", fire),
            K(2.55, "smooth", fire, 1.8),
            K(2.95, "smooth"),
        },
        marks = {
            M(0.45, "orb", { at = "hands", color = SKY, size = 1.7, life = 1.05, grow = true }),
            M(0.45, "aura", { at = "chest", color = SKY, life = 1.1 }),
            M(1.53, "beam", { at = "hands", color = SKY, size = 2.3, range = 30, life = 1.0 }),
            M(1.53, "impact", { at = "hands", color = SKY, size = 6, shake = 0.5 }),
        },
    }
end

-- Goku, first Super Saiyan: feet wide, fists at his hips, head down and trembling, then the
-- chin and chest thrown up as the gold aura bursts.
do
    local function clench(y, lean, nod, flare)
        return {
            root = { y = y, lean = lean },
            head = { nod = nod },
            rArm = aim({ 0.75 + flare, -0.65, -0.15 }, { 0.2, -0.45, 0.85 }),
            lArm = aim({ -0.75 - flare, -0.65, -0.15 }, { -0.2, -0.45, 0.85 }),
            rFoot = { 0.45, 0, 0 },
            lFoot = { -0.45, 0, 0 },
        }
    end
    local burst = {
        root = { y = -0.15, lean = -14 },
        head = { nod = -28 },
        rArm = aim({ 0.9, -0.55, -0.2 }, { 0.45, -0.75, 0.45 }),
        lArm = aim({ -0.9, -0.55, -0.2 }, { -0.45, -0.75, 0.45 }),
        rFoot = { 0.45, 0, 0 },
        lFoot = { -0.45, 0, 0 },
    }
    Library.moves.superSaiyan = {
        keys = {
            K(0, "smooth"),
            K(0.25, "antic", clench(-0.25, 14, 20, 0)),
            K(1.0, "smooth", clench(-0.45, 22, 28, 0.15), 3),
            K(1.12, "pop", burst),
            K(2.3, "smooth", burst, 2.4),
            K(2.75, "smooth"),
        },
        marks = {
            M(0.3, "sparks", { at = "feet", color = GOLD, size = 2 }),
            M(1.12, "column", { at = "feet", color = GOLD, size = 9 }),
            M(1.12, "impact", { at = "chest", color = GOLD, size = 9, shake = 0.55 }),
            M(1.12, "aura", { at = "chest", color = GOLD, life = 1.5 }),
        },
    }
end

-- Goku, Ultra Instinct vs Kefla: loose and calm, slipping each attack with a small glide, then
-- one unhurried palm strike.
do
    local loose = {
        root = { y = -0.15 },
        head = { nod = 8 },
        rArm = aim({ 0.3, -1, 0.05 }, { 0.2, -1, 0.2 }),
        lArm = aim({ -0.3, -1, 0.05 }, { -0.2, -1, 0.2 }),
    }
    -- Upright, the trunk swaying off planted feet and the head staying level: a deep crouch on
    -- blocky legs reads as kneeling, not as a dodge.
    local hang, hangL = aim({ 0.3, -1, -0.2 }, { 0.25, -1, 0.05 }), aim({ -0.45, -0.9, -0.25 }, { -0.35, -1, 0 })
    local function slip(x, tilt, turn, y, lean)
        return {
            root = { x = x, y = y, tilt = tilt, lean = lean },
            waist = { tilt = tilt * 0.7, turn = turn, lean = -6 },
            head = { tilt = -tilt * 0.8 },
            rArm = hang,
            lArm = hangL,
            rFoot = { 0.35, 0, 0 },
            lFoot = { -0.35, 0, 0 },
        }
    end
    local palm = {
        root = { y = -0.3, f = 0.35, turn = -22 },
        head = { turn = 22 },
        rArm = aim({ 0.1, 0, 1 }, { 0, 0.1, 1 }),
        lArm = aim({ -0.45, -0.9, -0.15 }, { -0.35, -0.9, 0.2 }),
        rFoot = { 0.15, 0, 0.55 },
        lFoot = { -0.25, 0, -0.55 },
    }
    Library.moves.ultraInstinct = {
        keys = {
            K(0, "smooth"),
            K(0.3, "smooth", loose),
            K(0.46, "snap", slip(-0.35, -20, -20, -0.1, -10)),
            K(0.78, "smooth", slip(-0.35, -18, -16, -0.1, -10)),
            K(0.94, "snap", slip(0.35, 20, 24, -0.1, -10)),
            K(1.22, "smooth", slip(0.35, 18, 20, -0.1, -10)),
            K(1.36, "snap", slip(0, 0, 0, -0.45, 30)),
            K(1.66, "smooth", slip(0, 0, 0, -0.45, 30)),
            K(1.84, "back", palm),
            K(2.65, "smooth", palm, 0.4),
            K(3.05, "smooth"),
        },
        marks = {
            M(0.4, "aura", { at = "chest", color = WHITE, life = 2.3 }),
            M(0.46, "ghost", { color = SKY }),
            M(0.94, "ghost", { color = SKY }),
            M(1.36, "ghost", { color = SKY }),
            M(1.84, "impact", { at = "rHand", color = WHITE, size = 7, shake = 0.4 }),
        },
    }
end

-- Ichigo, Getsuga Tensho: the blade trailed low out to one side, hauled overhead, then one
-- big diagonal cut with the whole body behind it.
do
    local trail = {
        root = { y = -0.3, turn = 35, lean = 10 },
        waist = { turn = 10 },
        head = { turn = -42 },
        rArm = aim({ 0.7, -0.7, -0.3 }, { 0.75, -0.4, -0.55 }),
        lArm = aim({ -0.3, -0.55, 0.8 }, { 0.2, -0.05, 1 }),
        rFoot = { 0.4, 0, -0.4 },
        lFoot = { -0.2, 0, 0.45 },
    }
    local high = {
        root = { y = 0.1, turn = 12, lean = -14 },
        head = { nod = -6, turn = -10 },
        rArm = reach({ 0.3, 0.9, -0.2 }, "head", { 1, 0, 0 }),
        lArm = reach({ -0.15, 0.85, -0.05 }, "head", { -1, 0, 0 }),
    }
    local cut = {
        root = { y = -0.55, f = 0.35, turn = -32, lean = 28 },
        waist = { turn = -18, lean = 10 },
        head = { turn = 28, nod = -14 },
        rArm = reach({ -0.55, -0.35, 1.05 }, "chest", { 1, -0.5, 0 }),
        lArm = reach({ -0.75, -0.45, 0.85 }, "chest", { -1, -1, 0 }),
        rFoot = { 0.2, 0, 0.65 },
        lFoot = { -0.35, 0, -0.55 },
    }
    trail.rArm.wrist = { lean = 90 } -- the blade low and behind
    Library.moves.getsuga = {
        blade = { color = { 25, 25, 32 }, edge = { 230, 240, 255 }, length = 4.2 },
        keys = {
            K(0, "smooth"),
            K(0.25, "back", trail),
            K(0.85, "smooth", trail, 1.6),
            K(1.04, "antic", high),
            K(1.14, "snap", cut),
            K(2.0, "smooth", cut, 0.6),
            K(2.45, "smooth"),
        },
        marks = {
            M(0.25, "orb", { at = "blade", color = SKY, size = 1.1, life = 0.85, grow = true }),
            M(1.12, "slash", { at = "front", color = SKY, size = 13, turn = -35 }),
            M(1.12, "crescent", { at = "front", color = SKY, size = 9, range = 26, life = 0.55, turn = -35 }),
            M(1.14, "impact", { at = "front", color = SKY, size = 7, shake = 0.5 }),
        },
    }

    -- Ichigo's hollow mask (vs Grimmjow): a clawed hand over the face, dragged down, a feral
    -- hunch and roar, then the cut in red and black.
    local low = aim({ 0.45, -0.9, -0.15 }, { 0.35, -0.9, 0.15 })
    local grab = {
        root = { y = -0.15 },
        waist = { lean = 8 },
        head = { nod = 14 },
        lArm = reach({ -0.12, 0.08, 0.78 }, "head", { -1, -0.6, 0.2 }),
        rArm = low,
    }
    local drag = {
        root = { y = -0.2 },
        waist = { lean = -6 },
        head = { nod = -12 },
        lArm = reach({ -0.12, -0.6, 1.05 }, "head", { -1, -0.6, 0.2 }),
        rArm = low,
    }
    local feral = {
        root = { y = -0.6, lean = 30 },
        head = { nod = -30 },
        rArm = aim({ 0.9, -0.45, 0.15 }, { 0.75, -0.2, 0.6 }),
        lArm = aim({ -0.9, -0.45, 0.15 }, { -0.75, -0.2, 0.6 }),
        rFoot = { 0.55, 0, 0.1 },
        lFoot = { -0.55, 0, -0.1 },
    }
    Library.moves.hollowMask = {
        blade = { color = { 20, 20, 24 }, edge = RED, length = 4.4 },
        keys = {
            K(0, "smooth"),
            K(0.2, "antic", { root = { y = -0.2 }, lArm = aim({ -0.4, -0.4, 0.6 }, { 0.2, 0.6, 0.5 }), rArm = low }),
            K(0.34, "snap", grab),
            K(0.82, "smooth", grab, 2.4),
            K(0.96, "snap", drag),
            K(1.16, "smooth", drag),
            K(1.34, "back", feral),
            K(1.95, "smooth", feral, 3),
            K(2.14, "antic", high),
            K(2.24, "snap", cut),
            K(2.95, "smooth", cut, 0.6),
            K(3.4, "smooth"),
        },
        marks = {
            M(0.34, "bolt", { at = "head", color = CRIMSON, size = 4 }),
            M(0.96, "burst", { at = "head", color = CRIMSON, size = 4 }),
            M(1.34, "column", { at = "feet", color = CRIMSON, size = 7 }),
            M(1.34, "aura", { at = "chest", color = CRIMSON, life = 1.6 }),
            M(2.22, "slash", { at = "front", color = RED, size = 14, turn = -35 }),
            M(2.22, "crescent", { at = "front", color = CRIMSON, size = 10, range = 26, life = 0.55, turn = -35 }),
            M(2.24, "impact", { at = "front", color = CRIMSON, size = 7, shake = 0.55 }),
        },
    }
end

-- Luffy, Gear 5: a huge squash, a leap, and the belly laugh: a hand over his eyes, the other on
-- his stomach, legs kicking one after the other; then hands on hips, still chuckling.
do
    local eyes = reach({ 0.1, 0.22, 0.75 }, "head", { 1, 0.35, 0 })
    local belly = reach({ 0.05, -0.4, 0.72 }, "chest", { -1, -0.2, 0 })
    local left = {
        root = { y = 1.5, lean = -26, tilt = -8 },
        head = { nod = -24, tilt = -10 },
        rArm = eyes,
        lArm = belly,
        lLeg = aim({ -0.3, -0.05, 1 }, { -0.3, -0.2, 1 }),
        rLeg = aim({ 0.55, -0.75, 0.35 }, { 0.45, -1, -0.1 }),
    }
    local right = {
        root = { y = 1.25, lean = -18, tilt = 8 },
        waist = { lean = 6 },
        head = { nod = -10, tilt = 10 },
        rArm = eyes,
        lArm = belly,
        lLeg = aim({ -0.55, -0.75, 0.35 }, { -0.45, -1, -0.1 }),
        rLeg = aim({ 0.3, -0.05, 1 }, { 0.3, -0.2, 1 }),
    }
    local hips = {
        root = { y = 0.1, lean = -10 },
        head = { nod = -20 },
        rArm = reach({ 0.95, 0.15, 0.1 }, "hips", { 1, 0.1, -0.5 }),
        lArm = reach({ -0.95, 0.15, 0.1 }, "hips", { -1, 0.1, -0.5 }),
        rFoot = { 0.35, 0, 0 },
        lFoot = { -0.35, 0, 0 },
    }
    local function bounce(y, nod)
        return {
            root = { y = y, lean = -8 },
            head = { nod = nod },
            rArm = hips.rArm,
            lArm = hips.lArm,
            rFoot = hips.rFoot,
            lFoot = hips.lFoot,
        }
    end
    Library.moves.gearFive = {
        keys = {
            K(0, "smooth"),
            K(0.24, "antic", {
                root = { y = -0.75, lean = 26 },
                head = { nod = 12 },
                rArm = aim({ 0.6, -0.7, -0.35 }, { 0.6, -0.7, 0 }),
                lArm = aim({ -0.6, -0.7, -0.35 }, { -0.6, -0.7, 0 }),
            }),
            K(0.44, "back", left),
            K(0.66, "back", right),
            K(0.88, "back", left),
            K(1.1, "back", right),
            K(1.32, "back", left),
            K(1.55, "drop", {
                root = { y = -0.65, lean = 16 },
                rArm = hips.rArm,
                lArm = hips.lArm,
                rFoot = hips.rFoot,
                lFoot = hips.lFoot,
            }),
            K(1.72, "back", hips),
            K(1.95, "smooth", bounce(-0.15, -6)),
            K(2.15, "smooth", bounce(0.15, -22)),
            K(2.35, "smooth", bounce(-0.15, -6)),
            K(2.6, "smooth", bounce(0.15, -22)),
            K(3.05, "smooth"),
        },
        marks = {
            M(0.3, "puff", { at = "feet", color = WHITE, size = 7 }),
            M(0.3, "ring", { at = "feet", color = WHITE, size = 12 }),
            M(0.44, "aura", { at = "chest", color = WHITE, life = 2.2 }),
            M(1.55, "puff", { at = "feet", color = WHITE, size = 8 }),
            M(1.55, "ring", { at = "feet", color = WHITE, size = 14, shake = 0.3 }),
        },
    }
end

-- Luffy, Gum-Gum Pistol (episode 1): the arm flung stretching far out behind him and held
-- there, then fired forward on a long rubber arm and snapped home, ending fist held out.
do
    local back = {
        root = { y = -0.35, turn = 42, f = -0.2 },
        waist = { turn = 16 },
        head = { turn = -50 },
        rArm = aim({ 0.3, -0.15, -1 }, { 0.25, 0, -1 }, 5.5),
        lArm = aim({ -0.2, 0, 1 }, { 0, 0.1, 1 }),
        rFoot = { 0.35, 0, -0.55 },
        lFoot = { -0.25, 0, 0.5 },
    }
    local function punch(stretch)
        return {
            root = { y = -0.45, turn = -38, f = 0.35, lean = 12 },
            waist = { turn = -18 },
            head = { turn = 50 },
            rArm = aim({ 0, 0.05, 1 }, { 0, 0.05, 1 }, stretch),
            lArm = aim({ -0.6, -0.4, -0.6 }, { -0.4, -0.2, -0.9 }),
            rFoot = { 0.3, 0, 0.65 },
            lFoot = { -0.35, 0, -0.55 },
        }
    end
    local fist = {
        root = { y = -0.15, turn = -14 },
        head = { nod = -8, tilt = 10, turn = 14 },
        rArm = aim({ 0.15, -0.2, 1 }, { 0, 0, 1 }),
        lArm = reach({ -0.95, 0.15, 0.1 }, "hips", { -1, 0.1, -0.5 }),
    }
    Library.moves.rubberPistol = {
        rubber = true,
        keys = {
            K(0, "smooth"),
            K(0.26, "antic", back),
            K(0.72, "smooth", back, 1.8),
            K(0.84, "snap", punch(7)),
            K(1.14, "smooth", punch(7)),
            K(1.34, "back", punch(0)),
            K(1.75, "back", fist),
            K(2.45, "smooth", fist),
            K(2.85, "smooth"),
        },
        marks = {
            M(0.3, "puff", { at = "feet", color = WHITE, size = 5 }),
            M(0.84, "impact", { at = "rHand", color = RED, size = 7, shake = 0.5 }),
            M(1.75, "ring", { at = "rHand", color = WHITE, size = 4 }),
        },
    }
end

-- Naruto, Rasengan: the ball spun up low by his side with the other hand circling it, then a
-- running lunge that drives it forward.
do
    local function spin(x, y)
        return {
            root = { y = -0.45, turn = 30, lean = 14 },
            head = { turn = -30, nod = 2 },
            rArm = aim({ 0.35, -0.9, 0.2 }, { 0.3, -0.45, 0.85 }),
            lArm = reach({ 0.35 + x, -0.05 + y, 0.65 }, "hips", { -1, 0.2, 0.5 }),
            rFoot = { 0.35, 0, -0.45 },
            lFoot = { -0.25, 0, 0.45 },
        }
    end
    local drive = {
        root = { y = -0.55, f = 0.75, turn = -28, lean = 20 },
        waist = { turn = -14 },
        head = { turn = 28, nod = -16 },
        rArm = aim({ 0.1, -0.1, 1 }, { 0, 0, 1 }),
        lArm = aim({ -0.55, -0.4, -0.75 }, { -0.5, -0.3, -0.8 }),
        rFoot = { 0.3, 0, 0.85 },
        lFoot = { -0.35, 0, -0.65 },
    }
    Library.moves.rasengan = {
        keys = {
            K(0, "smooth"),
            K(0.2, "antic", { root = { y = -0.25, lean = 8 }, rArm = LOOSE_R, lArm = LOOSE_L }),
            K(0.38, "back", spin(0, 0.3)),
            K(0.55, "smooth", spin(0.35, 0.05)),
            K(0.72, "smooth", spin(0, -0.2)),
            K(0.89, "smooth", spin(-0.3, 0.05)),
            K(1.1, "smooth", spin(0, 0.3), 1.5),
            K(1.24, "antic", spin(0, 0.1)),
            K(1.36, "snap", drive),
            K(2.2, "smooth", drive, 1.6),
            K(2.6, "smooth"),
        },
        marks = {
            M(0.38, "orb", { at = "rHand", color = SKY, size = 1.5, life = 0.95, grow = true }),
            M(0.38, "aura", { at = "chest", color = ORANGE, life = 1.9 }),
            M(1.34, "orb", { at = "rHand", color = SKY, size = 2.6, life = 0.75 }),
            M(1.38, "impact", { at = "rHand", color = SKY, size = 8, shake = 0.55 }),
        },
    }
end

-- Naruto, clones then Rasenshuriken: arms flung wide, snapped into the crossed clone sign; the
-- disc raised overhead, one more wind-up, and an overhand throw.
local SIGN = {
    root = { y = -0.25, turn = -10 },
    head = { nod = 6 },
    rArm = aim({ 0.25, -0.75, 0.6 }, { -0.5, 0.9, 0.2 }),
    lArm = aim({ -0.35, -0.55, 0.75 }, { 1, 0.05, 0.15 }),
    rFoot = { 0.25, 0, 0 },
    lFoot = { -0.25, 0, 0 },
}
local FLUNG = {
    root = { y = -0.15 },
    rArm = aim({ 1, -0.2, 0.1 }, { 1, -0.1, 0.3 }),
    lArm = aim({ -1, -0.2, 0.1 }, { -1, -0.1, 0.3 }),
}
do
    local held = {
        root = { y = -0.1, lean = -12, turn = 15 },
        head = { nod = -14, turn = -10 },
        rArm = aim({ 0.3, 0.95, -0.15 }, { 0.05, 1, -0.1 }),
        lArm = aim({ -0.6, -0.1, 0.8 }, { -0.2, 0.1, 1 }),
        rFoot = { 0.2, 0, -0.45 },
        lFoot = { -0.2, 0, 0.35 },
    }
    local wound = {
        root = { y = -0.25, turn = 36, lean = -18 },
        head = { turn = -36 },
        rArm = aim({ 0.6, 0.6, -0.6 }, { 0.35, 0.75, -0.55 }),
        lArm = held.lArm,
        rFoot = held.rFoot,
        lFoot = held.lFoot,
    }
    local throw = {
        root = { y = -0.5, f = 0.55, turn = -35, lean = 30 },
        waist = { turn = -15 },
        head = { turn = 30, nod = -24 },
        rArm = aim({ -0.15, -0.25, 1 }, { -0.4, -0.7, 0.6 }),
        lArm = aim({ -0.6, -0.5, -0.6 }, { -0.5, -0.4, -0.75 }),
        rFoot = { 0.25, 0, 0.75 },
        lFoot = { -0.3, 0, -0.7 },
    }
    Library.moves.rasenshuriken = {
        keys = {
            K(0, "smooth"),
            K(0.18, "antic", FLUNG),
            K(0.32, "snap", SIGN),
            K(0.86, "smooth", SIGN, 0.6),
            K(1.08, "back", held),
            K(1.75, "smooth", held, 1.6),
            K(1.92, "antic", wound),
            K(2.04, "snap", throw),
            K(2.75, "smooth", throw, 0.6),
            K(3.15, "smooth"),
        },
        marks = {
            M(0.32, "puff", { at = "left", color = WHITE, size = 6 }),
            M(0.32, "puff", { at = "right", color = WHITE, size = 6 }),
            M(1.08, "disc", { at = "rHand", color = SKY, size = 4.2, life = 0.94, above = 1.2 }),
            M(1.08, "aura", { at = "chest", color = GOLD, life = 1.6 }),
            M(2.02, "shot", { at = "rHand", color = SKY, size = 2.8, range = 26, life = 0.55, disc = true }),
            M(2.04, "impact", { at = "front", color = SKY, size = 8, shake = 0.55 }),
        },
    }
end

-- Hokage Naruto (the seventh Hokage ceremony): a fist to his chest, then thrust straight up to
-- the village and pumped twice with a wide grin.
do
    local down = aim({ -0.35, -1, -0.15 }, { -0.3, -1, 0 })
    -- The body tips away from the raised arm, which buys the fist the height over his hair.
    local function cheer(upper, fore, tip, nod)
        return {
            root = { y = 0.12, lean = -6 },
            waist = { tilt = -tip },
            head = { nod = nod, tilt = -tip * 0.65 },
            rArm = aim(upper, fore),
            lArm = down,
            rFoot = { 0.2, 0, 0 },
            lFoot = { -0.2, 0, 0 },
        }
    end
    local up = cheer({ 0.28, 0.96, 0.08 }, { 0.12, 1, 0.08 }, 12, -12)
    local bent = cheer({ 0.85, 0.35, 0.3 }, { -0.1, 1, 0.1 }, 6, -6)
    Library.moves.hokageCheer = {
        keys = {
            K(0, "smooth"),
            K(0.22, "antic", {
                root = { y = -0.25, lean = 10 },
                head = { nod = 10 },
                rArm = reach({ 0.25, 0.1, 0.8 }, "chest", { 1, -0.6, 0 }),
                lArm = down,
            }),
            K(0.38, "back", up),
            K(0.78, "smooth", up),
            K(0.94, "smooth", bent),
            K(1.1, "snap", up),
            K(1.28, "smooth", bent),
            K(1.44, "snap", up),
            K(2.5, "smooth", up, 0.3),
            K(2.95, "smooth"),
        },
        marks = {
            M(0.38, "column", { at = "behind", color = ORANGE, size = 7 }),
            M(0.38, "ring", { at = "feet", color = ORANGE, size = 14, shake = 0.3 }),
            M(0.4, "sparks", { at = "head", color = ORANGE, size = 4 }),
            M(0.4, "sparks", { at = "head", color = WHITE, size = 5 }),
            M(1.1, "sparks", { at = "rHand", color = GOLD, size = 3 }),
            M(1.44, "sparks", { at = "rHand", color = RED, size = 3 }),
        },
    }
end

-- Superman, first flight (Man of Steel): a knee and a fist to the ground, a launch with one arm
-- up, a hover with hands on hips and the chin high.
do
    local kneel = {
        root = { y = -1.15, lean = 30 },
        head = { nod = 30 },
        rArm = reach({ 0.5, -1.7, 0.75 }, "chest", { 1, 0, 0 }),
        lArm = aim({ -0.4, -0.8, -0.35 }, { -0.25, -0.65, 0.3 }),
        rFoot = { 0.15, 0, 0.55 },
        lFoot = { -0.15, 0, -0.75 },
    }
    local launch = {
        root = { y = 3.2, lean = 4 },
        head = { nod = -22 },
        rArm = aim({ 0.12, 1, 0.18 }, { 0.05, 1, 0.15 }),
        lArm = aim({ -0.2, -1, -0.12 }, { -0.15, -1, -0.08 }),
        rLeg = aim({ 0.05, -1, -0.08 }, { 0.05, -1, -0.2 }),
        lLeg = aim({ -0.12, -0.9, 0.35 }, { -0.08, -0.75, -0.6 }),
    }
    local function hover(y)
        return {
            root = { y = y, lean = -6 },
            head = { nod = -10 },
            rArm = reach({ 0.95, 0.15, 0.05 }, "hips", { 1, 0.2, -0.6 }),
            lArm = reach({ -0.95, 0.15, 0.05 }, "hips", { -1, 0.2, -0.6 }),
            rLeg = aim({ 0.08, -1, 0 }, { 0.08, -1, -0.1 }),
            lLeg = aim({ -0.08, -1, 0.12 }, { -0.08, -0.85, -0.5 }),
        }
    end
    Library.moves.manOfSteel = {
        keys = {
            K(0, "smooth"),
            K(0.28, "antic", kneel),
            K(0.76, "smooth", kneel, 1.6),
            K(0.9, "snap", launch),
            K(1.45, "smooth", hover(2.6)),
            K(2.1, "smooth", hover(2.85)),
            K(2.75, "smooth", hover(2.55)),
            K(3.05, "drop", { root = { y = -0.4, lean = 10 }, rArm = LOOSE_R, lArm = LOOSE_L }),
            K(3.45, "back"),
        },
        marks = {
            M(0.28, "ring", { at = "feet", color = WHITE, size = 8, shake = 0.3 }),
            M(0.88, "ring", { at = "feet", color = SKY, size = 18, shake = 0.5 }),
            M(0.88, "puff", { at = "feet", color = WHITE, size = 9 }),
            M(0.9, "column", { at = "feet", color = SKY, size = 5 }),
            M(3.05, "ring", { at = "feet", color = WHITE, size = 12, shake = 0.35 }),
        },
    }
end

-- Shanks: one arm (the other hangs), head low under the hat, the Conqueror's Haki stare, then
-- the sword drawn back over the shoulder and one huge cut (Divine Departure).
do
    local idle = aim({ -0.12, -1, 0 }, { -0.1, -1, 0.02 })
    local low = {
        head = { nod = 30 },
        waist = { lean = 4 },
        lArm = idle,
        rArm = aim({ 0.3, -0.95, 0 }, { 0.2, -0.95, 0.15 }),
        lFoot = { -0.25, 0, -0.1 },
        rFoot = { 0.3, 0, 0.2 },
    }
    local stare = {
        root = { y = -0.05 },
        waist = { lean = -8 },
        head = { nod = -6 },
        lArm = idle,
        rArm = low.rArm,
        lFoot = low.lFoot,
        rFoot = low.rFoot,
    }
    local drawn = {
        root = { y = -0.4, turn = 40, lean = 16 },
        waist = { turn = 16 },
        head = { turn = -44, nod = 12 },
        lArm = idle,
        rArm = reach({ 0.85, 0.55, -0.5 }, "chest", { 1, -0.2, -0.5 }),
        lFoot = { -0.2, 0, 0.55 },
        rFoot = { 0.35, 0, -0.5 },
    }
    local slash = {
        root = { y = -0.55, f = 0.65, turn = -24, lean = 20 },
        waist = { turn = -10 },
        head = { turn = 26, nod = -10 },
        lArm = aim({ -0.45, -0.8, -0.4 }, { -0.4, -0.8, -0.4 }),
        rArm = aim({ -0.15, -0.15, 1 }, { -1, -0.2, 0.25 }),
        lFoot = { -0.35, 0, -0.6 },
        rFoot = { 0.3, 0, 0.65 },
    }
    -- The blade rides the fist: turned so it goes back over the shoulder, then leads the cut.
    drawn.rArm.wrist = { lean = 180 }
    slash.rArm.wrist = { lean = 90 }
    Library.moves.haki = {
        blade = { color = { 190, 196, 205 }, edge = WHITE, length = 4, from = 1.86 },
        keys = {
            K(0, "smooth"),
            K(0.4, "smooth", low),
            K(0.95, "smooth", low),
            K(1.05, "snap", stare),
            K(1.65, "smooth", stare, 0.8),
            K(1.86, "antic", drawn),
            K(2.3, "smooth", drawn, 1),
            K(2.42, "snap", slash),
            K(3.15, "smooth", slash, 0.5),
            K(3.6, "smooth"),
        },
        marks = {
            M(1.05, "ring", { at = "feet", color = CRIMSON, size = 22, shake = 0.5 }),
            M(1.05, "bolt", { at = "chest", color = CRIMSON, size = 8 }),
            M(1.05, "aura", { at = "chest", color = CRIMSON, life = 1.3 }),
            M(2.4, "slash", { at = "front", color = RED, size = 13, turn = 0 }),
            M(2.42, "crescent", { at = "front", color = RED, size = 9, range = 26, life = 0.55, turn = 0 }),
            M(2.42, "impact", { at = "front", color = RED, size = 6, shake = 0.45 }),
        },
    }
end

-- Sung Jinwoo, "Arise": head bowed, one hand reached out palm up, then lifted as the shadows
-- rise, closed with a small tilt of the head.
do
    local bowed = {
        head = { nod = 30 },
        waist = { lean = 6 },
        rArm = aim({ 0.25, -1, 0 }, { 0.2, -1, 0.05 }),
        lArm = aim({ -0.25, -1, 0 }, { -0.2, -1, 0.05 }),
    }
    local offered = {
        waist = { turn = -8 },
        rArm = aim({ 0.55, -0.35, 0.75 }, { 0.45, 0.1, 0.9 }),
        lArm = bowed.lArm,
        lFoot = { -0.15, 0, -0.35 },
        rFoot = { 0.15, 0, 0.35 },
    }
    local raised = {
        root = { y = 0.3 },
        waist = { lean = -8 },
        head = { nod = -14 },
        rArm = aim({ 0.75, 0.15, 0.65 }, { 0.3, 0.85, 0.45 }),
        lArm = aim({ -0.55, -0.8, -0.1 }, { -0.45, -0.85, 0.15 }),
        lFoot = offered.lFoot,
        rFoot = offered.rFoot,
    }
    local closed = {
        head = { nod = 8, tilt = -10 },
        rArm = reach({ 0.4, 0.45, 0.75 }, "chest", { 1, -0.7, 0 }),
        lArm = bowed.lArm,
        lFoot = offered.lFoot,
        rFoot = offered.rFoot,
    }
    Library.moves.arise = {
        keys = {
            K(0, "smooth"),
            K(0.4, "smooth", bowed),
            K(0.58, "antic", {
                head = { nod = 22 },
                root = { y = -0.15 },
                rArm = aim({ 0.45, -0.85, -0.3 }, { 0.3, -0.9, 0.1 }),
                lArm = bowed.lArm,
            }),
            K(0.72, "back", offered),
            K(1.4, "smooth", offered, 0.3),
            K(2.0, "smooth", raised),
            K(2.75, "smooth", raised, 1.2),
            K(2.95, "pop", closed),
            K(3.45, "smooth", closed),
            K(3.85, "smooth"),
        },
        marks = {
            M(0.72, "ring", { at = "rHand", color = PURPLE, size = 4 }),
            M(1.55, "column", { at = "frontfeet", color = PURPLE, size = 8 }),
            M(1.55, "shadows", { at = "feet", color = DARK, life = 1.6 }),
            M(1.55, "aura", { at = "chest", color = PURPLE, life = 1.8 }),
            M(2.95, "burst", { at = "rHand", color = PURPLE, size = 5 }),
        },
    }
end

-- The Shadow Monarch (the Beru scene): standing still, a hand in his pocket, while the shadows
-- erupt behind him; he lifts his eyes and the other hand, palm up, and they answer.
do
    local pocket = reach({ -0.75, -0.15, 0.2 }, "hips", { -1, 0.3, -0.5 })
    local still = {
        head = { nod = 24 },
        waist = { lean = 2 },
        rArm = aim({ 0.22, -1, 0.02 }, { 0.15, -1, 0.1 }),
        lArm = pocket,
        rFoot = { 0.2, 0, 0.15 },
        lFoot = { -0.2, 0, -0.1 },
    }
    local eyesUp = {
        head = { nod = -6, turn = -6 },
        waist = { lean = -4, turn = 6 },
        rArm = still.rArm,
        lArm = pocket,
        rFoot = still.rFoot,
        lFoot = still.lFoot,
    }
    local command = {
        head = { nod = 2, tilt = -8 },
        waist = { turn = -10, lean = -4 },
        rArm = aim({ 0.6, -0.55, 0.6 }, { 0.3, 0.15, 0.95 }),
        lArm = pocket,
        rFoot = still.rFoot,
        lFoot = still.lFoot,
    }
    local raised = {
        root = { y = 0.1, lean = -6 },
        head = { nod = -10, tilt = -8 },
        waist = { turn = -10, lean = -8 },
        rArm = aim({ 0.85, 0.05, 0.5 }, { 0.3, 0.8, 0.5 }),
        lArm = pocket,
        rFoot = still.rFoot,
        lFoot = still.lFoot,
    }
    Library.moves.monarch = {
        keys = {
            K(0, "smooth"),
            K(0.4, "smooth", still),
            K(1.0, "smooth", still),
            K(1.14, "snap", eyesUp),
            K(1.6, "smooth", eyesUp),
            K(1.8, "back", command),
            K(2.35, "smooth", command, 0.4),
            K(2.75, "smooth", raised),
            K(3.45, "smooth", raised, 0.8),
            K(3.9, "smooth"),
        },
        marks = {
            M(0.45, "shadows", { at = "feet", color = DARK, life = 2.9 }),
            M(0.9, "column", { at = "behind", color = PURPLE, size = 13 }),
            M(0.9, "ring", { at = "feet", color = PURPLE, size = 18, shake = 0.45 }),
            M(1.14, "eyes", { color = PURPLE, life = 2.4 }),
            M(1.14, "aura", { at = "chest", color = PURPLE, life = 2.4 }),
            M(1.8, "burst", { at = "rHand", color = PURPLE, size = 4 }),
            M(2.75, "column", { at = "frontfeet", color = PURPLE, size = 9 }),
            M(2.75, "ring", { at = "feet", color = PURPLE, size = 22, shake = 0.3 }),
        },
    }
end

-- Batman (The Animated Series titles): crouched inside his cape, the cape thrown wide like
-- wings, then the rooftop stance, chin down.
do
    local wrapped = {
        root = { y = -0.95, lean = 24 },
        head = { nod = 24 },
        rArm = reach({ -0.45, 0.25, 0.75 }, "chest", { 1, -1, 0 }),
        lArm = reach({ 0.45, 0.05, 0.85 }, "chest", { -1, -1, 0 }),
        rFoot = { 0.2, 0, 0.3 },
        lFoot = { -0.2, 0, -0.35 },
    }
    local wings = {
        root = { y = 0.15, lean = -10 },
        head = { nod = -4 },
        rArm = aim({ 1, 0.15, -0.1 }, { 0.95, -0.2, 0.15 }),
        lArm = aim({ -1, 0.15, -0.1 }, { -0.95, -0.2, 0.15 }),
        rFoot = { 0.5, 0, 0 },
        lFoot = { -0.5, 0, 0 },
    }
    local rooftop = {
        root = { y = -0.15 },
        head = { nod = 18 },
        rArm = aim({ 0.45, -0.9, -0.05 }, { 0.3, -0.95, 0.05 }),
        lArm = aim({ -0.45, -0.9, -0.05 }, { -0.3, -0.95, 0.05 }),
        rFoot = { 0.45, 0, 0 },
        lFoot = { -0.45, 0, 0 },
    }
    Library.moves.capeSpread = {
        keys = {
            K(0, "smooth"),
            K(0.32, "snap", wrapped),
            K(1.0, "smooth", wrapped),
            K(1.16, "back", wings),
            K(1.75, "smooth", wings, 0.5),
            K(2.05, "smooth", rooftop),
            K(3.0, "smooth", rooftop),
            K(3.4, "smooth"),
        },
        marks = {
            M(1.14, "puff", { at = "feet", color = DARK, size = 9 }),
            M(1.16, "sparks", { at = "chest", color = DARK, size = 9 }),
            M(1.16, "ring", { at = "feet", color = DARK, size = 14, shake = 0.3 }),
        },
    }
end

-- Muzan (Asakusa alley): a hand to the brim of his hat, head low; a sharp look; the arms flared
-- as whips tear out; one finger pointed.
do
    local tip = {
        head = { nod = 22 },
        waist = { turn = -6 },
        rArm = reach({ 0.35, 0.45, 0.45 }, "head", { 1, -0.2, 0.3 }),
        lArm = aim({ -0.2, -1, 0 }, { -0.1, -1, 0.1 }),
    }
    local look = { head = { nod = -6, turn = 14 }, waist = { turn = 8 }, rArm = tip.rArm, lArm = tip.lArm }
    local flare = {
        root = { y = -0.2, lean = -10 },
        head = { nod = -10 },
        rArm = aim({ 0.9, -0.1, 0.4 }, { 0.85, 0.35, 0.4 }),
        lArm = aim({ -0.9, -0.1, 0.4 }, { -0.85, 0.35, 0.4 }),
        rFoot = { 0.3, 0, 0 },
        lFoot = { -0.3, 0, 0 },
    }
    local point = { head = { nod = 8, tilt = 10 }, rArm = aim({ 0.05, 0.05, 1 }, { 0, 0.02, 1 }), lArm = tip.lArm }
    Library.moves.demonKing = {
        keys = {
            K(0, "smooth"),
            K(0.35, "smooth", tip),
            K(1.05, "smooth", tip),
            K(1.14, "snap", look),
            K(1.5, "smooth", look),
            K(1.68, "back", flare),
            K(2.4, "smooth", flare, 1.5),
            K(2.58, "snap", point),
            K(3.15, "smooth", point),
            K(3.55, "smooth"),
        },
        marks = {
            M(1.14, "burst", { at = "head", color = RED, size = 3 }),
            M(1.68, "whips", { at = "chest", color = CRIMSON, life = 0.85 }),
            M(1.68, "ring", { at = "feet", color = CRIMSON, size = 16, shake = 0.45 }),
            M(2.58, "slash", { at = "front", color = RED, size = 8, turn = 90 }),
        },
    }
end

-- Homelander: stiff, hands clasped behind, chin dropped as the eyes light, the lasers swept
-- across, then the little smile and head tilt.
do
    local function stiff(turn, nod, tilt)
        return {
            waist = { lean = -4, turn = turn * 0.4 },
            head = { nod = nod, turn = turn, tilt = tilt },
            rArm = reach({ 0.1, 0, -0.62 }, "hips", { 1, -0.2, -0.5 }),
            lArm = reach({ -0.1, -0.08, -0.66 }, "hips", { -1, -0.2, -0.5 }),
            rFoot = { 0.15, 0, 0 },
            lFoot = { -0.15, 0, 0 },
        }
    end
    Library.moves.laserStare = {
        keys = {
            K(0, "smooth"),
            K(0.35, "smooth", stiff(0, 0, 8)),
            K(1.1, "smooth", stiff(0, 0, 8)),
            K(1.4, "antic", stiff(0, 20, 0)),
            K(1.6, "snap", stiff(-32, 8, 0)),
            K(2.35, "linear", stiff(32, 8, 0)),
            K(2.62, "back", stiff(0, -6, 15)),
            K(3.2, "smooth", stiff(0, -6, 15)),
            K(3.6, "smooth"),
        },
        marks = {
            M(1.25, "eyes", { color = RED, life = 1.2 }),
            M(1.55, "lasers", { color = RED, life = 0.85, range = 30 }),
            M(1.55, "impact", { at = "front", color = RED, size = 5, shake = 0.4 }),
        },
    }
end

-- Sukuna: a lazy smirk, his hands pressed together (Malevolent Shrine), arms flung
-- apart as the cuts fly, then a crossed cut.
do
    local smirk = {
        head = { tilt = 16, nod = -8 },
        waist = { tilt = 4 },
        lArm = reach({ -0.9, 0.1, 0.15 }, "hips", { -1, 0.1, -0.5 }),
        rArm = aim({ 0.25, -1, 0 }, { 0.2, -1, 0.1 }),
    }
    local sign = {
        root = { y = -0.1 },
        head = { nod = 6 },
        -- Elbows down and hands at the chest: a blocky arm cannot meet at the chin without
        -- the forearms covering his face.
        rArm = reach({ 0.16, -1.05, 1.1 }, "head", { 0.4, -1, 0.1 }),
        lArm = reach({ -0.16, -1.05, 1.1 }, "head", { -0.4, -1, 0.1 }),
    }
    local flung = {
        root = { y = -0.3, lean = -8 },
        head = { nod = -10 },
        rArm = aim({ 0.95, 0.25, 0.15 }, { 1, 0.35, 0.2 }),
        lArm = aim({ -0.95, 0.25, 0.15 }, { -1, 0.35, 0.2 }),
        rFoot = { 0.4, 0, 0 },
        lFoot = { -0.4, 0, 0 },
    }
    local crossed = {
        root = { y = -0.5, lean = 18 },
        head = { nod = -12 },
        rArm = aim({ -0.45, -0.1, 0.9 }, { -0.85, -0.25, 0.5 }),
        lArm = aim({ 0.45, -0.35, 0.85 }, { 0.85, -0.45, 0.4 }),
        rFoot = flung.rFoot,
        lFoot = flung.lFoot,
    }
    Library.moves.malevolentShrine = {
        keys = {
            K(0, "smooth"),
            K(0.35, "smooth", smirk),
            K(0.82, "smooth", smirk),
            K(0.96, "snap", sign),
            K(1.75, "smooth", sign, 1),
            K(1.9, "pop", flung),
            K(2.45, "smooth", flung),
            K(2.58, "snap", crossed),
            K(3.1, "smooth", crossed),
            K(3.5, "smooth"),
        },
        marks = {
            M(0.96, "ring", { at = "feet", color = CRIMSON, size = 10 }),
            M(1.88, "column", { at = "behind", color = CRIMSON, size = 12 }),
            M(1.88, "slash", { at = "right", color = RED, size = 9, turn = 30 }),
            M(1.95, "slash", { at = "left", color = WHITE, size = 9, turn = -30 }),
            M(2.02, "slash", { at = "front", color = RED, size = 8, turn = 70 }),
            M(1.9, "impact", { at = "chest", color = CRIMSON, size = 8, shake = 0.55 }),
            M(2.58, "slash", { at = "front", color = RED, size = 12, turn = -45 }),
            M(2.62, "slash", { at = "front", color = WHITE, size = 12, turn = 45 }),
        },
    }
end

-- Madara: hands behind his back, the tiger sign at his mouth, a deep breath and the Great Fire
-- Annihilation, then arms folded.
do
    local behind = {
        head = { nod = -4 },
        rArm = reach({ 0.1, 0, -0.62 }, "hips", { 1, -0.2, -0.5 }),
        lArm = reach({ -0.1, -0.08, -0.66 }, "hips", { -1, -0.2, -0.5 }),
    }
    local sign = {
        head = { nod = 10 },
        rArm = reach({ 0.12, -0.38, 0.75 }, "head", { 1, -0.7, 0 }),
        lArm = reach({ -0.12, -0.38, 0.75 }, "head", { -1, -0.7, 0 }),
    }
    local inhale =
        { root = { y = -0.1 }, waist = { lean = -20 }, head = { nod = -18 }, rArm = sign.rArm, lArm = sign.lArm }
    local breathe = {
        root = { y = -0.4, lean = 20 },
        head = { nod = -10 },
        rArm = aim({ 0.75, -0.4, -0.5 }, { 0.6, -0.4, -0.7 }),
        lArm = aim({ -0.75, -0.4, -0.5 }, { -0.6, -0.4, -0.7 }),
        rFoot = { 0.25, 0, 0.4 },
        lFoot = { -0.35, 0, -0.45 },
    }
    local folded = {
        head = { nod = 4 },
        rArm = reach({ -0.35, 0.2, 0.65 }, "chest", { 1, -1, 0 }),
        lArm = reach({ 0.35, 0.02, 0.78 }, "chest", { -1, -1, 0 }),
        rFoot = { 0.25, 0, 0 },
        lFoot = { -0.25, 0, 0 },
    }
    Library.moves.fireStyle = {
        keys = {
            K(0, "smooth"),
            K(0.35, "smooth", behind),
            K(0.8, "smooth", behind),
            K(0.94, "snap", sign),
            K(1.45, "smooth", sign),
            K(1.66, "antic", inhale),
            K(1.8, "snap", breathe),
            K(2.7, "smooth", breathe, 1.6),
            K(3.0, "smooth", folded),
            K(3.6, "smooth", folded),
            K(4.0, "smooth"),
        },
        marks = {
            M(0.94, "ring", { at = "feet", color = ORANGE, size = 8 }),
            M(1.8, "fire", { at = "mouth", color = ORANGE, life = 0.95, range = 24, size = 7 }),
            M(1.82, "impact", { at = "front", color = ORANGE, size = 7, shake = 0.5 }),
        },
    }
end

-- Darth Vader: the slow rise of a clawed hand, the squeeze, then the saber held ready.
do
    local reachOut = {
        head = { nod = 6, turn = 6 },
        rArm = aim({ 0.85, -0.2, 0.5 }, { 0.55, 0.55, 0.6 }),
        lArm = aim({ -0.25, -1, 0 }, { -0.2, -0.95, 0.25 }),
        lFoot = { -0.2, 0, 0 },
        rFoot = { 0.2, 0, 0.15 },
    }
    local squeeze = {
        head = { nod = 10, tilt = -10 },
        rArm = aim({ 0.8, 0.45, 0.4 }, { 0.15, 1, 0.2 }),
        lArm = reachOut.lArm,
        lFoot = reachOut.lFoot,
        rFoot = reachOut.rFoot,
    }
    local ready = {
        root = { y = -0.3, turn = 25 },
        head = { turn = -22, nod = 8 },
        rArm = aim({ 0.55, -0.75, 0.35 }, { 0.3, -0.45, 0.85 }),
        lArm = aim({ -0.3, -0.7, 0.65 }, { 0.4, -0.3, 0.85 }),
        rFoot = { 0.35, 0, -0.35 },
        lFoot = { -0.3, 0, 0.4 },
    }
    Library.moves.forceChoke = {
        keys = {
            K(0, "smooth"),
            K(0.65, "smooth", reachOut),
            K(1.2, "smooth", reachOut, 0.8),
            K(1.32, "snap", squeeze),
            K(1.9, "smooth", squeeze, 2),
            K(2.12, "back", ready),
            K(3.0, "smooth", ready),
            K(3.45, "smooth"),
        },
        marks = {
            M(1.32, "bolt", { at = "rHand", color = RED, size = 4 }),
            M(1.32, "ring", { at = "rHand", color = RED, size = 3 }),
            M(2.12, "impact", { at = "feet", color = RED, size = 5, shake = 0.35 }),
        },
    }
end

-- For anything else that evolves: gather, then burst.
do
    Library.moves.powerUp = {
        keys = {
            K(0, "smooth"),
            K(0.3, "antic", { root = { y = -0.4, lean = 16 }, head = { nod = 18 }, rArm = LOOSE_R, lArm = LOOSE_L }),
            K(
                0.8,
                "smooth",
                { root = { y = -0.5, lean = 20 }, head = { nod = 24 }, rArm = LOOSE_R, lArm = LOOSE_L },
                3
            ),
            K(0.95, "pop", { root = { y = 0.3, lean = -12 }, head = { nod = -20 }, rArm = SPREAD_R, lArm = SPREAD_L }),
            K(
                1.6,
                "smooth",
                { root = { y = 0.3, lean = -12 }, head = { nod = -20 }, rArm = SPREAD_R, lArm = SPREAD_L }
            ),
            K(2.0, "smooth"),
        },
        marks = {
            M(0.95, "column", { at = "feet", color = GOLD, size = 8 }),
            M(0.95, "impact", { at = "chest", color = GOLD, size = 6, shake = 0.35 }),
        },
    }
end

-- The raid villain: falls in braced, lands hard on a knee, stands up slowly.
do
    local falling = {
        root = { lean = 14 },
        head = { nod = 20 },
        rArm = aim({ 0.9, 0.35, 0 }, { 0.7, 0.7, 0.2 }),
        lArm = aim({ -0.9, 0.35, 0 }, { -0.7, 0.7, 0.2 }),
        rLeg = aim({ 0.2, -0.7, 0.7 }, { 0.15, -0.8, -0.55 }),
        lLeg = aim({ -0.2, -1, 0.1 }, { -0.15, -0.9, -0.4 }),
    }
    local landed = {
        root = { y = -1.2, lean = 30 },
        head = { nod = 28 },
        rArm = reach({ 0.5, -1.6, 0.8 }, "chest", { 1, 0, 0 }),
        lArm = aim({ -0.85, -0.45, -0.2 }, { -0.7, -0.5, 0.3 }),
        rFoot = { 0.3, 0, 0.55 },
        lFoot = { -0.35, 0, -0.65 },
    }
    Library.moves.bossDrop = {
        keys = {
            K(0, "smooth", falling),
            K(2.35, "smooth", falling, 1),
            K(2.52, "drop", landed),
            K(3.0, "smooth", landed, 1),
            K(3.6, "antic"),
        },
        marks = {
            M(2.5, "ring", { at = "feet", color = CRIMSON, size = 9, shake = 0.8 }),
            M(2.5, "puff", { at = "feet", color = DARK, size = 5 }),
        },
    }

    -- Breathing between attacks.
    Library.moves.bossIdle = {
        loop = true,
        keys = {
            K(0, "smooth"),
            K(1.1, "smooth", {
                root = { y = -0.08 },
                waist = { lean = -4 },
                head = { nod = 3 },
                rArm = aim({ 0.3, -1, 0 }, { 0.25, -1, 0.1 }),
                lArm = aim({ -0.3, -1, 0 }, { -0.25, -1, 0.1 }),
            }),
            K(2.4, "smooth"),
        },
        marks = {},
    }

    -- Short: the server removes a fallen villain after 0.6s.
    local slumped = {
        root = { y = -1.4, f = -0.9, lean = -48 },
        head = { nod = -20 },
        rArm = aim({ 0.9, -0.3, -0.3 }, { 0.8, -0.2, 0.2 }),
        lArm = aim({ -0.9, -0.3, -0.3 }, { -0.8, -0.2, 0.2 }),
    }
    Library.moves.bossDefeat = {
        keys = {
            K(0, "smooth"),
            K(0.1, "snap", {
                root = { y = 0.3, f = -0.6, lean = -30 },
                head = { nod = -30 },
                rArm = aim({ 0.8, 0.5, -0.2 }, { 0.6, 0.8, 0 }),
                lArm = aim({ -0.8, 0.5, -0.2 }, { -0.6, 0.8, 0 }),
            }),
            K(0.45, "drop", slumped),
            K(0.8, "linear", slumped),
        },
        marks = {},
    }
end

-- Which move each card does. Evolved forms have their own.
Library.units = {
    blindfold = "hollowPurple",
    showdownsensei = "honoredOne",
    sunfighter = "kamehameha",
    goldfighter = "superSaiyan",
    silverfighter = "ultraInstinct",
    soulreaper = "getsuga",
    hollowreaper = "hollowMask",
    cloudcaptain = "gearFive",
    eggheadcaptain = "rubberPistol",
    emberfox = "rasengan",
    sagefox = "rasenshuriken",
    hokagefox = "hokageCheer",
    skycaptain = "manOfSteel",
    redhairboss = "haki",
    shadowking = "arise",
    shadowlord = "monarch",
    armoredbat = "capeSpread",
    binzilla = "demonKing", -- took demonlord's raid Legendary slot (launch cast)
    goldencape = "laserStare",
    curseking = "malevolentShrine",
    ghostgeneral = "fireStyle",
    darkhelmet = "forceChoke",
}

--[[ Voxel twins (client/MoveKit/VoxMovePlayer): a block model has no joints, so a move is the whole
     body moving as one piece. A key is { t, ease, y, f, lean, turn, roll, scale, shake } where y (up)
     and f (forward) are studs for a figure 5.2 studs tall (bigger figures travel less than they
     grow), lean (+ bends forward), turn (+ to its right) and roll (+ tilts to its right) are degrees,
     scale grows it (1 = as it stands) and shake wobbles it in degrees. A key not named is 0 (scale 1)
     and "ease" shapes the way in, as Pose.EASE. Marks are the same cues as above (MoveFx), at one of
     Library.voxelAnchors, measured from the model: feet (the body's feet, in the air when it hovers),
     ground (the floor it stands on), chest, head, eyes, mouth, fistR, fistL (rHand and lHand
     answer too), hands, front, frontfeet, behind, right, left. Only the move's own two colours may
     tint an effect. Never "aura", "whips" or "blade": those need a rig.
     Library.voxel[name] is one move; Library.voxelUnits[id] is the move of a card; a card whose twin
     has none powers up. docs/VOXEL-MOVES.md has the rest. ]]
Library.voxel = {}
Library.voxelUnits = {}
Library.voxelKind = {}
Library.voxelColours = {}
Library.voxelArchetypes = {}
Library.voxelAnchors = {
    "feet",
    "ground",
    "chest",
    "head",
    "eyes",
    "mouth",
    "fistR",
    "fistL",
    "rHand",
    "lHand",
    "hands",
    "front",
    "frontfeet",
    "behind",
    "right",
    "left",
}

local function V(t, ease, fields, shake)
    local key = table.clone(fields or {})
    key.t, key.ease, key.shake = t, ease, shake
    return key
end

local function hex(code)
    return {
        tonumber(string.sub(code, 1, 2), 16),
        tonumber(string.sub(code, 3, 4), 16),
        tonumber(string.sub(code, 5, 6), 16),
    }
end

-- Neon reads by its brightness: a dark card colour is lifted to a glow of the same hue.
local function vivid(color)
    local top = math.max(color[1], color[2], color[3])
    if top >= 170 then
        return color
    elseif top < 40 then
        return { 150, 150, 160 }
    end
    local k = 170 / top
    return { math.floor(color[1] * k), math.floor(color[2] * k), math.floor(color[3] * k) }
end

local ARCH = Library.voxelArchetypes

-- Lifts off, rings spreading from the body, holds in the air and comes down.
function ARCH.hoverRing(a, b, o)
    local marks = {
        M(0.5, "column", { at = "feet", color = b, size = 6 }),
        M(0.5, "ring", { at = "ground", color = a, size = 9 }),
        M(0.95, "ring", { at = "chest", color = b, size = 5 }),
        M(1.55, "ring", { at = "chest", color = a, size = 6.5 }),
        M(2.3, "impact", { at = "ground", color = a, size = 6, shake = 0.3 }),
    }
    if o.orbs then
        table.insert(marks, M(0.6, "orb", { at = "fistR", color = b, size = 1.7, life = 1.5 }))
    end
    return {
        keys = {
            V(0, "smooth"),
            V(0.22, "antic", { y = -0.1, lean = 10 }),
            V(0.55, "back", { y = 1.6, lean = 16 }),
            V(1.7, "smooth", { y = 1.85, lean = 20 }),
            V(2.2, "smooth", { y = 1.5, lean = 12 }),
            V(2.35, "drop", { y = -0.1, lean = 6 }),
            V(2.55, "back"),
            V(2.9, "smooth"),
        },
        marks = marks,
    }
end

-- A step back, a lunge and a cut (or two, crossed).
function ARCH.lungeSlash(a, b, o)
    local keys = {
        V(0, "smooth"),
        V(0.22, "antic", { f = -0.35, turn = 28, lean = -6 }),
        V(0.42, "snap", { y = 0.05, f = 1.25, turn = -20, lean = 22 }),
        V(0.62, "smooth", { f = 1.1, turn = -14, lean = 18 }),
    }
    local marks = {
        M(0.42, "slash", { at = "front", color = a, size = 12, turn = -45 }),
        M(0.46, "slash", { at = "front", color = b, size = 12, turn = 45 }),
        M(0.44, "impact", { at = "front", color = a, size = 5, shake = 0.3 }),
    }
    if o.double then
        table.insert(keys, V(0.78, "antic", { f = 0.5, turn = 26, lean = 8 }))
        table.insert(keys, V(0.92, "snap", { y = 0.05, f = 1.4, turn = -26, lean = 24 }))
        table.insert(keys, V(1.15, "smooth", { f = 1.25, turn = -10, lean = 18 }))
        table.insert(keys, V(1.7, "smooth"))
        table.insert(marks, M(0.92, "slash", { at = "front", color = b, size = 12, turn = 45 }))
        table.insert(marks, M(0.96, "slash", { at = "front", color = a, size = 12, turn = -45 }))
        table.insert(marks, M(0.94, "impact", { at = "front", color = b, size = 5, shake = 0.3 }))
    else
        table.insert(keys, V(1.3, "smooth"))
    end
    return { keys = keys, marks = marks }
end

-- Head back, eyes lit, two beams.
function ARCH.eyeBeams(a, b)
    return {
        keys = {
            V(0, "smooth"),
            V(0.25, "antic", { y = 0.05, lean = -4 }),
            V(0.5, "back", { y = 0.3, lean = -9 }),
            V(1.6, "smooth", { y = 0.3, lean = -10 }, 1.2),
            V(2.0, "smooth"),
        },
        marks = {
            M(0.5, "eyes", { at = "eyes", color = a, life = 1.5 }),
            M(0.5, "ring", { at = "ground", color = b, size = 10 }),
            M(0.62, "lasers", { at = "eyes", color = a, life = 1, range = 24 }),
            M(0.7, "impact", { at = "front", color = b, size = 6, shake = 0.4 }),
            M(1.2, "sparks", { at = "front", color = a, size = 5 }),
        },
    }
end

-- A crouch, then the cape thrown wide: the body pops up, a double of it left behind.
function ARCH.capeFlare(a, b, o)
    local marks = {
        M(0.55, "ghost", { color = a }),
        M(0.55, "ring", { at = "ground", color = a, size = 9 }),
        M(0.58, "puff", { at = "ground", color = b, size = 6 }),
        M(0.6, "burst", { at = "chest", color = b, size = 6 }),
        M(0.9, "ghost", { color = b }),
    }
    if o.heavy then
        table.insert(marks, M(0.55, "impact", { at = "ground", color = b, size = 8, shake = 0.5 }))
    end
    return {
        keys = {
            V(0, "smooth"),
            V(0.3, "antic", { y = -0.1, lean = 12 }),
            V(0.55, "pop", { y = 0.5, lean = -6, scale = if o.heavy then 1.1 else 1.07 }),
            V(1.3, "smooth", { y = 0.1, lean = -2, scale = 1.04 }),
            V(1.7, "smooth"),
        },
        marks = marks,
    }
end

-- Up, then down hard: a shockwave from the ground (or from a fist), dust and sparks.
function ARCH.groundSlam(a, b, o)
    local marks = {
        M(0.78, "impact", { at = o.at or "ground", color = a, size = 8, shake = 0.6 }),
        M(0.78, "ring", { at = "ground", color = b, size = 13 }),
        M(0.8, "puff", { at = "ground", color = b, size = 6 }),
        M(0.85, "sparks", { at = "ground", color = a, size = 5 }),
    }
    if o.rings then
        table.insert(marks, M(0.95, "ring", { at = "ground", color = a, size = 18 }))
    end
    if o.claws then
        table.insert(marks, M(0.74, "slash", { at = "front", color = b, size = 9, turn = -70 }))
        table.insert(marks, M(0.78, "slash", { at = "front", color = a, size = 9, turn = 70 }))
    end
    return {
        keys = {
            V(0, "smooth"),
            V(0.3, "antic", { y = -0.05, lean = -8, turn = 10 }),
            V(0.6, "back", { y = 1.0, lean = -14, scale = if o.roar then 1.05 else nil }),
            V(0.78, "drop", { y = -0.1, lean = 24, f = 0.35 }),
            V(0.95, "back", { y = 0, lean = 18, f = 0.3 }),
            V(1.5, "smooth", { y = 0, lean = 16, f = 0.3 }),
            V(2.0, "smooth"),
        },
        marks = marks,
    }
end

-- A flying punch: a crouch, a streak forward, afterimages left in the air.
function ARCH.dash(a, b, o)
    local marks = {
        M(0.3, "ghost", { color = a }),
        M(0.36, "ghost", { color = b }),
        M(0.4, "burst", { at = "front", color = b, size = 7 }),
        M(0.42, "impact", { at = "front", color = a, size = 6, shake = 0.4 }),
        M(0.4, "ring", { at = "ground", color = a, size = 9 }),
        M(0.7, "ghost", { color = a }),
    }
    if o.bolts then
        table.insert(marks, M(0.5, "bolt", { at = "chest", color = a, size = 5 }))
    end
    return {
        keys = {
            V(0, "smooth"),
            V(0.2, "antic", { y = 0.05, f = -0.3, lean = 18 }),
            V(0.36, "snap", { y = 0.45, f = 1.9, lean = 46 }),
            V(0.75, "smooth", { y = 0.5, f = 2.0, lean = 50 }),
            V(1.15, "smooth", { y = 0.1, f = 1.0, lean = 20 }),
            V(1.5, "smooth"),
        },
        marks = marks,
    }
end

-- Gather, then a burst: the plain flash, and what a twin without a move does.
function ARCH.powerUp(a, b)
    return {
        keys = {
            V(0, "smooth"),
            V(0.3, "antic", { y = -0.1, lean = 10 }),
            V(0.8, "smooth", { y = -0.1, lean = 14 }, 2),
            V(0.95, "pop", { y = 0.3, lean = -8, scale = 1.06 }),
            V(1.6, "smooth", { y = 0.3, lean = -6, scale = 1.03 }),
            V(2.0, "smooth"),
        },
        marks = {
            M(0.8, "sparks", { at = "feet", color = b, size = 5 }),
            M(0.95, "column", { at = "feet", color = a, size = 8 }),
            M(0.95, "impact", { at = "chest", color = b, size = 6, shake = 0.35 }),
            M(0.97, "ring", { at = "ground", color = a, size = 10 }),
        },
    }
end

-- Raised high, lightning gathering, struck down into the ground.
function ARCH.thunderStrike(a, b)
    return {
        keys = {
            V(0, "smooth"),
            V(0.3, "antic", { lean = 8 }),
            V(0.7, "back", { y = 0.9, lean = -12 }),
            V(1.25, "smooth", { y = 0.9, lean = -12 }, 2),
            V(1.36, "snap", { y = -0.05, lean = 26, f = 0.4 }),
            V(1.9, "smooth", { lean = 12, f = 0.3 }),
            V(2.4, "smooth"),
        },
        marks = {
            M(0.7, "bolt", { at = "fistR", color = a, size = 4 }),
            M(1.0, "bolt", { at = "head", color = b, size = 5 }),
            M(1.2, "bolt", { at = "fistR", color = a, size = 5 }),
            M(1.36, "column", { at = "front", color = b, size = 9 }),
            M(1.36, "bolt", { at = "front", color = a, size = 8 }),
            M(1.36, "impact", { at = "ground", color = b, size = 8, shake = 0.6 }),
            M(1.4, "ring", { at = "ground", color = a, size = 14 }),
        },
    }
end

-- A thread flicked from the fist, then the swing: up and over in an arc, down again.
function ARCH.webSwing(a, b, o)
    local marks = {
        M(0.4, "shot", { at = "fistR", color = a, size = 1.4, range = 18, life = 0.45 }),
        M(0.42, "shot", { at = "fistR", color = b, size = 1, range = 14, life = 0.5 }),
        M(0.4, "burst", { at = "fistR", color = b, size = 3 }),
        M(0.95, "ghost", { color = a }),
        M(1.5, "ring", { at = "ground", color = a, size = 7 }),
    }
    if o.snow then
        table.insert(marks, M(0.95, "sparks", { at = "chest", color = b, size = 7 }))
    end
    if o.bolts then
        table.insert(marks, M(0.45, "bolt", { at = "fistR", color = b, size = 3 }))
    end
    return {
        keys = {
            V(0, "smooth"),
            V(0.2, "antic", { y = -0.05, lean = 8, turn = 20 }),
            V(0.4, "snap", { y = 0.1, lean = -12, turn = -12, roll = -6 }),
            V(0.65, "smooth", { y = 0.6, f = 0.5, roll = -18, turn = -30 }),
            V(0.95, "smooth", { y = 1.05, f = 1.4, roll = -26, turn = -60 }),
            V(1.25, "smooth", { y = 0.45, f = 1.0, roll = -10, turn = -30 }),
            V(1.5, "smooth", { y = -0.05, f = 0.2 }),
            V(1.85, "smooth"),
        },
        marks = marks,
    }
end

-- A deep breath, then a great breath of fire.
function ARCH.flameBurst(a, b)
    return {
        keys = {
            V(0, "smooth"),
            V(0.3, "antic", { y = 0.05, lean = -16 }),
            V(0.55, "smooth", { y = 0.1, lean = -22 }),
            V(0.65, "snap", { y = -0.05, lean = 14, f = 0.3 }),
            V(1.5, "smooth", { y = -0.05, lean = 14, f = 0.3 }, 1.6),
            V(1.9, "smooth"),
        },
        marks = {
            M(0.55, "sparks", { at = "mouth", color = a, size = 4 }),
            M(0.65, "fire", { at = "mouth", color = a, life = 0.95, range = 24, size = 7 }),
            M(0.67, "impact", { at = "front", color = b, size = 6, shake = 0.45 }),
            M(0.67, "ring", { at = "ground", color = a, size = 9 }),
        },
    }
end

-- Beats: it bobs in time and a ripple leaves it on every one, bigger each time.
function ARCH.pulse(a, b, o)
    local marks = {
        M(0.18, "ring", { at = "ground", color = a, size = 8 }),
        M(0.34, "ring", { at = "chest", color = b, size = 4 }),
        M(0.62, "ring", { at = "ground", color = a, size = 11 }),
        M(0.78, "ring", { at = "chest", color = b, size = 5 }),
        M(1.06, "ring", { at = "ground", color = a, size = 15 }),
        M(1.24, "impact", { at = "ground", color = b, size = 6, shake = 0.3 }),
    }
    if o.puff then
        table.insert(marks, M(1.06, "puff", { at = "ground", color = a, size = 6 }))
    end
    return {
        keys = {
            V(0, "smooth"),
            V(0.18, "snap", { y = -0.1, lean = 6 }),
            V(0.34, "back", { y = 0.14 }),
            V(0.62, "snap", { y = -0.1, lean = 6 }),
            V(0.78, "back", { y = 0.14 }),
            V(1.06, "snap", { y = -0.1, lean = 8 }),
            V(1.24, "pop", { y = 0.3, lean = -4, scale = 1.05 }),
            V(1.8, "smooth"),
        },
        marks = marks,
    }
end

-- Wind up, throw: a crescent, a bolt of power from the palm, or a fan of cards flying off.
function ARCH.throw(a, b, o)
    local marks, style = {}, o.style or "crescent"
    if style == "crescent" then
        marks = {
            M(0.5, "crescent", { at = "fistR", color = a, size = 6, range = 22, life = 0.7, turn = -20 }),
            M(0.5, "slash", { at = "fistR", color = b, size = 8, turn = 40 }),
            M(0.52, "sparks", { at = "fistR", color = b, size = 4 }),
        }
    elseif style == "orb" then
        marks = {
            M(0.2, "orb", { at = "fistR", color = a, size = 2.2, life = 0.35, grow = true }),
            M(0.5, "shot", { at = "fistR", color = a, size = 3, range = 26, life = 0.55 }),
            M(0.5, "impact", { at = "fistR", color = b, size = 6, shake = 0.4 }),
            M(0.52, "ring", { at = "ground", color = b, size = 9 }),
        }
    else
        marks = {
            M(0.5, "shot", { at = "fistR", color = a, size = 2, range = 22, life = 0.55, disc = true }),
            M(0.56, "shot", { at = "fistR", color = b, size = 2, range = 20, life = 0.55, disc = true }),
            M(0.62, "shot", { at = "fistR", color = a, size = 2, range = 18, life = 0.55, disc = true }),
            M(0.5, "sparks", { at = "fistR", color = b, size = 4 }),
            M(0.9, "ring", { at = "ground", color = b, size = 8 }),
        }
    end
    return {
        keys = {
            V(0, "smooth"),
            V(0.25, "antic", { f = -0.2, turn = 30, lean = -6 }),
            V(0.5, "snap", { f = 0.5, turn = -25, lean = 14 }),
            V(0.9, "smooth", { f = 0.4, turn = -15, lean = 10 }),
            V(1.3, "smooth"),
        },
        marks = marks,
    }
end

-- The raid villain (a twin block giant): falls in braced, lands hard, breathes, falls.
Library.voxel.bossDrop = {
    keys = {
        V(0, "smooth", { lean = 12 }),
        V(2.35, "smooth", { lean = 12 }, 1),
        V(2.52, "drop", { y = -0.35, lean = 24 }),
        V(3.0, "smooth", { y = -0.3, lean = 20 }, 1),
        V(3.6, "antic"),
    },
    marks = {
        M(2.5, "ring", { at = "ground", color = CRIMSON, size = 9, shake = 0.8 }),
        M(2.5, "puff", { at = "ground", color = DARK, size = 5 }),
    },
}
Library.voxel.bossIdle = {
    loop = true,
    keys = { V(0, "smooth"), V(1.1, "smooth", { y = 0.06, lean = -1.5 }), V(2.4, "smooth") },
    marks = {},
}
Library.voxel.bossDefeat = {
    keys = {
        V(0, "smooth"),
        V(0.1, "snap", { y = 0.3, f = -0.6, lean = -30 }),
        V(0.45, "drop", { y = -0.5, f = -0.9, lean = -62 }),
        V(0.8, "linear", { y = -0.5, f = -0.9, lean = -62 }),
    },
    marks = {},
}

-- The plain version of every archetype, in gold and white.
for name, make in ARCH do
    Library.voxel[name] = make(GOLD, WHITE, {})
end

--[[ Each twin's one move: archetype, the card's two colours (its AuraConfig line; tests/voxmoves
     checks them), and what makes it that card's own. ]]
local TWINS = {
    skycaptain = { "hoverRing", "2878f0", "ffd23c" },
    goldencape = { "eyeBeams", "ffcc30", "e03030" },
    purpletyrant = { "groundSlam", "a050dc", "ffd23c", { at = "fistL", rings = true } },
    moonfist = { "throw", "e6e6f0", "a0b4ff", { style = "crescent" } },
    irongenius = { "throw", "8ff0ff", "e63c1e", { style = "orb" } },
    nightbat = { "capeFlare", "1e2a50", "5a96ff" },
    webslinger = { "webSwing", "e02432", "2f62e6" },
    stormhammer = { "thunderStrike", "50a0ff", "e6f5ff" },
    invincible = { "dash", "32b4ff", "ffd21e" },
    grinningjester = { "throw", "8c3cc8", "5adc46", { style = "cards" } },
    flameskull = { "flameBurst", "ff7a14", "ffd23c" },
    armoredbat = { "capeFlare", "3c3c46", "ffb41e", { heavy = true } },
    xmas_webslinger = { "webSwing", "ff2832", "ffffff", { snow = true } },
    redspeedster = { "dash", "ffd040", "e62e1e", { bolts = true } },
    ironweb = { "lungeSlash", "c82222", "ffd040", { double = true } },
    chattymerc = { "lungeSlash", "d0282e", "ffffff", { double = true } },
    clawgrump = { "groundSlam", "ffc81e", "ffffff", { claws = true } },
    -- Black on a neon part would not show: its violet rim glows instead.
    blackgoo = { "pulse", "7846f0", "ffffff", { puff = true } },
    greensmasher = { "groundSlam", "46d23c", "a0ff64", { roar = true, rings = true } },
    blinddevil = { "pulse", "c81e28", "ff5a3c" },
    emeraldring = { "hoverRing", "28e65a", "d2f03c", { orbs = true } },
    starshield = { "powerUp", "3a6ae8", "ff4a4a" },
    nightweb = { "webSwing", "d2141e", "ff8a1e", { bolts = true } },
    drummerspider = { "pulse", "ff46aa", "28dcc8" },
}
for id, twin in TWINS do
    local a, b = vivid(hex(twin[2])), vivid(hex(twin[3]))
    Library.voxel[id] = ARCH[twin[1]](a, b, twin[4] or {})
    Library.voxelUnits[id] = id
    Library.voxelKind[id] = twin[1]
    Library.voxelColours[id] = { a = twin[2], b = twin[3] }
end

return Library
