from pathlib import Path
from PIL import Image
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pixel_loop_forge as plf


def test_pack_chained_sheets_respects_roblox_1024_cap(tmp_path: Path):
    frames = []
    for i in range(12):
        p = tmp_path / f"f_{i:02d}.png"
        Image.new("RGBA", (512, 288), (20 * i, 40, 120, 255)).save(p)
        frames.append(p)
    manifest = plf.pack_chained_sheets(frames, tmp_path / "sheets", "shibuya_loop", max_tex=1024, scale=1, fps=12.0)
    # 512x288 fits 2 cols x 3 rows = 6 frames per 1024x864 sheet -> 12 frames = 2 chained sheets!
    assert manifest["totalFrames"] == 12
    assert manifest["sheetCount"] == 2
    assert manifest["frameSize"] == [512, 288]
    for s in manifest["sheets"]:
        w, h = s["sheetSize"]
        assert w <= 1024 and h <= 1024
        assert (tmp_path / "sheets" / s["file"]).is_file()


def test_pack_chained_sheets_24_frame_ultimate_256(tmp_path: Path):
    frames = []
    for i in range(24):
        p = tmp_path / f"u_{i:02d}.png"
        Image.new("RGBA", (128, 128), (10 * i, 80, 220, 255)).save(p)
        frames.append(p)
    manifest = plf.pack_chained_sheets(frames, tmp_path / "ult", "hollow_purple", max_tex=1024, scale=2, fps=20.0)
    # 256x256 fits 4x4 = 16 frames per 1024x1024 sheet -> 24 frames = 2 chained sheets!
    assert manifest["totalFrames"] == 24
    assert manifest["sheetCount"] == 2
    assert manifest["frameSize"] == [256, 256]
    assert len(manifest["frames"]) == 24