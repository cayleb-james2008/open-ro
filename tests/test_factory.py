"""CLI integration tests for factory.py signals, follow-up, ideate, and status inbox summary."""

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FACTORY_PY = ROOT / "scripts" / "factory.py"


def _cli(*args: object, **env: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(FACTORY_PY), *map(str, args)],
        env={**os.environ, **env},
        capture_output=True,
        text=True,
        timeout=90,
    )


def _write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def test_cli_signals_lifecycle_and_status_shows_top3(tmp_path):
    fhome = tmp_path / "factory"
    pdir = tmp_path / "panel"
    rhome = tmp_path / "scratch"
    games_path = tmp_path / "games.json"
    game_dir = tmp_path / "beta"
    (game_dir / "src").mkdir(parents=True)
    _write_json(games_path, {"beta": {"dir": str(game_dir), "active": True}})

    _write_json(fhome / "gates" / "beta" / "latest.json", {
        "schema": 2, "kind": "game", "game": "beta", "at": "2026-12-17T08:00:00+00:00", "ok": False,
        "gates": [{"id": "server_safety", "status": "fail", "blocking": True, "tail": "client amount trusted"}],
    })
    panel = pdir / "beta-r1"
    panel.mkdir(parents=True)
    (panel / "REPORT.md").write_text(
        "# Player panel, 2026-12-17\n\n## Fix these, in order\n"
        "1. **Fix Shop button**: Tapping shop did nothing on phone. (01)\n"
        "2. **Show Robux price**: Price hidden. (08)\n"
        "3. **Improve tutorial**: Slow start. (07)\n",
        encoding="utf-8",
    )

    env = {
        "FACTORY_HOME": str(fhome),
        "FACTORY_GAMES": str(games_path),
        "OPENRO_PANEL_HOME": str(pdir),
        "GAME_RUN_HOME": str(rhome),
    }

    scan = _cli("signals", "scan", "--json", **env)
    assert scan.returncode == 0, scan.stderr
    scan_data = json.loads(scan.stdout)
    assert scan_data["open_count"] >= 4

    inbox = _cli("signals", "inbox", "--top", "3", "--json", **env)
    assert inbox.returncode == 0, inbox.stderr
    top_items = json.loads(inbox.stdout)["signals"]
    assert len(top_items) == 3

    status = _cli("status", **env)
    assert status.returncode == 0, status.stderr
    assert "top inbox signals" in status.stdout

    wiki = _cli("signals", "wiki", "beta", "--json", **env)
    assert wiki.returncode == 0, wiki.stderr
    assert Path(json.loads(wiki.stdout)["path"]).is_file()

    target_id = top_items[0]["id"]
    dis = _cli("signals", "dismiss", target_id, "--reason", "not actionable", "--json", **env)
    assert dis.returncode == 0, dis.stderr
    assert json.loads(dis.stdout)["status"] == "dismissed"

    second_id = top_items[1]["id"]
    res = _cli("signals", "resolve", second_id, "--note", "patched", "--json", **env)
    assert res.returncode == 0, res.stderr
    assert json.loads(res.stdout)["status"] == "resolved"


def test_cli_followup_and_ideate_commands(tmp_path):
    fhome = tmp_path / "factory"
    dhome = tmp_path / "data"
    games_path = tmp_path / "games.json"
    game_dir = tmp_path / "gamma"
    (game_dir / "src" / "ServerScriptService").mkdir(parents=True)
    (game_dir / "src" / "ServerScriptService" / "Core.server.luau").write_text("return {}", encoding="utf-8")
    _write_json(games_path, {"gamma": {"dir": str(game_dir), "active": True, "placeId": 1, "universeId": 2}})

    dhome.mkdir(parents=True)
    (dhome / "game-runs.jsonl").write_text(
        json.dumps({"at": "2026-12-16T00:00:00+00:00", "game": "gamma", "version": 1, "commit": "abc", "sha256": "deadbeef"}) + "\n",
        encoding="utf-8",
    )

    env = {"FACTORY_HOME": str(fhome), "FACTORY_GAMES": str(games_path), "GAME_RUN_HOME": str(dhome)}

    sched = _cli("follow-up", "schedule", "gamma", "--delay-hours", "0", "--json", **env)
    assert sched.returncode == 0, sched.stderr
    assert len(json.loads(sched.stdout)["scheduled"]) == 1

    # Missing live.json + missing gate -> check-due exits 1 and emits REGRESSION
    due = _cli("follow-up", "check-due", "--json", **env)
    assert due.returncode == 1
    checked = json.loads(due.stdout)["checked"]
    assert checked[0]["status"] == "failed"
    assert checked[0]["emitted_signal_id"]

    ig = _cli("ideate", "game", "gamma", "--json", **env)
    assert ig.returncode == 0, ig.stderr
    ig_data = json.loads(ig.stdout)
    assert len(ig_data["specs"]) == 3

    ic = _cli("ideate", "challenge", "Co-op dungeon pack opening", "--game", "gamma", "--json", **env)
    assert ic.returncode == 0, ic.stderr
    assert len(json.loads(ic.stdout)["mutations"]) == 3

    ing = _cli("ideate", "next-game", "--json", **env)
    assert ing.returncode == 0, ing.stderr
    assert len(json.loads(ing.stdout)["proposals"]) == 3
