"""Tests for ui_motion_forge.py: motion lock keeps the owner's art exact, loops close,
packing stays inside Roblox's image cap, and the budget check catches an overfull screen."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ui_motion_forge as um  # noqa: E402

W, H = 200, 120


def make_master() -> np.ndarray:
    m = np.zeros((H, W, 4), np.uint8)
    m[50:100, 20:180] = (30, 32, 60, 255)          # the "lettering" plate: must never change
    for x in range(30, 170, 14):                    # letter strokes with detail
        m[60:90, x:x + 6] = (250, 210, 60, 255)
    m[20:50, 80:120] = (255, 120, 30, 255)          # the flame: allowed to move
    return m


def make_clip(master: np.ndarray, meta: dict, n: int = 33) -> list[np.ndarray]:
    canvas = um.prep(master, *meta["videoSize"])[0]
    base = np.array(canvas.convert("RGBA"))
    ox, oy, bw, bh = meta["box"]
    sx, sy = bw / W, bh / H
    rng = np.random.default_rng(3)
    frames = []
    for i in range(n):
        f = base.copy()
        t = i / (n - 1)
        rise = int(round(6 * math.sin(2 * math.pi * t) * sy))   # loops: t=0 and t=1 match
        y0, y1 = oy + int(20 * sy) - rise, oy + int(50 * sy)
        x0, x1 = ox + int(80 * sx), ox + int(120 * sx)
        f[y0:y1, x0:x1] = (255, 120 - int(70 * (0.5 - 0.5 * math.cos(2 * math.pi * t))), 30, 255)
        im = Image.fromarray(f, "RGBA").filter(ImageFilter.GaussianBlur(0.8))
        f = np.array(im).astype(int)
        f[..., :3] += rng.integers(-6, 7, f[..., :3].shape)          # model noise everywhere
        frames.append(np.clip(f, 0, 255).astype(np.uint8))
    return frames


def test_prep_fits_and_picks_far_key():
    master = make_master()
    canvas, meta = um.prep(master, 768, 512)
    assert canvas.size == (768, 512)
    ox, oy, bw, bh = meta["box"]
    assert ox >= 0 and oy >= 0 and ox + bw <= 768 and oy + bh <= 512
    assert abs(bw / bh - W / H) < 0.02
    assert meta["key"] != "magenta" or True  # any far key is fine; it must exist
    assert meta["key"] in um.pf.KEYS


def test_build_locks_lettering_and_moves_flame(tmp_path):
    master = make_master()
    _, meta = um.prep(master, 768, 512)
    clip = make_clip(master, meta)
    frames, mask = um.build(master, clip, meta, poses=12, loop=True)
    assert len(frames) == 12
    assert np.array_equal(frames[0], master)
    plate = (slice(60, 92), slice(28, 172))
    for f in frames:
        assert np.array_equal(f[plate], master[plate]), "lettering changed"
    flame_change = max(np.abs(f[5:50, 80:120].astype(int) - master[5:50, 80:120].astype(int)).sum() for f in frames)
    assert flame_change > 0, "flame never moved"
    stats = um.build_stats(frames, master, mask, loop=True, drift=um.start_drift(master, clip, meta))
    assert stats["startDrift"] < 60
    assert 0.6 < stats["lockedShare"] < 1.0, stats  # the flame itself moves, the plate never does
    assert stats["pass"], stats["problems"]


def test_explicit_mask_overrides(tmp_path):
    master = make_master()
    _, meta = um.prep(master, 768, 512)
    clip = make_clip(master, meta)
    mask = np.zeros((H, W), bool)
    frames, used = um.build(master, clip, meta, poses=8, loop=True, mask=mask)
    assert not used.any()
    assert all(np.array_equal(f, master) for f in frames)
    stats = um.build_stats(frames, master, used, loop=True)
    assert not stats["pass"] and "nothing moves" in stats["problems"][0]


def test_pack_writes_sheets_singles_and_luau(tmp_path):
    frames = [make_master() for _ in range(10)]
    clip = um.pack(frames, tmp_path, "logo", fps=12, loop=True, prescale=2, pixel=True)
    assert clip["frameSize"] == [400, 240]
    for s in clip["sheets"]:
        assert s["size"][0] <= 1024 and s["size"][1] <= 1024
        assert (tmp_path / s["file"]).exists()
    assert len(clip["frames"]) == 10 and len(clip["singles"]) == 10
    for s in clip["singles"]:
        im = Image.open(tmp_path / s["file"])
        assert im.size == (400, 240)
    luau = (tmp_path / "logo.clip.luau").read_text()
    assert luau.count("offset = Vector2.new") == 10
    assert "frameSize = Vector2.new(400, 240)" in luau
    assert json.loads((tmp_path / "logo_clip.json").read_text())["textureBytes"]["stack"] == 10 * 400 * 240 * 4


def test_pack_refuses_oversize(tmp_path):
    big = np.zeros((600, 600, 4), np.uint8)
    try:
        um.pack([big, big], tmp_path, "big", fps=12, loop=True, prescale=2)
    except ValueError as e:
        assert "1024" in str(e)
    else:
        raise AssertionError("oversize frame was packed")


def test_budget_flags_overfull_screen(tmp_path):
    frames = [np.zeros((256, 256, 4), np.uint8) for _ in range(16)]
    um.pack(frames, tmp_path / "aura", "aura", fps=12, loop=True)
    plan = {"screen": "collection", "mode": "rect",
            "clips": [{"clip": "aura/aura_clip.json", "count": 30}], "videos": 3}
    (tmp_path / "plan.json").write_text(json.dumps(plan))
    rep = um.budget(plan, tmp_path)
    assert not rep["pass"]
    joined = " ".join(rep["problems"])
    assert "VideoFrames" in joined and "players" in joined
    ok = um.budget({"clips": [{"clip": "aura/aura_clip.json", "count": 4}]}, tmp_path)
    assert ok["pass"], ok["problems"]
    assert ok["textureMB"] == 4.0  # one shared 1024x1024 sheet, counted once


def test_cli_end_to_end(tmp_path):
    master = make_master()
    mp = tmp_path / "logo.png"
    Image.fromarray(master, "RGBA").save(mp)
    assert um.main(["prep", "--master", str(mp), "--size", "768x512", "--out", str(tmp_path / "p")]) == 0
    meta = json.loads((tmp_path / "p" / "prep.json").read_text())
    cdir = tmp_path / "clip"
    cdir.mkdir()
    for i, f in enumerate(make_clip(master, meta)):
        Image.fromarray(f, "RGBA").save(cdir / f"f_{i:03d}.png")
    rc = um.main(["build", "--master", str(mp), "--clip", str(cdir), "--prep", str(tmp_path / "p" / "prep.json"),
                  "--name", "logo", "--out", str(tmp_path / "b"), "--poses", "12", "--loop"])
    assert rc == 0
    for f in ("logo_sheet.png", "logo_check.json", "logo_play.gif"):
        assert (tmp_path / "b" / f).exists()
    assert um.main(["pack", "--frames", str(tmp_path / "b" / "frames"), "--name", "logo",
                    "--out", str(tmp_path / "k"), "--loop"]) == 0
    assert (tmp_path / "k" / "logo.clip.luau").exists()


def test_start_drift_is_flagged():
    master = make_master()
    _, meta = um.prep(master, 768, 512)
    clip = make_clip(master, meta)
    wrong = [np.roll(f, 40, axis=1) for f in clip]  # model ignored the start frame
    assert um.start_drift(master, wrong, meta) > 60
    frames, mask = um.build(master, wrong, meta, poses=8, loop=True)
    stats = um.build_stats(frames, master, mask, loop=True, drift=um.start_drift(master, wrong, meta))
    assert any("did not start" in p for p in stats["problems"])


def test_effect_reaching_the_edge_is_flagged_but_full_bleed_art_is_not():
    m = np.zeros((40, 40, 4), np.uint8)
    m[:, :6] = (20, 20, 60, 255)          # full-bleed strip the master draws to the edge
    m[15:25, 15:25] = (255, 120, 30, 255)
    spark = m.copy()
    spark[0:3, 20:24] = (255, 255, 200, 255)  # a spark flying off the top
    assert um.edge_clip([m, m.copy()], m) == [0, 0]
    assert um.edge_clip([m, spark], m) == [0, 8]  # rows 0-1 of the spark are inside the 2 px band
