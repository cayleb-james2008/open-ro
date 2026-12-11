"""Tests for the free local route's converter (synthetic clip, no model needed)."""
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pixel_frames as pf  # noqa: E402
import pixel_from_video as pv  # noqa: E402

GREEN, DARK, SKIN, RED = (60, 150, 60), (20, 40, 20), (230, 190, 150), (200, 30, 40)


def _master(arm=0):
    a = np.zeros((128, 128, 4), np.uint8)
    def box(x0, y0, x1, y1, c):
        a[y0:y1, x0:x1, :3] = c
        a[y0:y1, x0:x1, 3] = 255
    box(43, 21, 84, 57, SKIN)     # head
    box(51, 37, 56, 42, DARK)     # eye
    box(71, 37, 76, 42, DARK)
    box(39, 57, 88, 101, GREEN)   # body
    box(45, 101, 60, 122, DARK)   # legs, feet on row 121
    box(67, 101, 82, 122, DARK)
    box(88, 61 - arm, 97, 90 - arm, RED)  # arm, raised by `arm` px
    for y in range(59, 99, 3):     # belly stripes, odd spacing
        box(41, y, 86, y + 1, DARK)
    return a


def _fake_clip(tmp: Path, meta, n=33):
    """What a video model gives back: the master's pose changes, soft edges, colour noise,
    key-coloured fringe, mp4 compression."""
    k = meta["scale"]
    ox, oy = meta["offset"]
    rng = np.random.default_rng(1)
    key = pf.KEYS[meta["key"]]
    d = tmp / "src"
    d.mkdir()
    for i in range(n):
        arm = int(round(18 * np.sin(np.pi * i / (n - 1))))
        m = _master(arm)
        canvas = Image.new("RGB", tuple(meta["videoSize"]), key)
        big = Image.fromarray(m, "RGBA").resize((128 * k, 128 * k), Image.NEAREST)
        canvas.paste(big, (ox, oy), big)
        canvas = canvas.filter(ImageFilter.GaussianBlur(1.6))
        arr = np.array(canvas).astype(int) + rng.integers(-14, 15, (meta["videoSize"][1], meta["videoSize"][0], 3))
        Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)).save(d / f"f_{i:03d}.png")
    mp4 = tmp / "clip.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", "16", "-i", str(d / "f_%03d.png"),
                    "-c:v", "libx264", "-crf", "23", "-pix_fmt", "yuv420p", str(mp4)], check=True)
    return mp4


def test_prep_uses_a_whole_number_scale_and_a_far_key():
    m = _master()
    pal = pf.extract_palette(m)
    img, meta = pv.prep(m, 640, 640, pal)
    assert meta["scale"] == 5 and meta["offset"] == [0, 0]
    assert meta["key"] != "green"
    assert meta["groundLine"] == 121


def test_convert_lands_on_the_master_grid_with_no_fringe(tmp_path):
    m = _master()
    pal = pf.extract_palette(m)
    _, meta = pv.prep(m, 640, 640, pal)
    clip = pv.load_clip(_fake_clip(tmp_path, meta))
    frames = pv.convert(clip, m, meta, pal, poses=16, loop=False)
    assert len(frames) == 16
    assert (frames[0] == pf.clean_frame(m, pal)).all()
    rep = pf.check_frames(frames, pal, ground_y=121, master_area=pf.area(m))
    assert rep["pass"], rep["problems"]
    colours = {tuple(c) for f in frames for c in f[f[..., 3] > 0][:, :3]}
    assert colours <= {tuple(int(v) for v in c) for c in pal}
    # the arm really moves: peak frame differs from the master by the raised arm
    mid = frames[8]
    assert (mid[..., 3] != frames[0][..., 3]).sum() > 100
    # and the body outside the arm matches the master almost exactly
    body = np.zeros((128, 128), bool); body[20:122, 40:88] = True
    same = (mid[body] == frames[0][body]).all(-1).mean()
    assert same > 0.97, same


def test_loop_skips_the_closing_frame():
    assert pv.pick_poses(33, 16, loop=True) == [0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22, 24, 26, 28, 30]
    assert pv.pick_poses(33, 16, loop=False)[-1] == 32
    assert pv.pick_poses(10, 16, loop=True) == list(range(9))


def test_deflicker_fixes_one_frame_noise_and_keeps_motion():
    a = pf.clean_frame(_master(), pf.extract_palette(_master()))
    b = a.copy(); b[30, 60, :3] = (210, 180, 140)   # near colour, one frame only
    c = a.copy()
    out = pv.deflicker([a, b, c], loop=False)
    assert (out[1][30, 60] == a[30, 60]).all()
    moved = pf.clean_frame(_master(10), pf.extract_palette(_master()))
    out = pv.deflicker([a, moved, a], loop=False)
    assert (out[1][..., 3] != a[..., 3]).sum() > 50  # a real pose change is kept (shape differs)


def test_compare_scores_a_drifting_route_lower(tmp_path):
    m = _master()
    pal = pf.extract_palette(m)
    good = [pf.clean_frame(_master(i), pal) for i in range(0, 16, 2)]
    drift = []
    for i, f in enumerate(good):
        g = f.copy()
        sel = g[..., 3] > 0
        if i % 2:
            g[sel & (g[..., :3] == GREEN).all(-1), :3] = SKIN  # recoloured body: identity drift
        drift.append(g)
    sa = pv.route_stats(good, m, pal, None)
    sb = pv.route_stats(drift, m, pal, None)
    assert sa["identity"] > sb["identity"]
    assert sa["changePerFrame"] < sb["changePerFrame"]
    sheet = pv.compare_sheet({"local": good, "drift": drift}, m)
    assert sheet.size[1] == 2 * (128 * 3 + 4)
