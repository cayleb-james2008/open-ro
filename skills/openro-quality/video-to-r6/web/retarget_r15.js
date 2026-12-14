// Tracked video points -> R15 motor transforms (the games' rigs). retarget.js (RoAnime) does R6 only.
// Roblox axes: +X character right, +Y up, -Z front. R15 joints carry no rotation at rest (arms and legs
// hang down), so a motor's Transform is simply parentRotation^-1 * childRotation.
import { v, m3, q, smoothQuats, smoothScalars } from "./retarget.js";

export const JOINTS = ["LowerTorso", "UpperTorso", "Head", "RightUpperArm", "RightLowerArm", "RightHand",
  "LeftUpperArm", "LeftLowerArm", "LeftHand", "RightUpperLeg", "RightLowerLeg", "RightFoot",
  "LeftUpperLeg", "LeftLowerLeg", "LeftFoot"];

const DOWN = [0, -1, 0], UP = [0, 1, 0];
const rx = (a) => [[1, 0, 0], [0, Math.cos(a), Math.sin(a)], [0, -Math.sin(a), Math.cos(a)]];
const basis = (y, xHint) => { // Y exact, X as close to the hint as it can be
  y = v.norm(y); let x = v.perp(xHint, y);
  if (v.len(x) < 1e-6) x = v.perp([0, 0, 1], y);
  x = v.norm(x); return [x, y, v.cross(x, y)];
};
function swing(from, to) {
  const c = v.cross(from, to), s = v.len(c), d = v.dot(from, to);
  if (s < 1e-8) return d > 0 ? [0, 0, 0, 1] : q.axisAngle([0, 0, 1], Math.PI);
  return q.axisAngle(c, Math.atan2(s, d));
}

// Two-bone limb: shoulder/hip a, elbow/knee b, wrist/ankle c. side: +1 right arm, -1 left arm, 0 leg.
function limb(parent, a, b, c, side, clean) {
  const u = v.norm(v.sub(b, a)), l = v.norm(v.sub(c, b));
  const bend = Math.acos(Math.max(-1, Math.min(1, v.dot(u, l))));
  const sign = side ? 1 : -1; // elbows fold the forearm forward, knees fold the shin back
  const ref = side ? [side, 0, 0] : DOWN; // arms swing from sideways so overhead is not a singularity
  let rest = q.toMat(swing(ref, m3.tMulV(parent, u)));
  if (side) rest = m3.mul(rest, q.toMat(q.axisAngle([0, 0, 1], side * Math.PI / 2)));
  const still = m3.mul(parent, rest)[0]; // hinge axis to use while the limb is straight
  // the tracker's depth reads straight legs as bent by 20-35 degrees; take that bias off small knee angles only
  const fold = side || clean ? bend : Math.max(0, bend - 0.45 * Math.exp(-bend));
  const k = Math.max(0, Math.min(1, (Math.sin(bend) - 0.15) / 0.35));
  const hinge = v.lerp(still, v.mul(v.norm(v.cross(u, l)), sign), k);
  const upper = basis(v.mul(u, -1), hinge);
  return { upper, lower: m3.mul(upper, rx(sign * fold)), bend: sign * fold };
}

// One frame of points (already turned so the performer faces -Z) -> {joint: quaternion}
export function solvePose(pt, clean) { // clean: motion data, not a tracker's guess
  const hips = v.mid(pt.lHip, pt.rHip), shoulders = v.mid(pt.lSh, pt.rSh);
  const spine = v.norm(v.sub(shoulders, hips));
  // hip depth is the noisiest reading, so half the pelvis yaw comes from the shoulders: no phantom waist twist
  const across = v.lerp(v.norm(v.sub(pt.rHip, pt.lHip)), v.norm(v.sub(pt.rSh, pt.lSh)), 0.5);
  const lower = basis(v.lerp(UP, spine, 0.5), across);
  const upper = basis(spine, v.sub(pt.rSh, pt.lSh));
  let head = basis(v.cross(v.mul(pt.headFwd, -1), pt.headRight), pt.headRight);
  head = m3.mul(head, rx(0.26)); // the nose sits below the ears, so a level head reads as tipped down
  const rArm = limb(upper, pt.rSh, pt.rEl, pt.rWr, 1), lArm = limb(upper, pt.lSh, pt.lEl, pt.lWr, -1);
  const rLeg = limb(lower, pt.rHip, pt.rKn, pt.rAn, 0, clean), lLeg = limb(lower, pt.lHip, pt.lKn, pt.lAn, 0, clean);
  // A foot follows the toe only when the toe gives a real heading, and never turns more than 35 degrees off its leg.
  const foot = (leg, ankle, toe) => {
    const bone = v.sub(toe, ankle), seen = v.perp(bone, UP);
    let ahead = v.perp(m3.mulV(leg.lower, [0, 0, -1]), UP);
    if (v.len(ahead) < 0.3) ahead = v.perp(m3.mulV(lower, [0, 0, -1]), UP); // shin lying flat: go by the hips
    ahead = v.norm(ahead);
    if (v.len(seen) > 0.5 * v.len(bone)) {
      const yaw = Math.atan2(v.dot(v.cross(ahead, seen), UP), v.dot(ahead, seen));
      ahead = m3.mulV(q.toMat(q.axisAngle(UP, Math.max(-0.6, Math.min(0.6, yaw)))), ahead);
    }
    return m3.tMul(leg.lower, basis(UP, v.cross(ahead, UP)));
  };
  const out = {
    LowerTorso: lower,
    UpperTorso: m3.tMul(lower, upper),
    Head: m3.tMul(upper, head),
    RightUpperArm: m3.tMul(upper, rArm.upper), RightLowerArm: rx(rArm.bend), RightHand: m3.identity(),
    LeftUpperArm: m3.tMul(upper, lArm.upper), LeftLowerArm: rx(lArm.bend), LeftHand: m3.identity(),
    RightUpperLeg: m3.tMul(lower, rLeg.upper), RightLowerLeg: rx(rLeg.bend), RightFoot: foot(rLeg, pt.rAn, pt.rToe),
    LeftUpperLeg: m3.tMul(lower, lLeg.upper), LeftLowerLeg: rx(lLeg.bend), LeftFoot: foot(lLeg, pt.lAn, pt.lToe),
  };
  return Object.fromEntries(JOINTS.map((j) => [j, q.fromMat(out[j])]));
}

const pct = (list, p) => { const s = [...list].sort((a, b) => a - b); return s[Math.round((s.length - 1) * p)]; };
const POINTS = ["lHip", "rHip", "lSh", "rSh", "lEl", "lWr", "rEl", "rWr", "lKn", "lAn", "lToe", "rKn", "rAn", "rToe", "headRight", "headFwd"];
const median = (frames) => frames.map((f, i) => { // drops one-frame tracking spikes
  const near = frames.slice(Math.max(0, i - 2), i + 3), out = { ...f };
  for (const k of POINTS) out[k] = [0, 1, 2].map((a) => pct(near.map((n) => n[k][a]), 0.5));
  return out;
});

// Height of the hips in studs relative to standing: crouches from the pose, jumps from the picture.
function rootHeights(frames) {
  const leg = pct(frames.map((f) => v.len(v.sub(f.rKn, f.rHip)) + v.len(v.sub(f.rAn, f.rKn))), 0.5) || 1;
  const tall = frames.map((f) => (f.lHip[1] + f.rHip[1]) / 2 - Math.min(f.lAn[1], f.rAn[1]));
  const stand = pct(tall, 0.95);
  let air = frames.map(() => 0);
  if (frames[0].rootImg) {
    const feet = frames.map((f) => Math.min(f.rootImg.lAn[1], f.rootImg.rAn[1]));
    const legImg = pct(frames.map((f) => v.len(v.sub(f.rootImg.rHip, f.rootImg.rAn))), 0.9) || 1;
    const floor = pct(feet, 0.2);
    air = feet.map((y) => Math.max(0, (y - floor) / legImg - 0.08) * 2);
  }
  return tall.map((h, i) => (h - stand) * (2 / leg) + air[i]);
}

// Trim to the stretch whose two ends match best, then spread what is left of the mismatch over the cycle.
export function makeLoop(poses, heights, fps) {
  const gap = (a, b) => JOINTS.reduce((s, j) => s + q.angle(poses[a][j], poses[b][j]), 0);
  const min = Math.max(4, Math.round(fps * 0.4));
  // a cycle must travel: without this, two still-looking moments a few frames apart win and the step is cut off
  let reach = 0;
  for (let i = 0; i < poses.length; i += 2) for (let j = i + 1; j < poses.length; j += 2) reach = Math.max(reach, gap(i, j));
  let best = [0, poses.length - 1, Infinity];
  for (let i = 0; i + min < poses.length; i++) {
    let far = 0;
    for (let j = i + 1; j < poses.length; j++) {
      far = Math.max(far, gap(i, j));
      if (j - i >= min && far > reach * 0.6 && gap(i, j) < best[2]) best = [i, j, gap(i, j)];
    }
  }
  const [a, b] = best, n = b - a;
  const cut = poses.slice(a, b + 1), h = heights.slice(a, b + 1);
  const fix = Object.fromEntries(JOINTS.map((j) => [j, q.mul(cut[0][j], [-cut[n][j][0], -cut[n][j][1], -cut[n][j][2], cut[n][j][3]])]));
  // spreading the mismatch must not push a hinge past straight: elbows bend one way (+1), knees the other (-1)
  const hinge = (j, r) => {
    const way = j.endsWith("LowerArm") ? 1 : j.endsWith("LowerLeg") ? -1 : 0;
    return way && r[0] * r[3] * way < 0 ? [0, 0, 0, 1] : r;
  };
  return {
    offset: a / fps,
    poses: cut.map((p, i) => Object.fromEntries(JOINTS.map((j) => [j, hinge(j, q.norm(q.mul(q.slerp([0, 0, 0, 1], fix[j], i / n), p[j])))]))),
    heights: h.map((x, i) => x + (h[0] - h[n]) * (i / n)),
  };
}

export function captureToR15(capture, { name = "Motion", loop = false, priority } = {}) {
  let frames = median(capture.frames);
  // turn the world so the performer's average facing is the character's front
  let right = [0, 0, 0];
  for (const f of frames) right = v.add(right, v.add(v.sub(f.rHip, f.lHip), v.sub(f.rSh, f.lSh)));
  const world = basis(UP, right);
  frames = frames.map((f) => {
    const out = { ...f };
    for (const k of POINTS) out[k] = m3.tMulV(world, f[k]);
    return out;
  });
  let poses = frames.map((f) => solvePose(f, capture.clean));
  const tracks = Object.fromEntries(JOINTS.map((j) => [j, smoothQuats(poses.map((p) => p[j]), 0.8)]));
  poses = poses.map((_, i) => Object.fromEntries(JOINTS.map((j) => [j, tracks[j][i]])));
  let heights = smoothScalars(rootHeights(frames), 0.8), offset = 0;
  if (loop) ({ poses, heights, offset } = makeLoop(poses, heights, capture.fps));
  return {
    name, loop, priority: priority || (loop ? "Idle" : "Action"), fps: capture.fps,
    duration: (poses.length - 1) / capture.fps, poses, heights, offset, // offset: where in the clip the loop starts
  };
}

export function sampleR15(anim, t) {
  const at = Math.max(0, Math.min(anim.poses.length - 1, t * anim.fps)), i = Math.floor(at), j = Math.min(anim.poses.length - 1, i + 1);
  return {
    pose: Object.fromEntries(JOINTS.map((n) => [n, q.slerp(anim.poses[i][n], anim.poses[j][n], at - i)])),
    height: anim.heights[i] + (anim.heights[j] - anim.heights[i]) * (at - i),
  };
}

const num = (x) => String(Math.abs(x) < 0.0005 ? 0 : +x.toFixed(4));

// The clip shape R15AnimBank.luau holds, so KeyframeRigPlayer can play it unchanged.
export function toClipLuau(anim) {
  const frame = (p, i) => "{ " + JOINTS.map((j) => `${j} = CFrame.new(0, ${j === "LowerTorso" ? num(anim.heights[i]) : 0}, 0, ${p[j].map(num).join(", ")})`).join(", ") + " },";
  return [`-- Made from video by scripts/video_to_r6.py --rig r15`, "return {",
    `\tname = ${JSON.stringify(anim.name)},`, `\tduration = ${num(anim.duration)},`, `\tloop = ${anim.loop},`,
    `\tpriority = "${anim.priority}",`, `\ttimes = { ${anim.poses.map((_, i) => num(i / anim.fps)).join(", ")} },`,
    "\tframes = {", ...anim.poses.map((p, i) => "\t\t" + frame(p, i)), "\t},", "}", ""].join("\n");
}

// R15 box figure for the check strip (sizes in studs, joint to joint).
const RIG = [ // part, parent, joint offset from parent joint, box centre, box size
  ["LowerTorso", null, [0, 2.2, 0], [0, 0.1, 0], [2, 0.4, 1], "#2f6fed"],
  ["UpperTorso", "LowerTorso", [0, 0.2, 0], [0, 0.7, 0], [2, 1.4, 1], "#4b86ff"],
  ["Head", "UpperTorso", [0, 1.4, 0], [0, 0.6, 0], [1.2, 1.2, 1.2], "#f2d33a"],
  ["RightUpperArm", "UpperTorso", [1.25, 1.2, 0], [0.1, -0.35, 0], [0.8, 0.8, 0.8], "#e8303a"],
  ["RightLowerArm", "RightUpperArm", [0.1, -0.75, 0], [0, -0.45, 0], [0.75, 1, 0.75], "#ff8a8f"],
  ["LeftUpperArm", "UpperTorso", [-1.25, 1.2, 0], [-0.1, -0.35, 0], [0.8, 0.8, 0.8], "#22b455"],
  ["LeftLowerArm", "LeftUpperArm", [-0.1, -0.75, 0], [0, -0.45, 0], [0.75, 1, 0.75], "#7fe0a0"],
  ["RightUpperLeg", "LowerTorso", [0.5, -0.2, 0], [0, -0.45, 0], [0.9, 0.9, 0.9], "#8a3ffc"],
  ["RightLowerLeg", "RightUpperLeg", [0, -1, 0], [0, -0.5, 0], [0.85, 1, 0.85], "#c4a0ff"],
  ["RightFoot", "RightLowerLeg", [0, -1, 0], [0, -0.1, -0.2], [0.9, 0.25, 1.2], "#8a3ffc"],
  ["LeftUpperLeg", "LowerTorso", [-0.5, -0.2, 0], [0, -0.45, 0], [0.9, 0.9, 0.9], "#ff8a1f"],
  ["LeftLowerLeg", "LeftUpperLeg", [0, -1, 0], [0, -0.5, 0], [0.85, 1, 0.85], "#ffc58a"],
  ["LeftFoot", "LeftLowerLeg", [0, -1, 0], [0, -0.1, -0.2], [0.9, 0.25, 1.2], "#ff8a1f"],
];
const FACES = [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]];

export function drawR15(ctx, { pose, height }, x0, y0, w, h) {
  const turn = q.toMat(q.axisAngle(UP, Math.PI - 0.45)), world = {}, faces = [];
  for (const [part, parent, offset, centre, size, colour] of RIG) {
    const p = parent ? world[parent] : { m: m3.identity(), at: [0, height, 0] };
    const at = v.add(p.at, m3.mulV(p.m, offset)), m = m3.mul(p.m, q.toMat(pose[part]));
    world[part] = { m, at };
    const corners = [];
    for (const x of [-0.5, 0.5]) for (const y of [-0.5, 0.5]) for (const z of [-0.5, 0.5])
      corners.push(m3.mulV(turn, v.add(at, m3.mulV(m, v.add(centre, [x * size[0], y * size[1], z * size[2]])))));
    for (const f of FACES) faces.push({ pts: f.map((i) => corners[i]), depth: f.reduce((s, i) => s + corners[i][2], 0), colour });
  }
  const scale = h / 7.5;
  for (const face of faces.sort((a, b) => a.depth - b.depth)) {
    ctx.beginPath();
    face.pts.forEach((p, i) => ctx[i ? "lineTo" : "moveTo"](x0 + w / 2 + p[0] * scale, y0 + h - 12 - p[1] * scale));
    ctx.closePath(); ctx.fillStyle = face.colour; ctx.fill(); ctx.strokeStyle = "#111"; ctx.lineWidth = 1.2; ctx.stroke();
  }
}
