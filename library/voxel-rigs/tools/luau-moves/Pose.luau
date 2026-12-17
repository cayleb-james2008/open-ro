--[[ Pose maths for signature moves on the blocky R15 cast. Pure: no services, so specs run it.
     Character space: x = the character's right, y = up, f = forward. Angles in degrees:
     lean (+ bends forward), turn (+ turns to its right), tilt (+ to its right), nod (+ chin down).
     Arms are aimed (up, fore) or reach a point (hand, at = "chest" | "head" | "hips"). Legs keep
     their feet planted (foot = an offset from the rest ankle) unless aimed (up, low). ]]
local Pose = {}

local IDENTITY = CFrame.new()
local DOWN = Vector3.new(0, -1, 0)

-- Parents before children. A joint is named after the part it moves, as Roblox names rig attachments.
Pose.PARTS = {
    { name = "LowerTorso", parent = "HumanoidRootPart", joint = "Root" },
    { name = "UpperTorso", parent = "LowerTorso", joint = "Waist" },
    { name = "Head", parent = "UpperTorso", joint = "Neck" },
    { name = "RightUpperArm", parent = "UpperTorso", joint = "RightShoulder" },
    { name = "RightLowerArm", parent = "RightUpperArm", joint = "RightElbow" },
    { name = "RightHand", parent = "RightLowerArm", joint = "RightWrist" },
    { name = "LeftUpperArm", parent = "UpperTorso", joint = "LeftShoulder" },
    { name = "LeftLowerArm", parent = "LeftUpperArm", joint = "LeftElbow" },
    { name = "LeftHand", parent = "LeftLowerArm", joint = "LeftWrist" },
    { name = "RightUpperLeg", parent = "LowerTorso", joint = "RightHip" },
    { name = "RightLowerLeg", parent = "RightUpperLeg", joint = "RightKnee" },
    { name = "RightFoot", parent = "RightLowerLeg", joint = "RightAnkle" },
    { name = "LeftUpperLeg", parent = "LowerTorso", joint = "LeftHip" },
    { name = "LeftLowerLeg", parent = "LeftUpperLeg", joint = "LeftKnee" },
    { name = "LeftFoot", parent = "LeftLowerLeg", joint = "LeftAnkle" },
}

local PARENT = {}
for _, part in Pose.PARTS do
    PARENT[part.name] = part.parent
end

-- The reach of a blocky arm and leg at scale 1, used to scale authored offsets to any rig.
local NOMINAL_ARM = 1.62
local NOMINAL_LEG = 1.75

local function vector(value)
    return Vector3.new(value[1], value[2], -value[3])
end

local function turned(lean, turn, tilt)
    return CFrame.fromOrientation(math.rad(-(lean or 0)), math.rad(-(turn or 0)), math.rad(-(tilt or 0)))
end

local function spin(cframe)
    return cframe - cframe.Position
end

-- The shortest rotation that takes straight down to `direction`.
local function swing(direction)
    local axis = DOWN:Cross(direction)
    if axis.Magnitude < 1e-4 then
        axis = Vector3.new(1, 0, 0)
    end
    return CFrame.fromAxisAngle(axis.Unit, math.acos(math.clamp(DOWN:Dot(direction), -1, 1)))
end

--[[ Which way the next segment bends, at right angles to `u`. A nearly straight limb keeps the
     natural bend, so the upper part does not twist for a small difference. ]]
local function bendAxis(u, f, natural)
    local off = f - u * f:Dot(u)
    local default = swing(u):VectorToWorldSpace(natural)
    local weight = math.max(0, 0.3 - off.Magnitude)
    local mixed = off + default * weight
    mixed = mixed - u * mixed:Dot(u)
    if mixed.Magnitude < 1e-4 then
        mixed = default
    end
    return mixed.Unit
end

-- Rotation that points a resting arm (down) along `u`, with its elbow bending toward `f`.
local function armRotation(u, f)
    local b = bendAxis(u, f, Vector3.new(0, 0, -1))
    return CFrame.fromMatrix(Vector3.new(), u:Cross(b), -u, -b), math.acos(math.clamp(u:Dot(f), -1, 1))
end

local function legRotation(u, f)
    local b = bendAxis(u, f, Vector3.new(0, 0, 1))
    return CFrame.fromMatrix(Vector3.new(), b:Cross(u), -u, b), math.acos(math.clamp(u:Dot(f), -1, 1))
end

-- The shortest rotation taking unit vector `from` onto unit vector `to`.
local function arc(from, to)
    local axis = from:Cross(to)
    if axis.Magnitude < 1e-5 then
        if from:Dot(to) > 0 then
            return IDENTITY
        end
        axis = from:Cross(Vector3.new(1, 0, 0))
    end
    return CFrame.fromAxisAngle(axis.Unit, math.acos(math.clamp(from:Dot(to), -1, 1)))
end

--[[ A two-part limb from `joint` to `goal` (exact): the rotation of its upper part and the bend
     of the middle joint, that joint turned toward `pole`. `out` is the sideways offset of the
     blocky arm's middle line; `side` is which way the lower part folds (-1 elbow, 1 knee). ]]
local function twoBone(joint, goal, out, a, b, pole, side)
    local line = goal - joint
    local near = math.sqrt(out * out + (a - b) * (a - b))
    local far = math.sqrt(out * out + (a + b) * (a + b))
    local distance = math.clamp(line.Magnitude, near + 0.05, far - 0.001)
    local n = if line.Magnitude > 1e-4 then line.Unit else DOWN
    local cosine = (distance * distance - out * out - a * a - b * b) / (2 * a * b)
    local bend = math.min(math.acos(math.clamp(cosine, -1, 1)), math.rad(155))
    local upper = Vector3.new(out, -a, 0)
    local reachTo = upper + Vector3.new(0, -b * math.cos(bend), side * b * math.sin(bend))
    local r = arc(reachTo.Unit, n)
    local middle = r:VectorToWorldSpace(upper)
    local have = middle - n * middle:Dot(n)
    local want = pole - n * pole:Dot(n)
    if have.Magnitude > 1e-4 and want.Magnitude > 1e-4 then
        r = CFrame.fromAxisAngle(n, math.atan2(have:Cross(want):Dot(n), have:Dot(want))) * r
    end
    return r, bend
end

--[[ Clamp a joint move's rotation to `limit` degrees (the figure's seam-aware limit: the largest
     turn at which its joint covers still hide the gap, docs/VOXEL-RIG.md). Position is kept. ]]
local function clampMove(move, limit)
    if not limit or move == IDENTITY then
        return move
    end
    local _, _, _, r00, r01, r02, r10, r11, r12, r20, r21, r22 = move:GetComponents()
    local trace = r00 + r11 + r22
    local w = math.sqrt(math.max(0, 1 + trace)) / 2
    local angle = 2 * math.acos(math.clamp(w, -1, 1))
    local limitRad = math.rad(limit)
    if angle <= limitRad or angle < 1e-6 then
        return move
    end
    local s = math.sqrt(math.max(0, (1 - w * w)))
    if s < 1e-6 then
        return move
    end
    local axis = Vector3.new((r21 - r12) / (2 * s), (r02 - r20) / (2 * s), (r10 - r01) / (2 * s))
    local spin = CFrame.fromAxisAngle(axis.Unit, limitRad)
    return CFrame.new(move.Position) * spin
end

-- Joint CFrames with the part moves in `tf`, from the root.
function Pose.fk(rig, tf, base)
    local cf = { HumanoidRootPart = base or IDENTITY }
    for _, part in Pose.PARTS do
        local joint = rig.joints[part.name]
        if joint then
            local move = tf[part.name] or IDENTITY
            if rig.limits and rig.limits[part.name] then
                move = clampMove(move, rig.limits[part.name])
            end
            cf[part.name] = cf[part.parent] * joint.c0 * move * joint.c1inv
        end
    end
    return cf
end

--[[ joints[partName] = { c0, c1inv }, so that child = parent * c0 * move * c1inv.
     Measures the limbs from the rest pose. ]]
function Pose.rig(joints)
    local rig: any = { joints = joints, fix = {}, limits = {} }
    for name, joint in joints do
        if joint.limit then
            rig.limits[name] = joint.limit
        end
    end
    --[[ A limb part whose model is not built hanging straight down says which way it lies (joints[part].axis,
         a vector from its joint toward the next one at rest). Its moves then turn that axis, not "down". ]]
    for name, joint in joints do
        if joint.axis and joint.axis.Magnitude > 1e-4 then
            local axis = joint.axis.Unit
            if axis:Dot(DOWN) < 0.9999 then
                rig.fix[name] = arc(axis, DOWN)
            end
        end
    end
    local rest = Pose.fk(rig, {})
    rig.rest = rest
    local function at(parent, part)
        return (rest[parent] * joints[part].c0).Position
    end
    rig.arm, rig.leg = {}, {}
    for _, side in { "Right", "Left" } do
        local shoulder = at("UpperTorso", side .. "UpperArm")
        local elbow = at(side .. "UpperArm", side .. "LowerArm")
        local hand = rest[side .. "Hand"].Position
        -- The blocky arm's middle line sits outside the shoulder joint.
        local out = rest.UpperTorso:VectorToObjectSpace(elbow - shoulder).X
        if rig.fix[side .. "UpperArm"] then
            out = 0 -- a leaning arm is measured along its own axis
        end
        rig.arm[side] = {
            out = Vector3.new(out, 0, 0),
            a = (elbow - (shoulder + rest.UpperTorso:VectorToWorldSpace(Vector3.new(out, 0, 0)))).Magnitude,
            b = (hand - elbow).Magnitude,
        }
        local hip = at("LowerTorso", side .. "UpperLeg")
        local knee = at(side .. "UpperLeg", side .. "LowerLeg")
        local ankle = at(side .. "LowerLeg", side .. "Foot")
        rig.leg[side] = { a = (knee - hip).Magnitude, b = (ankle - knee).Magnitude, ankle = ankle }
    end
    rig.armScale = (rig.arm.Right.a + rig.arm.Right.b) / NOMINAL_ARM
    rig.scale = (rig.leg.Right.a + rig.leg.Right.b) / NOMINAL_LEG
    return rig
end

--[[ A part move for a wanted rotation `r` relative to the parent part (as if both hung straight down: a part built
     leaning is turned back to that frame by its rest axis). ]]
local function move(rig, name, r, shift)
    local joint = rig.joints[name]
    local c0, c1 = spin(joint.c0), spin(joint.c1inv):Inverse()
    local parent = rig.fix[PARENT[name]]
    if parent then
        r = parent:Inverse() * r
    end
    local made = c0:Inverse() * (r * (rig.fix[name] or IDENTITY)) * c1
    if shift then
        local axis = joint.axis
        made = made
            * CFrame.new(if axis and axis.Magnitude > 1e-4 then axis.Unit * shift else Vector3.new(0, -shift, 0))
    end
    return made
end

local function solveArm(rig, tf, cf, side, spec)
    if not spec then
        return
    end
    local mirror = if side == "Right" then 1 else -1
    local measure = rig.arm[side]
    local torso = spin(cf.UpperTorso)
    local upperName, lowerName = side .. "UpperArm", side .. "LowerArm"
    local r, angle
    if spec.hand then
        local anchorName = if spec.at == "head" then "Head" elseif spec.at == "hips" then "LowerTorso" else "UpperTorso"
        local goal = cf[anchorName] * (vector(spec.hand) * rig.armScale)
        local pole = torso:VectorToWorldSpace(vector(spec.elbow or { mirror, -0.5, -0.4 }))
        local shoulder = (cf.UpperTorso * rig.joints[upperName].c0).Position
        local world
        world, angle = twoBone(shoulder, goal, measure.out.X, measure.a, measure.b, pole, -1)
        r = torso:Inverse() * world
    else
        local u = torso:VectorToObjectSpace(vector(spec.up).Unit)
        local f = torso:VectorToObjectSpace(vector(spec.fore or spec.up).Unit)
        r, angle = armRotation(u, f)
    end
    tf[upperName] = move(rig, upperName, r)
    tf[lowerName] = move(rig, lowerName, CFrame.Angles(angle, 0, 0), spec.stretch and spec.stretch * rig.armScale)
    if spec.wrist then
        tf[side .. "Hand"] = move(rig, side .. "Hand", turned(spec.wrist.lean, spec.wrist.turn, spec.wrist.tilt))
    elseif rig.fix[lowerName] then
        tf[side .. "Hand"] = move(rig, side .. "Hand", IDENTITY)
    end
end

local function solveLeg(rig, tf, cf, side, spec, rootTurn)
    local upperName, lowerName, footName = side .. "UpperLeg", side .. "LowerLeg", side .. "Foot"
    local hips = spin(cf.LowerTorso)
    local measure = rig.leg[side]
    local r, angle
    local flat = not (spec and spec.up)
    if flat then
        local offset = if spec then vector(spec.foot or spec) else Vector3.new()
        local goal = measure.ankle + offset * rig.scale
        local hip = (cf.LowerTorso * rig.joints[upperName].c0).Position
        local knee = if side == "Right" then Vector3.new(0.15, 0, -1) else Vector3.new(-0.15, 0, -1)
        local pole = CFrame.Angles(0, rootTurn, 0):VectorToWorldSpace(knee)
        local world
        world, angle = twoBone(hip, goal, 0, measure.a, measure.b, pole, 1)
        r = hips:Inverse() * world
    else
        local u = hips:VectorToObjectSpace(vector(spec.up).Unit)
        local f = hips:VectorToObjectSpace(vector(spec.low or spec.fore or spec.up).Unit)
        r, angle = legRotation(u, f)
    end
    tf[upperName] = move(rig, upperName, r)
    tf[lowerName] = move(rig, lowerName, CFrame.Angles(-angle, 0, 0))
    if flat then
        local shin = hips * r * CFrame.Angles(-angle, 0, 0)
        tf[footName] = move(rig, footName, shin:Inverse() * CFrame.Angles(0, rootTurn, 0))
    elseif rig.fix[lowerName] then
        tf[footName] = move(rig, footName, IDENTITY)
    end
end

-- One authored pose as part moves. An empty pose is the rest pose.
function Pose.solve(rig, spec)
    local tf = {}
    if next(spec) == nil then
        return tf
    end
    local root = spec.root or {}
    local k = rig.scale
    tf.LowerTorso = CFrame.new((root.x or 0) * k, (root.y or 0) * k, -(root.f or 0) * k)
        * turned(root.lean, root.turn, root.tilt)
    local waist = spec.waist or {}
    tf.UpperTorso = turned(waist.lean, waist.turn, waist.tilt)
    local head = spec.head or {}
    tf.Head = turned(head.nod, head.turn, head.tilt)
    local cf = Pose.fk(rig, tf)
    solveArm(rig, tf, cf, "Right", spec.rArm)
    solveArm(rig, tf, cf, "Left", spec.lArm)
    local rootTurn = -math.rad(root.turn or 0)
    solveLeg(rig, tf, cf, "Right", spec.rLeg or spec.rFoot, rootTurn)
    solveLeg(rig, tf, cf, "Left", spec.lLeg or spec.lFoot, rootTurn)
    return tf
end

local function overshoot(a, s)
    return 1 + (s + 1) * (a - 1) ^ 3 + s * (a - 1) ^ 2
end

Pose.EASE = {
    linear = function(a)
        return a
    end,
    smooth = function(a)
        return a * a * (3 - 2 * a)
    end,
    antic = function(a)
        return if a < 0.5 then 4 * a * a * a else 1 - (-2 * a + 2) ^ 3 / 2
    end,
    snap = function(a)
        return 1 - (1 - a) ^ 4
    end,
    back = function(a)
        return overshoot(a, 1.7)
    end,
    pop = function(a)
        return overshoot(a, 2.8)
    end,
    drop = function(a)
        return a * a * a
    end,
}

-- Between two part moves. `alpha` may pass 1 (overshoot) or dip under 0.
function Pose.blend(a, b, alpha)
    if a == b then
        return a
    end
    if alpha >= 0 and alpha <= 1 then
        return a:Lerp(b, alpha)
    end
    local axis, angle = spin(a):ToObjectSpace(spin(b)):ToAxisAngle()
    local position = a.Position + (b.Position - a.Position) * alpha
    if math.abs(angle) < 1e-5 or axis.Magnitude < 1e-5 then
        return spin(b) + position
    end
    return (spin(a) * CFrame.fromAxisAngle(axis, angle * alpha)) + position
end

--[[ A move's keys ({ time, ease, pose, shake = degrees }) solved for one rig. `ease` shapes the
     way in to its key. ]]
function Pose.compile(rig, data)
    local keys = {}
    for index, key in data.keys do
        keys[index] = { t = key.t, ease = key.ease, tf = Pose.solve(rig, key.pose), shake = key.shake }
    end
    return { keys = keys, length = keys[#keys].t }
end

local SHAKEN = { "UpperTorso", "Head", "RightUpperArm", "LeftUpperArm", "RightLowerArm", "LeftLowerArm" }

-- The part moves at time `t`.
function Pose.sample(compiled, t)
    local keys = compiled.keys
    local index = 1
    while keys[index + 1] and keys[index + 1].t <= t do
        index += 1
    end
    local a, b = keys[index], keys[index + 1]
    if not b then
        return table.clone(a.tf)
    end
    local span = b.t - a.t
    local alpha = if span > 0 then Pose.EASE[b.ease](math.clamp((t - a.t) / span, 0, 1)) else 1
    local out = {}
    for _, part in Pose.PARTS do
        local from, to = a.tf[part.name], b.tf[part.name]
        if from or to then
            out[part.name] = Pose.blend(from or IDENTITY, to or IDENTITY, alpha)
        end
    end
    -- Trembling while power builds.
    if b.shake then
        local size = math.rad(b.shake)
        for order, name in SHAKEN do
            local wobble = CFrame.Angles(math.sin(t * 61 + order) * size, 0, math.sin(t * 47 + order * 2) * size)
            out[name] = (out[name] or IDENTITY) * wobble
        end
    end
    return out
end

return Pose
