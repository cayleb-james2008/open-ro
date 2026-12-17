"""Tests for Proactive Roblox Game & Feature Ideator (factory_ideate.py)."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import factory_ideate as fi  # noqa: E402
import factory_signals as fs  # noqa: E402


def _write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _seed_game(tmp_path: Path):
    fhome = tmp_path / "factory"
    repo = tmp_path / "my-game"
    (repo / "src" / "ServerScriptService").mkdir(parents=True)
    (repo / "src" / "ServerScriptService" / "ShopPassService.server.luau").write_text("return {}", encoding="utf-8")
    (repo / "src" / "ServerScriptService" / "CoreLoop.server.luau").write_text("return {}", encoding="utf-8")
    (repo / "src" / "StarterPlayerScripts").mkdir(parents=True)
    (repo / "src" / "StarterPlayerScripts" / "HudUI.client.luau").write_text("return {}", encoding="utf-8")
    games_path = tmp_path / "games.json"
    _write_json(games_path, {"my-game": {"dir": str(repo), "active": True}})

    _write_json(fhome / "metrics" / "my-game" / "1-2026-12-10-2026-12-15.json", {
        "game": "my-game", "version": 1, "source": "Creator Hub",
        "start": "2026-12-10", "end": "2026-12-15",
        "impressions": 2000, "clicks": 30, "first_minute_exit_pct": 42.0,
        "funnel": [["joined", 100], ["first_win", 40]],
    })
    fs.save_inbox({
        "schema": 1, "updated_at": "2026-12-17T10:00:00+00:00",
        "signals": [{
            "id": "sig-dead1", "game": "my-game", "area": "ui", "kind": "dead_button",
            "severity": "blocker", "title": "Snipe confirm button unresponsive",
            "summary": "Players tapped twice with black screen", "occurrences": 3, "status": "open",
            "sources": ["player_panel"], "tags": ["dead_button"],
        }],
    }, fhome)
    rtree = tmp_path / "radar"
    (rtree / "playbook" / "radar").mkdir(parents=True)
    (rtree / "playbook" / "radar" / "backlog.md").write_text("- [ ] 2026-12-16 Use UIBlur on shop modals.\n", encoding="utf-8")
    return fhome, games_path, rtree


def test_ideate_game_synthesizes_three_enriched_nlspecs(tmp_path):
    fhome, games_path, rtree = _seed_game(tmp_path)
    res = fi.ideate_game("my-game", offline=True, home=fhome, games_path=games_path, radar_tree=rtree)

    assert res["mode"] == "offline"
    assert res["game"] == "my-game"
    assert Path(res["context"]["wiki_path"]).is_file()
    specs = res["specs"]
    assert [s["slot"] for s in specs] == ["core_loop", "monetization_flex", "polish_feel"]

    for sp in specs:
        assert sp["nlspec"]
        assert sp["target_luau_modules"]
        assert any(m.startswith("src/") for m in sp["target_luau_modules"])
        assert sp["holdout_acceptance_criteria"]
        assert sp["post_release_metric_check"]
        assert sp["critic_pass"]["verdict"]
        assert all(axis in sp["scores"] for axis in fi.AXES)
        assert 2 <= len(sp["tickets"]) <= 4
        assert set(sp["review_axes"]) == {"spec_checks", "standards_checks"}
        assert set(sp["merge_danger"]) >= {"door_type", "blast_radius", "review_depth"}

    # Monetization slot touches Robux/pass -> auto-marked 1-way + large -> adversarial
    monet = next(s for s in specs if s["slot"] == "monetization_flex")
    assert monet["merge_danger"]["door_type"] == "1-way"
    assert monet["merge_danger"]["blast_radius"] == "large"
    assert monet["merge_danger"]["review_depth"] == "adversarial"


def test_ideate_challenge_returns_blind_spots_and_three_mutations(tmp_path):
    fhome, games_path, rtree = _seed_game(tmp_path)
    res = fi.ideate_challenge("Players collect anime pets and trade them", game="my-game", offline=True,
                              home=fhome, games_path=games_path, radar_tree=rtree)

    assert res["mode"] == "offline"
    assert res["blind_spots"]
    assert [m["mutation_type"] for m in res["mutations"]] == [
        "tighter_core_loop",
        "viral_monetization_twist",
        "fastest_high_leverage_cut",
    ]
    for mut in res["mutations"]:
        assert all(axis in mut["scores"] for axis in fi.AXES)
        assert 2 <= len(mut["tickets"]) <= 4
        assert "spec_checks" in mut["review_axes"] and "standards_checks" in mut["review_axes"]
        assert mut["merge_danger"]["review_depth"] in ("fast", "standard", "adversarial")


def test_ideate_next_game_avoids_existing_slugs_and_is_scaffold_ready(tmp_path):
    fhome = tmp_path / "factory"
    games_path = tmp_path / "games.json"
    _write_json(games_path, {"fuse-or-bust": {"dir": str(tmp_path / "fob"), "active": True}})
    rtree = tmp_path / "radar"
    (rtree / "playbook" / "radar").mkdir(parents=True)
    (rtree / "playbook" / "radar" / "backlog.md").write_text("- [ ] 2026-12-16 Co-op reserved server joins.\n", encoding="utf-8")

    res = fi.ideate_next_game(offline=True, home=fhome, games_path=games_path, radar_tree=rtree)
    assert len(res["proposals"]) == 3
    slugs = [p["slug"] for p in res["proposals"]]
    assert "fuse-or-bust" not in slugs
    for p in res["proposals"]:
        assert "factory.py scaffold" in p["scaffold_command"]
        assert p["merge_danger"]["door_type"] == "1-way"
        assert p["tickets"]
        assert p["review_axes"]["standards_checks"]


def test_ideate_live_uses_proposer_and_critic_models_with_fallback(tmp_path):
    fhome, games_path, rtree = _seed_game(tmp_path)
    seen_models: list[str] = []

    def fake_ask(model, image, prompt):
        seen_models.append(model)
        assert image is None
        if model == fi.PROPOSER_MODEL:
            return {"items": [{"title": "Live Proposer Title", "nlspec": "Live NLSpec with ProcessReceipt and GamePass checks."}]}
        if model == fi.CRITIC_MODEL:
            return {"reviews": [{
                "verdict": "hardened",
                "blind_spots": ["Receipt race condition"],
                "hardened_constraints": ["Idempotent DataStore key"],
                "scores": {"d1_retention_lift": 9, "arpu_monetization_lift": 9, "viral_discoverability": 8,
                           "build_speed_leverage": 8, "verifiability": 9},
            }]}
        return None

    live = fi.ideate_game("my-game", offline=False, home=fhome, games_path=games_path, radar_tree=rtree, ask_fn=fake_ask)
    assert live["mode"] == "live"
    assert seen_models == [fi.PROPOSER_MODEL, fi.CRITIC_MODEL]
    assert live["specs"][0]["title"] == "Live Proposer Title"
    assert live["specs"][0]["critic_pass"]["model"] == fi.CRITIC_MODEL
    assert live["specs"][0]["merge_danger"]["door_type"] == "1-way"

    # Graceful fallback when live calls return None
    fallback = fi.ideate_game("my-game", offline=False, home=fhome, games_path=games_path, radar_tree=rtree,
                              ask_fn=lambda *_: None)
    assert fallback["mode"] == "live_fallback_offline"
    assert len(fallback["specs"]) == 3
