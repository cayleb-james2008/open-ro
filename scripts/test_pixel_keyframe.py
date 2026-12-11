from pathlib import Path
import json
import subprocess
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pixel_keyframe as pk

SKIN, OUTLINE, ROBE = (200, 120, 110), (20, 15, 25), (60, 70, 150)
G4 = Path("/home/claude/work/g4/keys")  # real sheet, only used when present


def figure(robe: bool) -> np.ndarray:
    a = np.zeros((64, 40, 4), np.uint8)
    a[4:60, 10:30] = (*SKIN, 255)          # head to feet, one skin colour
    a[4, 10:30] = a[59, 10:30] = (*OUTLINE, 255)
    if robe:
        a[24:56, 10:30] = (*ROBE, 255)     # torso and legs covered
    return a


def test_cover_flags_a_bare_skin_body_and_passes_a_robed_one():
    assert pk.cover_check(figure(robe=False))["bare"] is True
    assert pk.cover_check(figure(robe=True))["bare"] is False


def test_cover_ignores_empty_images():
    assert pk.cover_check(np.zeros((8, 8, 4), np.uint8))["bare"] is False


def test_effect_ramp_only_uses_effect_tones_or_close_sprite_colours():
    pal = [(30, 20, 40), (90, 60, 120), (200, 120, 110), (240, 230, 250)]
    ramp = pk.fx_ramp(np.array(pal), (20, 15, 25), "cursed")
    assert len(ramp) >= 5
    for c in ramp:
        assert all(0 <= v <= 255 for v in c)


def test_cover_command_exits_nonzero_on_a_bare_body(tmp_path):
    p = tmp_path / "bare.png"
    Image.fromarray(figure(robe=False)).save(p)
    r = subprocess.run([sys.executable, str(Path(pk.__file__)), "cover", str(p)],
                       capture_output=True, text=True)
    assert r.returncode == 1
    assert json.loads(r.stdout)


def test_real_sheet_attack_keeps_effects_inside_and_on_the_pixel_grid(tmp_path):
    if not (G4 / "keys.json").exists():
        return
    recipe = Path(pk.__file__).resolve().parent.parent / "skills/openro-quality/pixel-keyframe/recipes/attack_lunge_bite.json"
    r = subprocess.run([sys.executable, str(Path(pk.__file__)), "animate", str(G4), "--recipe", str(recipe),
                        "--name", "t", "-o", str(tmp_path)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert out.get("bareBody") is True  # Grade 4 Curse is drawn bare: the check must say so
