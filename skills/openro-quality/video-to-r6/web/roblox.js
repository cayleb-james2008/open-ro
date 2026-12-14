// Export an R6 animation as a Roblox KeyframeSequence (.rbxmx) or a Lua script.
// Pose.CFrame == Motor6D.Transform. Our rotations live in Torso space about the joint pivot,
// so Transform = C0rot^T * R * C0rot (and for the RootJoint, position = C0rot^T * p).
import { PARTS, BODY, SWORD, q, m3, samplePose, unifyKeys, keyAt } from "./retarget.js";

// Rotation part of the standard R6 Motor6D C0 for each part (columns).
const ROOT_C0 = [[-1, 0, 0], [0, 0, 1], [0, 1, 0]]; // RootJoint & Neck: rows (-1,0,0),(0,0,1),(0,1,0)
const RIGHT_C0 = [[0, 0, -1], [0, 1, 0], [1, 0, 0]]; // Right Shoulder / Right Hip: rows (0,0,1),(0,1,0),(-1,0,0)
const LEFT_C0 = [[0, 0, 1], [0, 1, 0], [-1, 0, 0]]; // Left Shoulder / Left Hip: rows (0,0,-1),(0,1,0),(1,0,0)
const C0 = { Torso: ROOT_C0, Head: ROOT_C0, "Right Arm": RIGHT_C0, "Right Leg": RIGHT_C0, "Left Arm": LEFT_C0, "Left Leg": LEFT_C0, Sword: [[1, 0, 0], [0, 1, 0], [0, 0, 1]] };
// Sword prop joint (made by the Lua export, or add it yourself): Motor6D Part0 = the hand arm, Part1 = "Sword" part,
// C0 = CFrame.new(0,-1,0) (bottom of the arm), C1 = CFrame.new(0,0,1.85) (grip 0.4 studs from the blade's back end)

export const PRIORITIES = { Idle: 0, Movement: 1, Action: 2, Action2: 3, Action3: 4, Action4: 5, Core: 1000 };

// returns {pos:[x,y,z], rot:mat3(columns)} = Motor6D.Transform for a part
export function motorTransform(part, quat, pos) {
  const C = C0[part]; const R = q.toMat(quat);
  const rot = m3.tMul(C, m3.mul(R, C)); // C^T R C
  const p = pos ? m3.tMulV(C, pos) : [0, 0, 0]; // every joint may slide (detached limbs, Roblox style)
  return { pos: p, rot };
}

// CFrame components in Roblox order: x y z R00 R01 R02 R10 R11 R12 R20 R21 R22 (row-major)
export function cframeComponents(t) {
  const r = t.rot; const f = (x) => (Math.abs(x) < 1e-7 ? 0 : +x.toFixed(6));
  return [t.pos[0], t.pos[1], t.pos[2], r[0][0], r[1][0], r[2][0], r[0][1], r[1][1], r[2][1], r[0][2], r[1][2], r[2][2]].map(f);
}

// All distinct key times (seconds) across tracks + events
export function keyTimes(anim) {
  const set = new Set();
  for (const p of PARTS) for (const k of anim.tracks[p] || []) set.add(+k.t.toFixed(4));
  for (const e of anim.events || []) set.add(+e.t.toFixed(4));
  if (!set.size) set.add(0);
  // the animation length is the last keyframe time: clip anything past it, and make sure it has a keyframe
  const end = anim.duration > 0 ? +anim.duration.toFixed(4) : null;
  let times = [...set];
  if (end != null) { times = times.filter((t) => t <= end + 1e-4); if (!times.some((t) => Math.abs(t - end) < 1e-4)) times.push(end); }
  return times.sort((a, b) => a - b);
}

// Roblox enum values: PoseEasingStyle Linear=0 Constant=1 Elastic=2 Cubic=3 Bounce=4; PoseEasingDirection In=0 Out=1 InOut=2
const STYLE = { Linear: 0, Constant: 1, Cubic: 3 };
const DIR = { Linear: 0, Constant: 0, Cubic: 2 };

// Build the keyframe list WITHOUT resampling eased curves: every part is keyed at the shared key times (pose-to-pose),
// so Roblox interpolates exactly like the editor. Event-only times become pose-less keyframes holding markers.
export function buildFrames(anim) {
  const a = JSON.parse(JSON.stringify(anim)); unifyKeys(a);
  const end = anim.duration > 0 ? +anim.duration.toFixed(4) : Infinity;
  const frames = new Map();
  const get = (t) => { const k = +t.toFixed(4); if (!frames.has(k)) frames.set(k, { t: k, poses: null, markers: [] }); return frames.get(k); };
  for (const k of a.tracks.Torso) {
    if (k.t > end + 1e-4) continue;
    const f = get(k.t); f.poses = {};
    for (const p of PARTS) {
      const key = keyAt(a.tracks[p], k.t); const ease = key.ease || "Linear";
      f.poses[p] = { comps: cframeComponents(motorTransform(p, key.q, key.p)), ease, style: STYLE[ease] ?? 0, dir: DIR[ease] ?? 0 };
    }
  }
  for (const e of anim.events || []) if (e.t <= end + 1e-4) get(e.t).markers.push(e);
  if (isFinite(end) && !frames.has(end)) { // the length of a KeyframeSequence = its last keyframe: hold the last pose there
    const P = samplePose(a, end); const f = get(end); f.poses = {};
    for (const p of PARTS) f.poses[p] = { comps: cframeComponents(motorTransform(p, P[p].q, P[p].p)), ease: "Linear", style: 0, dir: 0 };
  }
  return [...frames.values()].sort((x, y) => x.t - y.t);
}

const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

export function toRbxmx(anim) {
  let ref = 0; const id = () => "RBX" + (ref++).toString(16).toUpperCase().padStart(8, "0");
  const out = [];
  out.push('<roblox xmlns:xmime="http://www.w3.org/2005/05/xmlmime" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:noNamespaceSchemaLocation="http://www.roblox.com/roblox.xsd" version="4">');
  out.push(`<Item class="KeyframeSequence" referent="${id()}"><Properties>`);
  out.push(`<bool name="Loop">${anim.loop ? "true" : "false"}</bool>`);
  out.push(`<string name="Name">${esc(anim.name || "Animation")}</string>`);
  out.push(`<token name="Priority">${PRIORITIES[anim.priority] ?? 2}</token>`);
  out.push("</Properties>");
  const cf = (c) => `<CoordinateFrame name="CFrame"><X>${c[0]}</X><Y>${c[1]}</Y><Z>${c[2]}</Z><R00>${c[3]}</R00><R01>${c[4]}</R01><R02>${c[5]}</R02><R10>${c[6]}</R10><R11>${c[7]}</R11><R12>${c[8]}</R12><R20>${c[9]}</R20><R21>${c[10]}</R21><R22>${c[11]}</R22></CoordinateFrame>`;
  const pose = (name, comps, weight, style, dir, children = "") =>
    `<Item class="Pose" referent="${id()}"><Properties>${cf(comps)}<token name="EasingDirection">${dir}</token><token name="EasingStyle">${style}</token><string name="Name">${esc(name)}</string><float name="Weight">${weight}</float></Properties>${children}</Item>`;
  const ID = [0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1];

  for (const f of buildFrames(anim)) {
    let body = "";
    if (f.poses) {
      const sw = anim.prop?.name === "Sword" ? pose("Sword", f.poses.Sword.comps, 1, f.poses.Sword.style, f.poses.Sword.dir) : "";
      const kids = BODY.slice(1).map((p) => pose(p, f.poses[p].comps, 1, f.poses[p].style, f.poses[p].dir, p === anim.prop?.hand ? sw : "")).join("");
      const T = f.poses.Torso;
      body = pose("HumanoidRootPart", ID, 0, 0, 0, pose("Torso", T.comps, 1, T.style, T.dir, kids));
    }
    const markers = f.markers.map((e) => `<Item class="KeyframeMarker" referent="${id()}"><Properties><string name="Name">${esc(e.name)}</string><string name="Value">${esc(e.value || "")}</string></Properties></Item>`).join("");
    out.push(`<Item class="Keyframe" referent="${id()}"><Properties><string name="Name">Keyframe</string><float name="Time">${f.t}</float></Properties>${body}${markers}</Item>`);
  }
  out.push("</Item></roblox>");
  return out.join("\n");
}

// Lua for the Studio command bar: builds the KeyframeSequence inside the selected rig's AnimSaves
// (or ServerStorage if nothing is selected).
export function toLua(anim) {
  const L = [];
  L.push(`-- RoAnime export: ${anim.name}`);
  L.push("-- Paste into Roblox Studio's Command Bar. Select your R6 rig first to put it into its AnimSaves.");
  L.push('local sel = game:GetService("Selection"):Get()[1]');
  L.push("local parent");
  L.push('if sel and sel:IsA("Model") then parent = sel:FindFirstChild("AnimSaves") or Instance.new("ObjectValue", sel); parent.Name = "AnimSaves" else parent = game:GetService("ServerStorage") end');
  if (anim.prop?.name === "Sword") { // give the rig a placeholder sword on a Motor6D so the animation can move it
    const [sx, sy, sz] = SWORD.size;
    L.push(`if sel and sel:IsA("Model") then local arm = sel:FindFirstChild(${JSON.stringify(anim.prop.hand)}); if arm and not sel:FindFirstChild("Sword") then`);
    L.push(`  local s = Instance.new("Part"); s.Name = "Sword"; s.Size = Vector3.new(${sx}, ${sy}, ${sz}); s.CanCollide = false; s.Massless = true; s.Material = Enum.Material.Metal; s.Color = Color3.fromRGB(190, 196, 206); s.CFrame = arm.CFrame; s.Parent = sel`);
    L.push(`  local m = Instance.new("Motor6D"); m.Name = "Sword"; m.Part0 = arm; m.Part1 = s; m.C0 = CFrame.new(${SWORD.grip.join(", ")}); m.C1 = CFrame.new(${SWORD.center.map((x) => -x).join(", ")}); m.Parent = arm`);
    L.push(`  print("RoAnime: added a placeholder Sword to " .. sel.Name) end end`);
  }
  L.push('local ks = Instance.new("KeyframeSequence")');
  L.push(`ks.Name = ${JSON.stringify(anim.name || "Animation")}`);
  L.push(`ks.Loop = ${anim.loop ? "true" : "false"}`);
  L.push(`ks.Priority = Enum.AnimationPriority.${anim.priority || "Action"}`);
  L.push("local E = { Linear = {Enum.PoseEasingStyle.Linear, Enum.PoseEasingDirection.In}, Constant = {Enum.PoseEasingStyle.Constant, Enum.PoseEasingDirection.In}, Cubic = {Enum.PoseEasingStyle.Cubic, Enum.PoseEasingDirection.InOut} }");
  L.push("local function P(parent, name, ease, ...) local p = Instance.new(\"Pose\"); p.Name = name; p.CFrame = CFrame.new(...); p.Weight = 1; p.EasingStyle = E[ease][1]; p.EasingDirection = E[ease][2]; p.Parent = parent; return p end");
  for (const f of buildFrames(anim)) {
    L.push(`do local k = Instance.new("Keyframe"); k.Time = ${f.t}`);
    if (f.poses) {
      L.push(`  local r = P(k, "HumanoidRootPart", "Linear") r.Weight = 0`);
      L.push(`  local t = P(r, "Torso", "${f.poses.Torso.ease}", ${f.poses.Torso.comps.join(", ")})`);
      for (const p of BODY.slice(1)) {
        const line = `P(t, ${JSON.stringify(p)}, "${f.poses[p].ease}", ${f.poses[p].comps.join(", ")})`;
        if (p === anim.prop?.hand) L.push(`  P(${line}, "Sword", "${f.poses.Sword.ease}", ${f.poses.Sword.comps.join(", ")})`);
        else L.push("  " + line);
      }
    }
    for (const e of f.markers) L.push(`  local m = Instance.new("KeyframeMarker"); m.Name = ${JSON.stringify(e.name)}; m.Value = ${JSON.stringify(e.value || "")}; m.Parent = k`);
    L.push("  k.Parent = ks end");
  }
  L.push("ks.Parent = parent");
  L.push('game:GetService("Selection"):Set({ks})');
  L.push('print("RoAnime: created KeyframeSequence " .. ks:GetFullName())');
  return L.join("\n");
}

