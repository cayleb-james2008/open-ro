"""Tests for scripts/pixel_fast_check.py: cheap pre-flight against a game project.

Synthetic project mirrors the Anime Pixel X layout the takeover used:
.openro/art-manifest.json + .openro/art-reviews/<sha>.json, PixelSprites.luau clips
resolved through AssetIds.luau to assets/ui/sprites/<kit>_<clip>.png, and a staged
acl/ tree (ui/sprites/...) like tools/stage_studio_assets.py writes.
"""
import hashlib
import json
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pixel_fast_check as pfc  # noqa: E402


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sheet(path: Path, drawn_h: int, size=(32, 32), cell=(16, 16)) -> None:
    """2x2 sheet of cell x cell frames; first cell opaque rect drawn_h tall."""
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    for y in range(drawn_h):
        for x in range(2, 12):
            img.putpixel((x, y), (200, 30, 30, 255))
    img.save(path)


def make_project(root: Path, *, attack_h: int = 12, idle_h: int = 12) -> Path:
    proj = root / "game"
    sprites = proj / "assets/ui/sprites"
    sheet(sprites / "testkit_idle.png", idle_h)
    sheet(sprites / "testkit_attack.png", attack_h)
    luau = proj / "src/shared/Config"
    luau.mkdir(parents=True, exist_ok=True)
    (proj / "src/shared").mkdir(parents=True, exist_ok=True)
    (proj / "src/shared/AssetIds.luau").write_text(
        "local AssetIds = {}\n"
        'AssetIds.UI = { PixelSprites = {\n'
        '\ttestkit_idle = "rbxasset://acl/ui/sprites/testkit_idle.png",\n'
        '\ttestkit_attack = "rbxasset://acl/ui/sprites/testkit_attack.png",\n'
        "} }\nreturn AssetIds\n"
    )
    clip = (
        "\t\t{clip} = makeClip({{\n"
        "\t\t\tassetId = AssetIds.UI.PixelSprites.testkit_{clip},\n"
        "\t\t\tscale = 7, sheetSize = Vector2.new(32, 32), looped = true,\n"
        "\t\t\tframes = freezeFrames({{\n"
        '\t\t\t\t{{ name = "{clip}_1", offset = Vector2.new(0, 0), size = Vector2.new(16, 16), duration = 0.04 }},\n'
        "\t\t\t}}),\n\t\t}}),\n"
    )
    (luau / "PixelSprites.luau").write_text(
        "local T = {\n" + clip.format(clip="idle") + clip.format(clip="attack") + "}\n"
    )
    artifacts = {}
    for rel in ("assets/ui/sprites/testkit_idle.png", "assets/ui/sprites/testkit_attack.png"):
        p = proj / rel
        artifacts[rel] = {"sha256": sha256(p), "size": p.stat().st_size}
    openro = proj / ".openro"
    openro.mkdir(parents=True, exist_ok=True)
    (openro / "art-manifest.json").write_text(json.dumps({"artifacts": artifacts}))
    reviews = openro / "art-reviews"
    reviews.mkdir(parents=True, exist_ok=True)
    p = proj / "assets/ui/sprites/testkit_idle.png"
    (reviews / f"{sha256(p)}.json").write_text(json.dumps(
        {"sha256": sha256(p), "path": "assets/ui/sprites/testkit_idle.png", "verdict": "pass"}))
    staged = root / "staged"
    # mirror stage_studio_assets.py: repo assets/ui/X -> staged acl/ui/X
    for name in ("testkit_idle.png", "testkit_attack.png"):
        dst = staged / "ui/sprites" / name
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes((sprites / name).read_bytes())
    return proj


def problems(root: Path, **kw):
    proj = make_project(root, **kw)
    return proj, pfc.collect_problems(proj, staged_dir=root / "staged")


def test_clean_project_passes(tmp_path):
    proj, probs = problems(tmp_path)
    assert probs == [], probs
    assert pfc.main(["--project", str(proj), "--staged-dir", str(tmp_path / "staged")]) == 0


def test_missing_frame_file_fails(tmp_path):
    proj, _ = problems(tmp_path)
    (proj / "assets/ui/sprites/testkit_attack.png").unlink()
    probs = pfc.collect_problems(proj, staged_dir=tmp_path / "staged")
    assert any("testkit_attack" in p and "missing" in p for p in probs), probs
    assert pfc.main(["--project", str(proj), "--staged-dir", str(tmp_path / "staged")]) == 1


def test_clip_scale_drift_fails(tmp_path):
    # attack drawn at half the idle height: the K4 scale-pop shape, caught pre-pack
    _, probs = problems(tmp_path, attack_h=6)
    assert any("scale" in p.lower() and "testkit" in p for p in probs), probs


def test_staged_hash_mismatch_fails(tmp_path):
    proj, _ = problems(tmp_path)
    staged_file = tmp_path / "staged/ui/sprites/testkit_idle.png"
    sheet(staged_file, 4)  # staging holds an older build of the sheet
    probs = pfc.collect_problems(proj, staged_dir=tmp_path / "staged")
    assert any("staged" in p and "testkit_idle" in p for p in probs), probs


def test_missing_staged_sprite_fails(tmp_path):
    proj, _ = problems(tmp_path)
    (tmp_path / "staged/ui/sprites/testkit_attack.png").unlink()
    probs = pfc.collect_problems(proj, staged_dir=tmp_path / "staged")
    assert any("staged" in p and "testkit_attack" in p for p in probs), probs


def test_stale_review_receipt_fails(tmp_path):
    proj, _ = problems(tmp_path)
    # image changes after its review: receipt and manifest record are both stale
    sheet(proj / "assets/ui/sprites/testkit_idle.png", 10)
    probs = pfc.collect_problems(proj, staged_dir=tmp_path / "staged")
    assert any("stale review receipt" in p for p in probs), probs
    assert any("manifest hash drift" in p for p in probs), probs


def test_sheet_size_mismatch_fails(tmp_path):
    proj, _ = problems(tmp_path)
    sheet(proj / "assets/ui/sprites/testkit_attack.png", 12, size=(16, 16))
    probs = pfc.collect_problems(proj, staged_dir=tmp_path / "staged")
    assert any("sheetSize" in p or "sheet size" in p.lower() for p in probs), probs
