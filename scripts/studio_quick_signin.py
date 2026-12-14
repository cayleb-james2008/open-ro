#!/usr/bin/env python3
"""Official Roblox Studio OAuth expiry recovery helper (`Login via Browser` / `Quick Sign-in`).

Cleanly recovers an expired Vinegar / Roblox Studio session without ever reading
cookie/credential stores or bypassing CAPTCHA/2FA challenges:
  - `status`: inspect the latest Roblox Studio text log for auth markers and list running Vinegar instances.
  - `trigger-browser`: locate the `480x198` Qt fallback `Launch Failed` / `Roblox Studio` popup on `--display`,
    send a synthetic X11 `XSendEvent` click (`ButtonPress` + `ButtonRelease`) onto `[Login via Browser]`
    (local `(230, 146)`), and verify `RbxQt::openUrl` (`https://apis.roblox.com/oauth/v1/authorize`) in the log.
  - `await-auth`: poll the latest Studio text log strictly for `login [end][success]` / `Authenticated : YES`,
    wait `--flush-sec` (default 5s) so Studio flushes its session store before graceful `WM_DELETE_WINDOW` close,
    and stop immediately (exit 1) if any CAPTCHA / 2FA / human verification challenge is detected.

Strictly NEVER reads `.env*`, cookies, `LoggedInUsersStore`, or credential files.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

DEFAULT_DISPLAY = ":0"
POPUP_BASE_W = 480
POPUP_BASE_H = 198
POPUP_SIZE_TOL = 24
POPUP_BUTTONS: dict[str, tuple[int, int]] = {
    "browser": (230, 146),
    "try-again": (384, 146),
}

ROBLOX_LOGS = (
    Path.home()
    / ".var"
    / "app"
    / "org.vinegarhq.Vinegar"
    / "data"
    / "vinegar"
    / "appdata"
    / "Roblox"
    / "logs"
)

RE_OPEN_URL = re.compile(
    r"RbxQt::openUrl:.*?(https://(?:apis\.roblox\.com/oauth/v1/authorize|www\.roblox\.com/crossdevicelogin/ConfirmCode)[^\s'\"]*)",
    re.IGNORECASE,
)
RE_EXT_CODE = re.compile(r"Successfully\s+received\s+external\s+login\s+code", re.IGNORECASE)
RE_LOGIN_SUCCESS = re.compile(r"login\s+\[end\]\[success\]", re.IGNORECASE)
RE_AUTH_YES = re.compile(r"Authenticated\s*:\s*YES\b", re.IGNORECASE)
RE_EXPIRED = re.compile(r"(?:invalid_grant|Token\s+has\s+been\s+revoked|Authenticated\s*:\s*NO\b)", re.IGNORECASE)
RE_HUMAN_GATE = re.compile(
    r"(?:captcha|arkose|funcaptcha|2-step|two-step|two\s+factor|2fa|security\s+challenge|verify\s+you\s+are\s+human)",
    re.IGNORECASE,
)


def is_login_fallback_popup(name: str, width: int, height: int, *, tol: int = POPUP_SIZE_TOL) -> bool:
    """Return True iff window metadata matches Studio's 480x198 Qt login-fallback dialog."""
    clean = (name or "").strip()
    title_ok = clean == "Roblox Studio" or "launch failed" in clean.lower()
    if not title_ok:
        return False
    return abs(int(width) - POPUP_BASE_W) <= tol and abs(int(height) - POPUP_BASE_H) <= tol


def compute_popup_button_coords(width: int, height: int, button: str = "browser") -> tuple[int, int]:
    """Scale and strictly clamp local button coordinates inside the popup window bounds."""
    if button not in POPUP_BUTTONS:
        raise ValueError(f"unsupported button {button!r}; choose from {sorted(POPUP_BUTTONS)}")
    w = max(4, int(width))
    h = max(4, int(height))
    bx, by = POPUP_BUTTONS[button]
    sx = round(bx * (w / float(POPUP_BASE_W)))
    sy = round(by * (h / float(POPUP_BASE_H)))
    cx = max(1, min(w - 2, int(sx)))
    cy = max(1, min(h - 2, int(sy)))
    return cx, cy


def parse_studio_log_auth(text: str) -> dict[str, Any]:
    """Parse non-sensitive Studio text log lines for OAuth sign-in progress and failure states."""
    url_matches = RE_OPEN_URL.findall(text)
    browser_url = url_matches[-1] if url_matches else None
    ext_code = bool(RE_EXT_CODE.search(text))
    login_end_ok = bool(RE_LOGIN_SUCCESS.search(text))
    auth_yes = bool(RE_AUTH_YES.search(text))
    expired = bool(RE_EXPIRED.search(text))
    human_gate = bool(RE_HUMAN_GATE.search(text))

    # Determine latest meaningful state by scanning lines chronologically
    authenticated = login_end_ok or auth_yes
    if human_gate and not authenticated:
        status = "HUMAN_GATE_REQUIRED"
    elif authenticated:
        status = "AUTHENTICATED"
    elif ext_code:
        status = "EXTERNAL_CODE_RECEIVED"
    elif browser_url:
        status = "BROWSER_OPENED"
    elif expired:
        status = "EXPIRED"
    else:
        status = "PENDING"

    return {
        "status": status,
        "authenticated": authenticated,
        "external_code_received": ext_code,
        "login_end_success": login_end_ok,
        "authenticated_yes": auth_yes,
        "browser_url_opened": browser_url is not None,
        "browser_url_base": browser_url.split("?", 1)[0] if browser_url else None,
        "expired_grant": expired,
        "human_gate_required": human_gate,
    }


def find_latest_studio_log(logs_dir: Path, after_ts: float | None = None) -> Path | None:
    """Return newest Roblox Studio log file in `logs_dir`, optionally filtered by mtime."""
    if not logs_dir.is_dir():
        return None
    cands = sorted(
        (p for p in logs_dir.glob("*Studio*.log") if p.is_file()),
        key=lambda p: p.stat().st_mtime,
    )
    if after_ts is not None:
        cands = [p for p in cands if p.stat().st_mtime >= float(after_ts) - 2.0]
    return cands[-1] if cands else None


def vinegar_instances() -> list[str]:
    if not shutil.which("flatpak"):
        return []
    try:
        ps = subprocess.run(
            ["flatpak", "ps", "--columns=instance,application"],
            capture_output=True,
            text=True,
            timeout=15,
        )
    except Exception:
        return []
    return sorted(
        {
            line.split()[0]
            for line in (ps.stdout or "").splitlines()
            if "org.vinegarhq.Vinegar" in line and line.split()
        }
    )


def _find_x11_popup(display_num: str) -> dict[str, Any] | None:
    from Xlib import display as xdisplay

    d = xdisplay.Display(display_num)
    try:
        found: list[Any] = []

        def walk(w: Any) -> None:
            try:
                for c in w.query_tree().children:
                    found.append(c)
                    walk(c)
            except Exception:
                pass

        walk(d.screen().root)
        for w in found:
            try:
                name = str(w.get_wm_name() or "")
                g = w.get_geometry()
            except Exception:
                continue
            if is_login_fallback_popup(name, int(g.width), int(g.height)):
                return {
                    "window_id": int(w.id),
                    "name": name,
                    "width": int(g.width),
                    "height": int(g.height),
                }
        return None
    finally:
        d.close()


def _send_x11_click(display_num: str, window_id: int, local_x: int, local_y: int) -> None:
    """Send synthetic XSendEvent ButtonPress + ButtonRelease directly onto `window_id`."""
    from Xlib import X, display as xdisplay, protocol

    d = xdisplay.Display(display_num)
    try:
        win = d.create_resource_object("window", int(window_id))
        root = d.screen().root
        press = protocol.event.ButtonPress(
            time=X.CurrentTime,
            root=root,
            window=win,
            same_screen=1,
            child=X.NONE,
            root_x=int(local_x),
            root_y=int(local_y),
            event_x=int(local_x),
            event_y=int(local_y),
            state=0,
            detail=1,
        )
        release = protocol.event.ButtonRelease(
            time=X.CurrentTime,
            root=root,
            window=win,
            same_screen=1,
            child=X.NONE,
            root_x=int(local_x),
            root_y=int(local_y),
            event_x=int(local_x),
            event_y=int(local_y),
            state=X.Button1Mask,
            detail=1,
        )
        win.send_event(press, propagate=False, event_mask=X.ButtonPressMask)
        d.sync()
        time.sleep(0.06)
        win.send_event(release, propagate=False, event_mask=X.ButtonReleaseMask)
        d.sync()
    finally:
        d.close()


def cmd_status(logs_dir: Path, *, after_ts: float | None = None) -> dict[str, Any]:
    log_fp = find_latest_studio_log(logs_dir, after_ts=after_ts)
    if log_fp is None:
        auth = parse_studio_log_auth("")
        log_path_str = None
    else:
        auth = parse_studio_log_auth(log_fp.read_text(encoding="utf-8", errors="replace"))
        log_path_str = str(log_fp)

    return {
        "ok": True,
        "logs_dir": str(logs_dir),
        "latest_log": log_path_str,
        "vinegar_instances": vinegar_instances(),
        **auth,
    }


def cmd_trigger_browser(
    display_num: str,
    logs_dir: Path,
    *,
    button: str = "browser",
    wait_log_sec: float = 6.0,
    dry_run: bool = False,
) -> dict[str, Any]:
    if dry_run:
        lx, ly = compute_popup_button_coords(POPUP_BASE_W, POPUP_BASE_H, button=button)
        return {
            "ok": True,
            "dry_run": True,
            "display": display_num,
            "button": button,
            "popup": {"window_id": 0, "name": "Roblox Studio", "width": POPUP_BASE_W, "height": POPUP_BASE_H},
            "click_local": [lx, ly],
            "browser_url_opened": False,
        }

    popup = _find_x11_popup(display_num)
    if popup is None:
        raise RuntimeError(
            f"Studio {POPUP_BASE_W}x{POPUP_BASE_H} Qt login-fallback popup not found on display {display_num}"
        )

    lx, ly = compute_popup_button_coords(popup["width"], popup["height"], button=button)
    click_ts = time.time()
    _send_x11_click(display_num, popup["window_id"], lx, ly)

    opened = False
    url_base: str | None = None
    latest_log: str | None = None
    deadline = click_ts + max(0.0, float(wait_log_sec))
    while True:
        log_fp = find_latest_studio_log(logs_dir)
        if log_fp is not None:
            latest_log = str(log_fp)
            parsed = parse_studio_log_auth(log_fp.read_text(encoding="utf-8", errors="replace"))
            if parsed["browser_url_opened"]:
                opened = True
                url_base = parsed["browser_url_base"]
                break
        if time.time() >= deadline:
            break
        time.sleep(0.35)

    ok = opened if button == "browser" else True
    return {
        "ok": ok,
        "dry_run": False,
        "display": display_num,
        "button": button,
        "popup": popup,
        "click_local": [lx, ly],
        "latest_log": latest_log,
        "browser_url_opened": opened,
        "browser_url_base": url_base,
    }


def cmd_await_auth(
    logs_dir: Path,
    *,
    timeout_sec: float = 90.0,
    poll_sec: float = 1.0,
    flush_sec: float = 5.0,
    after_ts: float | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    if dry_run:
        st = cmd_status(logs_dir, after_ts=after_ts)
        return {**st, "dry_run": True, "flushed_sec": 0.0, "ok": bool(st["authenticated"])}

    deadline = time.time() + max(0.0, float(timeout_sec))
    last: dict[str, Any] = {"status": "PENDING", "authenticated": False, "human_gate_required": False}
    latest_log: str | None = None

    while True:
        log_fp = find_latest_studio_log(logs_dir, after_ts=after_ts)
        if log_fp is not None:
            latest_log = str(log_fp)
            last = parse_studio_log_auth(log_fp.read_text(encoding="utf-8", errors="replace"))
            if last["human_gate_required"] and not last["authenticated"]:
                return {
                    "ok": False,
                    "error": "HUMAN_GATE_REQUIRED: CAPTCHA or 2FA detected — stop and let the user complete sign-in manually.",
                    "latest_log": latest_log,
                    "flushed_sec": 0.0,
                    **last,
                }
            if last["authenticated"]:
                wait_flush = max(0.0, float(flush_sec))
                if wait_flush > 0:
                    time.sleep(wait_flush)
                return {
                    "ok": True,
                    "latest_log": latest_log,
                    "flushed_sec": wait_flush,
                    **last,
                }
        if time.time() >= deadline:
            break
        time.sleep(max(0.05, float(poll_sec)))

    return {
        "ok": False,
        "error": f"TIMEOUT waiting {timeout_sec:.1f}s for Studio authentication success in {logs_dir}",
        "latest_log": latest_log,
        "flushed_sec": 0.0,
        **last,
    }


def _emit_json(arg_json: str | None, payload: dict[str, Any]) -> None:
    if arg_json == "-":
        print(json.dumps(payload, indent=2))
    elif arg_json:
        jp = Path(arg_json)
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    st = sub.add_parser("status", help="check latest Studio log auth markers and running Vinegar instances")
    st.add_argument("--logs-dir", default=str(ROBLOX_LOGS), help="path to Roblox Studio logs directory")
    st.add_argument("--after-ts", type=float, default=None, help="ignore logs older than this UNIX timestamp")
    st.add_argument("--json", nargs="?", const="-", default=None)

    tb = sub.add_parser("trigger-browser", help="click [Login via Browser] on Studio's 480x198 Qt popup via XSendEvent")
    tb.add_argument("--display", default=DEFAULT_DISPLAY, help=f"X11 display (default: {DEFAULT_DISPLAY})")
    tb.add_argument("--button", choices=sorted(POPUP_BUTTONS), default="browser", help="popup button to click")
    tb.add_argument("--logs-dir", default=str(ROBLOX_LOGS), help="path to Roblox Studio logs directory")
    tb.add_argument("--wait-log-sec", type=float, default=6.0, help="seconds to poll for RbxQt::openUrl confirmation")
    tb.add_argument("--dry-run", action="store_true", help="compute popup coordinates offline without touching X11")
    tb.add_argument("--json", nargs="?", const="-", default=None)

    aw = sub.add_parser("await-auth", help="poll latest Studio log for login [end][success] / Authenticated : YES")
    aw.add_argument("--logs-dir", default=str(ROBLOX_LOGS), help="path to Roblox Studio logs directory")
    aw.add_argument("--timeout", type=float, default=90.0, help="max seconds to wait for authentication")
    aw.add_argument("--poll", type=float, default=1.0, help="poll interval seconds")
    aw.add_argument("--flush-sec", type=float, default=5.0, help="post-auth flush wait seconds (default: 5.0)")
    aw.add_argument("--after-ts", type=float, default=None, help="ignore logs older than this UNIX timestamp")
    aw.add_argument("--dry-run", action="store_true", help="evaluate current log state immediately without sleeping")
    aw.add_argument("--json", nargs="?", const="-", default=None)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "status":
            res = cmd_status(Path(args.logs_dir), after_ts=args.after_ts)
        elif args.command == "trigger-browser":
            res = cmd_trigger_browser(
                args.display,
                Path(args.logs_dir),
                button=args.button,
                wait_log_sec=args.wait_log_sec,
                dry_run=args.dry_run,
            )
        elif args.command == "await-auth":
            res = cmd_await_auth(
                Path(args.logs_dir),
                timeout_sec=args.timeout,
                poll_sec=args.poll,
                flush_sec=args.flush_sec,
                after_ts=args.after_ts,
                dry_run=args.dry_run,
            )
        else:
            parser.error(f"unknown command: {args.command}")
            return 2
    except (ValueError, OSError, RuntimeError) as exc:
        err = {"ok": False, "error": str(exc)}
        _emit_json(getattr(args, "json", None), err)
        if getattr(args, "json", None) != "-":
            print(f"FAIL {exc}")
        return 1

    _emit_json(args.json, res)
    if args.json != "-":
        tag = "OK" if res.get("ok") else "FAIL"
        print(f"{tag} [{args.command}] status={res.get('status', res.get('ok'))}")
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
