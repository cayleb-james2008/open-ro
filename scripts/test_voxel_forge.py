import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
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
