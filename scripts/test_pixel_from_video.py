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


# ---------------------------------------------------------------- whole-sheet route
def _fake_model_sheet(meta, arms, out_size=None):
    """What an image-edit model gives back for a sheet swap: every cell redrawn soft, with
    colour noise, and the whole sheet possibly returned at another size."""
    cols, rows = meta["grid"]
    cw, ch = meta["videoSize"]
    k = meta["scale"]
    ox, oy = meta["offset"]
    key = pf.KEYS[meta["key"]]
    sheet = Image.new("RGB", tuple(meta["sheetSize"]), key)
    for i, arm in enumerate(arms):
        big = Image.fromarray(_master(arm), "RGBA").resize((128 * k, 128 * k), Image.NEAREST)
        sheet.paste(big, ((i % cols) * cw + ox, (i // cols) * ch + oy), big)
    sheet = sheet.filter(ImageFilter.GaussianBlur(1.4))
    rng = np.random.default_rng(3)
    arr = np.array(sheet).astype(int) + rng.integers(-12, 13, (sheet.height, sheet.width, 3))
    sheet = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    if out_size:
        sheet = sheet.resize(out_size, Image.LANCZOS)
    return np.array(sheet.convert("RGBA"))


def test_sheet_prep_puts_each_pose_in_its_cell_at_a_whole_scale():
    m = _master()
    pal = pf.extract_palette(m)
    template = [_master(a) for a in (0, 6, 12, 18)]
    sheet, ref, meta = pv.sheet_prep(m, template, 2, 2, 768, 768, pal)
    assert meta["scale"] == 3 and meta["videoSize"] == [384, 384] and meta["count"] == 4
    assert sheet.size == (768, 768) and ref.size == (384, 384)
    key = pf.KEYS[meta["key"]]
    assert sheet.getpixel((0, 0)) == key and ref.getpixel((0, 0)) == key
    # pose 4's raised arm sits in the bottom-right cell, three screen pixels per art pixel
    ox, oy = meta["offset"]
    x, y = 384 + ox + 92 * 3, 384 + oy + (61 - 18 + 2) * 3
    assert sheet.getpixel((x, y)) == RED


def test_sheet_prep_refuses_cells_too_small_or_poses_that_do_not_fit():
    m = _master()
    pal = pf.extract_palette(m)
    try:
        pv.sheet_prep(m, [m] * 16, 4, 4, 1024, 1024, pal)  # 256 px cells give k=2: fine
    except ValueError:
        raise AssertionError("k=2 should be allowed")
    for args in (([m] * 4, 4, 4, 512, 512), ([m] * 5, 2, 2, 768, 768)):
        try:
            pv.sheet_prep(m, *args, pal)
        except ValueError:
            continue
        raise AssertionError(f"should refuse {args[1:]}")


def test_sheet_convert_lands_every_cell_on_the_master_grid(tmp_path):
    m = _master()
    arms = [0, 6, 12, 18, 12, 6]
    tdir = tmp_path / "template"; tdir.mkdir()
    for i, a in enumerate(arms):
        pf.save_rgba(_master(a), tdir / f"t_{i + 1:02d}.png")
    mpath = tmp_path / "master.png"; pf.save_rgba(m, mpath)
    prep_dir = tmp_path / "prep"
    assert pv.main(["sheet-prep", str(mpath), "--template", str(tdir), "--grid", "3x2",
                    "--sheet", "1152x768", "-o", str(prep_dir)]) == 0
    meta = __import__("json").loads((prep_dir / "prep.json").read_text())
    assert (prep_dir / "template_sheet.png").exists() and (prep_dir / "character_ref.png").exists()
    returned = _fake_model_sheet(meta, arms, out_size=(1024, 683))  # model hands back another size
    rdir = tmp_path / "s1"; rdir.mkdir()
    rpath = rdir / "ComfyUI_00001_.png"; Image.fromarray(returned).save(rpath)
    out = tmp_path / "out"
    assert pv.main(["convert", str(rdir), "--master", str(mpath), "--prep", str(prep_dir / "prep.json"),
                    "-o", str(out), "--name", "wave", "--loop"]) == 0
    frames = [pf.load_rgba(p) for p in sorted((out / "frames").glob("wave_*.png"))]
    assert len(frames) == len(arms)
    for f, a in zip(frames, arms):
        want = _master(a)
        wrong = ((f[..., 3] > 127) != (want[..., 3] > 127)).sum()
        assert wrong < 0.02 * (want[..., 3] > 127).sum(), (a, wrong)


def test_clip_that_ignored_its_start_key_fails():
    """An unreferenced clip (Flow drew its own character) must not pass: its first frame is
    checked against the start key the slot should have held."""
    import pixel_from_video as pv
    import pixel_frames as pf
    rng = np.random.default_rng(0)
    key = np.zeros((32, 32, 4), np.uint8)
    key[8:28, 10:18] = (90, 140, 60, 255)
    key[8:12, 10:18] = (20, 20, 30, 255)
    other = np.zeros_like(key)
    other[14:28, 4:26] = (60, 80, 140, 255)  # some other figure
    pal = pf.extract_palette(np.concatenate([key, other], 1))
    meta = {"scale": 2, "offset": [0, 0], "masterSize": [32, 32], "videoSize": [64, 64], "key": "magenta"}

    def video(sprite):
        big = np.array(Image.fromarray(sprite, "RGBA").resize((64, 64), Image.NEAREST))
        out = np.zeros_like(big)
        out[...] = (255, 0, 255, 255)
        m = big[..., 3] > 0
        out[m] = big[m]
        return out

    good = pv.key_match(video(np.roll(key, 1, axis=1)), key, meta, pal)
    bad = pv.key_match(video(other), key, meta, pal)
    assert not pv.key_problems("start", good)
    assert pv.key_problems("start", bad)


def _fake_ffmpeg(tmp_path, refuse):
    """An ffmpeg stand-in that refuses one passthrough flag (like 9.1 refusing -vsync)."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(parents=True)
    exe = bin_dir / "ffmpeg"
    exe.write_text(
        f"#!{sys.executable}\n"
        "import sys\n"
        "from PIL import Image\n"
        f"if {refuse!r} in sys.argv:\n"
        "    sys.stderr.write('Unrecognized option\\n'); sys.exit(8)\n"
        "out = sys.argv[-1]\n"
        "for i in range(3):\n"
        "    Image.new('RGBA', (4, 4), (i, 0, 0, 255)).save(out % (i + 1))\n"
    )
    exe.chmod(0o755)
    return bin_dir


def test_clip_loads_on_ffmpeg_without_vsync_and_on_old_ffmpeg(tmp_path, monkeypatch):
    clip = tmp_path / "clip.mp4"
    clip.write_bytes(b"x")
    for refuse in ("-vsync", "-fps_mode"):
        bin_dir = _fake_ffmpeg(tmp_path / refuse.strip("-"), refuse)
        monkeypatch.setenv("PATH", f"{bin_dir}:{__import__('os').environ['PATH']}")
        frames = pv.load_clip(clip)
        assert [f[0, 0, 0] for f in frames] == [0, 1, 2]


def _on_magenta(sprite, size=64):
    big = np.array(Image.fromarray(sprite, "RGBA").resize((size, size), Image.NEAREST))
    out = np.zeros_like(big)
    out[...] = (255, 0, 255, 255)
    m = big[..., 3] > 0
    out[m] = big[m]
    return out


def test_segment_ends_where_it_reaches_the_end_key_not_after_its_drift():
    """Omni can land on the End frame's pose and then drift back toward the stance when the clip
    runs longer than the move. The segment is cut where the end pose lands; a clip that never
    gets there still fails, and says which frame came closest."""
    rest = np.zeros((32, 32, 4), np.uint8)
    rest[8:28, 12:20] = (90, 140, 60, 255)
    rest[8:12, 12:20] = (20, 20, 30, 255)
    windup = rest.copy()
    windup[6:14, 20:30] = (120, 80, 40, 255)  # club drawn back and up
    windup[8:28, 12:20] = 0
    windup[9:28, 10:18] = (90, 140, 60, 255)   # body leaning back
    windup[9:13, 10:18] = (20, 20, 30, 255)
    mid = (rest.astype(int) * 0).astype(np.uint8)
    mid[8:28, 11:19] = (90, 140, 60, 255)
    mid[8:12, 11:19] = (20, 20, 30, 255)
    mid[10:14, 19:26] = (120, 80, 40, 255)
    pal = pf.extract_palette(np.concatenate([rest, windup, mid], 1))
    meta = {"scale": 2, "offset": [0, 0], "masterSize": [32, 32], "videoSize": [64, 64], "key": "magenta"}

    drifted = [_on_magenta(f) for f in (rest, mid, windup, windup, mid, rest, rest)]
    assert pv.key_problems("end", pv.key_match(drifted[-1], windup, meta, pal))  # last frame alone fails
    cut, m = pv.trim_to_end_key(drifted, windup, meta, pal)
    assert cut == 3 and not pv.key_problems("end", m)

    never = [_on_magenta(f) for f in (rest, mid, mid, rest)]
    cut, m = pv.trim_to_end_key(never, windup, meta, pal)
    probs = pv.key_problems("end", m)
    assert probs and "No frame of the clip reaches the end pose" in probs[0] and m["bestFrame"] in (1, 2)
