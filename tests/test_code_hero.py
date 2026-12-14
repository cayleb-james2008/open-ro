import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import code_sprites  # noqa: E402


def test_original_hero_renders_every_clip_clean_and_from_code_only(tmp_path):
    spec = ROOT / "skills/openro-quality/code-sprites/characters/brass_courier.json"
    assert not any("cut" in p for p in code_sprites.load(spec)["parts"])  # no pixels lifted from art
    report = code_sprites.render(spec, tmp_path / "out", ["idle", "walk", "attack", "attack_cast", "hit", "death"])
    assert report["problems"] == []
