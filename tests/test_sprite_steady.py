import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import sprite_steady  # noqa: E402

SKIN, INK, COAT = (240, 190, 150, 255), (10, 8, 10, 255), (40, 60, 160, 255)


def figure(top=20, arm=False):
    """A figure on the floor line; `top` stretches it, `arm` throws a punch."""
    img = Image.new("RGBA", (128, 128))
    d = ImageDraw.Draw(img)
    d.rectangle((44, top + 36, 72, 118), fill=COAT, outline=INK)
    d.rectangle((44, top, 74, top + 35), fill=SKIN, outline=INK)
    d.rectangle((64, top + 14, 67, top + 18), fill=INK)  # eye
    if arm:
        d.rectangle((73, top + 40, 120, top + 52), fill=SKIN, outline=INK)
    return np.array(img)


def bbox(a):
    return Image.fromarray(a).getbbox()


def test_idle_keeps_feet_and_face_and_stops_stretching():
    drawn = [figure(top) for top in (20, 14, 10, 14, 20, 26)]
    out = sprite_steady.idle_frames(drawn)
    assert {bbox(f)[3] for f in out} == {bbox(drawn[0])[3]}
    assert max(bbox(f)[1] for f in out) - min(bbox(f)[1] for f in out) <= 3
    assert all(bbox(f)[2] - bbox(f)[0] == bbox(drawn[0])[2] - bbox(drawn[0])[0] for f in out)


def test_blink_covers_the_eye_and_nothing_else():
    f = figure()
    ys, xs = np.nonzero(f[..., 3])
    low = xs[ys > ys.max() - 14]
    left, top = (low.min() + low.max()) // 2 - 30, ys.min() + 10
    eyes = [int(v) for v in (63 - left, 33 - top, 69 - left, 40 - top)]
    out = sprite_steady.blink(f, eyes)
    changed = np.argwhere((out != f).any(axis=-1))
    assert len(changed) and changed[:, 0].min() >= 33 and changed[:, 0].max() < 40
    assert changed[:, 1].min() >= 63 and changed[:, 1].max() < 69
    assert tuple(out[34, 65]) == SKIN and tuple(out[37, 65]) == sprite_steady.INK


def test_held_pose_stays_one_drawing_and_a_punch_is_kept():
    rest = figure()
    drawn = [figure(top=17), figure(arm=True), figure(top=18, arm=True)]
    out = sprite_steady.held_frames(drawn, rest)
    assert np.array_equal(out[0], rest)  # standing frame is the idle drawing
    assert np.array_equal(out[1], drawn[1])  # new pose untouched
    assert bbox(out[2])[1] == bbox(drawn[1])[1]  # same drawing, not the restretched one


def test_unknown_hero_is_refused(tmp_path):
    (tmp_path / "src/shared/Config").mkdir(parents=True)
    (tmp_path / "src/shared/Config/PixelSprites.luau").write_text("")
    with pytest.raises(ValueError):
        sprite_steady.steady(tmp_path, "nobody", tmp_path, {})
