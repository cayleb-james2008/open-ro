--[[ Generic actions every rigged voxel character can play (docs/VOXEL-RIG.md section 8), in the signature-move
     format: a short wind-up, a snap, a held pose, a small overshoot. Marks are MoveFx cues and stay quiet on
     small figures. Per-character variants live in Library.overrides[id][action]. ]]
local Actions = {}

local GOLD = { 255, 214, 50 }
local WHITE = { 235, 240, 255 }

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

-- Breathing: the rest stance is kept (arms stay where the model was built with them), the chest and head lift a
-- little and the knees settle. Loops without a seam.
Actions.idle = {
    loop = true,
    keys = {
        K(0, "smooth"),
        K(1.3, "smooth", { root = { y = -0.04 }, waist = { lean = 1.5 }, head = { nod = 2 } }),
        K(2.6, "smooth"),
    },
    marks = {},
}

-- Reveal: dip, then rise into a proud planted pose, one fist lifted, and settle.
Actions.reveal = {
    keys = {
        K(0, "smooth"),
        K(0.28, "antic", { root = { y = -0.3, lean = 10 }, head = { nod = 12 }, rArm = aim({ 0.4, -1, -0.2 }, { 0.3, -1, 0.2 }), lArm = aim({ -0.4, -1, -0.2 }, { -0.3, -1, 0.2 }) }),
        K(0.62, "back", {
            root = { y = 0.18, lean = -7 },
            waist = { lean = -5 },
            head = { nod = -10 },
            rArm = aim({ 0.35, 0.92, 0.08 }, { 0.15, 1, 0.1 }),
            lArm = reach({ -0.25, -0.05, 0.75 }, "chest", { -1, -0.5, 0 }),
            rFoot = { 0.25, 0, 0 },
            lFoot = { -0.25, 0, 0 },
        }),
        K(1.5, "smooth", {
            root = { y = 0.14, lean = -6 },
            waist = { lean = -4 },
            head = { nod = -8 },
            rArm = aim({ 0.33, 0.94, 0.06 }, { 0.14, 1, 0.08 }),
            lArm = reach({ -0.25, -0.05, 0.75 }, "chest", { -1, -0.5, 0 }),
            rFoot = { 0.25, 0, 0 },
            lFoot = { -0.25, 0, 0 },
        }),
        K(1.95, "smooth"),
    },
    marks = {
        M(0.6, "ring", { at = "feet", color = GOLD, size = 5, quiet = true }),
        M(0.62, "sparks", { at = "rHand", color = GOLD, size = 3 }),
    },
}

-- Attack: coil to the right, drive a straight right with a step, hold the reach, recover.
Actions.attack = {
    keys = {
        K(0, "smooth"),
        K(0.2, "antic", {
            root = { y = -0.22, f = -0.1, turn = 24, lean = -6 },
            waist = { turn = 14 },
            head = { turn = -32 },
            rArm = aim({ 0.75, -0.25, -0.6 }, { 0.4, 0.2, -0.9 }),
            lArm = reach({ -0.1, 0.32, 0.82 }, "chest", { -1, -0.5, -0.1 }),
        }),
        K(0.38, "back", {
            root = { y = -0.34, f = 0.34, turn = -22, lean = 12 },
            waist = { turn = -10 },
            head = { turn = 22, nod = 4 },
            rArm = aim({ 0.06, 0.06, 1 }, { 0.04, 0.1, 1 }),
            lArm = reach({ 0.12, 0.5, 0.5 }, "chest", { -1, -0.6, 0 }),
            rFoot = { 0.15, 0, 0.7 },
            lFoot = { -0.3, 0, -0.55 },
        }),
        K(0.92, "smooth", {
            root = { y = -0.3, f = 0.3, turn = -20, lean = 9 },
            waist = { turn = -9 },
            head = { turn = 20, nod = 4 },
            rArm = aim({ 0.06, 0.04, 1 }, { 0.04, 0.08, 1 }),
            lArm = reach({ 0.12, 0.5, 0.5 }, "chest", { -1, -0.6, 0 }),
            rFoot = { 0.15, 0, 0.7 },
            lFoot = { -0.3, 0, -0.55 },
        }),
        K(1.4, "smooth"),
    },
    marks = {
        M(0.4, "impact", { at = "rHand", color = WHITE, size = 3.4, shake = 0.18 }),
        M(0.4, "sparks", { at = "rHand", color = GOLD, size = 2.6 }),
    },
}

-- Hurt: snap back from the blow, a small stagger, recover.
Actions.hurt = {
    keys = {
        K(0, "smooth"),
        K(0.1, "snap", {
            root = { y = -0.12, f = -0.3, lean = -16 },
            waist = { lean = -8 },
            head = { nod = -20 },
            rArm = aim({ 0.6, -0.6, 0.5 }, { 0.5, -0.7, 0.4 }),
            lArm = aim({ -0.6, -0.5, 0.5 }, { -0.5, -0.6, 0.4 }),
            rFoot = { 0.05, 0, -0.3 },
            lFoot = { -0.05, 0, 0.2 },
        }),
        K(0.42, "smooth", { root = { y = -0.16, lean = 8 }, head = { nod = 10 }, rArm = aim({ 0.3, -1, -0.15 }, { 0.3, -1, 0.1 }), lArm = aim({ -0.3, -1, -0.15 }, { -0.3, -1, 0.1 }) }),
        K(0.78, "smooth"),
    },
    marks = {},
}

-- Defeat: stagger, drop to the knees and slump forward. Holds the fallen pose (endsAtRest = false).
Actions.defeat = {
    endsAtRest = false,
    keys = {
        K(0, "smooth"),
        K(0.14, "snap", { root = { y = 0.1, f = -0.25, lean = -18 }, head = { nod = -24 }, rArm = aim({ 0.7, 0.3, -0.2 }, { 0.6, 0.6, 0 }), lArm = aim({ -0.7, 0.3, -0.2 }, { -0.6, 0.6, 0 }) }),
        K(0.55, "drop", {
            root = { y = -0.85, f = 0.1, lean = 26 },
            waist = { lean = 16 },
            head = { nod = 26 },
            rArm = aim({ 0.3, -1, 0.1 }, { 0.25, -1, 0.35 }),
            lArm = aim({ -0.3, -1, 0.1 }, { -0.25, -1, 0.35 }),
            rFoot = { 0.05, 0, -0.3 },
            lFoot = { -0.05, 0, -0.3 },
        }),
        K(1.2, "smooth", {
            root = { y = -1.0, f = 0.12, lean = 38 },
            waist = { lean = 20 },
            head = { nod = 34 },
            rArm = aim({ 0.3, -1, 0.1 }, { 0.25, -1, 0.45 }),
            lArm = aim({ -0.3, -1, 0.1 }, { -0.25, -1, 0.45 }),
            rFoot = { 0.05, 0, -0.3 },
            lFoot = { -0.05, 0, -0.3 },
        }, 0.4),
        K(1.8, "smooth", {
            root = { y = -1.0, f = 0.12, lean = 39 },
            waist = { lean = 20 },
            head = { nod = 35 },
            rArm = aim({ 0.3, -1, 0.1 }, { 0.25, -1, 0.45 }),
            lArm = aim({ -0.3, -1, 0.1 }, { -0.25, -1, 0.45 }),
            rFoot = { 0.05, 0, -0.3 },
            lFoot = { -0.05, 0, -0.3 },
        }),
    },
    marks = {
        M(0.56, "puff", { at = "feet", color = WHITE, size = 3 }),
    },
}

-- Victory: crouch, bound up with both fists lifted, land, raise one fist in triumph, settle.
Actions.victory = {
    keys = {
        K(0, "smooth"),
        K(0.2, "antic", { root = { y = -0.38, lean = 10 }, head = { nod = 8 }, rArm = aim({ 0.4, -1, -0.2 }, { 0.35, -1, 0.1 }), lArm = aim({ -0.4, -1, -0.2 }, { -0.35, -1, 0.1 }) }),
        K(0.52, "back", {
            root = { y = 0.62, lean = -6 },
            head = { nod = -12 },
            rArm = aim({ 0.45, 0.88, 0.05 }, { 0.25, 1, 0.1 }),
            lArm = aim({ -0.45, 0.88, 0.05 }, { -0.25, 1, 0.1 }),
            rLeg = aim({ 0.1, -0.95, 0.15 }, { 0.1, -0.4, -0.9 }),
            lLeg = aim({ -0.1, -0.95, 0.15 }, { -0.1, -0.4, -0.9 }),
        }),
        K(0.95, "drop", { root = { y = -0.26, lean = 8 }, head = { nod = 6 }, rArm = aim({ 0.5, -0.6, 0.4 }, { 0.4, -0.5, 0.6 }), lArm = aim({ -0.5, -0.6, 0.4 }, { -0.4, -0.5, 0.6 }) }),
        K(1.3, "back", {
            root = { y = 0.08, lean = -5 },
            head = { nod = -8, tilt = 6 },
            rArm = aim({ 0.32, 0.94, 0.08 }, { 0.2, 1, 0.06 }),
            lArm = reach({ -0.12, -0.05, 0.78 }, "chest", { -1, -0.5, 0 }),
        }),
        K(2.1, "smooth", {
            root = { y = 0.04, lean = -4 },
            head = { nod = -6, tilt = 5 },
            rArm = aim({ 0.3, 0.95, 0.08 }, { 0.18, 1, 0.06 }),
            lArm = reach({ -0.12, -0.05, 0.78 }, "chest", { -1, -0.5, 0 }),
        }),
        K(2.55, "smooth"),
    },
    marks = {
        M(0.52, "ring", { at = "feet", color = GOLD, size = 6, quiet = true }),
        M(0.52, "sparks", { at = "hands", color = GOLD, size = 3.4 }),
        M(1.3, "ring", { at = "rHand", color = GOLD, size = 3, quiet = true }),
    },
}

return Actions