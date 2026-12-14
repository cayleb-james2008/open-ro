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

export type RigHandle = {
  model: Model,
  motorsByPart: { [string]: Motor6D },
  motorsList: { Motor6D },
  weldsList: { Weld },
  rigidsList: { RigidConstraint },
  weldConstraintsList: { WeldConstraintEntry },
  wcRelCache: { [WeldConstraint]: CFrame },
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

function KeyframeRigPlayer.refreshJoints(rig: RigHandle)
  table.clear(rig.motorsByPart)
  table.clear(rig.motorsList)
  table.clear(rig.weldsList)
  table.clear(rig.rigidsList)
  table.clear(rig.weldConstraintsList)

  local hum = rig.model:FindFirstChildOfClass("Humanoid")
  local hip = if hum and hum.HipHeight > 0.2 then hum.HipHeight else 2.0
  rig.hipScale = math.clamp(hip / 2.0, 0.45, 3.0)

  collectJointsFrom(rig, rig.model)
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
  local clip = if initialClip and KeyframeRigPlayer.getClip(initialClip) then initialClip else "R15_IdleChill"
  local now = os.clock()
  local anchored = isAnchoredNpc == true
  if anchored then
    anchorModelParts(model)
  end
  local rig: RigHandle = {
    model = model,
    motorsByPart = {},
    motorsList = {},
    weldsList = {},
    rigidsList = {},
    weldConstraintsList = {},
    wcRelCache = {},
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
  }
  KeyframeRigPlayer.refreshJoints(rig)
  return rig
end

local function sampleClipInto(clip: AnimClip, clipTime: number, hipScale: number, out: { [string]: CFrame })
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

function KeyframeRigPlayer.suppressDefaultAnimator(char: Model)
  local animate = char:FindFirstChild("Animate")
  if animate and (animate:IsA("LocalScript") or animate:IsA("Script")) and not animate.Disabled then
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
    end
  end
end

function KeyframeRigPlayer.propagateAnchored(rig: RigHandle)
  local hrp = rig.model:FindFirstChild("HumanoidRootPart")
  if not hrp or not hrp:IsA("BasePart") then
    return
  end
  local placed: { [BasePart]: boolean } = { [hrp] = true }
  for _pass = 1, 6 do
    local progressed = false
    for _, m in ipairs(rig.motorsList) do
      local p0 = m.Part0
      local p1 = m.Part1
      if p0 and p1 then
        if placed[p0] and not placed[p1] then
          if not p1.Anchored then
            p1.Anchored = true
          end
          p1.CFrame = p0.CFrame * m.C0 * m.Transform * m.C1:Inverse()
          placed[p1] = true
          progressed = true
        elseif placed[p1] and not placed[p0] then
          if not p0.Anchored then
            p0.Anchored = true
          end
          p0.CFrame = p1.CFrame * m.C1 * m.Transform:Inverse() * m.C0:Inverse()
          placed[p0] = true
          progressed = true
        end
      end
    end
    if not progressed then
      break
    end
  end
  for _pass = 1, 2 do
    for _, w in ipairs(rig.weldsList) do
      local p0 = w.Part0
      local p1 = w.Part1
      if p0 and p1 then
        if placed[p0] and not placed[p1] then
          if not p1.Anchored then
            p1.Anchored = true
          end
          p1.CFrame = p0.CFrame * w.C0 * w.C1:Inverse()
          placed[p1] = true
        elseif placed[p1] and not placed[p0] then
          if not p0.Anchored then
            p0.Anchored = true
          end
          p0.CFrame = p1.CFrame * w.C1 * w.C0:Inverse()
          placed[p0] = true
        end
      end
    end
    for _, rc in ipairs(rig.rigidsList) do
      local a0 = rc.Attachment0
      local a1 = rc.Attachment1
      local p0 = if a0 then a0.Parent else nil
      local p1 = if a1 then a1.Parent else nil
      if a0 and a1 and p0 and p1 and p0:IsA("BasePart") and p1:IsA("BasePart") then
        if placed[p0] and not placed[p1] then
          if not p1.Anchored then
            p1.Anchored = true
          end
          p1.CFrame = p0.CFrame * a0.CFrame * a1.CFrame:Inverse()
          placed[p1] = true
        elseif placed[p1] and not placed[p0] then
          if not p0.Anchored then
            p0.Anchored = true
          end
          p0.CFrame = p1.CFrame * a1.CFrame * a0.CFrame:Inverse()
          placed[p0] = true
        end
      end
    end
    for _, entry in ipairs(rig.weldConstraintsList) do
      if entry.wc.Parent and entry.wc.Enabled then
        if placed[entry.p0] and not placed[entry.p1] then
          if not entry.p1.Anchored then
            entry.p1.Anchored = true
          end
          entry.p1.CFrame = entry.p0.CFrame * entry.rel
          placed[entry.p1] = true
        elseif placed[entry.p1] and not placed[entry.p0] then
          if not entry.p0.Anchored then
            entry.p0.Anchored = true
          end
          entry.p0.CFrame = entry.p1.CFrame * entry.rel:Inverse()
          placed[entry.p0] = true
        end
      end
    end
  end
end

function KeyframeRigPlayer.step(rig: RigHandle, now: number, rootOverlay: CFrame?)
  local clip = KeyframeRigPlayer.getClip(rig.clipName)
  if not clip then
    return
  end
  if next(rig.motorsByPart) == nil then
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
  end

  if rig.isAnchoredNpc then
    KeyframeRigPlayer.propagateAnchored(rig)
  end
end

return KeyframeRigPlayer
