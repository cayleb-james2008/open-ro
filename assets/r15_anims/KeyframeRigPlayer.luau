--!strict
-- Zero-upload 60fps IK KeyframeSequence runtime player for R15 rigs & LocalPlayer avatars.
-- Drives Motor6D.Transform smoothly with CFrame:Lerp interpolation + crossfade, plus optional
-- anchored-NPC forward-kinematics propagation (Motor6D, Weld, RigidConstraint, WeldConstraint).

local R15AnimBank = require(script.Parent:WaitForChild("R15AnimBank"))

export type AnimClip = R15AnimBank.AnimClip

export type WeldConstraintEntry = {
    wc: WeldConstraint,
    p0: BasePart,
    p1: BasePart,
    rel: CFrame,
}

export type R6MotorEntry = {
    motor: Motor6D,
    c0Rot: CFrame,
    c0RotInv: CFrame,
}

export type FkOp = {
    kind: number, -- 1=motorFwd, 2=motorRev, 3=staticFwd, 4=staticRev
    motor: Motor6D?,
    wc: WeldConstraint?,
    p0: BasePart,
    p1: BasePart,
    cfA: CFrame,
    cfB: CFrame,
}

export type RigHandle = {
    model: Model,
    hrp: BasePart?,
    motorsByPart: { [string]: Motor6D },
    animConstraintsByPart: { [string]: AnimationConstraint },
    motorsList: { Motor6D },
    weldsList: { Weld },
    rigidsList: { RigidConstraint },
    weldConstraintsList: { WeldConstraintEntry },
    wcRelCache: { [WeldConstraint]: CFrame },
    fkOps: { FkOp },
    isR6: boolean,
    r6Motors: { [string]: R6MotorEntry },
    clipName: string,
    prevClipName: string?,
    phase: number,
    speed: number,
    fadeDuration: number,
    switchClock: number,
    startedClock: number,
    prevClock: number,
    hipScale: number,
    isAnchoredNpc: boolean,
    prevSnapshot: { [string]: CFrame },
    curPose: { [string]: CFrame },
    lastApplied: { [string]: CFrame },
    customPoseActive: boolean,
}

local MOTOR_TO_PART: { [string]: string } = {
    Root = "LowerTorso",
    Waist = "UpperTorso",
    Neck = "Head",
    RightShoulder = "RightUpperArm",
    RightElbow = "RightLowerArm",
    RightWrist = "RightHand",
    LeftShoulder = "LeftUpperArm",
    LeftElbow = "LeftLowerArm",
    LeftWrist = "LeftHand",
    RightHip = "RightUpperLeg",
    RightKnee = "RightLowerLeg",
    RightAnkle = "RightFoot",
    LeftHip = "LeftUpperLeg",
    LeftKnee = "LeftLowerLeg",
    LeftAnkle = "LeftFoot",
}

local R6_MOTOR_NAMES: { [string]: boolean } = {
    Torso = true,
    Head = true,
    ["Right Arm"] = true,
    ["Left Arm"] = true,
    ["Right Leg"] = true,
    ["Left Leg"] = true,
}

local KeyframeRigPlayer = {}
KeyframeRigPlayer.Bank = R15AnimBank

function KeyframeRigPlayer.getClip(clipName: string): AnimClip?
    return (R15AnimBank :: { [string]: any })[clipName]
end

function KeyframeRigPlayer.listClipNames(): { string }
    local out: { string } = {}
    for k, v in pairs(R15AnimBank :: { [string]: any }) do
        if type(v) == "table" and v.frames ~= nil then
            table.insert(out, k)
        end
    end
    table.sort(out)
    return out
end

local function collectJointsFrom(rig: RigHandle, root: Instance)
    for _, desc in ipairs(root:GetDescendants()) do
        if desc:IsA("Motor6D") then
            table.insert(rig.motorsList, desc)
            local partKey: string? = if desc.Part1 and desc.Part1:IsA("BasePart")
                then desc.Part1.Name
                else MOTOR_TO_PART[desc.Name]
            if partKey then
                rig.motorsByPart[partKey] = desc
            end
        elseif desc:IsA("AnimationConstraint") then
            local a1 = desc.Attachment1
            local p1 = if a1 then a1.Parent else nil
            local partKey: string? = if p1 and p1:IsA("BasePart")
                then p1.Name
                else MOTOR_TO_PART[desc.Name]
            if
                partKey
                and (not rig.animConstraintsByPart[partKey] or MOTOR_TO_PART[desc.Name] == partKey)
            then
                rig.animConstraintsByPart[partKey] = desc
            end
        elseif desc:IsA("Weld") then
            table.insert(rig.weldsList, desc)
        elseif desc:IsA("RigidConstraint") then
            table.insert(rig.rigidsList, desc)
        elseif desc:IsA("WeldConstraint") then
            local p0 = desc.Part0
            local p1 = desc.Part1
            if p0 and p1 and p0:IsA("BasePart") and p1:IsA("BasePart") then
                local cached = rig.wcRelCache[desc]
                if not cached then
                    cached = p0.CFrame:ToObjectSpace(p1.CFrame)
                    rig.wcRelCache[desc] = cached
                end
                table.insert(rig.weldConstraintsList, {
                    wc = desc,
                    p0 = p0,
                    p1 = p1,
                    rel = cached,
                })
            end
        end
    end
end

local function rebuildFkOps(rig: RigHandle)
    table.clear(rig.fkOps)
    local hrp = rig.hrp
    if not hrp or not hrp.Parent then
        return
    end
    local visited: { [BasePart]: boolean } = { [hrp] = true }
    local usedMotors: { [Motor6D]: boolean } = {}
    local usedWelds: { [Weld]: boolean } = {}
    local usedRigids: { [RigidConstraint]: boolean } = {}
    local usedWcs: { [WeldConstraint]: boolean } = {}

    for _pass = 1, 10 do
        local progressed = false
        for _, m in ipairs(rig.motorsList) do
            if not usedMotors[m] then
                local p0 = m.Part0
                local p1 = m.Part1
                if p0 and p1 then
                    if visited[p0] and not visited[p1] then
                        if rig.isAnchoredNpc and not p1.Anchored then
                            p1.Anchored = true
                        end
                        table.insert(rig.fkOps, {
                            kind = 1,
                            motor = m,
                            wc = nil,
                            p0 = p0,
                            p1 = p1,
                            cfA = m.C0,
                            cfB = m.C1:Inverse(),
                        })
                        visited[p1] = true
                        usedMotors[m] = true
                        progressed = true
                    elseif visited[p1] and not visited[p0] then
                        if rig.isAnchoredNpc and not p0.Anchored then
                            p0.Anchored = true
                        end
                        table.insert(rig.fkOps, {
                            kind = 2,
                            motor = m,
                            wc = nil,
                            p0 = p0,
                            p1 = p1,
                            cfA = m.C1,
                            cfB = m.C0:Inverse(),
                        })
                        visited[p0] = true
                        usedMotors[m] = true
                        progressed = true
                    end
                end
            end
        end
        for _, w in ipairs(rig.weldsList) do
            if not usedWelds[w] then
                local p0 = w.Part0
                local p1 = w.Part1
                if p0 and p1 then
                    if visited[p0] and not visited[p1] then
                        if rig.isAnchoredNpc and not p1.Anchored then
                            p1.Anchored = true
                        end
                        table.insert(rig.fkOps, {
                            kind = 3,
                            motor = nil,
                            wc = nil,
                            p0 = p0,
                            p1 = p1,
                            cfA = w.C0 * w.C1:Inverse(),
                            cfB = CFrame.identity,
                        })
                        visited[p1] = true
                        usedWelds[w] = true
                        progressed = true
                    elseif visited[p1] and not visited[p0] then
                        if rig.isAnchoredNpc and not p0.Anchored then
                            p0.Anchored = true
                        end
                        table.insert(rig.fkOps, {
                            kind = 4,
                            motor = nil,
                            wc = nil,
                            p0 = p0,
                            p1 = p1,
                            cfA = w.C1 * w.C0:Inverse(),
                            cfB = CFrame.identity,
                        })
                        visited[p0] = true
                        usedWelds[w] = true
                        progressed = true
                    end
                end
            end
        end
        for _, rc in ipairs(rig.rigidsList) do
            if not usedRigids[rc] then
                local a0 = rc.Attachment0
                local a1 = rc.Attachment1
                local p0 = if a0 then a0.Parent else nil
                local p1 = if a1 then a1.Parent else nil
                if a0 and a1 and p0 and p1 and p0:IsA("BasePart") and p1:IsA("BasePart") then
                    if visited[p0] and not visited[p1] then
                        if rig.isAnchoredNpc and not p1.Anchored then
                            p1.Anchored = true
                        end
                        table.insert(rig.fkOps, {
                            kind = 3,
                            motor = nil,
                            wc = nil,
                            p0 = p0,
                            p1 = p1,
                            cfA = a0.CFrame * a1.CFrame:Inverse(),
                            cfB = CFrame.identity,
                        })
                        visited[p1] = true
                        usedRigids[rc] = true
                        progressed = true
                    elseif visited[p1] and not visited[p0] then
                        if rig.isAnchoredNpc and not p0.Anchored then
                            p0.Anchored = true
                        end
                        table.insert(rig.fkOps, {
                            kind = 4,
                            motor = nil,
                            wc = nil,
                            p0 = p0,
                            p1 = p1,
                            cfA = a1.CFrame * a0.CFrame:Inverse(),
                            cfB = CFrame.identity,
                        })
                        visited[p0] = true
                        usedRigids[rc] = true
                        progressed = true
                    end
                end
            end
        end
        for _, entry in ipairs(rig.weldConstraintsList) do
            if not usedWcs[entry.wc] then
                if visited[entry.p0] and not visited[entry.p1] then
                    if rig.isAnchoredNpc and not entry.p1.Anchored then
                        entry.p1.Anchored = true
                    end
                    table.insert(rig.fkOps, {
                        kind = 3,
                        motor = nil,
                        wc = entry.wc,
                        p0 = entry.p0,
                        p1 = entry.p1,
                        cfA = entry.rel,
                        cfB = CFrame.identity,
                    })
                    visited[entry.p1] = true
                    usedWcs[entry.wc] = true
                    progressed = true
                elseif visited[entry.p1] and not visited[entry.p0] then
                    if rig.isAnchoredNpc and not entry.p0.Anchored then
                        entry.p0.Anchored = true
                    end
                    table.insert(rig.fkOps, {
                        kind = 4,
                        motor = nil,
                        wc = entry.wc,
                        p0 = entry.p0,
                        p1 = entry.p1,
                        cfA = entry.rel:Inverse(),
                        cfB = CFrame.identity,
                    })
                    visited[entry.p0] = true
                    usedWcs[entry.wc] = true
                    progressed = true
                end
            end
        end
        if not progressed then
            break
        end
    end
end

function KeyframeRigPlayer.refreshJoints(rig: RigHandle)
    table.clear(rig.motorsByPart)
    table.clear(rig.animConstraintsByPart)
    table.clear(rig.motorsList)
    table.clear(rig.weldsList)
    table.clear(rig.rigidsList)
    table.clear(rig.weldConstraintsList)
    table.clear(rig.r6Motors)

    local hrp = rig.model:FindFirstChild("HumanoidRootPart")
    rig.hrp = if hrp and hrp:IsA("BasePart") then hrp else nil

    local hum = rig.model:FindFirstChildOfClass("Humanoid")
    local hip = if hum and hum.HipHeight > 0.2 then hum.HipHeight else 2.0
    rig.hipScale = math.clamp(hip / 2.0, 0.45, 3.0)

    collectJointsFrom(rig, rig.model)

    rig.isR6 = (rig.motorsByPart["LowerTorso"] == nil and rig.motorsByPart["Torso"] ~= nil)
    if rig.isR6 then
        for r6Name, _ in pairs(R6_MOTOR_NAMES) do
            local m = rig.motorsByPart[r6Name]
            if m then
                local c0Rot = m.C0 - m.C0.Position
                rig.r6Motors[r6Name] = {
                    motor = m,
                    c0Rot = c0Rot,
                    c0RotInv = c0Rot:Inverse(),
                }
            end
        end
    end

    if rig.isAnchoredNpc then
        rebuildFkOps(rig)
    else
        table.clear(rig.fkOps)
    end
end

local function anchorModelParts(model: Model)
    for _, desc in ipairs(model:GetDescendants()) do
        if desc:IsA("BasePart") then
            desc.Anchored = true
        end
    end
end

function KeyframeRigPlayer.newRig(
    model: Model,
    initialClip: string?,
    phase: number?,
    isAnchoredNpc: boolean?
): RigHandle
    local clip = if initialClip and KeyframeRigPlayer.getClip(initialClip)
        then initialClip
        else "R15_IdleChill"
    local now = os.clock()
    local anchored = isAnchoredNpc == true
    if anchored then
        anchorModelParts(model)
    end
    local rig: RigHandle = {
        model = model,
        hrp = nil,
        motorsByPart = {},
        animConstraintsByPart = {},
        motorsList = {},
        weldsList = {},
        rigidsList = {},
        weldConstraintsList = {},
        wcRelCache = {},
        fkOps = {},
        isR6 = false,
        r6Motors = {},
        clipName = clip,
        prevClipName = nil,
        phase = phase or 0,
        speed = 1.0,
        fadeDuration = 0.14,
        switchClock = now - 1.0,
        startedClock = now,
        prevClock = now,
        hipScale = 1.0,
        isAnchoredNpc = anchored,
        prevSnapshot = {},
        curPose = {},
        lastApplied = {},
        customPoseActive = false,
    }
    KeyframeRigPlayer.refreshJoints(rig)
    return rig
end

local function sampleClipInto(
    clip: AnimClip,
    clipTime: number,
    hipScale: number,
    out: { [string]: CFrame }
)
    local times = clip.times
    local frames = clip.frames
    local n = #frames
    if n == 0 then
        return
    end
    local duration = math.max(0.01, clip.duration)
    local t = if clip.loop then (clipTime % duration) else math.clamp(clipTime, 0, duration)

    if n == 1 or t <= times[1] then
        local f = frames[1]
        for partName, cf in pairs(f) do
            if partName == "LowerTorso" and hipScale ~= 1.0 then
                local p = cf.Position * hipScale
                out[partName] = CFrame.new(p) * (cf - cf.Position)
            else
                out[partName] = cf
            end
        end
        return
    end

    if t >= times[n] then
        local f = frames[n]
        for partName, cf in pairs(f) do
            if partName == "LowerTorso" and hipScale ~= 1.0 then
                local p = cf.Position * hipScale
                out[partName] = CFrame.new(p) * (cf - cf.Position)
            else
                out[partName] = cf
            end
        end
        return
    end

    local idx = 1
    while idx < n and times[idx + 1] <= t do
        idx += 1
    end
    local ta = times[idx]
    local tb = times[idx + 1]
    local span = math.max(1e-5, tb - ta)
    local alpha = math.clamp((t - ta) / span, 0, 1)
    local fa = frames[idx]
    local fb = frames[idx + 1]
    for partName, cfa in pairs(fa) do
        local cfb = fb[partName] or cfa
        local cf = cfa:Lerp(cfb, alpha)
        if partName == "LowerTorso" and hipScale ~= 1.0 then
            local p = cf.Position * hipScale
            out[partName] = CFrame.new(p) * (cf - cf.Position)
        else
            out[partName] = cf
        end
    end
end

function KeyframeRigPlayer.setClip(
    rig: RigHandle,
    clipName: string,
    speed: number?,
    fadeDuration: number?,
    resetOneShot: boolean?
)
    local resolved = if KeyframeRigPlayer.getClip(clipName) then clipName else "R15_IdleChill"
    if speed ~= nil then
        rig.speed = speed
    end
    if rig.clipName == resolved then
        if resetOneShot then
            rig.startedClock = os.clock()
        end
        return
    end
    local now = os.clock()
    rig.customPoseActive = false
    table.clear(rig.prevSnapshot)
    for partName, cf in pairs(rig.lastApplied) do
        rig.prevSnapshot[partName] = cf
    end
    rig.prevClipName = rig.clipName
    rig.clipName = resolved
    rig.fadeDuration = fadeDuration or 0.14
    rig.switchClock = now
    rig.startedClock = now
end

function KeyframeRigPlayer.ensureCrispLocalRig(char: Model): boolean
    local motorCount = 0
    local animConstraints: { AnimationConstraint } = {}
    local ballSockets: { BallSocketConstraint } = {}
    for _, desc in ipairs(char:GetDescendants()) do
        if desc:IsA("Motor6D") and desc.Part0 ~= nil and desc.Part1 ~= nil then
            motorCount += 1
        elseif desc:IsA("AnimationConstraint") then
            table.insert(animConstraints, desc)
        elseif desc:IsA("BallSocketConstraint") then
            table.insert(ballSockets, desc)
        end
    end
    if motorCount == 0 and #animConstraints > 0 then
        for _, ac in ipairs(animConstraints) do
            ac.IsKinematic = true
        end
        for _, bsc in ipairs(ballSockets) do
            bsc.Enabled = false
        end
        return true
    end
    return false
end

function KeyframeRigPlayer.suppressDefaultAnimator(char: Model)
    local animate = char:FindFirstChild("Animate")
    if
        animate
        and (animate:IsA("LocalScript") or animate:IsA("Script"))
        and not animate.Disabled
    then
        animate.Disabled = true
    end
    local hum = char:FindFirstChildOfClass("Humanoid")
    if hum then
        local animator = hum:FindFirstChildOfClass("Animator")
        if animator then
            for _, tr in ipairs(animator:GetPlayingAnimationTracks()) do
                pcall(function()
                    tr:Stop(0)
                end)
            end
            if animator:GetAttribute("_KeyframeSuppressed") ~= true then
                animator:SetAttribute("_KeyframeSuppressed", true)
                animator.AnimationPlayed:Connect(function(tr)
                    pcall(function()
                        tr:Stop(0)
                    end)
                end)
            end
        end
    end
end

function KeyframeRigPlayer.propagateAnchored(rig: RigHandle)
    local hrp = rig.hrp
    if not hrp or not hrp.Parent then
        return
    end
    local fkOps = rig.fkOps
    if #fkOps == 0 and next(rig.motorsByPart) ~= nil then
        rebuildFkOps(rig)
        fkOps = rig.fkOps
    end
    for _, op in ipairs(fkOps) do
        local p0 = op.p0
        local p1 = op.p1
        if p0.Parent and p1.Parent then
            local kind = op.kind
            if kind == 1 then
                local m = op.motor
                if m and m.Parent then
                    p1.CFrame = p0.CFrame * op.cfA * m.Transform * op.cfB
                end
            elseif kind == 2 then
                local m = op.motor
                if m and m.Parent then
                    p0.CFrame = p1.CFrame * op.cfA * m.Transform:Inverse() * op.cfB
                end
            elseif kind == 3 then
                local wc = op.wc
                if not wc or (wc.Parent and wc.Enabled) then
                    p1.CFrame = p0.CFrame * op.cfA
                end
            else
                local wc = op.wc
                if not wc or (wc.Parent and wc.Enabled) then
                    p0.CFrame = p1.CFrame * op.cfA
                end
            end
        end
    end
end

local function applyR6Retarget(rig: RigHandle, pose: { [string]: CFrame }, rootOverlay: CFrame?)
    local r6 = rig.r6Motors
    local lt = pose["LowerTorso"] or CFrame.identity
    local ut = pose["UpperTorso"] or CFrame.identity
    local torsoDelta = CFrame.new(lt.Position) * (lt - lt.Position) * (ut - ut.Position)
    if rootOverlay then
        torsoDelta = rootOverlay * torsoDelta
    end
    local torsoEntry = r6["Torso"]
    if torsoEntry and torsoEntry.motor.Parent then
        torsoEntry.motor.Transform = torsoEntry.c0RotInv * torsoDelta * torsoEntry.c0Rot
    end

    local cfZero = CFrame.new()

    local hd = pose["Head"]
    local hdEntry = r6["Head"]
    if hd and hdEntry and hdEntry.motor.Parent then
        local q = hd - hd.Position
        hdEntry.motor.Transform = hdEntry.c0RotInv * q * hdEntry.c0Rot
    end

    local rUa = pose["RightUpperArm"]
    local rLa = pose["RightLowerArm"]
    local rArmEntry = r6["Right Arm"]
    if rArmEntry and rArmEntry.motor.Parent then
        local uRot = if rUa then (rUa - rUa.Position) else cfZero
        local lRot = if rLa then (rLa - rLa.Position) else cfZero
        local q = uRot * cfZero:Lerp(lRot, 0.45)
        rArmEntry.motor.Transform = rArmEntry.c0RotInv * q * rArmEntry.c0Rot
    end

    local lUa = pose["LeftUpperArm"]
    local lLa = pose["LeftLowerArm"]
    local lArmEntry = r6["Left Arm"]
    if lArmEntry and lArmEntry.motor.Parent then
        local uRot = if lUa then (lUa - lUa.Position) else cfZero
        local lRot = if lLa then (lLa - lLa.Position) else cfZero
        local q = uRot * cfZero:Lerp(lRot, 0.45)
        lArmEntry.motor.Transform = lArmEntry.c0RotInv * q * lArmEntry.c0Rot
    end

    local rUl = pose["RightUpperLeg"]
    local rLl = pose["RightLowerLeg"]
    local rLegEntry = r6["Right Leg"]
    if rLegEntry and rLegEntry.motor.Parent then
        local uRot = if rUl then (rUl - rUl.Position) else cfZero
        local lRot = if rLl then (rLl - rLl.Position) else cfZero
        local q = uRot * cfZero:Lerp(lRot, 0.35)
        rLegEntry.motor.Transform = rLegEntry.c0RotInv * q * rLegEntry.c0Rot
    end

    local lUl = pose["LeftUpperLeg"]
    local lLl = pose["LeftLowerLeg"]
    local lLegEntry = r6["Left Leg"]
    if lLegEntry and lLegEntry.motor.Parent then
        local uRot = if lUl then (lUl - lUl.Position) else cfZero
        local lRot = if lLl then (lLl - lLl.Position) else cfZero
        local q = uRot * cfZero:Lerp(lRot, 0.35)
        lLegEntry.motor.Transform = lLegEntry.c0RotInv * q * lLegEntry.c0Rot
    end
end

function KeyframeRigPlayer.getJointCounts(rig: RigHandle): (number, number)
    local mCount = 0
    for _ in pairs(rig.motorsByPart) do
        mCount += 1
    end
    local acCount = 0
    for _ in pairs(rig.animConstraintsByPart) do
        acCount += 1
    end
    return mCount, acCount
end

function KeyframeRigPlayer.applyPoseMap(
    rig: RigHandle,
    pose: { [string]: CFrame },
    rootOverlay: CFrame?
)
    rig.customPoseActive = true
    if next(rig.motorsByPart) == nil and next(rig.animConstraintsByPart) == nil then
        KeyframeRigPlayer.refreshJoints(rig)
    end
    if rig.isR6 then
        applyR6Retarget(rig, pose, rootOverlay)
    else
        for partName, targetCf in pairs(pose) do
            local applied = if partName == "LowerTorso" and rootOverlay
                then (rootOverlay * targetCf)
                else targetCf
            rig.lastApplied[partName] = applied
            local motor = rig.motorsByPart[partName]
            if motor and motor.Parent then
                motor.Transform = applied
            end
            local ac = rig.animConstraintsByPart[partName]
            if ac and ac.Parent then
                ac.Transform = applied
            end
        end
    end
    if rig.isAnchoredNpc then
        KeyframeRigPlayer.propagateAnchored(rig)
    end
end

function KeyframeRigPlayer.step(rig: RigHandle, now: number, rootOverlay: CFrame?)
    rig.customPoseActive = false
    local clip = KeyframeRigPlayer.getClip(rig.clipName)
    if not clip then
        return
    end
    if next(rig.motorsByPart) == nil and next(rig.animConstraintsByPart) == nil then
        KeyframeRigPlayer.refreshJoints(rig)
    end

    local elapsed = if clip.loop
        then (now + rig.phase) * math.max(0.1, rig.speed)
        else (now - rig.startedClock) * math.max(0.1, rig.speed)

    sampleClipInto(clip, elapsed, rig.hipScale, rig.curPose)

    local fadeT = 1.0
    if rig.fadeDuration > 0.001 and next(rig.prevSnapshot) ~= nil then
        fadeT = math.clamp((now - rig.switchClock) / rig.fadeDuration, 0, 1)
    end

    if rig.isR6 then
        for partName, targetCf in pairs(rig.curPose) do
            local applied = targetCf
            if fadeT < 1.0 then
                local prevCf = rig.prevSnapshot[partName]
                if prevCf then
                    applied = prevCf:Lerp(targetCf, fadeT)
                end
            end
            rig.lastApplied[partName] = applied
        end
        applyR6Retarget(rig, rig.lastApplied, rootOverlay)
    else
        for partName, targetCf in pairs(rig.curPose) do
            local applied = targetCf
            if fadeT < 1.0 then
                local prevCf = rig.prevSnapshot[partName]
                if prevCf then
                    applied = prevCf:Lerp(targetCf, fadeT)
                end
            end
            if partName == "LowerTorso" and rootOverlay then
                applied = rootOverlay * applied
            end
            rig.lastApplied[partName] = applied
            local motor = rig.motorsByPart[partName]
            if motor and motor.Parent then
                motor.Transform = applied
            end
            local ac = rig.animConstraintsByPart[partName]
            if ac and ac.Parent then
                ac.Transform = applied
            end
        end
    end

    if rig.isAnchoredNpc then
        KeyframeRigPlayer.propagateAnchored(rig)
    end
end

function KeyframeRigPlayer.stepImmediate(rig: RigHandle, rootOverlay: CFrame?)
    if next(rig.motorsByPart) == nil and next(rig.animConstraintsByPart) == nil then
        KeyframeRigPlayer.refreshJoints(rig)
    end
    if rig.customPoseActive and next(rig.lastApplied) ~= nil then
        KeyframeRigPlayer.applyPoseMap(rig, rig.lastApplied, rootOverlay)
        return
    end
    KeyframeRigPlayer.step(rig, os.clock(), rootOverlay)
end

return KeyframeRigPlayer
