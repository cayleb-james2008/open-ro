"""The R15 retarget must move the right limb the right way: a mirrored or wrong-axis rig looks fine to a motion meter."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parents[1] / "skills/openro-quality/video-to-r6/web"

# A performer facing -Z (the character's front), +X their right, standing with arms hanging.
JS = """
import { solvePose, makeLoop, JOINTS } from "%s";
import { q, m3 } from "%s";
const stand = { lHip: [-1,0,0], rHip: [1,0,0], lSh: [-1,2,0], rSh: [1,2,0],
  lEl: [-1,1,0], lWr: [-1,0,0], rEl: [1,1,0], rWr: [1,0,0],
  lKn: [-1,-1,0], lAn: [-1,-2,0], lToe: [-1,-2,-0.4], rKn: [1,-1,0], rAn: [1,-2,0], rToe: [1,-2,-0.4],
  headRight: [1,0,0], headFwd: [0,-0.27,-1] };
const poses = {
  stand,
  rightOut: { ...stand, rEl: [2,2,0], rWr: [3,2,0] },
  leftUp: { ...stand, lEl: [-1,3,0], lWr: [-1,4,0] },
  rightElbow: { ...stand, rWr: [1,1,-1] },
  leftKnee: { ...stand, lAn: [-1,-1,1] },
  pointedToe: { ...stand, lToe: [-1.03,-2.4,0.02] },   // toe straight down: its heading is noise
  toeBack: { ...stand, rToe: [1,-2.3,0.4] },           // a foot can't point behind the knee
};
const down = (rot) => m3.mulV(q.toMat(rot), [0,-1,0]);
const out = {};
for (const [name, pt] of Object.entries(poses)) {
  const p = solvePose(pt);
  out[name] = { lft: m3.mulV(q.toMat(p.LeftFoot), [0,0,-1]), rft: m3.mulV(q.toMat(p.RightFoot), [0,0,-1]), rua: down(p.RightUpperArm), lua: down(p.LeftUpperArm), rla: down(p.RightLowerArm),
    lll: down(p.LeftLowerLeg), lul: down(p.LeftUpperLeg), rul: down(p.RightUpperLeg), crown: m3.mulV(q.toMat(p.Head), [0,1,0]) };
}
// a leg swinging once every 30 frames, held still at the top for a moment: the loop must keep a whole swing
const swingAt = (f) => q.axisAngle([1,0,0], Math.max(-0.8, Math.min(0.6, Math.sin(f / 30 * 2 * Math.PI))));
const walk = Array.from({ length: 90 }, (_, f) => Object.fromEntries(JOINTS.map((j) => [j, j === "RightUpperLeg" ? swingAt(f) : [0,0,0,1]])));
out.cycle = makeLoop(walk, walk.map(() => 0), 30).poses.length - 1;
// an elbow that stays slightly bent while its value drifts: closing the loop must not bend it backwards
const bent = Array.from({ length: 90 }, (_, f) => ({ ...walk[f], RightLowerArm: q.axisAngle([1,0,0], 0.1 + 0.8 * (1 - f / 90)),
  LeftLowerLeg: q.axisAngle([1,0,0], -0.1 - 0.8 * (1 - f / 90)) }));
const loop = makeLoop(bent, bent.map(() => 0), 30).poses;
out.elbow = Math.min(...loop.map((p) => p.RightLowerArm[0] * Math.sign(p.RightLowerArm[3])));
out.knee = Math.max(...loop.map((p) => p.LeftLowerLeg[0] * Math.sign(p.LeftLowerLeg[3])));
console.log(JSON.stringify(out));
""" % ((WEB / "retarget_r15.js").as_uri(), (WEB / "retarget.js").as_uri())


def near(a, b):
    assert all(abs(x - y) < 0.08 for x, y in zip(a, b)), (a, b)


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_each_limb_goes_where_the_performer_put_it(tmp_path):
    script = tmp_path / "t.mjs"
    script.write_text(JS)
    run = subprocess.run(["node", str(script)], capture_output=True, text=True, timeout=60)
    assert run.returncode == 0, run.stderr
    out = json.loads(run.stdout)
    for limb in ("rua", "lua", "rul", "lul"):
        near(out["stand"][limb], [0, -1, 0])
    near(out["stand"]["crown"], [0, 1, 0])      # the head is the right way up
    near(out["rightOut"]["rua"], [1, 0, 0])      # right arm out to the character's right
    near(out["rightOut"]["lua"], [0, -1, 0])     # and the left one stays put
    near(out["leftUp"]["lua"], [0, 1, 0])
    near(out["rightElbow"]["rla"], [0, 0, -1])   # elbow folds the forearm forward
    assert out["leftKnee"]["lll"][2] > 0.9, out["leftKnee"]["lll"]  # knee folds the shin back
    assert out["cycle"] % 30 == 0 and out["cycle"] > 0, out["cycle"]
    assert out["pointedToe"]["lft"][2] < -0.95, out["pointedToe"]["lft"]   # foot keeps facing forward
    assert out["toeBack"]["rft"][2] < -0.6, out["toeBack"]["rft"]
    assert out["elbow"] >= 0 and out["knee"] <= 0, (out["elbow"], out["knee"])
