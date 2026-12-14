import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import code_sprites  # noqa: E402


def test_walk_clip_keeps_feet_on_the_ground(tmp_path):
    spec = ROOT / "skills/openro-quality/code-sprites/characters/cursed_vessel.json"
    report = code_sprites.render(spec, tmp_path / "out", ["walk"])
    assert report["problems"] == []
