import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import art_runlog as rl  # noqa: E402


def test_add_then_kept_round_trip(tmp_path):
    chk = tmp_path / "check.json"
    chk.write_text(json.dumps({"pass": False, "problems": [
        "frame 3: art 0 px from the canvas edge (needs 2); it clips out of frame. Give it room",
        "frame 4: art 1 px from the canvas edge (needs 2); it clips out of frame. Give it room",
        "frame 5: keeps only 50% of the master's main colours (palette loss)"]}))
    log = tmp_path / "runs.jsonl"
    assert rl.main(["--log", str(log), "add", "--character", "goblin", "--action", "attack", "--route", "puppet",
                    "--seconds", "41.5", "--generations", "6", "--check", str(chk)]) == 0
    row = rl.read(log)[0]
    assert row["pass"] is False and len(row["failed"]) == 2
    assert rl.main(["--log", str(log), "kept", "--id", row["id"], "--verdict", "redo", "--words", "club gets cut off"]) == 0
    assert rl.read(log)[0]["kept"] == "redo"
