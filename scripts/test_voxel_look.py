import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import voxel_look as vl  # noqa: E402
import voxel_forge as vf  # noqa: E402

HERE = Path(__file__).resolve().parent
GAME = Path("/home/cayleb/Work/projects/snipe-for-anime-pixel/art/3d")
R6BIG = Path("/home/cayleb/Work/projects/snipe-for-anime-pixel/refs/characters/nami/sheet-r6big.png")

SKIN, HAIR, EYE, BROW, MOUTH, SHIRT, PANTS, PANTS_FAR, SHOE, DUPE = range(10)
PALETTE = [
    [240, 200, 160],   # skin
    [35, 25, 55],      # hair
    [10, 10, 12],      # eye
    [60, 45, 70],      # brow
    [150, 85, 80],     # mouth
    [205, 60, 55],     # shirt / sleeves
    [70, 100, 185],    # pants near leg
    [45, 62, 115],     # pants far leg (tinted result, >8% darker, >38 RGB away)
    [90, 95, 110],     # shoes
    [215, 70, 62],     # shirt near-duplicate, only in the dupes variant
]

# template boxes for the synthetic head (neck 64, headH 32, headW 28, centre 23.5)
EYE_L = (16, 20, 81, 85)
EYE_R = (26, 30, 81, 85)
BROW_L = (15, 20, 87, 87)
BROW_R = (26, 31, 87, 87)
MOUTH_BOX = (21, 25, 74, 74)


def _in(box, x, z):
    return box[0] <= x <= box[1] and box[2] <= z <= box[3]


def make_model(*, tinted=True, face=True, grooved_hands=False, dupes=False, arm_width=6):
    """A rectangular R6-ish synthetic model at H=96 that passes every look gate.
    Variants switch off the tint / face features / solid hands / clean palette."""
    palette = [list(c) for c in PALETTE if dupes or PALETTE.index(c) < 9]
    vox = []

    def add(x, y, z, part, colour, slots=None):
        faces = [colour] * 6
        if slots:
            for s, c in slots.items():  # slots are absolute voxel indices (4=px .. 7=ny)
                faces[s - 4] = c
        vox.append([x, y, z, part] + faces)

    # legs z0-23, 12 wide x 12 deep (ratio 1.0)
    for part, x0, x1 in (("RightLeg", 12, 23), ("LeftLeg", 24, 35)):
        for z in range(24):
            base = SHOE if z < 4 else PANTS
            for x in range(x0, x1 + 1):
                for y in range(8, 20):
                    slots = None
                    if part == "RightLeg" and tinted and z >= 4:
                        slots = {4: PANTS_FAR, 5: PANTS_FAR}
                    add(x, y, z, part, base, slots)
    # torso z24-63, 24 wide x 14 deep (0.583 <= 0.60)
    for z in range(24, 64):
        for x in range(12, 36):
            for y in range(7, 21):
                c = DUPE if (dupes and x <= 17 and z >= 50) else SHIRT
                add(x, y, z, "Torso", c)
    # arms z28-63; sleeves shirt, hands = lowest max(4, ceil(20% of 36)) = 8 rows, skin
    hand_top = 28 + 8 - 1
    for part, ax0 in (("RightArm", 6), ("LeftArm", 36)):
        ax1 = ax0 + arm_width - 1
        for z in range(28, 64):
            c = SKIN if z <= hand_top else SHIRT
            for x in range(ax0, ax1 + 1):
                for y in range(11, 11 + arm_width):
                    if grooved_hands and z <= hand_top:
                        if arm_width >= 6 and x in (ax0 + 2, ax0 + 3) and y in (11, 11 + arm_width - 1):
                            continue  # finger-groove gaps in the front/back layers
                        if arm_width < 6 and x == ax0 and y == 11:
                            continue
                    add(x, y, z, part, c)
    # head z64-95, 28 wide x 14 deep (0.5); hair cap + side locks, skin face
    def head_pattern(x, z):
        if z >= 91 or x <= 11 or x >= 36:
            return HAIR
        if not face and 14 <= x <= 31 and 84 <= z <= 88:
            return HAIR  # fringe over the face window, variant only
        return SKIN

    for z in range(64, 96):
        for x in range(10, 38):
            base = head_pattern(x, z)
            for y in range(8, 22):
                slots = None
                if y == 8 and face:
                    if _in(EYE_L, x, z) or _in(EYE_R, x, z):
                        slots = {7: EYE}
                    elif _in(BROW_L, x, z) or _in(BROW_R, x, z):
                        slots = {7: BROW}
                    elif _in(MOUTH_BOX, x, z):
                        slots = {7: MOUTH}
                add(x, y, z, "Head", base, slots)
    return {"format": "openro-vox/1", "size": [48, 28, 96], "palette": palette,
            "faces": list(vf.DIRS), "voxels": vox,
            "parts": {"hip": 24, "neck": 64, "torso_x": [12, 36], "center_x": 23.5,
                      "center_y": 14.0, "arms": True, "legs": True, "accessories": [],
                      "size": [48, 28, 96], "voxels_count": len(vox)}}


def check_problems(model, config=None):
    return vl.check_model(model, config)


# ---------------------------------------------------------------- synthetic pass + apply

def test_synthetic_model_passes_every_gate():
    rep = check_problems(make_model())
    assert rep["pass"], rep["problems"]
    m = rep["measures"]
    assert m["head_fraction"] == pytest.approx(32 / 96, abs=0.01)
    assert m["eye_mode"] == "pair"
    assert m["palette_dupes"] == 0
    assert m["leg_separation_pct"] >= 0.08
    assert m["hands"]["LeftArm"]["blocked"] and m["hands"]["RightArm"]["blocked"]
    assert m["banding_flips"] == 0 and m["speckle_components"] == {}


def test_apply_fixes_tint_face_hands_and_palette_dupes():
    broken = make_model(tinted=False, face=False, grooved_hands=True, dupes=True)
    before = check_problems(broken)
    assert not before["pass"]
    text = "\n".join(before["problems"])
    assert "far leg" in text and "palette" in text and "solid Roblox block" in text
    applied, look = vl.apply_look(broken)
    after = check_problems(applied)
    assert after["pass"], after["problems"]
    assert look["passes"]["dedup"]["merges"], "near-duplicate shirt colour should merge"
    assert look["passes"]["hands"]["hands"]["LeftArm"]["filled_cells"] > 0
    assert look["passes"]["tint"]["faces_tinted"] > 0
    assert look["derived_colours"]["skin"]["rgb"] == [240, 200, 160]
    assert look["face"]["eyes"]["Left"] == [16, 20, 81, 85]
    # the pre-apply model was not mutated in place
    assert check_problems(broken)["pass"] is False


def test_hand_region_is_bottom_segment_not_whole_rows_on_diagonal_arm():
    # Diagonal arm: bottom rows contain forearm (x10-13, sleeve colour 1) and
    # fist (x30-35, skin colour 0). The hand bbox must be the fist segment
    # (width 6), not the whole bottom-rows extent (width 26) - the Sanji
    # paddle bug. No hip clause: parts hip=20 must not pull forearm rows in.
    vox = []
    for z in range(28):
        for x in range(10 + z // 3, 14 + z // 3):
            for y in (4, 5):
                vox.append([x, y, z, "LeftArm"] + [1] * 6)
    for z in range(6):
        for x in range(30, 36):
            for y in (4, 5):
                vox.append([x, y, z, "LeftArm"] + [0] * 6)
    model = {"palette": [[240, 200, 160], [30, 30, 40]], "size": [40, 10, 28],
             "voxels": vox, "parts": {"hip": 20}}
    _region, bbox = vl._hand_region_voxels(model, "LeftArm")
    assert bbox[0] == 30 and bbox[1] == 35 and bbox[1] - bbox[0] + 1 == 6
    assert bbox[5] <= 5  # bottom 20% rows only (z0-5), never the below-hip forearm


def test_hands_below_6_wide_warn_only():
    # 2-wide arms with a groove gap: hands_blocked is warning-only under 6 voxels.
    # (Depth is 2 too, so the arm section stays 1x1.)
    rep = check_problems(make_model(arm_width=2, grooved_hands=True))
    assert rep["pass"], rep["problems"]
    assert rep["measures"]["hands"]["LeftArm"]["warning_lt6"] is True
    assert any("warning-only" in w for w in rep["measures"]["warnings"])
    assert not any("solid Roblox block" in p for p in rep["problems"])


def test_face_opt_out_config_skips_face_gates():
    rep = check_problems(make_model(face=False), {"face": False})
    assert rep["measures"]["face_skipped"] == "config face=false"
    assert not any("eye" in p or "brow" in p or "mouth" in p for p in rep["problems"])


def test_cli_check_exit_codes_and_apply_writes_look_json(tmp_path):
    good = tmp_path / "good.vox.json"
    good.write_text(json.dumps(make_model()))
    bad = tmp_path / "bad.vox.json"
    bad.write_text(json.dumps(make_model(tinted=False, face=False, grooved_hands=True, dupes=True)))
    here = str(HERE / "voxel_look.py")
    r = subprocess.run([sys.executable, here, "check", str(good)], capture_output=True, text=True)
    assert r.returncode == 0 and json.loads(r.stdout)["pass"] is True
    r = subprocess.run([sys.executable, here, "check", str(bad)], capture_output=True, text=True)
    assert r.returncode == 3 and json.loads(r.stdout)["pass"] is False
    out = tmp_path / "fixed.vox.json"
    r = subprocess.run([sys.executable, here, "apply", str(bad), "--out", str(out)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (tmp_path / "look.json").exists()
    look = json.loads((tmp_path / "look.json").read_text())
    assert look["derived_colours"]["eye"]["rgb"]
    r = subprocess.run([sys.executable, here, "check", str(out)], capture_output=True, text=True)
    assert r.returncode == 0 and json.loads(r.stdout)["pass"] is True


# ---------------------------------------------------------------- real cast: default-fail

@pytest.mark.skipif(not (GAME / "nami/model.vox.json").exists(), reason="cast model not on disk")
def test_check_fails_today_nami_head_palette_leg_separation():
    rep = vl.check_model(json.loads((GAME / "nami/model.vox.json").read_text()))
    assert rep["pass"] is False
    text = "\n".join(rep["problems"])
    assert "head is 26% of height" in text
    assert "torso part is only 8%" in text
    assert "used palette pairs within 38" in text
    assert "far leg (RightLeg) side faces are only 0% darker" in text
    assert rep["measures"]["leg_separation_pct"] == pytest.approx(0.0, abs=0.01)


@pytest.mark.skipif(not (GAME / "nami-voxel/model.vox.json").exists(), reason="cast model not on disk")
def test_check_fails_today_nami_voxel_waist_split():
    rep = vl.check_model(json.loads((GAME / "nami-voxel/model.vox.json").read_text()))
    assert rep["pass"] is False
    text = "\n".join(rep["problems"])
    assert "head is 55% of height" in text   # neck=43: waist labelled as neck
    assert "torso part is only 10%" in text


@pytest.mark.skipif(not (GAME / "sung-jinwoo-voxel/model.vox.json").exists(), reason="cast model not on disk")
def test_check_fails_today_jinwoo_hair_and_depth():
    rep = vl.check_model(json.loads((GAME / "sung-jinwoo-voxel/model.vox.json").read_text()))
    assert rep["pass"] is False
    text = "\n".join(rep["problems"])
    assert "hair covers 80% of the head front plane" in text
    assert "Torso depth/width 0.84 (bbox) exceeds the 0.60 cap" in text
    assert "LeftLeg depth/width 1.35 (bbox)" in text


@pytest.mark.skipif(not (GAME / "sanji-voxel/model.vox.json").exists(), reason="cast model not on disk")
def test_check_fails_today_sanji_hair_over_eye():
    rep = vl.check_model(json.loads((GAME / "sanji-voxel/model.vox.json").read_text()))
    assert rep["pass"] is False
    assert rep["measures"]["hair_head_front_pct"] > 0.40
    assert rep["measures"]["mirror_eye_hair_pct"] > 0


@pytest.mark.skipif(not (GAME / "nami/model.vox.json").exists(), reason="cast model not on disk")
def test_apply_on_cast_copy_still_builds_in_the_forge():
    model = json.loads((GAME / "nami/model.vox.json").read_text())
    applied, _look = vl.apply_look(model)
    verts, polys, _cols, _parts = vf.mesh_data(applied)
    assert verts and polys


# ---------------------------------------------------------------- normalize

def _make_views(tmp_path):
    from PIL import Image
    import numpy as np
    d = tmp_path / "views"
    d.mkdir()
    W, H = 200, 300

    def canvas():
        return np.zeros((H, W, 4), dtype=np.uint8)

    def rect(a, x0, x1, z0, z1):
        a[H - 1 - z1:H - z0, x0:x1 + 1] = (200, 150, 100, 255)

    front = canvas()
    rect(front, 40, 79, 0, 99)      # legs
    rect(front, 120, 159, 0, 99)
    rect(front, 50, 149, 100, 119)  # torso
    rect(front, 85, 114, 120, 149)  # narrow waist (30 wide) - must NOT be taken for the neck
    rect(front, 50, 149, 150, 199)  # torso again
    rect(front, 80, 119, 200, 209)  # neck (40 wide)
    rect(front, 60, 139, 210, 299)  # head
    Image.fromarray(front, "RGBA").save(d / "front.png")
    for name in ("side", "back"):
        a = canvas()
        rect(a, 70, 129, 0, 199)
        rect(a, 85, 114, 200, 209)
        rect(a, 60, 139, 210, 299)
        Image.fromarray(a, "RGBA").save(d / f"{name}.png")
    return d


def test_normalize_band_detector_ignores_the_waist(tmp_path):
    views = _make_views(tmp_path)
    rep = vl.normalize_views(views, tmp_path / "views-r6")
    m = rep["measures"]
    assert rep["pass"] and m["warped"] is False
    assert m["neck_method"] == "band_narrowest_centre_run"
    assert 199 <= m["neck_z_image"] <= 210  # the real neck, not the 30-wide waist at z120-149
    assert m["head_fraction"] == pytest.approx(99 / 300, abs=0.02)
    assert (tmp_path / "views-r6" / "look.json").exists()
    look = json.loads((tmp_path / "views-r6" / "look.json").read_text())
    assert look["head_from"] == m["head_from"]
    assert 59 <= m["head_from"] <= 70  # neck z 0.62-0.72 of the 96-voxel height


def test_normalize_warps_with_override_and_rescales_hip(tmp_path):
    views = _make_views(tmp_path)
    rep = vl.normalize_views(views, tmp_path / "views-r6", head_from_override=150)
    m = rep["measures"]
    assert m["warped"] is True
    assert m["head_fraction"] == pytest.approx(0.5, abs=0.01)
    assert m["head_fraction_after"] == pytest.approx(0.33, abs=0.01)
    assert m["hip_z_image_before"] == 100
    assert m["hip_z_image_after"] == 134  # 100 * body factor 201/150
    out = json.loads((tmp_path / "views-r6" / "look.json").read_text())
    assert out["measures"]["override"] == 150


def test_normalize_override_fraction(tmp_path):
    views = _make_views(tmp_path)
    rep = vl.normalize_views(views, tmp_path / "views-r6", head_from_override=0.67)
    assert rep["measures"]["neck_z_image"] == 201
    assert rep["measures"]["neck_method"] == "override_fraction"


@pytest.mark.skipif(not R6BIG.exists(), reason="sheet-r6big.png not on disk")
def test_normalize_reports_r6big_sheet_inside_band_no_warp(tmp_path):
    rep = vl.normalize_views(R6BIG, tmp_path / "views-r6")
    m = rep["measures"]
    assert 0.28 <= m["head_fraction"] <= 0.38
    assert m["warped"] is False
    assert 59 <= m["head_from"] <= 70
    assert (tmp_path / "views-r6" / "front.png").exists()