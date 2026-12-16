"""sheet_cut against planted sheets: one good sheet, then one per way an image model spoils it."""
import json

import numpy as np
import pytest
from PIL import Image, ImageDraw

import sheet_cut as sc

KEY = (250, 6, 247)  # image tools never draw exact #FF00FF
NAMES = ["coin", "ring", "gem"]


def sheet(extra=None, bg=KEY, size=(600, 300)):
    """Three anti-aliased items on a key background; `extra(draw)` plants a defect (4x coordinates)."""
    im = Image.new("RGB", (size[0] * 4, size[1] * 4), bg)
    d = ImageDraw.Draw(im)
    d.ellipse([200, 300, 600, 700], fill=(250, 200, 40), outline=(20, 20, 20), width=16)
    d.ellipse([1000, 300, 1400, 700], fill=(235, 235, 235))  # white, no outline: the halo case
    d.ellipse([1120, 420, 1280, 580], fill=bg)  # a hole the background shows through
    d.rectangle([1800, 320, 2200, 680], fill=(40, 90, 220))
    if extra:
        extra(d)
    return im.resize(size, Image.LANCZOS)


def run(tmp_path, im, names=NAMES, *args):
    im.save(tmp_path / "s.png")
    code = sc.main([str(tmp_path / "s.png"), "--names", ",".join(names), "--out", str(tmp_path / "out"), *args])
    return code, tmp_path / "out"


def pixels(path):
    return np.asarray(Image.open(path).convert("RGBA")).astype(int)


def test_good_sheet_cuts_named_parts_without_magenta(tmp_path):
    code, out = run(tmp_path, sheet())
    assert code == 0
    manifest = json.loads((out / "manifest.json").read_text())
    assert [i["name"] for i in manifest["items"]] == NAMES
    for name in NAMES:
        a = pixels(out / f"{name}.png")
        seen = a[a[..., 3] > 16]
        assert (np.minimum(seen[:, 0], seen[:, 2]) - seen[:, 1]).max() <= 40  # no magenta left
        assert not a[0, :, 3].any() and not a[:, 0, 3].any()  # padded
    ring = pixels(out / "ring.png")
    assert ring[ring.shape[0] // 2, ring.shape[1] // 2, 3] == 0  # the hole is cut too


def test_reading_order_over_two_rows(tmp_path):
    im = Image.new("RGB", (300, 300), KEY)
    d = ImageDraw.Draw(im)
    for x, y in [(30, 40), (180, 30), (40, 190), (190, 200)]:
        d.rectangle([x, y, x + 60, y + 60], fill=(x, 90, y))
    code, out = run(tmp_path, im, ["a", "b", "c", "d"])
    assert code == 0
    boxes = [i["box"] for i in json.loads((out / "manifest.json").read_text())["items"]]
    assert [(b[0], b[1]) for b in boxes] == [(30, 40), (180, 30), (40, 190), (190, 200)]


def checker(size, a=(255, 255, 255), b=(204, 204, 204), cell=16):
    y, x = np.indices((size[1], size[0]))
    return Image.fromarray(np.where((((x // cell) + (y // cell)) % 2)[..., None], a, b).astype(np.uint8))


def fails(tmp_path, capsys, im, word, names=NAMES):
    code, out = run(tmp_path, im, names)
    assert code == 1
    assert word in capsys.readouterr().err
    assert not out.exists()  # nothing half-cut for a later step to pick up


def test_fake_transparency_checkerboard_fails(tmp_path, capsys):
    im = checker((600, 300))
    ImageDraw.Draw(im).ellipse([60, 80, 160, 180], fill=(250, 200, 40))
    fails(tmp_path, capsys, im, "checkerboard", ["coin"])


def test_checkerboard_panel_on_magenta_fails(tmp_path, capsys):
    im = sheet()
    panel = checker((120, 120))
    ImageDraw.Draw(panel).ellipse([30, 30, 90, 90], fill=(200, 40, 40))
    im.paste(panel, (240, 165))
    fails(tmp_path, capsys, im, "checkerboard", NAMES + ["panel"])


def test_plain_grey_texture_square_is_not_a_checkerboard(tmp_path):
    rng = np.random.default_rng(1)
    im = sheet()
    im.paste(Image.fromarray(rng.integers(180, 240, (90, 90), dtype=np.uint8)).convert("RGB"), (250, 190))
    assert run(tmp_path, im, NAMES + ["stone"])[0] == 0


def test_magenta_glow_fringe_fails(tmp_path, capsys):
    def glow(d):
        for r, mix in [(235, 0.25), (225, 0.45), (215, 0.6)]:  # a soft shadow the model painted on the key
            c = tuple(int(k * (1 - mix)) for k in KEY)
            d.ellipse([400 - r, 500 - r, 400 + r, 500 + r], fill=c)
        d.ellipse([200, 300, 600, 700], fill=(250, 200, 40))

    fails(tmp_path, capsys, sheet(glow), "fringe")


def test_touching_parts_fail_as_merged(tmp_path, capsys):
    fails(tmp_path, capsys, sheet(lambda d: d.rectangle([580, 480, 1020, 520], fill=(9, 9, 9))), "merged or missing")


def test_missing_part_fails(tmp_path, capsys):
    fails(tmp_path, capsys, sheet(), "merged or missing", NAMES + ["sword"])


def test_extra_part_fails(tmp_path, capsys):
    fails(tmp_path, capsys, sheet(), "extra", NAMES[:2])


def test_part_cut_off_by_the_sheet_edge_fails(tmp_path, capsys):
    im = sheet(lambda d: d.rectangle([2320, 320, 2400, 680], fill=(20, 160, 60)))
    fails(tmp_path, capsys, im, "sheet edge", NAMES + ["half"])


def test_wrong_background_fails(tmp_path, capsys):
    fails(tmp_path, capsys, sheet(bg=(255, 255, 255)), "not the key colour")


def test_purple_art_is_neither_rejected_nor_greyed(tmp_path):
    big = Image.new("RGB", (800, 800), KEY)
    ImageDraw.Draw(big).ellipse([200, 200, 600, 600], fill=(168, 85, 247))  # Epic purple, no outline
    code, out = run(tmp_path, big.resize((200, 200), Image.LANCZOS), ["epic"])
    assert code == 0
    a = pixels(out / "epic.png")
    solid = a[a[..., 3] > 200][:, :3]
    assert np.abs(solid - (168, 85, 247)).max() < 45


def test_pink_highlight_inside_art_is_not_punched_out(tmp_path):
    im = Image.new("RGB", (200, 200), KEY)
    d = ImageDraw.Draw(im)
    d.ellipse([40, 40, 160, 160], fill=(90, 10, 120), outline=(20, 0, 30), width=6)
    d.ellipse([80, 70, 120, 100], fill=(232, 60, 230))  # a gem highlight close to the key
    code, out = run(tmp_path, im, ["velvet"])
    assert code == 0
    a = pixels(out / "velvet.png")
    assert tuple(a[a.shape[0] // 2 - 15, a.shape[1] // 2]) == (232, 60, 230, 255)


def test_green_key_keeps_pink_art(tmp_path):
    im = Image.new("RGB", (200, 200), (4, 250, 6))
    ImageDraw.Draw(im).rectangle([50, 50, 150, 150], fill=(240, 60, 230))
    code, out = run(tmp_path, im, ["pink"], "--key", "00FF00")
    assert code == 0
    a = pixels(out / "pink.png")
    assert tuple(a[a.shape[0] // 2, a.shape[1] // 2]) == (240, 60, 230, 255)


@pytest.mark.parametrize("names", [["a", "a"], ["../x"]])
def test_bad_names_are_refused(tmp_path, names):
    with pytest.raises(SystemExit):
        run(tmp_path, sheet(), names)
