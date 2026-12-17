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


def test_cli_digests_writes_daily_shortlist_and_summary(tmp_path):
    fhome = tmp_path / "factory"
    pdir = tmp_path / "panel"
    rhome = tmp_path / "scratch"
    dhome = tmp_path / "data"
    games_path = tmp_path / "games.json"
    game_dir = tmp_path / "delta"
    (game_dir / "src" / "ServerScriptService").mkdir(parents=True)
    (game_dir / "src" / "ServerScriptService" / "Loop.server.luau").write_text("return {}", encoding="utf-8")

    bot_dir = tmp_path / "bot-delta"
    (bot_dir / "discord").mkdir(parents=True)
    (bot_dir / "discord" / "state.json").write_text(
        json.dumps({"guild_id": "123", "managed": {"channel:bugs": "456"}}),
        encoding="utf-8",
    )
    stub = tmp_path / "openro-rs"
    stub.write_text("#!/bin/sh\nprintf '# Player reports\\n## Bug reports\\n- secret member line\\n'\n", encoding="utf-8")
    stub.chmod(0o755)

    _write_json(games_path, {"delta": {"dir": str(game_dir), "discord": str(bot_dir), "active": True}})
    _write_json(fhome / "gates" / "delta" / "latest.json", {
        "schema": 2, "kind": "game", "game": "delta", "at": "2026-12-17T08:00:00+00:00", "ok": False,
        "gates": [{"id": "server_safety", "status": "fail", "blocking": True, "tail": "client amount trusted"}],
    })
    panel = pdir / "delta-r1"
    panel.mkdir(parents=True)
    (panel / "REPORT.md").write_text(
        "# Player panel, 2026-12-17\n\n## Fix these, in order\n"
        "1. **Fix Shop button**: Tapping shop did nothing on phone. (01)\n",
        encoding="utf-8",
    )
    dhome.mkdir(parents=True)
    (dhome / "game-runs.jsonl").write_text(
        json.dumps({"at": "2026-12-16T00:00:00+00:00", "game": "delta", "version": 3, "commit": "abc", "sha256": "deadbeef"}) + "\n",
        encoding="utf-8",
    )
    _write_json(fhome / "signals" / "followups.json", {
        "schema": 1,
        "checks": [{
            "id": "fup-delta-v3",
            "game": "delta",
            "version": 3,
            "sha256": "deadbeef",
            "published_at": "2026-12-16T00:00:00+00:00",
            "due_at": "2026-12-16T01:00:00+00:00",
            "status": "pending",
        }],
    })

    env = {
        "FACTORY_HOME": str(fhome),
        "FACTORY_GAMES": str(games_path),
        "OPENRO_PANEL_HOME": str(pdir),
        "GAME_RUN_HOME": str(rhome),
        "OPENRO_DIGEST_BIN": str(stub),
    }

    res = _cli("digests", **env)
    assert res.returncode == 0, res.stderr

    shortlist = fhome / "signals" / "daily-shortlist.md"
    assert shortlist.is_file()
    md = shortlist.read_text(encoding="utf-8")
    assert "# Daily Top-3 Morning Shortlist" in md
    assert "## Top 3 Inbox Signals" in md
    assert "## Top Ideation Specs (delta)" in md
    assert "fup-delta-v3" in md
    assert "secret member line" not in md
    assert "secret member line" not in res.stdout + res.stderr

    assert (fhome / "wiki" / "delta.md").is_file()
    assert (fhome / "signals" / "inbox.json").is_file()

    summary_lines = [line for line in res.stdout.splitlines() if not line.startswith("wrote ")]
    assert len(summary_lines) == 3
    assert summary_lines[0].startswith("Shortlist:")
    assert summary_lines[1].startswith("Top 3 signals:")
    assert summary_lines[2].startswith("Top ideation (delta):")


def test_digests_nonfatal_when_shortlist_substeps_fail(tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT / "scripts"))
    import argparse
    import factory
    import factory_ideate
    import factory_signals

    fhome = tmp_path / "factory"
    games_path = tmp_path / "games.json"
    game_dir = tmp_path / "eps"
    (game_dir / "src").mkdir(parents=True)
    _write_json(games_path, {"eps": {"dir": str(game_dir), "active": True}})

    monkeypatch.setattr(factory, "HOME", fhome)
    monkeypatch.setattr(factory, "GAMES_HOME", tmp_path / "scratch" / "openro-games")
    monkeypatch.setattr(factory, "GAMES_PATH", games_path)
    monkeypatch.setattr(factory, "write_digests", lambda: ([], []))
    monkeypatch.setattr(factory_signals, "scan_all", lambda **_: (_ for _ in ()).throw(RuntimeError("scan boom")))
    monkeypatch.setattr(factory_signals, "check_due_followups", lambda **_: (_ for _ in ()).throw(RuntimeError("fup boom")))
    monkeypatch.setattr(factory_signals, "build_player_wiki", lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("wiki boom")))
    monkeypatch.setattr(factory_ideate, "ideate_game", lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("ideate boom")))

    rc = factory.cmd_digests(argparse.Namespace())
    assert rc == 0
    assert (fhome / "signals" / "daily-shortlist.md").is_file()
