// RoAnime retargeting core: mocap (BVH / MediaPipe) -> R6 animation.
// Pure math, no dependencies, so it runs in the browser and in Node tests.
//
// Conventions (same as Roblox): right-handed, +Y up, character faces -Z, +X is the character's right.
// An R6 animation stores, per part, keys {t, q:[x,y,z,w], p?:[x,y,z]}:
//   Torso q = torso rotation relative to HumanoidRootPart, p = torso offset (studs)
//   Head / limbs q = rotation in Torso space about that joint's pivot.

export const PARTS = ["Torso", "Head", "Right Arm", "Left Arm", "Right Leg", "Left Leg", "Sword"];
export const BODY = PARTS.slice(0, 6);
// Optional prop (anim.prop = { name: "Sword", hand: "Right Arm" | "Left Arm" }). Its track always exists so every
// tool can treat it like a body part; its rotation is relative to the HAND (arm block), gripped at the arm's bottom.
export const SWORD = { size: [0.15, 0.35, 4.5], grip: [0, -1, 0], center: [0, 0, -1.85] }; // blade points -Z at rest

// Give older animations (made before props existed) every track, so all tools can loop over PARTS.
export function ensureParts(anim) {
  if (!anim?.tracks) return anim;
  for (const p of PARTS) if (!anim.tracks[p]?.length) anim.tracks[p] = (anim.tracks.Torso || [{ t: 0 }]).map((k) => ({ t: k.t, q: [0, 0, 0, 1], p: [0, 0, 0], ...(k.ease ? { ease: k.ease } : {}) }));
  return anim;
}

// ---------- vector / quaternion helpers ----------
export const v = {
  add: (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]],
  sub: (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]],
  mul: (a, s) => [a[0] * s, a[1] * s, a[2] * s],
  dot: (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2],
  cross: (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]],
  len: (a) => Math.hypot(a[0], a[1], a[2]),
  norm: (a) => { const l = Math.hypot(a[0], a[1], a[2]) || 1; return [a[0] / l, a[1] / l, a[2] / l]; },
  mid: (a, b) => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2],
  lerp: (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t],
  perp: (a, axis) => { const d = a[0] * axis[0] + a[1] * axis[1] + a[2] * axis[2]; return [a[0] - axis[0] * d, a[1] - axis[1] * d, a[2] - axis[2] * d]; },
};

// 3x3 matrices are stored as column arrays: m = [colX, colY, colZ]
export const m3 = {
  mulV: (m, a) => [
    m[0][0] * a[0] + m[1][0] * a[1] + m[2][0] * a[2],
    m[0][1] * a[0] + m[1][1] * a[1] + m[2][1] * a[2],
    m[0][2] * a[0] + m[1][2] * a[1] + m[2][2] * a[2],
  ],
  tMulV: (m, a) => [v.dot(m[0], a), v.dot(m[1], a), v.dot(m[2], a)], // transpose(m) * a
  mul: (a, b) => [m3.mulV(a, b[0]), m3.mulV(a, b[1]), m3.mulV(a, b[2])],
  tMul: (a, b) => [m3.tMulV(a, b[0]), m3.tMulV(a, b[1]), m3.tMulV(a, b[2])], // transpose(a) * b
  identity: () => [[1, 0, 0], [0, 1, 0], [0, 0, 1]],
};

// Build orthonormal bases. Roblox: X right, Y up, Z back (front faces -Z).
function basisXY(x, y) { // primary X, secondary Y
  x = v.norm(x); let z = v.norm(v.cross(x, y)); y = v.cross(z, x); return [x, y, z];
}
function basisYF(y, fwd) { // primary Y, front hint
  y = v.norm(y); let z = v.perp(v.mul(fwd, -1), y);
  if (v.len(z) < 1e-6) z = v.perp([0, 0, 1], y);
  if (v.len(z) < 1e-6) z = v.perp([1, 0, 0], y);
  z = v.norm(z); const x = v.cross(y, z); return [x, y, z];
}
function basisXF(x, fwd) { // primary front, secondary X
  let z = v.norm(v.mul(fwd, -1)); let y = v.norm(v.cross(z, x)); x = v.cross(y, z); return [x, y, z];
}

export const q = {
  fromMat(m) {
    const [m00, m10, m20] = m[0], [m01, m11, m21] = m[1], [m02, m12, m22] = m[2];
    const tr = m00 + m11 + m22; let x, y, z, w;
    if (tr > 0) { const s = Math.sqrt(tr + 1) * 2; w = s / 4; x = (m21 - m12) / s; y = (m02 - m20) / s; z = (m10 - m01) / s; }
    else if (m00 > m11 && m00 > m22) { const s = Math.sqrt(1 + m00 - m11 - m22) * 2; w = (m21 - m12) / s; x = s / 4; y = (m01 + m10) / s; z = (m02 + m20) / s; }
    else if (m11 > m22) { const s = Math.sqrt(1 + m11 - m00 - m22) * 2; w = (m02 - m20) / s; x = (m01 + m10) / s; y = s / 4; z = (m12 + m21) / s; }
    else { const s = Math.sqrt(1 + m22 - m00 - m11) * 2; w = (m10 - m01) / s; x = (m02 + m20) / s; y = (m12 + m21) / s; z = s / 4; }
    return q.norm([x, y, z, w]);
  },
  toMat([x, y, z, w]) {
    return [
      [1 - 2 * (y * y + z * z), 2 * (x * y + z * w), 2 * (x * z - y * w)],
      [2 * (x * y - z * w), 1 - 2 * (x * x + z * z), 2 * (y * z + x * w)],
      [2 * (x * z + y * w), 2 * (y * z - x * w), 1 - 2 * (x * x + y * y)],
    ];
  },
  norm(a) { const l = Math.hypot(a[0], a[1], a[2], a[3]) || 1; return [a[0] / l, a[1] / l, a[2] / l, a[3] / l]; },
  dot: (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3],
  mul(a, b) {
    return [
      a[3] * b[0] + a[0] * b[3] + a[1] * b[2] - a[2] * b[1],
      a[3] * b[1] - a[0] * b[2] + a[1] * b[3] + a[2] * b[0],
      a[3] * b[2] + a[0] * b[1] - a[1] * b[0] + a[2] * b[3],
      a[3] * b[3] - a[0] * b[0] - a[1] * b[1] - a[2] * b[2],
    ];
  },
  axisAngle(axis, ang) { const s = Math.sin(ang / 2); const n = v.norm(axis); return [n[0] * s, n[1] * s, n[2] * s, Math.cos(ang / 2)]; },
  slerp(a, b, t) {
    let d = q.dot(a, b); if (d < 0) { b = b.map((x) => -x); d = -d; }
    if (d > 0.9995) return q.norm(a.map((x, i) => x + (b[i] - x) * t));
    const th = Math.acos(d), s = Math.sin(th);
    const wa = Math.sin((1 - t) * th) / s, wb = Math.sin(t * th) / s;
    return a.map((x, i) => x * wa + b[i] * wb);
  },
  angle(a, b) { return 2 * Math.acos(Math.min(1, Math.abs(q.dot(a, b)))); },
};

// ---------- BVH parsing + forward kinematics ----------
export function parseBVH(text) {
  const tok = text.split(/\s+/).filter(Boolean);
  let i = 0; const joints = []; const stack = [];
  const next = () => tok[i++];
  if (next().toUpperCase() !== "HIERARCHY") throw new Error("Not a BVH file (missing HIERARCHY)");
  let channelCount = 0;
  while (i < tok.length) {
    const t = next(); const T = t.toUpperCase();
    if (T === "ROOT" || T === "JOINT") {
      const j = { name: next(), parent: stack.length ? stack[stack.length - 1] : -1, offset: [0, 0, 0], channels: [], chanIndex: 0 };
      joints.push(j); stack.push(joints.length - 1);
    } else if (T === "END") { // End Site { OFFSET x y z }
      next(); next(); next(); next(); next(); next(); next();
    } else if (T === "OFFSET") {
      joints[stack[stack.length - 1]].offset = [+next(), +next(), +next()];
    } else if (T === "CHANNELS") {
      const j = joints[stack[stack.length - 1]]; const n = +next();
      j.chanIndex = channelCount; channelCount += n;
      for (let k = 0; k < n; k++) j.channels.push(next());
    } else if (T === "}") { stack.pop(); }
    else if (T === "MOTION") break;
  }
  next(); const frames = +next(); // Frames: N
  next(); next(); const frameTime = +next(); // Frame Time: x
  const data = new Float32Array(frames * channelCount);
  for (let k = 0; k < data.length; k++) data[k] = +tok[i++];
  if (!(frames > 0) || !(frameTime > 0)) throw new Error("BVH has no motion frames");
  return { joints, frames, frameTime, channelCount, data };
}

function rotAxis(axis, deg) {
  const a = deg * Math.PI / 180, c = Math.cos(a), s = Math.sin(a);
  if (axis === "X") return [[1, 0, 0], [0, c, s], [0, -s, c]];
  if (axis === "Y") return [[c, 0, -s], [0, 1, 0], [s, 0, c]];
  return [[c, s, 0], [-s, c, 0], [0, 0, 1]];
}

// Returns per frame: { pos: [[x,y,z] per joint], rot: [mat3 per joint] } in BVH world space.
export function bvhFK(bvh, frame) {
  const { joints, data, channelCount } = bvh; const base = frame * channelCount;
  const pos = [], rot = [];
  joints.forEach((j, idx) => {
    let local = m3.identity(); let tr = [...j.offset];
    j.channels.forEach((c, k) => {
      const val = data[base + j.chanIndex + k]; const C = c[0].toUpperCase();
      if (/rotation/i.test(c)) local = m3.mul(local, rotAxis(C, val));
      else if (/position/i.test(c)) { if (C === "X") tr[0] = val; else if (C === "Y") tr[1] = val; else tr[2] = val; }
    });
    if (j.parent < 0) { pos.push(tr); rot.push(local); }
    else { pos.push(v.add(pos[j.parent], m3.mulV(rot[j.parent], tr))); rot.push(m3.mul(rot[j.parent], local)); }
    void idx;
  });
  return { pos, rot };
}

// Name matching that works for RGBMocap (SMPL Mixamo-style names), Mixamo, CMU and SMPL-raw names.
const ALIASES = {
  hips: ["hips", "pelvis", "hip", "root"],
  lUpLeg: ["leftupleg", "lefthip", "lhip", "l_hip", "leftthigh", "lthigh", "leftupperleg"],
  rUpLeg: ["rightupleg", "righthip", "rhip", "r_hip", "rightthigh", "rthigh", "rightupperleg"],
  lKnee: ["leftleg", "leftknee", "lknee", "l_knee", "leftshin", "leftlowerleg", "lshin"],
  rKnee: ["rightleg", "rightknee", "rknee", "r_knee", "rightshin", "rightlowerleg", "rshin"],
  lAnkle: ["leftfoot", "leftankle", "lankle", "l_ankle", "lfoot"],
  rAnkle: ["rightfoot", "rightankle", "rankle", "r_ankle", "rfoot"],
  lToe: ["lefttoebase", "lefttoe", "ltoe", "l_foot", "lefttoes"],
  rToe: ["righttoebase", "righttoe", "rtoe", "r_foot", "righttoes"],
  neck: ["neck", "neck1"],
  head: ["head"],
  lShoulder: ["leftarm", "leftupperarm", "lshoulder", "l_shoulder", "lupperarm"],
  rShoulder: ["rightarm", "rightupperarm", "rshoulder", "r_shoulder", "rupperarm"],
  lElbow: ["leftforearm", "leftlowerarm", "lelbow", "l_elbow", "lforearm"],
  rElbow: ["rightforearm", "rightlowerarm", "relbow", "r_elbow", "rforearm"],
  lWrist: ["lefthand", "leftwrist", "lwrist", "l_wrist", "lhand"],
  rWrist: ["righthand", "rightwrist", "rwrist", "r_wrist", "rhand"],
};

export function mapBVHJoints(bvh) {
  const clean = (n) => n.toLowerCase().replace(/^.*[:|]/, "").replace(/[\s_.-]/g, "");
  const names = bvh.joints.map((j) => clean(j.name));
  const map = {};
  for (const [key, list] of Object.entries(ALIASES)) {
    const want = list.map((a) => a.replace(/_/g, ""));
    const idx = names.findIndex((n) => want.includes(n));
    if (idx >= 0) map[key] = idx;
  }
  if (map.hips === undefined) map.hips = 0;
  const missing = ["lUpLeg", "rUpLeg", "lShoulder", "rShoulder", "lElbow", "rElbow", "lWrist", "rWrist", "lKnee", "rKnee", "lAnkle", "rAnkle", "head"].filter((k) => map[k] === undefined);
  if (missing.length) throw new Error("BVH skeleton not recognised, missing joints: " + missing.join(", "));
  return map;
}

// Determine the BVH rest-pose frame: which world direction the head "forward" and "right" are when rotations are zero.
// For a T-pose skeleton facing +Z (SMPL/Mixamo/RGBMocap) this is fwd=+Z, right=-X. We detect it from the offsets.
function bvhRestAxes(bvh, map) {
  const zero = { ...bvh, data: new Float32Array(bvh.channelCount), frames: 1 };
  // keep root rotation zero, compute rest positions
  const { pos } = bvhFK(zero, 0);
  const right = v.norm(v.sub(pos[map.rShoulder], pos[map.lShoulder]));
  const up = v.norm(v.sub(pos[map.head], pos[map.hips]));
  const fwd = v.norm(v.cross(up, right)); // right-handed: right x up = back, so up x right = forward
  return { right, up, fwd };
}

// Convert parsed BVH to a "capture": per-frame named points in a Y-up world (units: arbitrary, consistent)
export function captureFromBVH(bvh) {
  const map = mapBVHJoints(bvh); const rest = bvhRestAxes(bvh, map);
  const frames = [];
  for (let f = 0; f < bvh.frames; f++) {
    const { pos, rot } = bvhFK(bvh, f); const P = (k) => (map[k] !== undefined ? pos[map[k]] : null);
    const headRot = rot[map.head];
    const pt = {
      hips: P("hips"), lHip: P("lUpLeg"), rHip: P("rUpLeg"), lSh: P("lShoulder"), rSh: P("rShoulder"),
      neck: P("neck") || v.mid(P("lShoulder"), P("rShoulder")), head: P("head"),
      lEl: P("lElbow"), lWr: P("lWrist"), rEl: P("rElbow"), rWr: P("rWrist"),
      lKn: P("lKnee"), lAn: P("lAnkle"), lToe: P("lToe"), rKn: P("rKnee"), rAn: P("rAnkle"), rToe: P("rToe"),
      headRight: m3.mulV(headRot, rest.right), headFwd: m3.mulV(headRot, rest.fwd),
    };
    frames.push(pt);
  }
  return { source: "bvh", fps: 1 / bvh.frameTime, frames, upAxis: rest.up };
}

// MediaPipe pose landmarker -> capture. Each input frame: {world:[33 x {x,y,z}], image:[33 x {x,y,z}], aspect} or null.
export function captureFromMediaPipe(mpFrames, fps) {
  const frames = [];
  let last = null;
  for (const fr of mpFrames) {
    if (!fr) { frames.push(last); continue; }
    const W = (i) => [fr.world[i].x, -fr.world[i].y, -fr.world[i].z]; // y-down/z-into-screen -> y-up (keeps handedness)
    const I = (i) => [fr.image[i].x * fr.aspect, -fr.image[i].y, 0];
    const earMid = v.mid(W(7), W(8));
    const pt = {
      hips: v.mid(W(23), W(24)), lHip: W(23), rHip: W(24), lSh: W(11), rSh: W(12),
      neck: v.mid(W(11), W(12)), head: earMid,
      lEl: W(13), lWr: W(15), rEl: W(14), rWr: W(16),
      lKn: W(25), lAn: W(27), lToe: W(31), rKn: W(26), rAn: W(28), rToe: W(32),
      lPinky: W(17), lIndex: W(19), lThumb: W(21), rPinky: W(18), rIndex: W(20), rThumb: W(22), // knuckles (sword grip)
      handVis: { l: Math.min(fr.image[17].visibility ?? 1, fr.image[19].visibility ?? 1), r: Math.min(fr.image[18].visibility ?? 1, fr.image[20].visibility ?? 1) },
      headRight: v.sub(W(8), W(7)), headFwd: v.sub(W(0), earMid),
      // image-space points used only for root motion (world landmarks are hip-centred)
      rootImg: { hips: v.mid(I(23), I(24)), lAn: I(27), rAn: I(28), lHip: I(23), rHip: I(24), lKn: I(25), rKn: I(26), lToe: I(31), rToe: I(32) },
      vis: Math.min(fr.image[11].visibility ?? 1, fr.image[12].visibility ?? 1, fr.image[23].visibility ?? 1, fr.image[24].visibility ?? 1),
    };
    frames.push(pt); last = pt;
  }
  // back-fill leading empty frames
  const firstGood = frames.find(Boolean);
  if (!firstGood) throw new Error("No person was detected in the video.");
  for (let k = 0; k < frames.length && !frames[k]; k++) frames[k] = firstGood;
  return { source: "mediapipe", fps, frames, upAxis: [0, 1, 0] };
}

// ---------- capture -> R6 animation ----------
const MIRROR_SWAP = [["lHip", "rHip"], ["lSh", "rSh"], ["lEl", "rEl"], ["lWr", "rWr"], ["lKn", "rKn"], ["lAn", "rAn"], ["lToe", "rToe"], ["lPinky", "rPinky"], ["lIndex", "rIndex"], ["lThumb", "rThumb"]];
function mirrorFrame(pt) {
  const m = (p) => (p ? [-p[0], p[1], p[2]] : p);
  const o = {};
  for (const k of Object.keys(pt)) o[k] = Array.isArray(pt[k]) ? m(pt[k]) : pt[k];
  for (const [a, b] of MIRROR_SWAP) { const t = o[a]; o[a] = o[b]; o[b] = t; }
  o.headRight = v.mul(o.headRight, -1); // mirrored right vector points left; flip back to "right"
  if (pt.handVis) o.handVis = { l: pt.handVis.r, r: pt.handVis.l };
  if (pt.rootImg) {
    const r = {}; for (const k of Object.keys(pt.rootImg)) r[k] = m(pt.rootImg[k]);
    [r.lAn, r.rAn] = [r.rAn, r.lAn]; [r.lHip, r.rHip] = [r.rHip, r.lHip]; [r.lKn, r.rKn] = [r.rKn, r.lKn]; [r.lToe, r.rToe] = [r.rToe, r.lToe];
    o.rootImg = r;
  }
  return o;
}

// ---- cleanup of raw tracked points (video trackers glitch: L/R swaps, single-frame spikes) ----
const POINT_KEYS = ["hips", "lHip", "rHip", "lSh", "rSh", "neck", "head", "lEl", "lWr", "rEl", "rWr", "lKn", "lAn", "lToe", "rKn", "rAn", "rToe", "headRight", "headFwd", "lPinky", "lIndex", "lThumb", "rPinky", "rIndex", "rThumb"];
const ARM_L = ["lEl", "lWr", "lPinky", "lIndex", "lThumb"], ARM_R = ["rEl", "rWr", "rPinky", "rIndex", "rThumb"], LEG_L = ["lKn", "lAn", "lToe"], LEG_R = ["rKn", "rAn", "rToe"];

function swapKeys(pt, A, B) { const o = { ...pt }; A.forEach((a, i) => { o[a] = pt[B[i]]; o[B[i]] = pt[a]; }); return o; }
function pairCost(pt, prev, A, B) { let c = 0; A.forEach((a, i) => { if (pt[a] && prev[a]) c += v.len(v.sub(pt[a], prev[a])); if (pt[B[i]] && prev[B[i]]) c += v.len(v.sub(pt[B[i]], prev[B[i]])); }); return c; }
// Fix frames where the tracker swaps the left and right limb (very common on side views / crossed limbs).
function fixSwaps(pts) {
  const out = [pts[0]];
  for (let i = 1; i < pts.length; i++) {
    let pt = pts[i]; const prev = out[i - 1];
    for (const [A, B] of [[ARM_L, ARM_R], [LEG_L, LEG_R]]) {
      const keep = pairCost(pt, prev, A, B), swapped = swapKeys(pt, A, B), sw = pairCost(swapped, prev, A, B);
      if (sw < keep * 0.55) pt = swapped;
    }
    out.push(pt);
  }
  return out;
}
// Median filter over a window removes 1-2 frame spikes without adding lag.
function medianPoints(pts, radius) {
  if (radius <= 0 || pts.length < 3) return pts;
  const med = (arr) => { arr.sort((a, b) => a - b); return arr[arr.length >> 1]; };
  return pts.map((pt, i) => {
    const lo = Math.max(0, i - radius), hi = Math.min(pts.length - 1, i + radius); const o = { ...pt };
    for (const k of POINT_KEYS) {
      if (!pt[k]) continue; const c = [[], [], []];
      for (let j = lo; j <= hi; j++) { const p = pts[j][k]; if (p) { c[0].push(p[0]); c[1].push(p[1]); c[2].push(p[2]); } }
      o[k] = [med(c[0]), med(c[1]), med(c[2])];
    }
    return o;
  });
}

// ---- per-frame solve ----
// Arms swing from a sideways reference (singularity = arm pointing through the chest, which can't happen),
// legs from straight down (singularity = leg pointing straight up). Twist about the limb axis is solved separately.
const REF = {
  "Right Arm": { dir: [1, 0, 0], q: null }, "Left Arm": { dir: [-1, 0, 0], q: null },
  "Right Leg": { dir: [0, -1, 0], q: [0, 0, 0, 1] }, "Left Leg": { dir: [0, -1, 0], q: [0, 0, 0, 1] },
};
REF["Right Arm"].q = q.axisAngle([0, 0, 1], Math.PI / 2);  // rest (hanging) -> pointing +X
REF["Left Arm"].q = q.axisAngle([0, 0, 1], -Math.PI / 2);  // rest -> pointing -X
function swingQ(from, to) {
  const c = v.cross(from, to), s = v.len(c), d = v.dot(from, to);
  if (s < 1e-8) return d > 0 ? [0, 0, 0, 1] : q.axisAngle(Math.abs(from[0]) > 0.9 ? [0, 0, 1] : [1, 0, 0], Math.PI);
  return q.axisAngle(c, Math.atan2(s, d));
}
const qConj = (a) => [-a[0], -a[1], -a[2], a[3]];
const qRot = (a, vec) => m3.mulV(q.toMat(a), vec);

function solveFrame(pt) {
  const right = v.add(v.sub(pt.rSh, pt.lSh), v.sub(pt.rHip, pt.lHip));
  const up = v.sub(v.mid(pt.lSh, pt.rSh), v.mid(pt.lHip, pt.rHip));
  const T = basisXY(right, up);
  const L = (p) => m3.tMulV(T, p); // world vector -> torso space
  const halfShoulder = Math.abs(L(v.sub(pt.rSh, pt.lSh))[0]) / 2;

  // returns { base: swing quaternion (no twist), twist: desired twist angle (rad), conf: 0..1 how trustworthy the twist is }
  // R6 limbs are one block, so each one follows the LOWER segment only:
  // arm = elbow -> wrist (forearm), leg = knee -> ankle (shin). The block still pivots at the shoulder/hip,
  // so it may not line up with the real elbow/knee position (that's fine, Roblox animators do this all the time).
  const limb = (part, a, b, c, toe, isLeg) => {
    let seg = L(v.sub(c, b));
    if (v.len(seg) < 1e-6) seg = L(v.sub(c, a)); // degenerate lower segment: fall back to the whole limb
    const d = v.norm(seg);
    const base = q.mul(swingQ(REF[part].dir, d), REF[part].q);
    let front = null, conf = 0;
    if (isLeg && toe) {
      const f = v.perp(L(v.sub(toe, c)), d); const fl = v.len(f) / (v.len(L(v.sub(toe, c))) || 1);
      if (fl > 0.2) { front = f; conf = Math.min(1, (fl - 0.2) / 0.4); }
    }
    if (!front) {
      // Elbow/knee bend: the upper segment's direction across the lower one tells which way the block faces.
      const upper = v.norm(L(v.sub(b, a)));
      const bend = v.perp(upper, d); const amt = v.len(bend); // sin(bend angle)
      if (amt > 0.12) { front = isLeg ? bend : v.mul(bend, -1); conf = Math.min(1, (amt - 0.12) / 0.4); }
    }
    let twist = 0;
    if (front && v.len(front) > 1e-6) {
      const fl = qRot(qConj(base), v.norm(front)); // desired front in the limb's own (untwisted) frame
      twist = Math.atan2(-fl[0], -fl[2]);           // Ry(t)*(0,0,-1) = (-sin t, 0, -cos t)
    } else conf = 0;
    // Detach (Roblox style): slide the block so its END (hand / foot) lands where the real wrist / ankle is.
    // Real end point, relative to the shoulder/hip, scaled so a fully straight limb = the R6 block reach.
    // A straight limb gives offset 0; a bent elbow pulls the block in (e.g. a boxing guard puts the hands at the chest).
    const full = v.len(v.sub(b, a)) + v.len(v.sub(c, b)) || 1;
    const rel = L(v.sub(c, a));
    const reachVec = v.mul(rel, 1 / full); // shoulder->wrist as a fraction of the full limb length (|1| = straight)
    // where the fist / foot should be relative to the joint, in R6 studs. Up/down/forward scale by limb length
    // (block = 2 studs); sideways, arms scale by shoulder width instead, because an R6 torso is far wider than a
    // real chest for its arm length. Without that, hands that meet at the chest would stay out at the shoulders.
    const sy = 2 / full, sx = isLeg ? sy : 1 / Math.max(1e-6, halfShoulder);
    const target = [rel[0] * sx, rel[1] * sy, rel[2] * sy];
    return { base, twist, conf, reachVec, target };
  };

  // Sword grip: a blade held in a fist runs along the knuckle line (pinky -> index) and comes out on the thumb side;
  // its edge faces the way the knuckles point (wrist -> knuckles). Returned as directions in torso space.
  const grip = (wr, pinky, index, thumb, vis) => {
    if (!wr || !pinky || !index) return null;
    const knuck = v.mid(pinky, index);
    const fingers = L(v.sub(knuck, wr));
    let blade = L(v.sub(index, pinky));
    if (thumb) { const th = L(v.sub(thumb, knuck)); if (v.dot(blade, th) < 0 && v.len(th) > 1e-6) blade = v.add(blade, v.mul(th, 0.5)); } // lean toward the thumb side
    blade = v.perp(blade, v.norm(fingers));
    if (v.len(blade) < 1e-6 || v.len(fingers) < 1e-6) return null;
    return { blade: v.norm(blade), edge: v.norm(fingers), conf: vis ?? 1 };
  };

  return {
    torso: T,
    gripR: grip(pt.rWr, pt.rPinky, pt.rIndex, pt.rThumb, pt.handVis?.r),
    gripL: grip(pt.lWr, pt.lPinky, pt.lIndex, pt.lThumb, pt.handVis?.l),
    Head: q.fromMat(basisXF(L(pt.headRight), L(pt.headFwd))),
    "Right Arm": limb("Right Arm", pt.rSh, pt.rEl, pt.rWr, null, false),
    "Left Arm": limb("Left Arm", pt.lSh, pt.lEl, pt.lWr, null, false),
    "Right Leg": limb("Right Leg", pt.rHip, pt.rKn, pt.rAn, pt.rToe, true),
    "Left Leg": limb("Left Leg", pt.lHip, pt.lKn, pt.lAn, pt.lToe, true),
  };
}

function percentile(arr, p) { const s = [...arr].sort((a, b) => a - b); return s[Math.min(s.length - 1, Math.max(0, Math.round((s.length - 1) * p)))]; }

// ---- smoothing (centred Gaussian = zero lag) ----
function gaussKernel(sigma) { const r = Math.ceil(sigma * 2.5); const k = []; for (let i = -r; i <= r; i++) k.push(Math.exp(-(i * i) / (2 * sigma * sigma))); return { r, k }; }
export function smoothQuats(list, sigma) {
  if (!(sigma > 0.05) || list.length < 3) return list;
  const { r, k } = gaussKernel(sigma);
  return list.map((qi, i) => {
    const acc = [0, 0, 0, 0];
    for (let j = -r; j <= r; j++) {
      const qj = list[Math.min(list.length - 1, Math.max(0, i + j))]; const s = q.dot(qi, qj) < 0 ? -1 : 1; const w = k[j + r] * s;
      acc[0] += qj[0] * w; acc[1] += qj[1] * w; acc[2] += qj[2] * w; acc[3] += qj[3] * w;
    }
    return q.norm(acc);
  });
}
export function smoothScalars(list, sigma, weights) {
  if (!(sigma > 0.05) || list.length < 3) return list;
  const { r, k } = gaussKernel(sigma);
  return list.map((_, i) => {
    let s = 0, ws = 0;
    for (let j = -r; j <= r; j++) { const idx = Math.min(list.length - 1, Math.max(0, i + j)); const w = k[j + r] * (weights ? weights[idx] + 1e-3 : 1); s += list[idx] * w; ws += w; }
    return s / ws;
  });
}
const smoothVecs = (list, sigma) => { if (!(sigma > 0.05)) return list; const c = [0, 1, 2].map((a) => smoothScalars(list.map((p) => p[a]), sigma)); return list.map((_, i) => [c[0][i], c[1][i], c[2][i]]); };

// ---- ground contact ----
// R6 geometry: rig root (HumanoidRootPart) at y=3; parts are rigid boxes around their joint pivots.
const R6_PIVOT = { Head: [0, 1, 0], "Right Arm": [1, 0.5, 0], "Left Arm": [-1, 0.5, 0], "Right Leg": [1, -1, 0], "Left Leg": [-1, -1, 0] };
const R6_OFFSET = { "Right Arm": [0.5, -0.5, 0], "Left Arm": [-0.5, -0.5, 0], "Right Leg": [-0.5, -1, 0], "Left Leg": [0.5, -1, 0] };
const BOX_CORNERS = (sx, sy, sz) => { const c = []; for (const x of [-sx, sx]) for (const y of [-sy, sy]) for (const z of [-sz, sz]) c.push([x, y, z]); return c; };
const LIMB_CORNERS = BOX_CORNERS(0.5, 1, 0.5), TORSO_CORNERS = BOX_CORNERS(1, 1, 0.5);
// lowest world Y of the R6 body for a pose {Torso:{q,p}, part:{q}}
export function r6LowestY(pose) {
  const Rt = q.toMat(pose.Torso.q); const tp = [pose.Torso.p[0], 3 + pose.Torso.p[1], pose.Torso.p[2]];
  let low = Infinity;
  for (const c of TORSO_CORNERS) low = Math.min(low, tp[1] + m3.mulV(Rt, c)[1]);
  for (const part of ["Right Arm", "Left Arm", "Right Leg", "Left Leg"]) {
    const Rp = q.toMat(pose[part].q); const off = R6_OFFSET[part];
    const piv = pose[part].p ? v.add(R6_PIVOT[part], pose[part].p) : R6_PIVOT[part]; // detached limbs slide their pivot
    for (const c of LIMB_CORNERS) { const local = v.add(piv, m3.mulV(Rp, v.add(off, c))); low = Math.min(low, tp[1] + m3.mulV(Rt, local)[1]); }
  }
  return low;
}
const TWIST_LIMIT = { "Right Arm": 1.9, "Left Arm": 1.9, "Right Leg": 0.9, "Left Leg": 0.9 }; // radians (~110deg arms, ~50deg legs)

// Put the body exactly on the floor every frame. lift[i] = how high the lowest point should be (0 = planted, >0 = jumping).
function plantRoots(roots, poses, lift) {
  return roots.map((r, i) => {
    const low = r6LowestY({ ...poses[i], Torso: { q: poses[i].Torso.q, p: [r[0], 0, r[2]] } });
    return [r[0], (lift ? lift[i] : 0) - low, r[2]];
  });
}

// Real jumps only: the lowest foot in the capture must be clearly off the floor for a sustained time.
function detectJumps(footLift, fps, minHeight = 0.35, minTime = 0.13) {
  const n = footLift.length; const air = footLift.map((h) => h > minHeight);
  const minRun = Math.max(2, Math.round(minTime * fps)); const out = new Array(n).fill(0);
  for (let i = 0; i < n;) {
    if (!air[i]) { i++; continue; }
    let j = i; while (j < n && air[j]) j++;
    if (j - i >= minRun) for (let k = i; k < j; k++) out[k] = footLift[k];
    i = j;
  }
  // soft take-off / landing: smooth, but never let smoothing lift frames that should be planted far from a jump
  const sm = smoothScalars(out, 1.5);
  return sm.map((h, i) => (out[i] > 0 || h > 0.05 ? Math.max(0, h) : 0));
}

// ---- easing (matches Roblox PoseEasingStyle) ----
export const EASES = ["Cubic", "Linear", "Constant"];
export function easeValue(ease, u) {
  if (ease === "Constant") return 0;
  if (ease === "Cubic") return u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2; // InOut
  return u;
}

// Pose-to-pose key reduction: picks ONE set of key times shared by every part (like a hand-made Roblox animation),
// choosing frames where the interpolated motion (with the chosen easing) would drift too far from the capture.
// dense: {part: quats[]}, roots: [x,y,z][], tolDeg: rotation tolerance, tolPos: studs, ground: also keep the floor contact.
function reducePoses(times, dense, roots, ease, tolDeg, tolPos, lift, minGap, groundTol = 0.1, offs = null) {
  const n = times.length; if (n <= 2 || tolDeg <= 0) return times.map((_, i) => i);
  const tol = tolDeg * Math.PI / 180; const keep = new Uint8Array(n); keep[0] = keep[n - 1] = 1;
  // Seed keys at the motion peaks (frames where the whole body moves slowest). Eased keys "stop" at each key,
  // so putting them where real motion turns around is what makes the result read as a smooth wave.
  if (ease === "Cubic") {
    const speed = new Array(n).fill(0);
    for (let i = 1; i < n; i++) {
      let s = v.len(v.sub(roots[i], roots[i - 1])) * 4;
      for (const p of PARTS) s += q.angle(dense[p][i - 1], dense[p][i]) * (p === "Torso" ? 2 : 1);
      speed[i] = s;
    }
    const sp = smoothScalars(speed, 1.5);
    const W = Math.max(3, Math.round(0.15 * n / Math.max(1e-6, times[n - 1] || 1)), minGap); // +-0.15 s window
    for (let i = 2; i < n - 2; i++) {
      let isMin = true;
      for (let j = Math.max(0, i - W); j <= Math.min(n - 1, i + W) && isMin; j++) if (sp[j] < sp[i]) isMin = false;
      if (isMin) keep[i] = 1;
    }
  }
  const seeds = []; keep.forEach((k, i) => k && seeds.push(i));
  const stack = []; for (let j = 0; j < seeds.length - 1; j++) stack.push([seeds[j], seeds[j + 1]]);
  while (stack.length) {
    const [a, b] = stack.pop(); if (b - a < 2) continue;
    let worst = 0, wi = -1;
    const interp = [];
    for (let i = a; i <= b; i++) {
      const u = easeValue(ease, (times[i] - times[a]) / (times[b] - times[a]));
      const pose = {}; for (const p of PARTS) pose[p] = { q: q.slerp(dense[p][a], dense[p][b], u) };
      if (offs) for (const p in offs) pose[p].p = v.lerp(offs[p][a], offs[p][b], u);
      interp.push({ u, pose });
    }
    const pathMode = ease === "Cubic"; // eased keys: follow the captured PATH; timing may differ (that's the easing)
    for (let i = a + 1; i < b; i++) {
      const { u, pose } = interp[i - a];
      let err = 0;
      for (const p of PARTS) err = Math.max(err, q.angle(pose[p].q, dense[p][i]) / (pathMode ? tol * 3 : tol));
      if (pathMode) { // distance from the interpolated pose to the closest captured pose anywhere in this segment
        let best = Infinity;
        for (let j = a; j <= b && best > 0; j++) { let m = 0; for (const p of PARTS) { m = Math.max(m, q.angle(pose[p].q, dense[p][j])); if (m >= best) break; } best = Math.min(best, m); }
        err = Math.max(err, best / tol);
      }
      if (offs) for (const p in offs) err = Math.max(err, v.len(v.sub(pose[p].p, offs[p][i])) / 0.15); // detached limb drift (studs)
      const ri = v.lerp(roots[a], roots[b], u);
      // horizontal travel only: height is judged by the floor-contact check below (planted height wiggles with the pose)
      err = Math.max(err, Math.hypot(ri[0] - roots[i][0], ri[2] - roots[i][2]) / tolPos);
      if (!lift) err = Math.max(err, Math.abs(ri[1] - roots[i][1]) / tolPos);
      if (lift) { // floating / sinking between keys counts as error too (0.1 studs)
        pose.Torso.p = ri; const dy = r6LowestY(pose) - lift[i];
        err = Math.max(err, dy < 0 ? -dy / Math.min(groundTol, 0.04) : dy / groundTol); // sinking is far worse than a tiny hover
      }
      if (err > worst) { worst = err; wi = i; }
    }
    if (worst > 1 && wi > 0) { keep[wi] = 1; stack.push([a, wi], [wi, b]); }
  }
  // enforce a minimum spacing between keys (except first/last) so the timeline stays readable
  const idx = []; keep.forEach((k, i) => k && idx.push(i));
  if (minGap > 1) {
    const out = [idx[0]];
    for (let j = 1; j < idx.length - 1; j++) if (idx[j] - out[out.length - 1] >= minGap) out.push(idx[j]);
    if (idx[idx.length - 1] - out[out.length - 1] < minGap && out.length > 1) out.pop();
    out.push(idx[idx.length - 1]); return out;
  }
  return idx;
}

/**
 * Convert a capture into an R6 animation.
 * opts: { fps=30, smoothing=0.6, tolerance=4 (deg; 0 = every frame), ease="Cubic"|"Linear",
 *         rootMotion: "full"|"vertical"|"none", jumps=true, mirror=false, trimStart=0, trimEnd=null, cleanup=true, name }
 *  - the body is ALWAYS planted on the floor; it only leaves the floor in a detected jump (jumps=true and rootMotion != "none").
 */
export function captureToR6(capture, opts = {}) {
  const o = { fps: 30, smoothing: 0.6, tolerance: 4, ease: "Cubic", rootMotion: "full", jumps: true, mirror: false, trimStart: 0, trimEnd: null, cleanup: true, detach: "all", name: "Animation", ...opts };
  const srcFps = capture.fps; const srcN = capture.frames.length; const srcDur = (srcN - 1) / srcFps;
  const t0 = Math.max(0, o.trimStart), t1 = Math.min(srcDur, o.trimEnd ?? srcDur);
  const n = Math.max(2, Math.round((t1 - t0) * o.fps) + 1);
  const sample = (t) => capture.frames[Math.min(srcN - 1, Math.max(0, Math.round(t * srcFps)))];
  const fpsScale = o.fps / 30;

  let pts = []; for (let i = 0; i < n; i++) pts.push(sample(t0 + i / o.fps));
  if (o.mirror) pts = pts.map(mirrorFrame);
  if (o.cleanup && capture.source !== "bvh") { pts = fixSwaps(pts); pts = medianPoints(pts, Math.max(1, Math.round(2 * fpsScale))); }

  const solved = pts.map(solveFrame);

  // Yaw-align so the first frame faces -Z (forward in Roblox)
  const f0 = solved[0].torso[2];
  const align = q.toMat(q.axisAngle([0, 1, 0], -Math.atan2(f0[0], f0[2])));

  const legLen = (p) => (v.len(v.sub(p.lHip, p.lKn)) + v.len(v.sub(p.lKn, p.lAn)) + v.len(v.sub(p.rHip, p.rKn)) + v.len(v.sub(p.rKn, p.rAn))) / 2;
  const legs = percentile(pts.map(legLen), 0.5) || 1;

  // horizontal root motion + how high the lowest foot is above the floor in the capture (studs)
  let roots, footLift;
  if (capture.source === "mediapipe") {
    const R = (p) => p.rootImg;
    const legImg = percentile(pts.map((p) => (v.len(v.sub(R(p).lHip, R(p).lKn)) + v.len(v.sub(R(p).lKn, R(p).lAn)) + v.len(v.sub(R(p).rHip, R(p).rKn)) + v.len(v.sub(R(p).rKn, R(p).rAn))) / 2), 0.5) || 1;
    const lowest = (p) => Math.min(R(p).lAn[1], R(p).rAn[1], R(p).lToe?.[1] ?? Infinity, R(p).rToe?.[1] ?? Infinity);
    const floor = percentile(pts.map(lowest), 0.1);
    footLift = pts.map((p) => (lowest(p) - floor) / legImg * 2);
    const x0 = pts[0].rootImg.hips[0];
    roots = pts.map((p) => m3.mulV(align, [(p.rootImg.hips[0] - x0) / legImg * 2, 0, 0]));
  } else {
    const upA = capture.upAxis || [0, 1, 0];
    const height = (p) => v.dot(p, upA);
    const lowest = (p) => Math.min(height(p.lAn), height(p.rAn), p.lToe ? height(p.lToe) : Infinity, p.rToe ? height(p.rToe) : Infinity);
    const floor = percentile(pts.map(lowest), 0.05);
    footLift = pts.map((p) => (lowest(p) - floor) / legs * 2);
    const h0 = pts[0].hips;
    roots = pts.map((p) => { const d = v.perp(v.sub(p.hips, h0), upA); return m3.mulV(align, [d[0] / legs * 2, 0, d[2] / legs * 2]); });
  }
  if (o.rootMotion !== "full") roots = roots.map(() => [0, 0, 0]);
  else roots = roots.map((r) => [r[0], 0, r[2]]);

  const sigma = Math.max(0, o.smoothing) * 3 * fpsScale; // Gaussian sigma in frames
  const dense = { Torso: [], Head: [] };
  const HEAD_LIMIT = 75 * Math.PI / 180; // a real neck can't turn further; trackers sometimes think it does
  solved.forEach((s) => {
    dense.Torso.push(q.fromMat(m3.mul(align, s.torso)));
    const ang = q.angle([0, 0, 0, 1], s.Head);
    dense.Head.push(ang > HEAD_LIMIT ? q.slerp([0, 0, 0, 1], s.Head, HEAD_LIMIT / ang) : s.Head);
  });

  // limbs: unwrap the twist, smooth it heavily (weighted by confidence), clamp it to a natural range, then recombine
  for (const part of ["Right Arm", "Left Arm", "Right Leg", "Left Leg"]) {
    const tw = [], conf = solved.map((s) => s[part].conf);
    let prev = 0;
    solved.forEach((s, i) => {
      let t = s[part].twist;
      if (conf[i] < 0.05) t = prev;
      while (t - prev > Math.PI) t -= 2 * Math.PI; while (t - prev < -Math.PI) t += 2 * Math.PI;
      tw.push(t); prev = t;
    });
    let twS = smoothScalars(tw, Math.max(2, sigma * 2), conf);
    const lim = TWIST_LIMIT[part];
    twS = twS.map((t) => Math.max(-lim, Math.min(lim, t)));
    dense[part] = solved.map((s, i) => q.mul(s[part].base, q.axisAngle([0, 1, 0], twS[i])));
  }

  // sword (prop): its orientation in torso space from the hand grip; turned into "relative to the hand" below
  const hand = o.prop === "left" ? "Left Arm" : o.prop === "right" ? "Right Arm" : null;
  let swordT = null;
  if (hand) {
    let prev = q.mul(dense[hand][0], [0, 0, 0, 1]); swordT = [];
    solved.forEach((s, i) => {
      const g = hand === "Right Arm" ? s.gripR : s.gripL;
      if (g && g.conf > 0.3) { const Z = v.mul(g.blade, -1), Y = v.mul(g.edge, -1); prev = q.fromMat([v.cross(Y, Z), Y, Z]); } // blade = -Z
      else if (i === 0 || !swordT.length) prev = dense[hand][i]; // nothing seen yet: sword straight out of the hand
      swordT.push(prev);
    });
  }
  dense.Sword = dense.Torso.map(() => [0, 0, 0, 1]);

  for (const p of PARTS) for (let i = 1; i < n; i++) if (q.dot(dense[p][i - 1], dense[p][i]) < 0) dense[p][i] = dense[p][i].map((x) => -x);
  for (const p of PARTS) dense[p] = smoothQuats(dense[p], p === "Torso" || p === "Head" ? sigma * 1.2 : sigma);
  roots = smoothVecs(roots, sigma * 1.5);
  if (swordT) {
    for (let i = 1; i < n; i++) if (q.dot(swordT[i - 1], swordT[i]) < 0) swordT[i] = swordT[i].map((x) => -x);
    swordT = smoothQuats(swordT, Math.max(1.5, sigma * 1.5)); // knuckle points are small and noisy: smooth more
    dense.Sword = swordT.map((qs, i) => { const qa = dense[hand][i]; return q.norm(q.mul([-qa[0], -qa[1], -qa[2], qa[3]], qs)); });
    for (let i = 1; i < n; i++) if (q.dot(dense.Sword[i - 1], dense.Sword[i]) < 0) dense.Sword[i] = dense.Sword[i].map((x) => -x);
  }

  // detached limbs (Roblox style): each block slides so its end sits where the real hand / foot is
  const detachParts = o.detach === "none" ? [] : o.detach === "all" ? ["Right Arm", "Left Arm", "Right Leg", "Left Leg"] : ["Right Arm", "Left Arm"];
  const offs = {};
  for (const part of detachParts) {
    const raw = solved.map((s, i) => { const o3 = detachOffset(part, dense[part][i], s[part].reachVec, s[part].target); const l = v.len(o3); return l > 2.5 ? v.mul(o3, 2.5 / l) : o3; });
    offs[part] = smoothVecs(raw, Math.max(sigma, 1));
  }
  const offAt = (p, i) => (offs[p] ? offs[p][i] : [0, 0, 0]);

  // floor: planted every frame, airborne only in real jumps
  const lift = o.jumps && o.rootMotion !== "none" ? detectJumps(smoothScalars(footLift, 1), o.fps) : new Array(n).fill(0);
  const poses = dense.Torso.map((_, i) => Object.fromEntries(PARTS.map((p) => [p, { q: dense[p][i], p: offAt(p, i) }])));
  roots = plantRoots(roots, poses, lift);

  // shared key times, chosen for the eased interpolation; keys are at least ~2 frames apart
  const times = dense.Torso.map((_, i) => +(i / o.fps).toFixed(5));
  const ease = o.ease === "Linear" ? "Linear" : "Cubic";
  const idx = reducePoses(times, dense, roots, ease, o.tolerance, 0.06, lift, o.tolerance > 0 ? Math.max(2, Math.round(2 * fpsScale)) : 1, o.groundTol ?? 0.1, detachParts.length ? offs : null);
  const tracks = {};
  for (const p of PARTS) tracks[p] = idx.map((i) => ({ t: times[i], q: dense[p][i].map(round6), p: (p === "Torso" ? roots[i] : offAt(p, i)).map(round6), ease }));
  const anim = { name: o.name, fps: o.fps, duration: times[n - 1], loop: false, priority: "Action", ease, tracks, events: [] };
  if (hand) anim.prop = { name: "Sword", hand };
  if (o.rootMotion !== "none") liftOutOfFloor(anim, idx, lift);
  return anim;
}

// Detach (Roblox style): how far to slide a limb block (torso space, studs) so its END (fist / foot) lands where
// the real wrist / ankle is. reachVec = shoulder->wrist / full limb length (length 1 when the limb is straight).
//  - straight limb: the rotated block already reaches the right spot -> no slide
//  - bent limb (e.g. boxing guard): the end is placed relative to a virtual shoulder at the top of the block,
//    so fists come in front of the chest instead of hanging off the shoulder pivot
function detachOffset(part, quat, reachVec, target) {
  const R = q.toMat(quat), O = R6_OFFSET[part];
  const endLocal = [O[0], O[1] - 1, O[2]];            // block end centre, relative to the pivot (arm (±.5,-1.5), leg (∓.5,-2))
  const reach = -endLocal[1];
  const d = m3.mulV(R, [0, -1, 0]);                   // block axis (pivot -> end)
  const straight = v.mul(v.sub(reachVec, d), reach);  // zero for any straight limb
  const isArm = part.endsWith("Arm");
  const anchor = isArm ? [0, O[1] + 1, 0] : [O[0] * 0.5, O[1] + 1, 0]; // virtual shoulder (joint, top of torso) / hip
  const bent = v.sub(v.add(anchor, target), m3.mulV(R, endLocal));
  const w = Math.max(0, Math.min(1, (0.9 - v.len(reachVec)) / 0.4)); // 0 = straight ... 1 = clearly bent
  return v.lerp(straight, bent, w);
}

// Between two keys the rigid limbs swing while the root moves in a straight line, so the feet can dip a
// little under the floor. Raise the keys around any dip just enough that nothing ever goes below it.
function liftOutOfFloor(anim, idx, lift) {
  const T = anim.tracks.Torso;
  for (let pass = 0; pass < 3; pass++) {
    let moved = false;
    for (let j = 0; j + 1 < T.length; j++) {
      let sink = 0;
      for (let i = idx[j] + 1; i < idx[j + 1]; i++) {
        const t = i / anim.fps; sink = Math.max(sink, lift[i] - r6LowestY(samplePose(anim, t)));
      }
      if (sink > 0.002) { T[j].p[1] = round6(T[j].p[1] + sink); T[j + 1].p[1] = round6(T[j + 1].p[1] + sink); moved = true; }
    }
    if (!moved) break;
  }
}
const round6 = (x) => Math.round(x * 1e6) / 1e6;

// ---------- editor tools working on an existing (possibly hand-edited) animation ----------
function allKeyTimes(anim) { const s = new Set(); for (const p of PARTS) for (const k of anim.tracks[p] || []) s.add(+k.t.toFixed(5)); return [...s].sort((a, b) => a - b); }
export function keyAt(keys, t) { return keys.find((k) => Math.abs(k.t - t) < 1e-4); }

// Make every part keyed at the same times (pose-to-pose). Missing keys are filled from the current curve.
export function unifyKeys(anim) {
  ensureParts(anim);
  const times = allKeyTimes(anim);
  for (const p of PARTS) {
    const keys = anim.tracks[p] || [];
    const out = times.map((t) => {
      const k = keyAt(keys, t); if (k) return k;
      const s = sampleTrack(keys, t); const prev = [...keys].reverse().find((x) => x.t < t) || keys[0];
      return { t, q: s.q.map(round6), p: (s.p || [0, 0, 0]).map(round6), ...(prev?.ease ? { ease: prev.ease } : {}) };
    });
    anim.tracks[p] = out;
  }
}

// Plant the body on the floor at every key: removes floating AND sinking. Keeps clear jumps (> jumpKeep studs up).
export function fixGround(anim, jumpKeep = 0.6) {
  unifyKeys(anim);
  for (const k of anim.tracks.Torso) {
    const pose = samplePose(anim, k.t);
    const low = r6LowestY(pose);
    if (low < jumpKeep) k.p = [k.p[0], round6(k.p[1] - low), k.p[2]];
  }
  return anim.tracks.Torso.length;
}

// Smooth one part (or several) by resampling, Gaussian filtering and re-reducing at the same shared key times.
export function smoothParts(anim, parts, strength = 0.6) {
  ensureParts(anim);
  const fps = anim.fps || 30; const n = Math.round(anim.duration * fps) + 1;
  const times = Array.from({ length: n }, (_, i) => +(i / fps).toFixed(5));
  const sigma = strength * 3 * (fps / 30);
  const keyTimes = allKeyTimes(anim);
  for (const part of parts) {
    const keys = anim.tracks[part]; if (!keys || keys.length < 3) continue;
    let rots = times.map((t) => sampleTrack(keys, t).q);
    for (let i = 1; i < n; i++) if (q.dot(rots[i - 1], rots[i]) < 0) rots[i] = rots[i].map((x) => -x);
    rots = smoothQuats(rots, sigma);
    const pos = smoothVecs(times.map((t) => sampleTrack(keys, t).p || [0, 0, 0]), sigma);
    anim.tracks[part] = keyTimes.map((t) => {
      const i = Math.min(n - 1, Math.round(t * fps)); const old = keyAt(keys, t) || {};
      return { t, q: rots[i].map(round6), p: pos[i].map(round6), ...(old.ease ? { ease: old.ease } : {}) };
    });
  }
}

// Re-pick fewer keyframes from the current animation (keeps its look, uses smooth easing between keys).
export function simplifyKeys(anim, tolDeg = 4, ease = "Cubic") {
  ensureParts(anim);
  const fps = anim.fps || 30; const n = Math.round(anim.duration * fps) + 1;
  const times = Array.from({ length: n }, (_, i) => +(i / fps).toFixed(5));
  const dense = {}; for (const p of PARTS) { dense[p] = times.map((t) => sampleTrack(anim.tracks[p], t).q); for (let i = 1; i < n; i++) if (q.dot(dense[p][i - 1], dense[p][i]) < 0) dense[p][i] = dense[p][i].map((x) => -x); }
  const pos = {}; for (const p of PARTS) pos[p] = times.map((t) => sampleTrack(anim.tracks[p], t).p || [0, 0, 0]);
  const roots = pos.Torso; const offs = {}; for (const p of PARTS) if (p !== "Torso") offs[p] = pos[p];
  const lift = times.map((_, i) => Math.max(0, r6LowestY(Object.fromEntries(PARTS.map((p) => [p, { q: dense[p][i], p: pos[p][i] }])))));
  const idx = reducePoses(times, dense, roots, ease, tolDeg, 0.06, lift, Math.max(2, Math.round(2 * fps / 30)), 0.1, offs);
  for (const p of PARTS) anim.tracks[p] = idx.map((i) => ({ t: times[i], q: dense[p][i].map(round6), p: pos[p][i].map(round6), ease }));
  anim.ease = ease;
}

// ---------- sampling an R6 animation ----------
export function sampleTrack(keys, t) {
  if (!keys || !keys.length) return null;
  if (t <= keys[0].t) return keys[0];
  const last = keys[keys.length - 1]; if (t >= last.t) return last;
  let lo = 0, hi = keys.length - 1;
  while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (keys[mid].t <= t) lo = mid; else hi = mid; }
  const a = keys[lo], b = keys[hi];
  const e = easeValue(a.ease || "Linear", (t - a.t) / (b.t - a.t));
  const out = { t, q: q.slerp(a.q, b.q, e) };
  if (a.p || b.p) out.p = v.lerp(a.p || [0, 0, 0], b.p || [0, 0, 0], e);
  return out;
}
export function samplePose(anim, t) {
  const pose = {};
  for (const p of PARTS) { const s = sampleTrack(anim.tracks[p], t); pose[p] = s ? { q: s.q, p: s.p || [0, 0, 0] } : { q: [0, 0, 0, 1], p: [0, 0, 0] }; }
  return pose;
}
