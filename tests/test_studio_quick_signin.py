"""Unit tests for scripts/studio_quick_signin.py (strictly offline, zero X11/Studio/cookies)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import studio_quick_signin as sqs  # noqa: E402


def test_popup_window_geometry_matching_and_coordinate_clamping() -> None:
    # Exact 480x198 fallback dialog matches
    assert sqs.is_login_fallback_popup("Roblox Studio", 480, 198) is True
    assert sqs.is_login_fallback_popup("Launch Failed", 484, 204) is True
    # Full Studio editor window NEVER matches
    assert sqs.is_login_fallback_popup("MyPlace - Roblox Studio", 1920, 1080) is False
    assert sqs.is_login_fallback_popup("Roblox Studio", 1280, 720) is False
    # Unrelated dialog of similar size NEVER matches
    assert sqs.is_login_fallback_popup("Settings", 480, 198) is False

    # Button scaling & strict clamping
    assert sqs.compute_popup_button_coords(480, 198, "browser") == (230, 146)
    assert sqs.compute_popup_button_coords(480, 198, "try-again") == (384, 146)
    cx, cy = sqs.compute_popup_button_coords(10, 10, "try-again")
    assert 1 <= cx <= 8 and 1 <= cy <= 8


def test_studio_log_auth_parsing_success_expired_browser_and_human_gate() -> None:
    expired_log = "2026-12-13T18:03:00Z [FLog::Studio] OAuth refresh failed: invalid_grant: Token has been revoked\n"
    p_exp = sqs.parse_studio_log_auth(expired_log)
    assert p_exp["status"] == "EXPIRED"
    assert p_exp["authenticated"] is False
    assert p_exp["expired_grant"] is True

    browser_log = (
        expired_log
        + "2026-12-13T18:04:10Z [FLog::Output] RbxQt::openUrl: User opened an external link "
        "'https://apis.roblox.com/oauth/v1/authorize?client_id=abc&state=xyz'\n"
    )
    p_br = sqs.parse_studio_log_auth(browser_log)
    assert p_br["status"] == "BROWSER_OPENED"
    assert p_br["browser_url_opened"] is True
    # Query parameters (PKCE/state) are stripped from reported base URL
    assert p_br["browser_url_base"] == "https://apis.roblox.com/oauth/v1/authorize"
    assert "state=" not in (p_br["browser_url_base"] or "")

    success_log = (
        browser_log
        + "2026-12-13T18:04:22Z [FLog::Studio] Successfully received external login code\n"
        + "2026-12-13T18:04:24Z [FLog::Studio] login [end][success]\n"
        + "2026-12-13T18:04:25Z [FLog::Studio] Authenticated : YES\n"
    )
    p_ok = sqs.parse_studio_log_auth(success_log)
    assert p_ok["status"] == "AUTHENTICATED"
    assert p_ok["authenticated"] is True
    assert p_ok["external_code_received"] is True
    assert p_ok["login_end_success"] is True
    assert p_ok["authenticated_yes"] is True

    captcha_log = "2026-12-13T18:04:15Z [FLog::Auth] Arkose CAPTCHA security challenge required\n"
    p_cap = sqs.parse_studio_log_auth(captcha_log)
    assert p_cap["status"] == "HUMAN_GATE_REQUIRED"
    assert p_cap["human_gate_required"] is True
    assert p_cap["authenticated"] is False


def test_cli_status_trigger_dry_run_and_await_auth(tmp_path: Path, capsys, monkeypatch) -> None:
    monkeypatch.setattr(sqs, "vinegar_instances", lambda: [])
    logs_dir = tmp_path / "logs"
    logs_dir.mkdir()
    log_fp = logs_dir / "0.744_20261213_Studio_last.log"
    log_fp.write_text("invalid_grant: Token has been revoked\n", encoding="utf-8")

    # 1. status on expired log
    rc = sqs.main(["status", "--logs-dir", str(logs_dir), "--json"])
    assert rc == 0
    st = json.loads(capsys.readouterr().out)
    assert st["ok"] is True
    assert st["status"] == "EXPIRED"
    assert st["authenticated"] is False

    # 2. trigger-browser --dry-run (never touches X11)
    rc2 = sqs.main(["trigger-browser", "--display", ":0", "--logs-dir", str(logs_dir), "--dry-run", "--json"])
    assert rc2 == 0
    tb = json.loads(capsys.readouterr().out)
    assert tb["ok"] is True
    assert tb["dry_run"] is True
    assert tb["click_local"] == [230, 146]

    # 3. await-auth immediately stops on CAPTCHA / human gate
    log_fp.write_text("Arkose CAPTCHA challenge required\n", encoding="utf-8")
    rc3 = sqs.main(["await-auth", "--logs-dir", str(logs_dir), "--timeout", "1", "--poll", "0.05", "--flush-sec", "0", "--json"])
    assert rc3 == 1
    cap_out = json.loads(capsys.readouterr().out)
    assert cap_out["ok"] is False
    assert cap_out["status"] == "HUMAN_GATE_REQUIRED"

    # 4. await-auth succeeds cleanly when Studio log records login [end][success]
    log_fp.write_text(
        "Successfully received external login code\nlogin [end][success]\nAuthenticated : YES\n",
        encoding="utf-8",
    )
    rc4 = sqs.main(["await-auth", "--logs-dir", str(logs_dir), "--timeout", "2", "--poll", "0.05", "--flush-sec", "0", "--json"])
    assert rc4 == 0
    ok_out = json.loads(capsys.readouterr().out)
    assert ok_out["ok"] is True
    assert ok_out["authenticated"] is True
    assert ok_out["status"] == "AUTHENTICATED"
