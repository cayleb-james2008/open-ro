from pathlib import Path
import json
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cinematic_frames as cf


def _oneshot(p: Path) -> Path:
    """A two-panel image: a red square on the left panel, a blue one moved on the right."""
    a = np.full((120, 250, 3), 240, np.uint8)
    a[:, 123:127] = 30                      # gutter
    a[40:80, 20:60] = (200, 40, 40)
    a[30:70, 180:220] = (40, 40, 200)
    Image.fromarray(a).save(p)
    return p


def test_split_then_check_passes(tmp_path):
    src = _oneshot(tmp_path / "one.png")
    meta = cf.split(src, tmp_path / "cine")
    assert meta["layout"] == "lr"
    assert cf.check(tmp_path / "cine") == []
    s = np.asarray(Image.open(tmp_path / "cine/start.png"))
    assert (s[..., 0] > 150).any() and not ((s[..., 2] > 150) & (s[..., 0] < 100)).any()


def test_frames_without_one_shot_are_refused(tmp_path):
    d = tmp_path / "loose"
    d.mkdir()
    Image.new("RGB", (40, 40), (255, 0, 0)).save(d / "start.png")
    Image.new("RGB", (40, 40), (0, 0, 255)).save(d / "end.png")
    probs = cf.check(d)
    assert probs and "ONE image" in probs[0]


def test_swapped_end_frame_is_refused(tmp_path):
    src = _oneshot(tmp_path / "one.png")
    cf.split(src, tmp_path / "cine")
    Image.new("RGB", (40, 40), (0, 255, 0)).save(tmp_path / "cine/end.png")
    assert any("swapped" in p for p in cf.check(tmp_path / "cine"))


def test_check_cli_exit_code(tmp_path):
    d = tmp_path / "empty"
    d.mkdir()
    assert cf.main(["check", str(d)]) == 1


def test_flow_driver_refuses_cinematic_without_one_shot(tmp_path, capsys):
    import flow_omni_video
    d = tmp_path / "loose"
    d.mkdir()
    rc = flow_omni_video.main(["teamup", "-o", str(tmp_path / "x.mp4"), "--cinematic", str(d), "--dry-run"])
    assert rc == 4
    assert "ONE image" in json.loads(capsys.readouterr().out)["problem"]
