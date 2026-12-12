import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import voxel_batch as vb  # noqa: E402
import voxel_forge as vf  # noqa: E402
import voxel_testsheet as ts  # noqa: E402

HERE = Path(__file__).resolve().parent


@pytest.fixture(scope="module")
def cut_views(tmp_path_factory):
    d = tmp_path_factory.mktemp("vox")
    sheet = d / "sheet.png"
    ts.make_sheet().save(sheet)
    assert vf.main(["cut", str(sheet), "--out", str(d / "views")]) == 0
    return d


def test_cut_finds_three_views_and_drops_the_labels(cut_views):
    from PIL import Image

    for v in ("front", "side", "back"):
        im = Image.open(cut_views / "views" / f"{v}.png")
        assert im.mode == "RGBA" and im.size[1] > 400  # the drawing, not a text label


def test_cut_refuses_a_wrong_view_count(cut_views, capsys):
    rc = vf.main(["cut", str(cut_views / "sheet.png"), "--out", str(cut_views / "v2"), "--views", "front,side"])
    assert rc == 3 and "found 3 views" in capsys.readouterr().out


def test_carve_finds_body_parts_and_a_few_flat_colours(cut_views):
    model = vf.carve(cut_views / "views", 48, 24)
    info = model["parts"]
    assert info["legs"] and info["arms"]
    assert 10 <= info["hip"] <= 18 and 28 <= info["neck"] <= 36
    assert model["size"][2] == 48
    assert len(model["palette"]) <= 14  # soft edges and shading folded away
    parts = {v[3] for v in model["voxels"]}
    assert parts == {"Head", "Torso", "LeftArm", "RightArm", "LeftLeg", "RightLeg"}
    # arms got their own depth: not as deep as the torso plus the backpack
    depth = {}
    for x, y, z, p, *_ in model["voxels"]:
        depth.setdefault(p, set()).add(y)
    assert len(depth["LeftArm"]) < len(depth["Torso"])
    # the front faces of the eyes row carry the eye colour (near black)
    dark = [c for c in model["palette"] if sum(c) < 150]
    assert dark, model["palette"]


def test_edit_fill_carve_paint():
    model = {"size": [2, 2, 2], "palette": [[10, 10, 10]], "voxels": [[0, 0, 0, "Torso"] + [0] * 6],
             "parts": {}}
    vf.apply_edits(model, [{"op": "fill", "box": [0, 0, 1, 0, 0, 1], "color": [200, 0, 0], "part": "Head"},
                           {"op": "paint", "box": [0, 0, 0, 0, 0, 0], "color": [0, 200, 0], "faces": ["ny"]},
                           {"op": "carve", "box": [5, 5, 5, 5, 5, 5]}])
    vox = {tuple(v[:3]): v for v in model["voxels"]}
    assert vox[(0, 0, 1)][3] == "Head"
    assert model["palette"][vox[(0, 0, 0)][4 + vf.DIRS.index("ny")]] == [0, 200, 0]
    assert model["palette"][vox[(0, 0, 0)][4]] == [10, 10, 10]


def test_greedy_merges_a_flat_wall_into_one_quad():
    faces = {("ny", 0, u, v): (0, "Torso") for u in range(4) for v in range(3)}
    q = vf.greedy_quads(faces)
    assert len(q) == 1 and q[0][2:6] == (0, 0, 4, 3)


def test_single_voxel_mesh_is_closed_and_faces_point_out():
    model = {"voxels": [[0, 0, 0, "Torso"] + [0] * 6]}
    verts, polys, cols, parts = vf.mesh_data(model)
    assert len(verts) == 8 and len(polys) == 6
    v = np.array(verts, float)
    centre = v.mean(axis=0)
    for p in polys:
        a, b, c = v[p[0]], v[p[1]], v[p[2]]
        n = np.cross(b - a, c - a)
        assert np.dot(n, v[p].mean(axis=0) - centre) > 0


def test_parts_do_not_share_vertices():
    model = {"voxels": [[0, 0, 0, "Torso"] + [0] * 6, [1, 0, 0, "LeftArm"] + [0] * 6]}
    verts, polys, cols, parts = vf.mesh_data(model)
    by_part = {}
    for p, part in zip(polys, parts):
        by_part.setdefault(part, set()).update(p)
    assert not (by_part["Torso"] & by_part["LeftArm"])


def _has_bpy():
    try:
        import bpy  # noqa: F401
        return True
    except ImportError:
        return False


@pytest.mark.skipif(not _has_bpy(), reason="needs Blender's bpy module (pip install bpy) for build and check")
def test_build_then_check_end_to_end(cut_views):
    d = cut_views
    assert vf.main(["carve", str(d / "views"), "--out", str(d / "model.vox.json"), "--height", "40"]) == 0
    r = subprocess.run([sys.executable, str(HERE / "voxel_forge.py"), "build", str(d / "model.vox.json"),
                        "--out", str(d / "build"), "--name", "T"], capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stderr[-2000:]
    r = subprocess.run([sys.executable, str(HERE / "voxel_check.py"), str(d / "build" / "T.fbx"),
                        "--front", str(d / "views" / "front.png"), "--studs", "5", "--out", str(d / "check.json")],
                       capture_output=True, text=True, timeout=600)
    rep = json.loads((d / "check.json").read_text())
    assert rep["pass"], rep["problems"]
    assert rep["measures"]["silhouette_iou"] >= 0.85
    assert len(rep["measures"]["moving_bones"]) >= 2


def test_a_legless_blob_gets_head_and_torso_only():
    F = np.zeros((20, 16), bool)
    F[0:14, 2:14] = True   # body
    F[14:20, 4:12] = True  # head, narrower
    lab, info = vf.find_parts(F)
    assert not info["legs"] and not info["arms"]
    assert set(lab[F].tolist()) <= {"Head", "Torso"}

def test_below_hip_leg_columns_are_never_labelled_arms():
    # A-pose: arms hang past the hip row in columns that overlap the legs'
    # x-range, and the legs are wider than the torso. The outer leg columns
    # sit outside the torso width, so a naive grow-down from the hip row
    # labelled thin arm strips down both legs (and the look pass then treated
    # a shoe column as the hand). Below the hip, a voxel inside the leg
    # x-range (measured at half the hip height) must stay a leg.
    F = np.zeros((40, 32), bool)
    F[0:15, 6:13] = True    # right leg (viewer's left), wider than torso half
    F[0:15, 19:26] = True   # left leg
    F[15:17, 4:28] = True   # hip row: torso and arms one run (stops hip detection)
    F[17:31, 13:20] = True  # torso
    F[17:25, 4:11] = True   # right arm hanging free beside the torso
    F[17:25, 21:28] = True  # left arm
    F[31:40, 14:19] = True  # head
    lab, info = vf.find_parts(F, {"head_from": 31})
    assert info["hip"] == 15
    assert (lab[15] == "RightArm").any() and (lab[15] == "LeftArm").any()  # arms exist at the hip
    for z in range(info["hip"]):
        for x in list(range(6, 13)) + list(range(19, 26)):
            if F[z, x]:
                assert lab[z, x] in ("RightLeg", "LeftLeg"), (x, z, lab[z, x])
    # the hand columns overlapping the legs (x 9-11 and 21-24, z 8-14) are legs
    assert set(lab[8:15, 9:12].ravel().tolist()) <= {"RightLeg"}
    assert set(lab[8:15, 21:25].ravel().tolist()) <= {"LeftLeg"}


# ---- detail: texture atlas, baked shading, accessories, glow

def test_atlas_merges_across_colours_and_keeps_each_voxel_colour():
    # a 4-wide, 1-deep, 1-tall bar: red, red, blue, blue
    pal = [[200, 0, 0], [0, 0, 200]]
    model = {"palette": pal, "voxels": [[x, 0, 0, "Torso"] + [0 if x < 2 else 1] * 6 for x in range(4)]}
    verts, polys, uvs, keys, atlas, px = vf.atlas_mesh(model, px=4, ao=False, bevel=0)
    assert len(polys) == 6  # one quad per side, colour doesn't split it
    front = [i for i, p in enumerate(polys) if all(abs(verts[v][1]) < 1e-9 for v in p)][0]
    h, w = atlas.shape[:2]
    us = [u * w for u, v in uvs[front]]
    vs = [v * h for u, v in uvs[front]]
    # on a -Y face, u runs along z and v along x: the bar's two ends are the first and last rows
    mid_u = int((min(us) + max(us)) / 2)
    first, last = atlas[int(min(vs)) + 1, mid_u], atlas[int(max(vs)) - 2, mid_u]
    assert first[0] > 0.6 and last[2] > 0.6  # red end and blue end


def test_ao_darkens_a_corner():
    model = {"palette": [[200, 200, 200]],
             "voxels": [[0, 0, 0, "Torso"] + [0] * 6, [1, 0, 0, "Torso"] + [0] * 6, [1, 0, 1, "Torso"] + [0] * 6]}
    occ = {(0, 0, 0), (1, 0, 0), (1, 0, 1)}
    # the top face of voxel (0,0,0) meets the wall (1,0,1) along its +x edge
    ao = vf._corner_ao(occ, "pz", 0, 0, 0)  # pz: u = y, v = x
    assert max(ao) >= 1 and min(ao) == 0


def test_accessory_override_and_glow(tmp_path):
    sheet = tmp_path / "sheet.png"
    ts.make_warden_sheet().save(sheet)
    assert vf.main(["cut", str(sheet), "--out", str(tmp_path / "views")]) == 0
    parts = {"torso_x": [7, 21], "accessories": [{"name": "Staff", "x": [2, 4], "z": [0, 41], "parent": "RightArm"},
                                                 {"name": "Staff", "x": [0, 6], "z": [41, 64], "parent": "RightArm"}]}
    model = vf.carve(tmp_path / "views", 64, 24, parts, glow_colors=ts.GLOW_COLORS)
    names = {v[3] for v in model["voxels"]}
    assert "Staff" in names and {"Head", "Torso", "LeftArm", "RightArm"} <= names
    glow = [v for v in model["voxels"] if v[10]]
    assert glow and all(v[3] in ("Staff", "Head") for v in glow)  # the crystal and the eyes
    # the staff seen in the side view is not painted onto the body's side faces
    # (rows above the belt: their side faces show robe, steel or trim, never the staff's wood)
    pal = np.array(model["palette"])
    wood = np.array(ts.WOOD)
    robe = [v for v in model["voxels"] if v[3] in ("Head", "Torso") and 28 <= v[2] <= 36]
    assert robe
    for v in robe:
        for f in (4, 5):
            assert np.abs(wood - pal[v[f]]).sum(axis=1).min() > 30, (v, pal[v[f]])
    vf.apply_edits(model, [{"op": "glow", "box": [0, 0, 0, 63, 63, 0], "off": True}])


@pytest.mark.skipif(not _has_bpy(), reason="needs Blender's bpy module (pip install bpy) for build and check")
def test_detailed_build_has_a_staff_bone_and_a_glow_mesh(tmp_path):
    sheet = tmp_path / "sheet.png"
    ts.make_warden_sheet().save(sheet)
    assert vf.main(["cut", str(sheet), "--out", str(tmp_path / "views")]) == 0
    (tmp_path / "parts.json").write_text(json.dumps(
        {"torso_x": [7, 21], "accessories": [{"name": "Staff", "x": [2, 4], "z": [0, 41], "parent": "RightArm"},
                                             {"name": "Staff", "x": [0, 6], "z": [41, 64], "parent": "RightArm"}]}))
    assert vf.main(["carve", str(tmp_path / "views"), "--out", str(tmp_path / "m.vox.json"), "--height", "64",
                    "--parts", str(tmp_path / "parts.json"), "--glow", ",".join(ts.GLOW_COLORS)]) == 0
    r = subprocess.run([sys.executable, str(HERE / "voxel_forge.py"), "build", str(tmp_path / "m.vox.json"),
                        "--out", str(tmp_path / "b"), "--name", "W", "--studs", "6"],
                       capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stderr[-2000:]
    b = json.loads((tmp_path / "b" / "build.json").read_text())
    assert "Staff" in b["bones"] and "W_Glow" in b["objects"] and b["texture"] == "atlas"
    assert max(b["texture_size"]) <= 1024
    r = subprocess.run([sys.executable, str(HERE / "voxel_check.py"), str(tmp_path / "b" / "W.fbx"),
                        "--front", str(tmp_path / "views" / "front.png"), "--studs", "6",
                        "--out", str(tmp_path / "check.json")], capture_output=True, text=True, timeout=600)
    rep = json.loads((tmp_path / "check.json").read_text())
    assert rep["pass"], rep["problems"]
    assert "Staff" in rep["measures"]["moving_bones"]


def test_glow_colours_stay_exact_in_the_palette(tmp_path):
    # a small bright lantern used to fold into a paler colour, so it neither glowed nor matched the sheet
    sheet = tmp_path / "glowcap.png"
    ts.make_glowcap_sheet().save(sheet)
    assert vf.main(["cut", str(sheet), "--out", str(tmp_path / "views")]) == 0
    model = vf.carve(tmp_path / "views", 96, 24, glow_colors=ts.GLOWCAP_GLOW)
    pal = np.array(model["palette"], dtype=float)
    for c in ts.GLOWCAP_GLOW:  # its own colour, or one within a hair of it
        assert np.sqrt(((pal - vf._hex(c)) ** 2).sum(axis=1)).min() <= 6
    assert model["parts"]["glow_voxels"] > 0

# ---- run wiring: look passes + gates in the one-command sequence

from types import SimpleNamespace  # noqa: E402


def _run_args(out, **kw):
    a = SimpleNamespace(sheet="sheet.png", out=str(out), name="T", height=96, colors=24, studs=5.0,
                        views="front,side,back", side_faces="left", parts=None, glow=None, edits=None,
                        look_config=None, texture="atlas", flip_forward=False, size=480, blender=None,
                        merge=None, no_look=False, no_render=False, render_samples=None)
    for k, v in kw.items():
        setattr(a, k, v)
    return a


def test_palette_merge_default_is_32():
    import inspect
    assert inspect.signature(vf._palette).parameters["merge"].default == 32.0
    assert inspect.signature(vf.carve).parameters["merge"].default == 32.0


def test_run_plan_look_sequence_and_flags(tmp_path):
    out = tmp_path / "out"
    py, look_py, bl, blc = ["PY", "voxel_forge.py"], ["PY", "voxel_look.py"], ["BL"], ["BLC"]

    steps, ctx = vf._run_plan(_run_args(out, edits="e.json"), Path("."), py, look_py, bl, blc, out)
    names = [n for n, _ in steps]
    # cut, normalize, carve, look apply, edits, look check, build, exported check, render, sheet
    assert names == ["cut", "normalize", "carve", "look_apply", "edit", "look_check",
                     "build", "check", "render", "sheet"]
    by = dict(steps)
    assert by["carve"][3] == str(out / "views-r6")  # carve reads the normalized views
    i = by["carve"].index("--merge")
    assert by["carve"][i + 1] == "32.0"
    assert by["normalize"][by["normalize"].index("--height") + 1] == "96"
    assert by["check"][by["check"].index("--front") + 1] == str(out / "views-r6" / "front.png")
    assert "--samples" not in by["render"]
    assert ctx["look_on"] and ctx["merge"] == 32.0

    steps, _ = vf._run_plan(_run_args(out, render_samples=8), Path("."), py, look_py, bl, blc, out)
    by = dict(steps)
    assert by["render"][by["render"].index("--samples") + 1] == "8"  # render has a real --samples

    steps, ctx = vf._run_plan(_run_args(out, no_render=True), Path("."), py, look_py, bl, blc, out)
    assert [n for n, _ in steps][-1] == "check"

    steps, ctx = vf._run_plan(_run_args(out, no_look=True), Path("."), py, look_py, bl, blc, out)
    assert [n for n, _ in steps] == ["cut", "carve", "build", "check", "render", "sheet"]
    by = dict(steps)
    assert by["carve"][3] == str(out / "views")  # unwarped views, todays sequence
    assert by["carve"][by["carve"].index("--merge") + 1] == "22.0"  # old default: byte-compatible
    assert by["check"][by["check"].index("--front") + 1] == str(out / "views" / "front.png")
    assert not ctx["look_on"] and ctx["merge"] == 22.0


def test_carve_uses_look_json_head_from(cut_views, tmp_path):
    import shutil
    r6 = tmp_path / "views-r6"
    shutil.copytree(cut_views / "views", r6)
    (r6 / "look.json").write_text(json.dumps(
        {"measures": {"head_from": 24, "head_from_vox_height": 48, "head_from_fraction_bottom_up": 0.5}}))
    model = vf.carve(r6, 48, 24)
    assert model["parts"]["neck"] == 24  # pinned by look.json, not the auto search (28-36)
    assert model["parts"]["head_from_source"] == "look.json"
    # an explicit --parts head_from still wins over look.json
    model = vf.carve(r6, 48, 24, {"head_from": 36})
    assert model["parts"]["neck"] == 36 and "head_from_source" not in model["parts"]
    # no look.json: exactly the old auto split
    plain = vf.carve(cut_views / "views", 48, 24)
    assert 28 <= plain["parts"]["neck"] <= 36 and "head_from_source" not in plain["parts"]


def _fake_blender(monkeypatch):
    monkeypatch.setattr(vf, "_blender_cmd", lambda script, blender=None: ["BLENDER", str(script)])


def test_run_look_check_failure_stops_before_build(tmp_path, monkeypatch, capsys):
    _fake_blender(monkeypatch)
    sheet = tmp_path / "sheet.png"
    sheet.write_bytes(b"sheet")
    out = tmp_path / "out"
    seen = []

    def fake_run(cmd, capture_output=True, text=True):
        seen.append(cmd)
        if any(c.endswith("voxel_look.py") for c in cmd) and "check" in cmd:
            rep = {"pass": False, "problems": ["hair covers 60% of the face window (bad look)"],
                   "measures": {"head_fraction": 0.5}}
            Path(cmd[cmd.index("--out") + 1]).write_text(json.dumps(rep))
            return subprocess.CompletedProcess(cmd, 3, stdout=json.dumps(rep), stderr="")
        return subprocess.CompletedProcess(cmd, 0, stdout="{}", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    rc = vf.cmd_run(_run_args(out, sheet=str(sheet)))
    assert rc == 1
    run = json.loads((out / "run.json").read_text())
    assert run["failed"] == "look_check" and run["problems"] == ["hair covers 60% of the face window (bad look)"]
    assert [s["step"] for s in run["steps"]][-1] == "look_check"
    assert not any("build" in c for c in seen)  # never reached Blender: fails in seconds
    assert "look check: hair covers 60%" in capsys.readouterr().err


def test_run_records_look_measures_and_both_checks(tmp_path, monkeypatch):
    _fake_blender(monkeypatch)
    sheet = tmp_path / "sheet.png"
    sheet.write_bytes(b"sheet")
    out = tmp_path / "out"
    order = []

    def fake_run(cmd, capture_output=True, text=True):
        def after(flag):
            return cmd[cmd.index(flag) + 1]
        if "normalize" in cmd:
            order.append("normalize")
            d = Path(after("--out"))
            d.mkdir(parents=True, exist_ok=True)
            (d / "look.json").write_text(json.dumps(
                {"pass": True, "measures": {"head_fraction": 0.33, "head_from": 63}}))
        elif any(c.endswith("voxel_look.py") for c in cmd) and "apply" in cmd:
            order.append("look_apply")
            (out / "look.json").write_text(json.dumps({"format": "openro-voxel-look/1", "head_from": 63, "passes": {}}))
        elif any(c.endswith("voxel_look.py") for c in cmd) and "check" in cmd:
            order.append("look_check")
            Path(after("--out")).write_text(json.dumps(
                {"pass": True, "problems": [], "measures": {"head_fraction": 0.34}}))
        elif "carve" in cmd:
            order.append("carve")
            Path(after("--out")).write_text(json.dumps({"parts": {"neck": 63}}))
        elif "build" in cmd and cmd[0] == "BLENDER":
            order.append("build")
            d = Path(after("--out"))
            d.mkdir(parents=True, exist_ok=True)
            (d / "build.json").write_text(json.dumps({"triangles": 123, "bones": [], "objects": []}))
            (d / "T_atlas.png").write_bytes(b"atlas")
        elif any(c.endswith("voxel_check.py") for c in cmd):
            order.append("check")
            Path(after("--out")).parent.mkdir(parents=True, exist_ok=True)
            Path(after("--out")).write_text(json.dumps(
                {"pass": True, "problems": [], "measures": {"silhouette_iou": 0.9, "head_fraction_fbx": 0.33}}))
        elif "render" in cmd:
            order.append("render")
        elif "sheet" in cmd:
            order.append("sheet")
            d = Path(cmd[cmd.index("sheet") + 1])
            d.mkdir(parents=True, exist_ok=True)
            (d / "compare_views.png").write_bytes(b"png")
        else:
            order.append("cut")
        return subprocess.CompletedProcess(cmd, 0, stdout="{}", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    assert vf.cmd_run(_run_args(out, sheet=str(sheet))) == 0
    assert order == ["cut", "normalize", "carve", "look_apply", "look_check", "build", "check", "render", "sheet"]
    run = json.loads((out / "run.json").read_text())
    assert run["pass"] and run["settings"]["merge"] == 32.0 and not run["settings"]["no_look"]
    assert run["look"]["enabled"] and run["look"]["normalize"]["head_from"] == 63
    assert run["look"]["apply"]["head_from"] == 63
    assert run["look_check"]["pass"] and run["look_check"]["measures"]["head_fraction"] == 0.34
    assert run["exported_check"]["measures"]["head_fraction_fbx"] == 0.33
    assert run["fingerprint"]["model"] and run["triangles"] == 123 and run["silhouette_iou"] == 0.9


# ---- per-character look config: forge --look-config + batch job key "look"

def _run_until_look_check(tmp_path, monkeypatch, look_config=None):
    _fake_blender(monkeypatch)
    sheet = tmp_path / "sheet.png"
    sheet.write_bytes(b"sheet")
    out = tmp_path / "out"
    seen = []

    def fake_run(cmd, capture_output=True, text=True):
        seen.append(list(cmd))
        if any(c.endswith("voxel_look.py") for c in cmd) and "normalize" in cmd:
            d = Path(cmd[cmd.index("--out") + 1])
            d.mkdir(parents=True, exist_ok=True)
            (d / "look.json").write_text(json.dumps({"pass": True, "measures": {"head_from": 63}}))
        elif any(c.endswith("voxel_look.py") for c in cmd) and "apply" in cmd:
            (out / "look.json").write_text(json.dumps({"head_from": 63}))
        elif any(c.endswith("voxel_look.py") for c in cmd) and "check" in cmd:
            rep = {"pass": False, "problems": ["bad look"], "measures": {}}
            Path(cmd[cmd.index("--out") + 1]).write_text(json.dumps(rep))
            return subprocess.CompletedProcess(cmd, 3, stdout=json.dumps(rep), stderr="")
        return subprocess.CompletedProcess(cmd, 0, stdout="{}", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    rc = vf.cmd_run(_run_args(out, sheet=str(sheet), look_config=look_config))
    return rc, json.loads((out / "run.json").read_text()), seen


def test_run_passes_look_config_to_all_three_look_calls_and_records_it(tmp_path, monkeypatch):
    cfg = tmp_path / "nami-look.json"
    cfg.write_text(json.dumps({"look": {"single_eye": True}}))
    # the fake look check fails, so the run stops there (1); passthrough and recording are the point
    rc, run, seen = _run_until_look_check(tmp_path, monkeypatch, look_config=str(cfg))
    assert rc == 1 and run["failed"] == "look_check"
    look_cmds = [c for c in seen if any(x.endswith("voxel_look.py") for x in c)]
    kinds = [next(x for x in ("normalize", "apply", "check") if x in c) for c in look_cmds]
    assert kinds == ["normalize", "apply", "check"]
    for c in look_cmds:
        assert c[c.index("--config") + 1] == str(cfg)
    assert run["settings"]["look_config"] == str(cfg)
    assert run["settings"]["look_config_sha256"] == hashlib.sha256(cfg.read_bytes()).hexdigest()


def test_run_without_look_config_is_unchanged(tmp_path, monkeypatch):
    rc, run, seen = _run_until_look_check(tmp_path, monkeypatch)
    assert rc == 1 and run["failed"] == "look_check"
    assert all("--config" not in c for c in seen)
    assert [s["step"] for s in run["steps"]] == ["cut", "normalize", "carve", "look_apply", "look_check"]
    assert run["settings"]["look_config"] is None
    assert run["settings"]["look_config_sha256"] is None
    # hand-built arg namespaces predating the flag (no look_config attr) still plan the old way
    out = tmp_path / "plan-out"
    a = _run_args(out)
    del a.look_config
    steps, ctx = vf._run_plan(a, Path("."), ["PY"], ["PYLOOK"], ["BL"], ["BLC"], out)
    assert all("--config" not in cmd for _, cmd in steps)
    assert ctx["look_config"] is None


def _stub_batch(monkeypatch, seen):
    def fake_precheck(sheet, out):
        Path(out).mkdir(parents=True, exist_ok=True)
        return {"pass": True, "problems": [], "seconds": 0.01, "panels": [], "gutters_px": [],
                "baseline_bottoms": [], "background_rgb": [255, 255, 255], "size": [10, 10],
                "sheet_split": str(Path(out) / "sheet-split.png"), "sheet_split_sha256": "split-sha"}

    def fake_run(cmd, capture_output=True, text=True):
        seen.append(list(cmd))
        o = Path(cmd[cmd.index("--out") + 1])
        o.mkdir(parents=True, exist_ok=True)
        (o / "run.json").write_text(json.dumps({"pass": True, "problems": []}))
        return subprocess.CompletedProcess(cmd, 0, stdout="{}", stderr="")

    monkeypatch.setattr(vb, "precheck_sheet", fake_precheck)
    monkeypatch.setattr(subprocess, "run", fake_run)


def test_batch_look_key_resolves_hashes_and_mirrors_to_forge(tmp_path, monkeypatch):
    cfg = tmp_path / "looks" / "nami.json"
    cfg.parent.mkdir()
    cfg.write_text(json.dumps({"look": {"single_eye": True}}))
    job = vb.normalize_job({"sheet": "nami.png", "name": "Nami", "look": "looks/nami.json"},
                           base_dir=tmp_path, batch_out_dir=None, index=0)
    assert job["look"] == cfg  # relative to the jobs file's folder
    abs_job = vb.normalize_job({"sheet": "nami.png", "name": "Nami", "look": str(cfg)},
                               base_dir=tmp_path, batch_out_dir=None, index=0)
    assert abs_job["look"] == cfg  # absolute passes through

    (tmp_path / "nami.png").write_bytes(b"png")
    seen = []
    _stub_batch(monkeypatch, seen)
    rec = vb.run_job(job, blender=None, force=True)
    assert "--look-config" in seen[0] and seen[0][seen[0].index("--look-config") + 1] == str(cfg)
    assert rec["look"] == str(cfg)
    assert rec["look_sha256"] == hashlib.sha256(cfg.read_bytes()).hexdigest()
    first_inputs = rec["inputs_sha256"]

    # a run.json recorded with the current config hash matches; once the config
    # changes it no longer matches, and the inputs hash changes too
    run_like = {"settings": {**job["settings"], "look_config_sha256": rec["look_sha256"]},
                "edits": None, "parts": None}
    assert vb._settings_match(run_like, job)
    cfg.write_text(json.dumps({"look": {"single_eye": True, "hands": False}}))
    assert not vb._settings_match(run_like, job)
    rec2 = vb.run_job(job, blender=None, force=True)
    assert rec2["look_sha256"] == hashlib.sha256(cfg.read_bytes()).hexdigest()
    assert rec2["inputs_sha256"] != first_inputs


def test_batch_job_without_look_has_no_look_config_flag(tmp_path, monkeypatch):
    (tmp_path / "a.png").write_bytes(b"png")
    job = vb.normalize_job({"sheet": "a.png", "name": "A"}, base_dir=tmp_path, batch_out_dir=None, index=0)
    assert job["look"] is None
    seen = []
    _stub_batch(monkeypatch, seen)
    rec = vb.run_job(job, blender=None, force=True)
    assert "--look-config" not in seen[0]
    assert rec["look"] is None and rec["look_sha256"] is None
