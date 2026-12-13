"""Tests for scripts/discord_server_provision.py."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import discord_server_provision as dsp


def _valid_blueprint() -> dict:
    return {
        "game_name": "Seal an Anime",
        "server_name": "Seal an Anime Community",
        "guild_id": None,
        "bot": {"name": "SealBot", "status": "not connected"},
        "permanent_invite": {
            "url": "NEEDS-OWNER",
            "max_age": 0,
            "max_uses": 0,
            "expires_at": None,
            "is_permanent": True,
        },
        "categories": [
            {
                "name": "INFO",
                "channels": [
                    {"name": "welcome", "type": "text", "read_only": True, "topic": "Start here"},
                    {"name": "rules", "type": "text", "read_only": True, "topic": "Community rules"},
                    {"name": "faq", "type": "text", "read_only": True, "topic": "Common questions"},
                    {"name": "announcements", "type": "announcement", "read_only": True, "topic": "Launch & updates"},
                    {"name": "codes", "type": "text", "read_only": True, "topic": "Active reward codes"},
                ],
            },
            {
                "name": "COMMUNITY",
                "channels": [
                    {"name": "general", "type": "text", "topic": "Chat about seals & heroes"},
                    {"name": "bug-reports", "type": "forum", "topic": "Report bugs"},
                ],
            },
        ],
        "roles": [
            {"name": "Update Pings", "opt_in": True, "is_ping_role": True},
            {"name": "Code Pings", "opt_in": True, "is_ping_role": True},
            {"name": "Event Pings", "opt_in": True, "is_ping_role": True},
        ],
        "posts": {
            "welcome": {"channel": "welcome", "title": "Welcome to Seal an Anime", "body": "Grab your opt-in ping roles!"},
            "rules": {"channel": "rules", "title": "Server Rules", "body": "Be respectful and follow Roblox ToS."},
            "faq": {"channel": "faq", "title": "FAQ", "body": "Throw seal cubes in the canyon and build your squad."},
            "codes": {"channel": "codes", "title": "Launch Codes", "body": "Redeem LAUNCH500 in-game!"},
            "launch": {
                "channel": "announcements",
                "title": "Launch Day",
                "body": "We are live! Tagging <@&Update Pings> for day-1 rewards.",
                "ping_role": "Update Pings",
            },
        },
    }


def test_dry_run_valid_blueprint_passes_and_renders_state(tmp_path: Path, capsys) -> None:
    bp = tmp_path / "discord-server-blueprint.json"
    bp.write_text(json.dumps(_valid_blueprint(), indent=2), encoding="utf-8")
    state_md = tmp_path / "seal-an-anime.md"

    rc = dsp.main([
        "--dry-run",
        "--blueprint", str(bp),
        "--state-out", str(state_md),
        "--json",
    ])
    assert rc == 0
    rep = json.loads(capsys.readouterr().out)
    assert rep["ok"] is True
    assert rep["channel_count"] == 7
    assert rep["matched_post_kinds"] == ["codes", "faq", "launch", "rules", "welcome"]

    md = state_md.read_text(encoding="utf-8")
    assert "type: state" in md
    assert "## Discord Mapping" in md
    assert "`#announcements`" in md
    assert "Update Pings" in md


def test_duplicate_channel_names_fail(tmp_path: Path, capsys) -> None:
    data = _valid_blueprint()
    data["categories"][1]["channels"].append({"name": "codes", "type": "text"})
    bp = tmp_path / "dup.json"
    bp.write_text(json.dumps(data), encoding="utf-8")

    rc = dsp.main(["--dry-run", "--blueprint", str(bp), "--json"])
    assert rc == 1
    rep = json.loads(capsys.readouterr().out)
    assert any("duplicate channel name #codes" in p for p in rep["problems"])


def test_mass_pings_and_widget_invite_and_missing_posts_fail(tmp_path: Path, capsys) -> None:
    data = _valid_blueprint()
    data["posts"]["launch"]["body"] = "Hey @everyone we launched!"
    data["permanent_invite"] = {"url": "https://discord.gg/abc123", "max_age": 86400, "is_widget": True}
    del data["posts"]["faq"]
    bp = tmp_path / "bad.json"
    bp.write_text(json.dumps(data), encoding="utf-8")

    rc = dsp.main(["--dry-run", "--blueprint", str(bp), "--json"])
    assert rc == 1
    rep = json.loads(capsys.readouterr().out)
    probs = "\n".join(rep["problems"])
    assert "FORBIDDEN_MASS_PING" in probs
    assert "widget invites" in probs or "max_age" in probs
    assert "missing required seed post(s): faq" in probs


def test_apply_fails_closed_when_token_env_unset(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.delenv("TEST_OPENRO_DISCORD_TOKEN", raising=False)
    data = _valid_blueprint()
    data["guild_id"] = "1580263055445590108"
    bp = tmp_path / "bp.json"
    bp.write_text(json.dumps(data), encoding="utf-8")

    rc = dsp.main([
        "--apply",
        "--blueprint", str(bp),
        "--token-env", "TEST_OPENRO_DISCORD_TOKEN",
        "--json",
    ])
    assert rc == 1
    out_raw = capsys.readouterr().out
    rep = json.loads(out_raw)
    assert any("TOKEN_ENV_UNSET" in p for p in rep["problems"])


def test_apply_mocked_api_creates_missing_without_leaking_secret(tmp_path: Path, monkeypatch) -> None:
    secret = "SUPER_SECRET_BOT_TOKEN_VALUE_12345"
    monkeypatch.setenv("TEST_OPENRO_DISCORD_TOKEN", secret)
    data = _valid_blueprint()
    data["guild_id"] = "1580263055445590108"
    summary = dsp.validate_blueprint(data)
    assert summary["ok"] is True

    calls: list[tuple[str, str]] = []

    def fake_api(method: str, endpoint: str, token: str, payload=None):
        assert token == secret
        calls.append((method, endpoint))
        if method == "GET" and endpoint.endswith("/roles"):
            return [{"name": "Update Pings"}]
        if method == "GET" and endpoint.endswith("/channels"):
            return []
        if method == "POST" and endpoint.endswith("/channels") and payload.get("type") == 4:
            return {"id": "999999999999999999"}
        return {"id": "111111111111111111"}

    res = dsp.apply_blueprint(summary, token_env="TEST_OPENRO_DISCORD_TOKEN", api_call=fake_api)
    assert res["applied"] is True
    assert "Code Pings" in res["created_roles"]
    assert "Update Pings" not in res["created_roles"]
    assert len(res["created_categories"]) == 2
    assert len(res["created_channels"]) == 7
    assert secret not in json.dumps(res)
