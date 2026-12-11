from pathlib import Path
import json
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pixel_frames as pf

SKIN, DARK, CLOTH = (90, 140, 60), (20, 20, 30), (60, 80, 140)


def sprite(x=10, foot=28, h=16, w=8):
    a = np.zeros((32, 32, 4), np.uint8)
    a[foot - h + 1:foot + 1, x:x + w] = (*SKIN, 255)
    a[foot - h + 1, x:x + w] = (*DARK, 255)
    a[foot - 4:foot + 1, x:x + w] = (*CLOTH, 255)
    return a


def test_palette_picks_key_far_from_a_green_character():
    pal = pf.extract_palette(sprite())
    assert pf.pick_key(pal) != "green"


def test_clean_removes_green_fringe_and_snaps_to_palette():
    base = sprite()
    pal = pf.extract_palette(base)
    dirty = base.copy()
    dirty[..., :3][dirty[..., 3] == 0] = (0, 255, 0)
    dirty[..., 3] = 255
    dirty[12:28, 9] = (60, 200, 40, 255)      # anti-aliased green edge
    dirty[20, 12] = (92, 138, 63, 255)        # near-palette noise
    out = pf.clean_frame(dirty, pal, pf.KEYS["green"])
    rep = pf.check_frames([out], pal, pf.KEYS["green"], ground_y=28)
    assert rep["frames"][0]["keyResidue"] == 0
    assert rep["frames"][0]["offPalette"] == 0
    assert rep["frames"][0]["softAlpha"] == 0
    assert out[20, 12, 3] == 255 and tuple(out[20, 12, :3]) == SKIN
    assert out[0, 0, 3] == 0


def test_register_puts_feet_on_ground_line():
    f = sprite(foot=25)
    assert pf.foot_line(pf.register_feet(f, 28)) == 28


def test_check_flags_scale_drift_feet_repeats_and_holes():
    pal = pf.extract_palette(sprite())
    big = np.zeros((32, 32, 4), np.uint8)
    big[4:31, 4:26] = (*SKIN, 255)
    holed = sprite(w=14, h=20)
    holed[12:20, 13:19, 3] = 0
    holed[12:20, 13:19, :3] = 0
    frames = [sprite(), sprite(), sprite(foot=25), big, holed]
    rep = pf.check_frames(frames, pal, ground_y=28, master_area=pf.area(sprite()), hole_px=10)
    text = "\n".join(rep["problems"])
    assert "frame 2: same drawing as frame 1" in text
    assert "frame 3: feet at row 25" in text
    assert "frame 4: size" in text
    assert "frame 5: 48 see-through pixels" in text
    assert not rep["pass"]


def test_airborne_frames_may_leave_the_ground():
    pal = pf.extract_palette(sprite())
    rep = pf.check_frames([sprite(), sprite(x=12, foot=22)], pal, ground_y=28, airborne={2})
    assert rep["pass"], rep["problems"]


def test_native_grid_is_found_and_sampled_not_averaged():
    rng = np.random.default_rng(3)
    small = sprite(w=16, h=24)
    body = small[..., 3] > 0
    shades = np.array([SKIN, DARK, CLOTH, (200, 190, 140)], np.uint8)
    small[..., :3][body] = shades[rng.integers(0, 4, body.sum())]
    big = np.kron(small, np.ones((6, 6, 1), np.uint8))
    b, ox, oy = pf.native_block(big)
    assert b == 6
    back = pf.to_native(big, b, ox, oy)
    assert np.array_equal(back, small)


def test_template_then_cut_round_trip(tmp_path: Path):
    prev, nxt = sprite(x=6), sprite(x=16)
    img, meta = pf.make_template(prev, nxt, middles=2, block=4, key_name="magenta", ground_y=28, top_y=13)
    W, H = meta["templateSize"]
    assert min(abs(np.log((W / H) / a)) for a in pf.ASPECTS) < 0.02
    # pretend the model drew a pose in the first middle cell
    drawn = np.array(img)
    mid = np.kron(sprite(x=11), np.ones((4, 4, 1), np.uint8))
    m = mid[..., 3] > 0
    x0, y0 = meta["origins"][1]
    cell = drawn[y0:y0 + 128, x0:x0 + 128]
    cell[m] = mid[..., :3][m]
    frames = pf.cut_template(Image.fromarray(drawn), meta)
    assert len(frames) == 2
    pal = pf.extract_palette(prev)
    clean = pf.clean_frame(frames[0], pal, pf.KEYS["magenta"])
    assert np.array_equal(clean[..., 3] > 0, sprite(x=11)[..., 3] > 0)


def test_fx_split_keeps_only_the_effect():
    body = sprite()
    drawn = body.copy()
    drawn[5:8, 20:30] = (250, 240, 200, 255)
    fx, _ = pf.fx_split(drawn, body)
    assert pf.area(fx) == 30


def test_play_writes_24fps_timeline_with_holds(tmp_path: Path):
    frames = [sprite(x=6), sprite(x=10), sprite(x=14)]
    meta = pf.write_play(frames, [3, 1, 4], tmp_path, "goon_attack", scale=1)
    assert meta["fps"] == 24 and meta["ticks"] == 8
    assert meta["timeline"] == [0, 0, 0, 1, 2, 2, 2, 2]
    tl = json.loads((tmp_path / "goon_attack_timeline.json").read_text())
    assert tl["holds"] == [3, 1, 4]


def test_contact_sheet_is_png_only(tmp_path: Path):
    src = tmp_path / "frames"
    src.mkdir()
    for i in range(3):
        Image.fromarray(sprite(x=6 + 3 * i), "RGBA").save(src / f"frame_{i + 1:02d}.png")
    assert pf.main(["sheet", str(src), "-o", str(tmp_path / "s.png")]) == 0
    try:
        pf.main(["sheet", str(src), "-o", str(tmp_path / "s.gif")])
        raise AssertionError("gif sheet allowed")
    except SystemExit:
        pass


def test_palette_fit_keeps_a_soft_master_looking_the_same():
    rng = np.random.default_rng(7)
    m = sprite(w=16, h=24)
    body = m[..., 3] > 0
    base = np.array([SKIN, DARK, CLOTH], int)
    pick = base[rng.integers(0, 3, body.sum())] + rng.integers(-12, 13, (body.sum(), 3))
    m[..., :3][body] = np.clip(pick, 0, 255)
    pal = pf.extract_palette(m, max_colours=24)
    assert len(pal) <= 24
    assert pf.snap_error(m, pal) < 6


def _noisy_sprite(seed=1, size=64):
    rng = np.random.default_rng(seed)
    cols = np.array([SKIN, DARK, CLOTH, (200, 170, 120)], np.uint8)
    a = np.zeros((size, size, 4), np.uint8)
    a[8:60, 12:52, :3] = cols[rng.integers(0, 4, (52, 40))]
    a[8:60, 12:52, 3] = 255
    return a


def test_detail_check_catches_a_2x_blow_up():
    real = _noisy_sprite()
    low = _noisy_sprite(size=64)[::2, ::2]
    blown = np.repeat(np.repeat(low, 2, 0), 2, 1)
    assert pf.doubled_share(real) < 0.7
    assert pf.doubled_share(blown) > 0.95
    pal = np.array([SKIN, DARK, CLOTH, (200, 170, 120)], np.uint8)
    assert pf.check_frames([real], pal)["pass"]
    rep = pf.check_frames([blown], pal)
    assert not rep["pass"] and any("2x grid" in p for p in rep["problems"])


def test_check_flags_a_sprite_shorter_than_the_rules():
    pal = np.array([SKIN, DARK, CLOTH, (200, 170, 120)], np.uint8)
    rep = pf.check_frames([_noisy_sprite()], pal, min_height=110)
    assert any("px tall" in p for p in rep["problems"])
    assert pf.check_frames([_noisy_sprite()], pal, min_height=56)["pass"]


# ---- the owner's art corrections as pass/fail (palette loss, soft/blurry boil, feet sliding)
def test_master_against_itself_passes_the_master_checks():
    m = sprite()
    rep = pf.check_frames([m, m.copy()], pf.extract_palette(m), ground_y=28, master=m, planted=True)
    assert [p for p in rep["problems"] if "same drawing" not in p] == []
    assert rep["frames"][0]["masterColoursKept"] == 1.0


def test_palette_loss_fails():
    m = sprite()
    flat = m.copy()
    op = flat[..., 3] > 127
    flat[op, :3] = SKIN  # dark trim and cloth gone: one colour left
    rep = pf.check_frames([flat], pf.extract_palette(m), ground_y=28, master=m)
    assert any("palette loss" in p for p in rep["problems"])


def test_soft_pixels_boiled_into_speckle_fail():
    m = sprite()
    noisy = m.copy()
    rng = np.random.default_rng(0)
    ys, xs = np.nonzero(noisy[..., 3] > 127)
    for k in rng.choice(len(ys), size=len(ys) // 4, replace=False):
        noisy[ys[k], xs[k], :3] = CLOTH if tuple(noisy[ys[k], xs[k], :3]) != CLOTH else DARK
    rep = pf.check_frames([noisy], pf.extract_palette(m), ground_y=28, master=m)
    assert any("speckle" in p for p in rep["problems"])


def test_feet_sliding_fails_only_when_planted():
    m = sprite()
    slid = sprite(x=17)
    pal = pf.extract_palette(m)
    assert not any("slid" in p for p in pf.check_frames([slid], pal, ground_y=28, master=m)["problems"])
    rep = pf.check_frames([slid], pal, ground_y=28, master=m, planted=True)
    assert any("slid" in p for p in rep["problems"])
    rep = pf.check_frames([slid], pal, ground_y=28, master=m, planted=True, airborne={1})
    assert not any("slid" in p for p in rep["problems"])


def test_art_touching_the_canvas_edge_fails_and_padding_fixes_it():
    m = sprite()
    ys, xs = np.nonzero(m[..., 3] > 127)
    shoved = np.zeros_like(m)
    shoved[:, : m.shape[1] - xs.min()] = m[:, xs.min():]  # same art pushed against the left edge
    rep = pf.check_frames([shoved], pf.extract_palette(m), ground_y=28)
    assert pf.edge_gap(shoved) == 0
    assert any("clips out of frame" in p for p in rep["problems"])
    room = pf.room_needed([shoved])
    assert room == 8
    padded = pf.pad_canvas(shoved, room, room)
    assert pf.edge_gap(padded) == room
    assert np.array_equal(padded[room:-room, room:-room], shoved)  # copied, never resampled
    rep = pf.check_frames([padded], pf.extract_palette(m))
    assert not any("clips out of frame" in p for p in rep["problems"])


def test_keysheet_slices_named_poses_onto_one_canvas(tmp_path: Path):
    """A 2x2 pose sheet drawn 3x big on flat magenta comes back as named keys at sprite size,
    on one shared canvas, background gone, feet on the ground row."""
    poses = [sprite(x=10), sprite(x=10, h=12), sprite(x=8, w=12), sprite(x=10, h=14)]
    cell_w, cell_h = 32 * 3 + 20, 32 * 3 + 10
    sheet = np.zeros((cell_h * 2, cell_w * 2, 4), np.uint8)
    sheet[...] = (250, 5, 248, 255)  # an image tool's not-quite-exact magenta
    for i, p in enumerate(poses):
        big = np.array(Image.fromarray(p, "RGBA").resize((96, 96), Image.NEAREST))
        y0, x0 = (i // 2) * cell_h + 6, (i % 2) * cell_w + 4 + i * 3
        m = big[..., 3] > 0
        sheet[y0:y0 + 96, x0:x0 + 96][m] = big[m]
    res = pf.keysheet(sheet, 2, 2, ["rest", "a_start", "a_end", "-"], (32, 32), 28, 16)
    assert set(res["frames"]) == {"rest", "a_start", "a_end"}
    assert res["step"] == 3.0
    for f in res["frames"].values():
        assert f.shape[:2] == (res["size"][1], res["size"][0])
        assert pf.foot_line(f) == res["ground"]
        opaque = f[f[..., 3] > 127][:, :3]
        assert not ((opaque[:, 0] > 200) & (opaque[:, 1] < 60) & (opaque[:, 2] > 200)).any()  # no magenta left
    assert pf.sprite_height(res["frames"]["rest"]) == 16
    assert all(not c["problems"] for c in res["cells"].values())


def test_keysheet_flags_a_pose_drawn_at_another_scale():
    small, big = sprite(x=10), sprite(x=4, h=26, w=20)
    sheet = np.zeros((32, 64, 4), np.uint8)
    sheet[...] = (255, 0, 255, 255)
    for i, p in enumerate((small, big)):
        m = p[..., 3] > 0
        sheet[:, i * 32:(i + 1) * 32][m] = p[m]
    res = pf.keysheet(sheet, 2, 1, ["rest", "huge"], (32, 32), 28, 16, inset=0)
    assert res["cells"]["huge"]["problems"]


def test_keysheet_grows_only_the_sides_a_swing_needs():
    """A club swung far to the side widens the shared canvas; it must not also add room above
    the head and under the feet (that pushed goons past what 360p holds at 2x, and the game pins
    the frame bottom to the ground). Nothing may end up closer than the margin to an edge."""
    rest = sprite(x=12)
    swing = np.zeros((32, 64, 4), np.uint8)
    swing[:, :32] = sprite(x=12)
    swing[18:20, 20:62] = (*DARK, 255)  # club held straight out to the right, 42 px long
    sheet = np.zeros((32, 128, 4), np.uint8)
    sheet[...] = (255, 0, 255, 255)
    for x0, p in ((0, rest), (64, swing)):
        m = p[..., 3] > 0
        sheet[:p.shape[0], x0:x0 + p.shape[1]][m] = p[m]
    res = pf.keysheet(sheet, 2, 1, ["rest", "attack_impact"], (32, 32), 28, 16, inset=0)
    w, h = res["size"]
    assert h == 32 and res["pad"]["top"] == 0 and res["pad"]["bottom"] == 0
    assert w > 32 and res["pad"]["side"] > 0
    assert res["ground"] == 28
    for f in res["frames"].values():
        assert pf.edge_gap(f) >= 2  # the no-clip margin still holds
        assert pf.foot_line(f) == 28
    rest_feet = pf.foot_x(res["frames"]["rest"])
    assert abs(rest_feet - w / 2) <= 1  # feet stay centred: the game anchors frames at the middle
