local fs = require("@lune/fs")
local luau = require("@lune/luau")
local serde = require("@lune/serde")
local process = require("@lune/process")
local roblox = require("@lune/roblox")

local CFrame, Vector3 = roblox.CFrame, roblox.Vector3

local function load(path, env)
    return luau.load(fs.readFile(path), { debugName = path, environment = env })()
end
local env = { CFrame = CFrame, Vector3 = Vector3, math = math, next = next, table = table, string = string, ipairs = ipairs, pairs = pairs, type = type, tostring = tostring }
local function movesPath(name)
    for _, p in ipairs({ "src/shared/Moves/" .. name, "tools/luau-moves/" .. name, "luau-moves/" .. name }) do
        local ok = pcall(function()
            return fs.readFile(p)
        end)
        if ok then
            return p
        end
    end
    return "src/shared/Moves/" .. name
end
local Pose = load(movesPath("Pose.luau"), env)
local Library = load(movesPath("Library.luau"), env)
local Actions = {}
pcall(function()
    Actions = load(movesPath("Actions.luau"), env)
end)
local Extra = nil
if process.args[4] then
    Extra = load(process.args[4], env)
end
local rigPath, outPath, mode = process.args[1], process.args[2], process.args[3] or "all"
local data = serde.decode("json", fs.readFile(rigPath)).spec

local function vec(v)
    return Vector3.new(v[1], v[2], v[3])
end

local parts = data.parts
local joints = {}
for name, joint in data.joints do
    local parent = parts[joint.parent]
    local own = parts[name]
    local axis = data.axis[name]
    joints[name] = {
        c0 = CFrame.new(vec(joint.a)),
        c1inv = CFrame.new(-vec(joint.b)):Inverse():Inverse(),
        axis = if axis then vec(axis) else nil,
    }
    -- child = parent * c0 * move * c1inv: c1inv carries the joint-to-part-origin offset
    joints[name].c1inv = CFrame.new(-vec(joint.b))
end
local rig = Pose.rig(joints)
local base = CFrame.new(vec(parts.HumanoidRootPart.c))

local function frames(tf)
    local cf = Pose.fk(rig, tf, base)
    local out = {}
    for name in parts do
        if cf[name] then
            local c = { cf[name]:GetComponents() }
            out[name] = c
        end
    end
    return out
end

local result = { rig = { scale = rig.scale, armScale = rig.armScale }, rest = frames({}), poses = {} }

-- Plain test poses: every limb through its range, then the head and spine.
local TEST = {
    arms_up = { rArm = { up = { 0.2, 1, 0 }, fore = { 0.2, 1, 0 } }, lArm = { up = { -0.2, 1, 0 }, fore = { -0.2, 1, 0 } } },
    arms_forward = { rArm = { up = { 0, 0, 1 }, fore = { 0, 0, 1 } }, lArm = { up = { 0, 0, 1 }, fore = { 0, 0, 1 } } },
    arms_t = { rArm = { up = { 1, 0, 0 }, fore = { 1, 0, 0 } }, lArm = { up = { -1, 0, 0 }, fore = { -1, 0, 0 } } },
    elbows_bent = { rArm = { up = { 0.3, -0.2, 0.9 }, fore = { 0.2, 0.9, 0.4 } }, lArm = { up = { -0.3, -0.2, 0.9 }, fore = { -0.2, 0.9, 0.4 } } },
    hands_chest = { rArm = { hand = { 0.2, 0, 0.95 }, at = "chest", elbow = { 1, -0.3, -0.2 } }, lArm = { hand = { -0.2, 0, 0.95 }, at = "chest", elbow = { -1, -0.3, -0.2 } } },
    arms_back = { rArm = { up = { 0.3, -0.3, -1 }, fore = { 0.3, -0.3, -1 } }, lArm = { up = { -0.3, -0.3, -1 }, fore = { -0.3, -0.3, -1 } } },
    arms_hang = { rArm = { up = { 0.1, -1, 0 }, fore = { 0.1, -1, 0 } }, lArm = { up = { -0.1, -1, 0 }, fore = { -0.1, -1, 0 } } },
    crouch = { root = { y = -0.6, lean = 20 } },
    lean_fwd = { root = { lean = 25 }, waist = { lean = 15 }, head = { nod = 20 } },
    lean_back = { root = { lean = -15 }, waist = { lean = -15 }, head = { nod = -25 } },
    twist = { waist = { turn = 40 }, head = { turn = -50 }, root = { turn = 20 } },
    kick = { rLeg = { up = { 0, 0, 1 }, fore = { 0, 0, 1 } } },
    knee_up = { lLeg = { up = { -0.15, -0.2, 1 }, fore = { -0.1, -1, 0.2 } } },
    lunge = { root = { y = -0.4, f = 0.4 }, rFoot = { 0.15, 0, 0.75 }, lFoot = { -0.35, 0, -0.65 } },
    split_legs = { rLeg = { up = { 1, -1, 0 }, fore = { 1, -1, 0 } }, lLeg = { up = { -1, -1, 0 }, fore = { -1, -1, 0 } } },
    head_tilt = { head = { nod = 25, tilt = 25, turn = 40 } },
}

local order = {}
for name in TEST do
    table.insert(order, name)
end
table.sort(order)
if mode == "poses" or mode == "all" or mode == "batch" then
    for _, name in order do
        result.poses[name] = { source = "test", tf = frames(Pose.solve(rig, TEST[name])) }
    end
end
if mode == "moves" or mode == "all" then
    local names = {}
    for name in Library.moves do
        table.insert(names, name)
    end
    table.sort(names)
    for _, name in names do
        local compiled = Pose.compile(rig, Library.moves[name])
        for index, key in compiled.keys do
            result.poses[`{name}@{index}`] =
                { source = "move", move = name, t = key.t, rubber = Library.moves[name].rubber == true, tf = frames(key.tf) }
        end
    end
end
local function evalActions(actions, prefix)
    local names = {}
    for name in actions do
        table.insert(names, name)
    end
    table.sort(names)
    for _, name in names do
        local move = actions[name]
        if type(move) == "table" and move.keys then
            local compiled = Pose.compile(rig, move)
            for index, key in compiled.keys do
                result.poses[prefix .. ":" .. name .. "@" .. tostring(index)] =
                    { source = "action", move = name, t = key.t, rubber = move.rubber == true, tf = frames(key.tf) }
            end
        end
    end
end
if mode == "actions" or mode == "all" or mode == "batch" then
    evalActions(Actions, "action")
end
if Extra and (mode == "actions" or mode == "all" or mode == "batch" or mode == "extra") then
    if Extra.keys then
        evalActions({ retargeted = Extra }, "extra")
    else
        evalActions(Extra, "extra")
    end
end
fs.writeFile(outPath, serde.encode("json", result))
print(`wrote {outPath}: {#order} test poses, rig scale {rig.scale}`)