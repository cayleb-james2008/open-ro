"""Tests for the puppet that makes control clips for the LTX-2.5 Union Control route
(synthetic master and rig, no model needed)."""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pixel_from_video as pv  # noqa: E402
import pixel_puppet as pp  # noqa: E402
from test_pixel_from_video import _master  # noqa: E402

HERE = Path(__file__).resolve().parent
ACTIONS = HERE.parent / "skills" / "openro-quality" / "pixel-animate-local" / "actions"

RIG = {
    "facing": "left",
    "joints": {
        "pelvis": [63, 98], "chest": [63, 60], "neck": [63, 57], "head_top": [63, 21],
        "f_shoulder": [45, 62], "f_elbow": [42, 75], "f_hand": [42, 88], "weapon_tip": [30, 88],
        "b_shoulder": [92, 62], "b_elbow": [92, 75], "b_hand": [92, 88],
        "f_hip": [52, 101], "f_knee": [50, 111], "f_foot": [52, 121],
        "b_hip": [74, 101], "b_knee": [76, 111], "b_foot": [74, 121],
    },
    "regions": [{"bone": "head", "box": [43, 21, 84, 56]}],
}


def _rig(tmp_path):
    p = tmp_path / "rig.json"
    p.write_text(json.dumps(RIG))
    return pp.load_rig(p)


def _action(tmp_path, keys, frames=9, loop=False, name="a.json"):
    p = tmp_path / name
    p.write_text(json.dumps({"frames": frames, "loop": loop, "keys": keys}))
    return pp.load_action(p)


def test_every_opaque_pixel_gets_a_bone(tmp_path):
    m = _master()
    lab = pp.label_pixels(m, _rig(tmp_path))
    opaque = m[..., 3] >= 128
    assert (lab[opaque] >= 0).all()
    assert (lab[~opaque] == -1).all()
    head = pp.bones_of(RIG).index("head")
    assert (lab[21:57, 43:85][opaque[21:57, 43:85]] == head).all()  # the region won


def test_rest_pose_redraws_the_master(tmp_path):
    m = _master()
    rig = _rig(tmp_path)
    mats = pp.solve(rig, {})
    out = pp.render(m, rig, pp.label_pixels(m, rig), mats, (128, 128), 1, (0, 0))
    opaque = m[..., 3] >= 128
    assert ((out[..., 3] >= 128) == opaque).all()
    assert (out[opaque][:, :3] == m[opaque][:, :3]).all()


def test_feet_stay_planted_when_the_body_bobs(tmp_path):
    rig = _rig(tmp_path)
    # within the leg's reach: a bob down or sideways bends the knee, the foot doesn't slide
    for root in ([0, 3], [1, 2], [-2, 1]):
        joints = pp.posed_joints(rig, pp.solve(rig, {"root": root}))
        for foot in ("f_foot", "b_foot"):
            assert np.allclose(joints[foot], RIG["joints"][foot], atol=1e-6)
        assert np.allclose(joints["pelvis"], np.add(RIG["joints"]["pelvis"], root))


def test_overstretched_leg_reaches_as_far_as_it_can(tmp_path):
    rig = _rig(tmp_path)
    joints = pp.posed_joints(rig, pp.solve(rig, {"root": [0, -6]}))
    assert np.isfinite(joints["f_foot"]).all()
    assert abs(joints["f_foot"][0] - RIG["joints"]["f_foot"][0]) < 1


def test_facing_right_mirrors_the_move(tmp_path):
    rig = _rig(tmp_path)
    left = pp.posed_joints(rig, pp.solve(rig, {"f_upper": 30, "root": [2, 0]}))
    rig["facing"] = "right"
    right = pp.posed_joints(rig, pp.solve(rig, {"f_upper": 30, "root": [2, 0]}))
    rest = RIG["joints"]
    assert left["pelvis"][0] - rest["pelvis"][0] == pytest.approx(2)
    assert right["pelvis"][0] - rest["pelvis"][0] == pytest.approx(-2)
    dl = np.subtract(left["f_hand"], rest["f_hand"])
    dr = np.subtract(right["f_hand"], rest["f_hand"])
    assert not np.allclose(dl, dr)  # the arm swings the other way round


def test_pose_at_hits_its_keys_and_eases_between(tmp_path):
    a = _action(tmp_path, [{"t": 0}, {"t": 0.5, "f_upper": 40, "root": [0, 2], "ease": "linear"}, {"t": 1}])
    assert pp.pose_at(a, 0).get("f_upper", 0) == pytest.approx(0)
    assert pp.pose_at(a, 0.5)["f_upper"] == pytest.approx(40)
    assert pp.pose_at(a, 0.25)["f_upper"] == pytest.approx(20)
    assert pp.pose_at(a, 0.25)["root"] == pytest.approx([0, 1])
    assert pp.pose_at(a, 1).get("f_upper", 0) == pytest.approx(0)


def test_action_keys_must_cover_the_whole_clip(tmp_path):
    with pytest.raises(ValueError):
        _action(tmp_path, [{"t": 0.1}, {"t": 1}])


def test_a_swing_off_the_canvas_is_reported(tmp_path):
    m = _master()
    rig = _rig(tmp_path)
    still = _action(tmp_path, [{"t": 0}, {"t": 1}], frames=3, name="still.json")
    shove = _action(tmp_path, [{"t": 0}, {"t": 1, "root": [-45, 0]}], frames=3, name="shove.json")
    assert max(pp.build_clip(m, rig, still, None, margin=24)["spill"]) == 0
    assert pp.build_clip(m, rig, shove, None, margin=24)["spill"][-1] > 0


def test_loop_ends_on_the_start_pose(tmp_path):
    a = _action(tmp_path, [{"t": 0}, {"t": 0.5, "spine": 3}, {"t": 1}], frames=8, loop=True)
    times = pp.frame_times(a)
    assert len(times) == 9 and times[0] == 0 and times[-1] == 1


def test_prep_scale_leaves_a_margin_and_refuses_what_does_not_fit():
    m = _master()
    pal = pv.pf.extract_palette(m)
    _, meta = pv.prep(m, 640, 640, pal, scale=4)
    assert meta["scale"] == 4 and meta["offset"] == [64, 64]
    with pytest.raises(ValueError):
        pv.prep(m, 640, 640, pal, scale=6)


def test_outside_window_counts_only_what_left_the_canvas():
    m = _master()
    _, meta = pv.prep(m, 640, 640, pv.pf.extract_palette(m), scale=4)
    key = pv.pf.KEYS[meta["key"]]
    f = np.zeros((640, 640, 3), np.uint8)
    f[:] = key
    f[100:300, 100:300] = (30, 30, 30)  # inside the window: fine
    assert pv.outside_window(f, meta) == 0
    f[300:340, 10:50] = (30, 30, 30)    # 40x40 video px left of the window = 100 art px
    assert pv.outside_window(f, meta) == 100


def test_shipped_actions_load():
    names = sorted(p.name for p in ACTIONS.glob("*.json"))
    assert {"idle_breathe.json", "attack_smash.json"} <= set(names)
    for n in names:
        a = pp.load_action(ACTIONS / n)
        assert a["frames"] % 8 in (0, 1)  # LTX wants 8n+1 frames (a loop adds its closing frame)


def test_cli_check_and_render(tmp_path):
    m = _master()
    from PIL import Image
    Image.fromarray(m, "RGBA").save(tmp_path / "master.png")
    (tmp_path / "rig.json").write_text(json.dumps(RIG))
    py = sys.executable
    r = subprocess.run([py, str(HERE / "pixel_puppet.py"), "check", str(tmp_path / "master.png"),
                        "--rig", str(tmp_path / "rig.json"), "-o", str(tmp_path / "chk")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert json.loads((tmp_path / "chk" / "rig_check.json").read_text())["pass"]
    r = subprocess.run([py, str(HERE / "pixel_puppet.py"), "render", str(tmp_path / "master.png"),
                        "--rig", str(tmp_path / "rig.json"), "--action", str(ACTIONS / "idle_breathe.json"),
                        "-o", str(tmp_path / "ctl")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    rep = json.loads((tmp_path / "ctl" / "control.json").read_text())
    assert rep["frames"] == 33 and rep["pass"]
    assert len(list((tmp_path / "ctl" / "depth").glob("*.png"))) == 33
    assert (tmp_path / "ctl" / "puppet_sheet.png").exists()


def test_canvas_fit_pads_so_every_action_stays_inside(tmp_path):
    m = _master()
    rig = _rig(tmp_path)
    shove = _action(tmp_path, [{"t": 0}, {"t": 1, "root": [-45, 0]}], frames=3, name="shove.json")
    still = _action(tmp_path, [{"t": 0}, {"t": 1}], frames=3, name="still.json")
    pad, per = pp.fit_canvas(m, rig, [still, shove])
    assert pad > 0 and pad % 8 == 0 and min(per.values()) < 0
    big = pp.pf.pad_canvas(m, pad, pad)
    moved = pp.shift_rig(rig, pad, pad)
    assert min(pp.canvas_gaps(big, moved, shove)) >= 2
    # the shifted rig redraws the padded master exactly in the rest pose
    labels = pp.label_pixels(big, moved)
    rest = pp.render(big, moved, labels, pp.solve(moved, pp.pose_at(still, 0)), big.shape[1::-1], 1, (0, 0))
    assert np.array_equal(rest[..., 3] > 127, big[..., 3] > 127)


def test_render_refuses_an_action_that_clips(tmp_path):
    m = _master()
    from PIL import Image
    Image.fromarray(m, "RGBA").save(tmp_path / "master.png")
    (tmp_path / "rig.json").write_text(json.dumps(RIG))
    act = tmp_path / "shove.json"
    act.write_text(json.dumps({"name": "shove", "frames": 8, "loop": False,
                               "keys": [{"t": 0}, {"t": 1, "root": [-45, 0]}]}))
    py = sys.executable
    r = subprocess.run([py, str(HERE / "pixel_puppet.py"), "render", str(tmp_path / "master.png"), "--rig",
                        str(tmp_path / "rig.json"), "--action", str(act), "-o", str(tmp_path / "ctl")],
                       capture_output=True, text=True)
    assert r.returncode == 1
    assert "clip out of frame" in json.loads((tmp_path / "ctl" / "control.json").read_text())["problem"]
    r = subprocess.run([py, str(HERE / "pixel_puppet.py"), "canvas", str(tmp_path / "master.png"), "--rig",
                        str(tmp_path / "rig.json"), "--action", str(act), "-o", str(tmp_path / "cv")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    r = subprocess.run([py, str(HERE / "pixel_puppet.py"), "render", str(tmp_path / "cv" / "master.png"), "--rig",
                        str(tmp_path / "cv" / "rig.json"), "--action", str(act), "-o", str(tmp_path / "ctl2")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
