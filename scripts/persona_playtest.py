#!/usr/bin/env python3
"""Live headless :99 synthetic player-persona playtest driver (Open-Ro).

Drives a blind, cold-play 15–20 minute Roblox Studio playtest session from a
grounded player persona profile (`playbook/personas/*.md`) using pure Python
`Xlib`/`XTest` + ImageMagick `import` (with `PIL.ImageGrab` fallback) + Pillow.
Zero `xdotool` or `scrot` dependency, and strictly keeps `CaptureDebugHotkeys`
OFF so personas play like real Roblox players with zero dev shortcuts.

Subcommands:
  start  --place <rbxlx> --persona <md> --out <dir> [--minutes 15] [--dry-run] [--json]
  look   --session <dir> [--dry-run] [--json]
  act    --session <dir> [--move w|a|s|d --sec F] [--jump] [--look-drag dx dy]
         [--click x01 y01] [--hover x01 y01] [--hold-key k --sec F] [--tap k]
         [--wait F] [--dry-run] [--json]
  note   --session <dir> --severity blocker|major|polish|delight
         --category ftue|animation|ui|map|character|feel|loop --text "..." [--frame step_NNN.png] [--json]
  audit  --session <dir> --check <id> --status pass|fail --frame <frame> --evidence "<observation>" [--json]
  report --session <dir> [--json]
  stop   --session <dir> [--dry-run] [--json]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

DEFAULT_DISPLAY = ":99"
DEFAULT_MINUTES = 15.0
SEVERITIES = ("blocker", "major", "polish", "delight")
SEVERITY_ORDER = {"blocker": 0, "major": 1, "polish": 2, "delight": 3}
CATEGORIES = ("ftue", "animation", "ui", "map", "character", "feel", "loop")
FORBIDDEN_DEBUG_KEYS = {"f8"}
AUDIT_STATUSES = ("pass", "fail")
MIN_AUDIT_FRAMES = 5
VISUAL_AUDIT_CHECKS: tuple[str, ...] = (
    "boot_hero_clarity",
    "walk_sprint_anatomy",
    "companion_follow_pace",
    "action_anim_grip",
    "pen_wander_sightline",
    "flight_pose_camera",
    "reveal_stage_backdrop",
    "phone_desktop_text_fit",
    "hud_collision_clean",
    "video_proof_smooth",
)

PASS_SCORE_BAR = 8.5
BLOCKER_SCORE_CAP = 5.0
MAJOR_SCORE_CAP = 8.4
RUBRIC_PILLARS: tuple[tuple[str, str, float, tuple[str, ...]], ...] = (
    ("ftue_sightline", "FTUE / Sightline", 2.5, ("ftue",)),
    ("core_loop_feel", "Core Loop / Feel", 2.5, ("loop", "feel")),
    ("vfx_animation", "VFX / Animation", 1.5, ("animation",)),
    ("ui_readability", "UI / Readability", 2.0, ("ui",)),
    ("map_characters", "Map / Characters", 1.5, ("map", "character")),
)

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

KEYSYMS: dict[str, int] = {
    "return": 0xFF0D,
    "enter": 0xFF0D,
    "escape": 0xFF1B,
    "esc": 0xFF1B,
    "tab": 0xFF09,
    "space": 0x20,
    "up": 0xFF52,
    "down": 0xFF54,
    "left": 0xFF51,
    "right": 0xFF53,
    "backspace": 0xFF08,
    "delete": 0xFFFF,
    "f5": 0xFFC2,
    "shift": 0xFFE1,
    "ctrl": 0xFFE3,
}

# Match player-visible Lua runtime errors only (no internal debug/source dumps)
LUA_ERROR_RE = re.compile(
    r"(?:Script\s+Error|attempt\s+to\s+\w+|is\s+not\s+a\s+valid\s+member|"
    r"infinite\s+yield\s+possible|stack\s+begin|error\s+in\s+script)",
    re.IGNORECASE,
)
SPOILER_STRIP_RE = re.compile(r"([A-Za-z0-9_.-]+\.luau?:\d+)", re.IGNORECASE)


def _load_font(size: int = 14, bold: bool = False) -> ImageFont.ImageFont:
    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]
    )
    for fp in candidates:
        if Path(fp).is_file():
            try:
                return ImageFont.truetype(fp, size)
            except OSError:
                pass
    return ImageFont.load_default()


def clamp_norm(val: float) -> float:
    """Clamp normalized viewport coordinate strictly into [0.0, 1.0]."""
    if math.isnan(val) or math.isinf(val):
        return 0.5
    return max(0.0, min(1.0, float(val)))


def norm_to_pixel(x01: float, y01: float, viewport_box: list[int]) -> tuple[int, int]:
    """Map clamped normalized [0, 1] coordinates into viewport pixel (x, y)."""
    vx0, vy0, vx1, vy1 = (int(v) for v in viewport_box)
    vw = max(1, vx1 - vx0 - 1)
    vh = max(1, vy1 - vy0 - 1)
    cx = clamp_norm(x01)
    cy = clamp_norm(y01)
    return vx0 + round(cx * vw), vy0 + round(cy * vh)


def parse_persona_meta(persona_path: Path) -> dict[str, Any]:
    """Extract frontmatter metadata and title from a persona Markdown file."""
    text = persona_path.read_text(encoding="utf-8", errors="replace")
    meta: dict[str, Any] = {"path": str(persona_path), "persona_id": persona_path.stem, "title": persona_path.stem}
    lines = text.splitlines()
    if lines and lines[0].strip() == "---":
        for line in lines[1:]:
            if line.strip() == "---":
                break
            m = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
            if m:
                meta[m.group(1)] = m.group(2).strip()
    for line in lines:
        if line.startswith("# "):
            meta["title"] = line[2:].strip()
            break
    return meta


def classify_phase(elapsed_min: float) -> str:
    if elapsed_min < 2.0:
        return "0-2m"
    if elapsed_min < 8.0:
        return "2-8m"
    return "8-20m"


def _private_env(display_num: str) -> dict[str, str]:
    env = os.environ.copy()
    env.pop("WAYLAND_DISPLAY", None)
    env["DISPLAY"] = display_num
    env["GDK_BACKEND"] = "x11"
    env.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    return env


def vinegar_instances() -> list[str]:
    if not shutil.which("flatpak"):
        return []
    try:
        ps = subprocess.run(
            ["flatpak", "ps", "--columns=instance,application"],
            capture_output=True,
            text=True,
            timeout=20,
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


def _xvfb_lock_path(display_num: str) -> Path:
    num = display_num.lstrip(":").split(".")[0]
    return Path(f"/tmp/.X{num}-lock")


def _xvfb_running(display_num: str) -> bool:
    lock = _xvfb_lock_path(display_num)
    if not lock.exists():
        return False
    try:
        os.kill(int(lock.read_text().strip()), 0)
        return True
    except (ValueError, ProcessLookupError):
        return False
    except PermissionError:
        return True


def _ensure_xvfb(display_num: str, run_dir: Path) -> int | None:
    if _xvfb_running(display_num):
        lock = _xvfb_lock_path(display_num)
        try:
            return int(lock.read_text().strip())
        except (OSError, ValueError):
            return None
    proc = subprocess.Popen(
        ["Xvfb", display_num, "-screen", "0", "1920x1080x24", "-ac"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    for _ in range(50):
        if _xvfb_running(display_num):
            break
        time.sleep(0.1)
    (run_dir / "xvfb.pid").write_text(f"{proc.pid}\n", encoding="utf-8")
    return int(proc.pid)


def _has_window_manager(display_num: str) -> bool:
    from Xlib import X, display

    d = display.Display(display_num)
    try:
        chk = d.screen().root.get_full_property(d.intern_atom("_NET_SUPPORTING_WM_CHECK"), X.AnyPropertyType)
        return chk is not None
    finally:
        d.close()


def _ensure_window_manager(display_num: str, run_dir: Path) -> int | None:
    if _has_window_manager(display_num):
        return None
    proc = subprocess.Popen(
        ["dbus-run-session", "--", "xfwm4", "--compositor=off"],
        env=_private_env(display_num),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    time.sleep(2.5)
    (run_dir / "xfwm4.pid").write_text(f"{proc.pid}\n", encoding="utf-8")
    return int(proc.pid)


def _find_studio_window(d: Any) -> Any | None:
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
        except Exception:
            continue
        if name.endswith("- Roblox Studio"):
            return w
    return None


def _winbox(w: Any) -> list[int]:
    x = y = 0
    c = w
    while c is not None:
        try:
            g = c.get_geometry()
            x += g.x
            y += g.y
            c = c.query_tree().parent
        except Exception:
            break
    g = w.get_geometry()
    return [int(x), int(y), int(x + g.width), int(y + g.height)]


def _detect_viewport_box(shot_path: Path) -> list[int]:
    with Image.open(shot_path) as opened:
        im = opened.convert("RGB")
        w, h = im.size
        arr = np.asarray(im)
    blue = (arr[:, :, 2] > 170) & (arr[:, :, 0] < 90) & (arr[:, :, 1] > 80) & (arr[:, :, 1] < 170)
    if h > 120:
        blue[:115, :] = False
    h_lines = np.where(blue.sum(axis=1) >= 300)[0]
    v_lines = np.where(blue.sum(axis=0) >= 200)[0]
    if len(h_lines) >= 2 and len(v_lines) >= 2:
        x0, x1 = int(v_lines.min()), int(v_lines.max())
        y0, y1 = int(h_lines.min()), int(h_lines.max())
        if x1 - x0 >= 300 and y1 - y0 >= 200:
            return [x0, y0, x1, y1]
    return [0, 0, w, h]


def _capture_x11_frame(display_num: str, out_png: Path, crop_box: list[int] | None = None) -> None:
    """Capture :99 screenshot via ImageMagick `import` with `PIL.ImageGrab` fallback."""
    out_png.parent.mkdir(parents=True, exist_ok=True)
    tmp_full = out_png.with_suffix(".full.png")
    used_import = False
    if shutil.which("import"):
        r = subprocess.run(
            ["import", "-window", "root", str(tmp_full)],
            env=_private_env(display_num),
            capture_output=True,
            text=True,
            timeout=25,
        )
        if r.returncode == 0 and tmp_full.is_file():
            used_import = True
    if not used_import:
        from PIL import ImageGrab

        ImageGrab.grab(xdisplay=display_num).convert("RGB").save(tmp_full, format="PNG")

    with Image.open(tmp_full) as opened:
        im = opened.convert("RGB")
        if crop_box and len(crop_box) == 4:
            x0, y0, x1, y1 = (int(v) for v in crop_box)
            x0, y0 = max(0, x0), max(0, y0)
            x1, y1 = min(im.width, x1), min(im.height, y1)
            if x1 > x0 and y1 > y0:
                im = im.crop((x0, y0, x1, y1))
        im.save(out_png, format="PNG")
    if tmp_full.exists():
        tmp_full.unlink()


def _render_dry_run_frame(out_png: Path, session: dict[str, Any], step_idx: int, action_note: str) -> None:
    """Generate a crisp synthetic 640x360 frame for offline `--dry-run` testing."""
    w, h = 640, 360
    im = Image.new("RGB", (w, h), (22, 28, 42))
    draw = ImageDraw.Draw(im)
    title_font = _load_font(16, bold=True)
    body_font = _load_font(12, bold=False)

    # Distinct shifting color accent per step so frames are visibly distinct
    hue_shift = (step_idx * 47) % 180
    draw.rectangle((0, 0, w, 46), fill=(32, 42, 66))
    draw.rectangle((0, 240, w, h), fill=(48 + hue_shift // 4, 132, 76))
    draw.rounded_rectangle(
        (24 + (step_idx * 17) % 180, 90, 220 + (step_idx * 17) % 180, 220),
        radius=10,
        fill=(64 + hue_shift, 120, 210),
        outline=(250, 212, 82),
        width=3,
    )
    draw.text((16, 14), f"DRY-RUN PLAYTEST | {session.get('persona_id')} | step_{step_idx:03d}", fill=(245, 248, 255), font=title_font)
    draw.text((16, 58), f"Place: {Path(session['place']).name} | DebugHotkeys=OFF", fill=(165, 215, 255), font=body_font)
    draw.text((16, 330), f"Last action: {action_note[:72]}", fill=(242, 244, 248), font=body_font)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    im.save(out_png, format="PNG")


def _keycode(d: Any, key_name: str) -> int:
    low = key_name.strip().lower()
    if low in KEYSYMS:
        return int(d.keysym_to_keycode(KEYSYMS[low]))
    if len(low) == 1:
        return int(d.keysym_to_keycode(ord(low)))
    raise ValueError(f"unsupported key name: {key_name!r}")


def _x11_exec_action(display_num: str, viewport_box: list[int], action: dict[str, Any]) -> None:
    """Execute one real X11/XTest action inside the Studio viewport."""
    from Xlib import X, display
    from Xlib.ext import xtest

    d = display.Display(display_num)
    try:
        if action.get("move"):
            kc = _keycode(d, action["move"])
            sec = max(0.05, min(15.0, float(action.get("sec", 1.0))))
            xtest.fake_input(d, X.KeyPress, kc)
            d.sync()
            time.sleep(sec)
            xtest.fake_input(d, X.KeyRelease, kc)
            d.sync()

        if action.get("jump"):
            kc = _keycode(d, "space")
            xtest.fake_input(d, X.KeyPress, kc)
            d.sync()
            time.sleep(0.08)
            xtest.fake_input(d, X.KeyRelease, kc)
            d.sync()

        if action.get("look_drag"):
            dx, dy = action["look_drag"]
            cx, cy = norm_to_pixel(0.5, 0.5, viewport_box)
            xtest.fake_input(d, X.MotionNotify, x=cx, y=cy)
            d.sync()
            time.sleep(0.08)
            xtest.fake_input(d, X.ButtonPress, 3)  # right-mouse orbit drag
            d.sync()
            steps = 12
            for i in range(1, steps + 1):
                tx = cx + round(dx * i / steps)
                ty = cy + round(dy * i / steps)
                xtest.fake_input(d, X.MotionNotify, x=tx, y=ty)
                d.sync()
                time.sleep(0.02)
            xtest.fake_input(d, X.ButtonRelease, 3)
            d.sync()

        if action.get("hover"):
            hx, hy = norm_to_pixel(action["hover"][0], action["hover"][1], viewport_box)
            xtest.fake_input(d, X.MotionNotify, x=hx, y=hy)
            d.sync()
            time.sleep(0.15)

        if action.get("click"):
            px, py = norm_to_pixel(action["click"][0], action["click"][1], viewport_box)
            xtest.fake_input(d, X.MotionNotify, x=px, y=py)
            d.sync()
            time.sleep(0.1)
            xtest.fake_input(d, X.ButtonPress, 1)
            d.sync()
            time.sleep(0.06)
            xtest.fake_input(d, X.ButtonRelease, 1)
            d.sync()

        if action.get("hold_key"):
            kc = _keycode(d, action["hold_key"])
            sec = max(0.05, min(15.0, float(action.get("sec", 0.5))))
            xtest.fake_input(d, X.KeyPress, kc)
            d.sync()
            time.sleep(sec)
            xtest.fake_input(d, X.KeyRelease, kc)
            d.sync()

        if action.get("tap"):
            kc = _keycode(d, action["tap"])
            xtest.fake_input(d, X.KeyPress, kc)
            d.sync()
            time.sleep(0.04)
            xtest.fake_input(d, X.KeyRelease, kc)
            d.sync()

        if action.get("wait"):
            time.sleep(max(0.0, min(30.0, float(action["wait"]))))
    finally:
        d.close()


def read_player_visible_lua_errors(after_ts: float, limit: int = 8) -> list[str]:
    """Return player-visible Lua error lines from the newest Studio log (redacting source paths)."""
    if not ROBLOX_LOGS.is_dir():
        return []
    cands = [p for p in ROBLOX_LOGS.glob("*Studio*last.log") if p.stat().st_mtime >= after_ts - 5.0]
    if not cands:
        return []
    newest = max(cands, key=lambda p: p.stat().st_mtime)
    errors: list[str] = []
    for line in newest.read_text(encoding="utf-8", errors="replace").splitlines():
        if LUA_ERROR_RE.search(line):
            clean = SPOILER_STRIP_RE.sub("<script>", line.strip())
            errors.append(clean[:200])
    return errors[-limit:]


def _load_session(session_dir: Path) -> dict[str, Any]:
    sp = session_dir / "session.json"
    if not sp.is_file():
        raise FileNotFoundError(f"session.json not found in {session_dir}")
    return json.loads(sp.read_text(encoding="utf-8"))


def _save_session(session_dir: Path, session: dict[str, Any]) -> None:
    (session_dir / "session.json").write_text(json.dumps(session, indent=2) + "\n", encoding="utf-8")


def _append_jsonl(path: Path, obj: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(obj) + "\n")


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def cmd_start(
    place: Path,
    persona: Path,
    out_dir: Path,
    *,
    minutes: float = DEFAULT_MINUTES,
    display_num: str = DEFAULT_DISPLAY,
    dry_run: bool = False,
) -> dict[str, Any]:
    if not place.is_file():
        raise FileNotFoundError(f"place file not found: {place}")
    if not persona.is_file():
        raise FileNotFoundError(f"persona profile not found: {persona}")

    out_dir.mkdir(parents=True, exist_ok=True)
    frames_dir = out_dir / "frames"
    run_dir = out_dir / "run"
    frames_dir.mkdir(parents=True, exist_ok=True)
    run_dir.mkdir(parents=True, exist_ok=True)

    pmeta = parse_persona_meta(persona)
    now_ts = time.time()
    step0 = frames_dir / "step_000.png"
    viewport_box = [0, 0, 1920, 1080]

    session: dict[str, Any] = {
        "session_id": f"{pmeta['persona_id']}-{int(now_ts)}",
        "place": str(place.resolve()),
        "persona": str(persona.resolve()),
        "persona_id": pmeta["persona_id"],
        "persona_title": pmeta["title"],
        "out_dir": str(out_dir.resolve()),
        "display": display_num,
        "target_minutes": float(minutes),
        "started_ts": now_ts,
        "started_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "capture_debug_hotkeys": False,
        "dry_run": bool(dry_run),
        "viewport_box": viewport_box,
        "step_count": 1,
        "latest_frame": "frames/step_000.png",
        "pids": {},
        "active": True,
    }

    if dry_run:
        _render_dry_run_frame(step0, session, 0, "start (Play Solo F5, CaptureDebugHotkeys=OFF)")
    else:
        before = set(vinegar_instances())
        xvfb_pid = _ensure_xvfb(display_num, run_dir)
        time.sleep(1.0)
        wm_pid = _ensure_window_manager(display_num, run_dir)
        cmd = [
            "flatpak",
            "run",
            "--nosocket=wayland",
            "--env=GDK_BACKEND=x11",
            f"--filesystem={place.parent.resolve()}",
            "org.vinegarhq.Vinegar",
            str(place.resolve()),
        ]
        proc = subprocess.Popen(
            cmd,
            env=_private_env(display_num),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        (run_dir / "vinegar-launcher.pid").write_text(f"{proc.pid}\n", encoding="utf-8")
        pids: dict[str, int] = {"vinegar_launcher": int(proc.pid)}
        if xvfb_pid is not None:
            pids["xvfb"] = xvfb_pid
        if wm_pid is not None:
            pids["xfwm4"] = wm_pid
        session["pids"] = pids

        deadline = time.time() + 90.0
        new_inst: set[str] = set()
        while time.time() < deadline:
            time.sleep(2.0)
            new_inst = set(vinegar_instances()) - before
            if new_inst:
                break
        if new_inst:
            inst_id = sorted(new_inst)[0]
            (run_dir / "our-instance.txt").write_text(inst_id + "\n", encoding="utf-8")
            session["vinegar_instance"] = inst_id

        # Wait for Roblox Studio window and start Play Solo via F5 (NEVER F8!)
        from Xlib import display as xdisplay

        win_deadline = time.time() + 60.0
        studio_w = None
        while time.time() < win_deadline:
            d = xdisplay.Display(display_num)
            try:
                studio_w = _find_studio_window(d)
                if studio_w is not None:
                    viewport_box = _winbox(studio_w)
                    break
            finally:
                d.close()
            time.sleep(1.5)

        _x11_exec_action(display_num, viewport_box, {"tap": "f5", "wait": 5.0})
        full_probe = frames_dir / "_probe_full.png"
        _capture_x11_frame(display_num, full_probe, None)
        viewport_box = _detect_viewport_box(full_probe)
        if full_probe.exists():
            full_probe.unlink()
        session["viewport_box"] = viewport_box
        _capture_x11_frame(display_num, step0, viewport_box)

    _save_session(out_dir, session)
    return {"ok": True, **session}


def cmd_look(session_dir: Path, *, dry_run: bool = False) -> dict[str, Any]:
    session = _load_session(session_dir)
    is_dry = dry_run or bool(session.get("dry_run"))
    idx = int(session.get("step_count", 0))
    rel_frame = f"frames/step_{idx:03d}.png"
    out_png = session_dir / rel_frame
    elapsed_min = round(max(0.0, (time.time() - float(session["started_ts"])) / 60.0), 2)

    if is_dry:
        _render_dry_run_frame(out_png, session, idx, f"look @ {elapsed_min:.2f}m")
        lua_errors: list[str] = []
    else:
        _capture_x11_frame(session["display"], out_png, session.get("viewport_box"))
        lua_errors = read_player_visible_lua_errors(float(session["started_ts"]))

    session["step_count"] = idx + 1
    session["latest_frame"] = rel_frame
    _save_session(session_dir, session)
    return {
        "ok": True,
        "session_dir": str(session_dir),
        "frame": rel_frame,
        "frame_path": str(out_png),
        "elapsed_min": elapsed_min,
        "phase": classify_phase(elapsed_min),
        "lua_errors": lua_errors,
    }


def cmd_act(
    session_dir: Path,
    *,
    move: str | None = None,
    sec: float = 1.0,
    jump: bool = False,
    look_drag: tuple[int, int] | None = None,
    click: tuple[float, float] | None = None,
    hover: tuple[float, float] | None = None,
    hold_key: str | None = None,
    tap: str | None = None,
    wait: float | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    session = _load_session(session_dir)
    is_dry = dry_run or bool(session.get("dry_run"))
    v_box = session.get("viewport_box") or [0, 0, 1920, 1080]

    for key_arg in (hold_key, tap):
        if key_arg and key_arg.strip().lower() in FORBIDDEN_DEBUG_KEYS:
            raise ValueError(f"debug hotkey {key_arg!r} is forbidden during blind persona playtests")

    action: dict[str, Any] = {}
    if move:
        action["move"] = move.lower()
        action["sec"] = float(sec)
    if jump:
        action["jump"] = True
    if look_drag is not None:
        action["look_drag"] = [int(look_drag[0]), int(look_drag[1])]
    if hover is not None:
        cx, cy = clamp_norm(hover[0]), clamp_norm(hover[1])
        action["hover"] = [cx, cy]
        action["hover_px"] = list(norm_to_pixel(cx, cy, v_box))
    if click is not None:
        cx, cy = clamp_norm(click[0]), clamp_norm(click[1])
        action["click"] = [cx, cy]
        action["click_px"] = list(norm_to_pixel(cx, cy, v_box))
    if hold_key:
        action["hold_key"] = hold_key
        action["sec"] = float(sec)
    if tap:
        action["tap"] = tap
    if wait is not None:
        action["wait"] = float(wait)

    if not action:
        raise ValueError("act requires at least one action flag (--move/--jump/--look-drag/--click/--hover/--hold-key/--tap/--wait)")

    idx = int(session.get("step_count", 0))
    rel_frame = f"frames/step_{idx:03d}.png"
    out_png = session_dir / rel_frame
    elapsed_min = round(max(0.0, (time.time() - float(session["started_ts"])) / 60.0), 2)

    if is_dry:
        _render_dry_run_frame(out_png, session, idx, json.dumps(action))
    else:
        _x11_exec_action(session["display"], v_box, action)
        _capture_x11_frame(session["display"], out_png, v_box)

    rec = {
        "step": idx,
        "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(),
        "elapsed_min": elapsed_min,
        "action": action,
        "frame": rel_frame,
    }
    _append_jsonl(session_dir / "actions.jsonl", rec)
    session["step_count"] = idx + 1
    session["latest_frame"] = rel_frame
    _save_session(session_dir, session)

    return {
        "ok": True,
        "frame": rel_frame,
        "frame_path": str(out_png),
        "elapsed_min": elapsed_min,
        "action": action,
    }


FRAME_REF_RE = re.compile(r"\b(step_\d+\.png)\b", re.IGNORECASE)


def _resolve_note_frame(session_dir: Path, session: dict[str, Any], text: str, frame_override: str | None) -> str:
    """Resolve explicit `--frame` or first existing `step_NNN.png` cited in text, else latest_frame."""
    if frame_override:
        raw = frame_override.strip()
        cand = session_dir / raw if "/" in raw else session_dir / "frames" / raw
        if cand.is_file():
            return str(cand.relative_to(session_dir))
        return raw if raw.startswith("frames/") else f"frames/{raw}"

    m = FRAME_REF_RE.search(text)
    if m:
        ref_rel = f"frames/{m.group(1)}"
        if (session_dir / ref_rel).is_file():
            return ref_rel
    return str(session.get("latest_frame", "frames/step_000.png"))


def _truncate_line(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int) -> str:
    """Trim a single line to fit `max_width` pixels with an ellipsis if needed."""
    clean = " ".join(text.split())
    if draw.textlength(clean, font=font) <= max_width:
        return clean
    ellipsis = "..."
    lo, hi = 0, len(clean)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if draw.textlength(clean[:mid].rstrip() + ellipsis, font=font) <= max_width:
            lo = mid
        else:
            hi = mid - 1
    return (clean[:lo].rstrip() + ellipsis) if lo > 0 else ellipsis


def _wrap_caption(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
    max_width: int,
    max_lines: int = 2,
) -> list[str]:
    """Wrap caption text cleanly on word boundaries up to `max_lines` within `max_width` pixels."""
    words = text.split()
    if not words:
        return [""]

    lines: list[str] = []
    idx = 0
    while idx < len(words) and len(lines) < max_lines:
        is_last = len(lines) == max_lines - 1
        if is_last:
            rem = " ".join(words[idx:])
            lines.append(_truncate_line(draw, rem, font, max_width))
            idx = len(words)
            break

        cur = words[idx]
        if draw.textlength(cur, font=font) > max_width:
            lines.append(_truncate_line(draw, cur, font, max_width))
            idx += 1
            continue

        idx += 1
        while idx < len(words):
            cand = f"{cur} {words[idx]}"
            if draw.textlength(cand, font=font) <= max_width:
                cur = cand
                idx += 1
            else:
                break
        lines.append(cur)

    return lines


def cmd_note(
    session_dir: Path,
    *,
    severity: str,
    category: str,
    text: str,
    elapsed_min_override: float | None = None,
    frame_override: str | None = None,
) -> dict[str, Any]:
    session = _load_session(session_dir)
    if severity not in SEVERITIES:
        raise ValueError(f"invalid severity {severity!r}")
    if category not in CATEGORIES:
        raise ValueError(f"invalid category {category!r}")
    clean_text = text.strip()
    if not clean_text:
        raise ValueError("note --text cannot be empty")

    elapsed_min = (
        round(float(elapsed_min_override), 2)
        if elapsed_min_override is not None
        else round(max(0.0, (time.time() - float(session["started_ts"])) / 60.0), 2)
    )
    frame_rel = _resolve_note_frame(session_dir, session, clean_text, frame_override)
    entry = {
        "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(),
        "elapsed_min": elapsed_min,
        "phase": classify_phase(elapsed_min),
        "severity": severity,
        "category": category,
        "text": clean_text,
        "frame": frame_rel,
    }
    _append_jsonl(session_dir / "journal.jsonl", entry)
    return {"ok": True, "entry": entry}


def _resolve_audit_frame(session_dir: Path, frame: str) -> str:
    clean = frame.strip()
    if not clean:
        raise ValueError("audit --frame cannot be empty")
    if "/" not in clean and (session_dir / "frames" / clean).is_file():
        return f"frames/{clean}"
    return clean


def cmd_audit(
    session_dir: Path,
    *,
    check: str,
    status: str,
    frame: str,
    evidence: str,
) -> dict[str, Any]:
    _load_session(session_dir)
    if check not in VISUAL_AUDIT_CHECKS:
        raise ValueError(f"invalid audit check {check!r}; expected one of {', '.join(VISUAL_AUDIT_CHECKS)}")
    if status not in AUDIT_STATUSES:
        raise ValueError(f"invalid audit status {status!r}; expected 'pass' or 'fail'")
    resolved_frame = _resolve_audit_frame(session_dir, frame)
    clean_evidence = evidence.strip()
    if not clean_evidence:
        raise ValueError("audit --evidence cannot be empty")

    entry = {
        "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(),
        "check": check,
        "status": status,
        "frame": resolved_frame,
        "evidence": clean_evidence,
    }
    _append_jsonl(session_dir / "visual_audit.jsonl", entry)
    return {"ok": True, "entry": entry}


def evaluate_visual_audit(session_dir: Path, session: dict[str, Any]) -> dict[str, Any]:
    """Summarize the 10-point adversarial visual audit gate for a playtest session."""
    rows = _read_jsonl(session_dir / "visual_audit.jsonl")
    latest_by_check: dict[str, dict[str, Any]] = {}
    for row in rows:
        chk = str(row.get("check", "")).strip()
        if chk in VISUAL_AUDIT_CHECKS:
            latest_by_check[chk] = row

    passed: list[str] = []
    failed: list[str] = []
    missing: list[str] = []
    table_rows: list[dict[str, str]] = []

    for chk in VISUAL_AUDIT_CHECKS:
        row = latest_by_check.get(chk)
        if not row:
            missing.append(chk)
            table_rows.append({"check": chk, "status": "MISSING", "frame": "-", "evidence": "not audited"})
            continue
        frame_val = str(row.get("frame", "")).strip()
        ev_val = str(row.get("evidence", "")).strip()
        st_val = str(row.get("status", "")).strip().lower()
        if not frame_val or not ev_val or st_val not in AUDIT_STATUSES:
            missing.append(chk)
            table_rows.append({"check": chk, "status": "MISSING", "frame": frame_val or "-", "evidence": ev_val or "missing frame/evidence"})
        elif st_val == "fail":
            failed.append(chk)
            table_rows.append({"check": chk, "status": "FAIL", "frame": frame_val, "evidence": ev_val})
        else:
            passed.append(chk)
            table_rows.append({"check": chk, "status": "PASS", "frame": frame_val, "evidence": ev_val})

    step_count = int(session.get("step_count", 0))
    complete = len(missing) == 0
    passed_all = complete and len(failed) == 0 and step_count >= MIN_AUDIT_FRAMES
    return {
        "required_checks": list(VISUAL_AUDIT_CHECKS),
        "passed": passed,
        "failed": failed,
        "missing": missing,
        "passed_count": len(passed),
        "failed_count": len(failed),
        "missing_count": len(missing),
        "step_count": step_count,
        "min_steps": MIN_AUDIT_FRAMES,
        "complete": complete,
        "passed_all": passed_all,
        "enforced": not bool(session.get("dry_run")),
        "rows": table_rows,
    }


def _render_highlights_sheet(session_dir: Path, notes: list[dict[str, Any]], out_png: Path) -> None:
    """Stitch a labeled visual contact sheet of flagged playtest frames with 2-line wrapped captions."""
    items = notes[:12] if notes else []
    if not items:
        fallback = session_dir / "frames" / "step_000.png"
        items = [{"severity": "delight", "category": "ftue", "text": "No issues logged", "frame": "frames/step_000.png"}] if fallback.is_file() else []

    cols = min(3, max(1, len(items)))
    rows = max(1, math.ceil(len(items) / cols))
    tile_w, tile_h = 360, 202
    cap_h = 68
    pad = 16
    gap = 14
    title_h = 44

    sheet_w = pad * 2 + cols * tile_w + max(0, cols - 1) * gap
    sheet_h = title_h + pad + rows * (tile_h + cap_h) + max(0, rows - 1) * gap + pad
    sheet = Image.new("RGB", (sheet_w, sheet_h), (15, 18, 26))
    draw = ImageDraw.Draw(sheet)
    title_font = _load_font(16, bold=True)
    badge_font = _load_font(12, bold=True)
    cap_font = _load_font(11, bold=False)

    draw.rectangle((0, 0, sheet_w, title_h), fill=(24, 30, 44))
    draw.text((pad, 12), f"Synthetic Persona Playtest Highlights ({len(items)} frames)", fill=(242, 246, 255), font=title_font)

    sev_colors = {
        "blocker": (232, 62, 62),
        "major": (242, 152, 46),
        "polish": (72, 184, 248),
        "delight": (68, 214, 128),
    }

    text_max_w = tile_w - 14
    for idx, n in enumerate(items):
        r, c = divmod(idx, cols)
        x0 = pad + c * (tile_w + gap)
        y0 = title_h + pad + r * (tile_h + cap_h + gap)
        accent = sev_colors.get(n["severity"], (140, 150, 170))

        draw.rounded_rectangle((x0 - 2, y0 - 2, x0 + tile_w + 2, y0 + tile_h + cap_h + 2), radius=6, fill=(22, 26, 36), outline=accent, width=2)
        fp = session_dir / str(n.get("frame", ""))
        if fp.is_file():
            with Image.open(fp) as im:
                thumb = im.convert("RGB").resize((tile_w, tile_h), Image.LANCZOS)
            sheet.paste(thumb, (x0, y0))
        else:
            draw.rectangle((x0, y0, x0 + tile_w, y0 + tile_h), fill=(42, 26, 30))
            draw.text((x0 + 16, y0 + 90), f"Missing frame: {n.get('frame')}", fill=(255, 190, 190), font=badge_font)

        badge = f"[{n['severity'].upper()} | {n['category']}] {Path(str(n.get('frame', ''))).name}"
        draw.text((x0 + 7, y0 + tile_h + 6), _truncate_line(draw, badge, badge_font, text_max_w), fill=accent, font=badge_font)
        wrapped = _wrap_caption(draw, str(n.get("text", "")), cap_font, text_max_w, max_lines=2)
        for line_idx, line_txt in enumerate(wrapped):
            draw.text((x0 + 7, y0 + tile_h + 24 + line_idx * 17), line_txt, fill=(232, 236, 244), font=cap_font)

    out_png.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_png, format="PNG")


def compute_retention_scoreboard(notes: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute a deterministic 0–10 weighted Ideal-Player Scoreboard with hard-gate caps."""
    total_blockers = sum(1 for n in notes if n.get("severity") == "blocker")
    total_majors = sum(1 for n in notes if n.get("severity") == "major")
    total_weight = sum(w for _, _, w, _ in RUBRIC_PILLARS)

    rows: list[dict[str, Any]] = []
    weighted_sum = 0.0
    for pid, label, weight, cats in RUBRIC_PILLARS:
        p_notes = [n for n in notes if n.get("category") in cats]
        b = sum(1 for n in p_notes if n.get("severity") == "blocker")
        m = sum(1 for n in p_notes if n.get("severity") == "major")
        p = sum(1 for n in p_notes if n.get("severity") == "polish")
        d = sum(1 for n in p_notes if n.get("severity") == "delight")

        raw = max(0.0, 10.0 - (4.5 * b + 2.5 * m + 0.5 * p))
        if b > 0:
            raw = min(raw, BLOCKER_SCORE_CAP)
        score = round(raw, 1)
        weighted_sum += weight * score
        rows.append(
            {
                "id": pid,
                "label": label,
                "weight": weight,
                "score": score,
                "blockers": b,
                "majors": m,
                "polish": p,
                "delights": d,
            }
        )

    base = weighted_sum / total_weight if total_weight > 0 else 0.0
    adjusted = max(0.0, base - 0.5 * total_majors)

    gate_cap: float | None = None
    if total_blockers > 0:
        gate_cap = BLOCKER_SCORE_CAP
        adjusted = min(adjusted, BLOCKER_SCORE_CAP)
    elif total_majors > 0:
        gate_cap = MAJOR_SCORE_CAP
        adjusted = min(adjusted, MAJOR_SCORE_CAP)

    overall_score = round(max(0.0, min(10.0, adjusted)), 1)
    ready_for_owner = total_blockers == 0 and total_majors == 0 and overall_score >= PASS_SCORE_BAR
    return {
        "overall_score": overall_score,
        "pass_bar": PASS_SCORE_BAR,
        "gate_cap": gate_cap,
        "ready_for_owner": ready_for_owner,
        "scoreboard": rows,
    }


def cmd_report(session_dir: Path) -> dict[str, Any]:
    session = _load_session(session_dir)
    notes = _read_jsonl(session_dir / "journal.jsonl")
    actions = _read_jsonl(session_dir / "actions.jsonl")

    counts_sev = {s: 0 for s in SEVERITIES}
    counts_cat = {c: 0 for c in CATEGORIES}
    by_phase: dict[str, list[dict[str, Any]]] = {"0-2m": [], "2-8m": [], "8-20m": []}
    for n in notes:
        sev = n.get("severity", "polish")
        cat = n.get("category", "ui")
        ph = n.get("phase") or classify_phase(float(n.get("elapsed_min", 0.0)))
        if sev in counts_sev:
            counts_sev[sev] += 1
        if cat in counts_cat:
            counts_cat[cat] += 1
        by_phase.setdefault(ph, []).append(n)

    backlog = sorted(
        [n for n in notes if n.get("severity") != "delight"],
        key=lambda n: (SEVERITY_ORDER.get(n.get("severity", "polish"), 9), float(n.get("elapsed_min", 0.0))),
    )
    delights = [n for n in notes if n.get("severity") == "delight"]

    rubric = compute_retention_scoreboard(notes)
    overall_score = rubric["overall_score"]
    ready_for_owner = rubric["ready_for_owner"]
    gate_cap = rubric["gate_cap"]
    visual_audit = evaluate_visual_audit(session_dir, session)

    if session.get("dry_run"):
        verdict = (
            "BLOCKED"
            if counts_sev["blocker"] > 0
            else ("SHIP_READY" if ready_for_owner else "NEEDS_POLISH")
        )
    else:
        if counts_sev["blocker"] > 0:
            verdict = "BLOCKED"
            ready_for_owner = False
        elif visual_audit["failed_count"] > 0 or counts_sev["major"] > 0:
            verdict = "NEEDS_POLISH"
            ready_for_owner = False
            if gate_cap is None or gate_cap > MAJOR_SCORE_CAP:
                gate_cap = MAJOR_SCORE_CAP
            overall_score = min(overall_score, MAJOR_SCORE_CAP)
        elif not visual_audit["complete"] or visual_audit["step_count"] < MIN_AUDIT_FRAMES:
            verdict = "INCOMPLETE_AUDIT"
            ready_for_owner = False
            if gate_cap is None or gate_cap > MAJOR_SCORE_CAP:
                gate_cap = MAJOR_SCORE_CAP
            overall_score = min(overall_score, MAJOR_SCORE_CAP)
        elif ready_for_owner and visual_audit["passed_all"]:
            verdict = "SHIP_READY"
        else:
            verdict = "NEEDS_POLISH"
            ready_for_owner = False

    def fmt_items(items: list[dict[str, Any]]) -> list[str]:
        if not items:
            return ["- *(none logged)*"]
        return [
            f"- **[{it['severity'].upper()} / {it['category']}]** (`{it['elapsed_min']:.1f}m`, `{it['frame']}`): {it['text']}"
            for it in items
        ]

    cap_note = f" (capped <= {gate_cap:.1f} by gate)" if gate_cap is not None else ""
    score_table = [
        "| Pillar | Weight | Score (/10) | Blockers | Majors | Polish | Delights |",
        "|---|---:|---:|---:|---:|---:|---:|",
        *[
            f"| {r['label']} | {r['weight']:.1f} | {r['score']:.1f} | {r['blockers']} | {r['majors']} | {r['polish']} | {r['delights']} |"
            for r in rubric["scoreboard"]
        ],
    ]

    audit_table = [
        f"- **Enforced:** `{visual_audit['enforced']}` | **Checks:** `{visual_audit['passed_count']}/{len(VISUAL_AUDIT_CHECKS)} pass`, `{visual_audit['failed_count']} fail`, `{visual_audit['missing_count']} missing` | **Frames:** `{visual_audit['step_count']}` (min `{MIN_AUDIT_FRAMES}`)",
        "",
        "| Check | Status | Frame | Evidence |",
        "|---|---|---|---|",
        *[
            f"| `{r['check']}` | **{r['status']}** | `{r['frame']}` | {r['evidence'].replace('|', '/')} |"
            for r in visual_audit["rows"]
        ],
    ]

    md_lines = [
        f"# Persona Playtest Report: {session.get('persona_title')}",
        "",
        f"- **Persona:** `{session.get('persona_id')}` (`{session.get('persona')}`)",
        f"- **Place:** `{session.get('place')}`",
        f"- **Blind-Play Integrity:** `CaptureDebugHotkeys = OFF` (`dry_run={session.get('dry_run')}`)",
        f"- **Actions / Frames / Notes:** `{len(actions)}` actions, `{session.get('step_count', 0)}` frames, `{len(notes)}` notes",
        f"- **Verdict:** **{verdict}** (`blockers={counts_sev['blocker']}`, `majors={counts_sev['major']}`, `polish={counts_sev['polish']}`, `delights={counts_sev['delight']}`)",
        f"- **Overall Score:** **{overall_score:.1f} / 10.0**{cap_note} (pass bar `>= {PASS_SCORE_BAR:.1f}`, `ready_for_owner={ready_for_owner}`)",
        "",
        "## Ideal-Player Scoreboard (0–10 Weighted Rubric)",
        *score_table,
        "",
        "## Adversarial Visual Audit (10-Point Gate)",
        *audit_table,
        "",
        "## 0–2m FTUE",
        *fmt_items(by_phase["0-2m"]),
        "",
        "## 2–8m Core Loop",
        *fmt_items(by_phase["2-8m"]),
        "",
        "## 8–20m Progression & Rebirth",
        *fmt_items(by_phase["8-20m"]),
        "",
        "## Severity-Ranked Fix Backlog",
        *fmt_items(backlog),
        "",
        "## Delights",
        *fmt_items(delights),
        "",
    ]

    report_md = session_dir / "REPORT.md"
    report_md.write_text("\n".join(md_lines), encoding="utf-8")

    highlights_png = session_dir / "highlights_sheet.png"
    _render_highlights_sheet(session_dir, backlog + delights, highlights_png)

    summary = {
        "ok": True,
        "verdict": verdict,
        "overall_score": overall_score,
        "pass_bar": PASS_SCORE_BAR,
        "gate_cap": gate_cap,
        "ready_for_owner": ready_for_owner,
        "scoreboard": rubric["scoreboard"],
        "session_id": session.get("session_id"),
        "persona_id": session.get("persona_id"),
        "place": session.get("place"),
        "capture_debug_hotkeys": False,
        "action_count": len(actions),
        "frame_count": int(session.get("step_count", 0)),
        "note_count": len(notes),
        "severity_counts": counts_sev,
        "category_counts": counts_cat,
        "visual_audit": visual_audit,
        "report_md": str(report_md),
        "highlights_sheet": str(highlights_png),
    }
    summary_json = session_dir / "summary.json"
    summary_json.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    summary["summary_json"] = str(summary_json)
    return summary


def cmd_stop(session_dir: Path, *, dry_run: bool = False) -> dict[str, Any]:
    session = _load_session(session_dir)
    is_dry = dry_run or bool(session.get("dry_run"))
    stopped_pids: list[str] = []

    if not is_dry:
        display_num = str(session.get("display", DEFAULT_DISPLAY))
        try:
            from Xlib import X, display, protocol

            d = display.Display(display_num)
            try:
                w = _find_studio_window(d)
                if w is not None:
                    ev = protocol.event.ClientMessage(
                        window=w,
                        client_type=d.intern_atom("WM_PROTOCOLS"),
                        data=(32, [d.intern_atom("WM_DELETE_WINDOW"), X.CurrentTime, 0, 0, 0]),
                    )
                    w.send_event(ev, event_mask=X.NoEventMask)
                    d.sync()
                    time.sleep(4.0)
            finally:
                d.close()
        except Exception:
            pass

        run_dir = session_dir / "run"
        targets: list[tuple[str, int]] = []
        seen_pids: set[int] = set()

        for name in ("vinegar-launcher.pid", "xfwm4.pid", "xvfb.pid"):
            pf = run_dir / name
            if not pf.is_file():
                continue
            try:
                pid = int(pf.read_text().strip())
                if pid > 0 and pid not in seen_pids:
                    seen_pids.add(pid)
                    targets.append((name, pid))
            except ValueError:
                stopped_pids.append(f"{name}=invalid")
            pf.unlink(missing_ok=True)

        sess_pids = session.get("pids") or {}
        if isinstance(sess_pids, dict):
            for key in ("vinegar_launcher", "xfwm4", "xvfb"):
                val = sess_pids.get(key)
                if isinstance(val, int) and val > 0 and val not in seen_pids:
                    seen_pids.add(val)
                    targets.append((key, val))

        for label, pid in targets:
            try:
                os.kill(pid, 15)
                stopped_pids.append(f"{label}={pid}")
            except ProcessLookupError:
                stopped_pids.append(f"{label}=gone")

        our_inst = session.get("vinegar_instance")
        if not our_inst:
            inst_file = run_dir / "our-instance.txt"
            if inst_file.is_file():
                our_inst = inst_file.read_text(encoding="utf-8").strip() or None
                inst_file.unlink(missing_ok=True)

        lingering = vinegar_instances()
        if our_inst and our_inst in lingering and shutil.which("flatpak"):
            try:
                import studio_seat  # waits for the sign-in to reach disk first

                studio_seat.close_studio([our_inst])
                time.sleep(1.0)
            except Exception:
                pass
            lingering = vinegar_instances()
    else:
        lingering = []

    session["active"] = False
    session["pids"] = {}
    session["stopped_utc"] = dt.datetime.now(dt.timezone.utc).isoformat()
    _save_session(session_dir, session)

    return {
        "ok": len(lingering) == 0,
        "session_dir": str(session_dir),
        "dry_run": is_dry,
        "stopped_pids": stopped_pids,
        "vinegar_instances": lingering,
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

    st = sub.add_parser("start", help="launch Studio on :99 (CaptureDebugHotkeys OFF), start Play Solo, capture step_000")
    st.add_argument("--place", required=True, help="path to .rbxlx / .rbxl place file")
    st.add_argument("--persona", required=True, help="path to playbook/personas/*.md profile")
    st.add_argument("--out", required=True, help="output session directory")
    st.add_argument("--minutes", type=float, default=DEFAULT_MINUTES, help="target playtest length in minutes")
    st.add_argument("--display", default=DEFAULT_DISPLAY, help=f"X11 display (default: {DEFAULT_DISPLAY})")
    st.add_argument("--dry-run", action="store_true", help="simulate session offline without launching Xvfb/Studio")
    st.add_argument("--json", nargs="?", const="-", default=None)

    lk = sub.add_parser("look", help="capture next step_NNN.png and print elapsed min + player-visible Lua errors")
    lk.add_argument("--session", required=True, help="session directory")
    lk.add_argument("--dry-run", action="store_true")
    lk.add_argument("--json", nargs="?", const="-", default=None)

    ac = sub.add_parser("act", help="send real X11/XTest player input into Studio viewport and capture step_NNN.png")
    ac.add_argument("--session", required=True, help="session directory")
    ac.add_argument("--move", choices=("w", "a", "s", "d"), help="hold movement key")
    ac.add_argument("--sec", type=float, default=1.0, help="hold duration in seconds (default: 1.0)")
    ac.add_argument("--jump", action="store_true", help="tap spacebar to jump")
    ac.add_argument("--look-drag", nargs=2, type=int, metavar=("DX", "DY"), help="right-mouse camera drag delta")
    ac.add_argument("--click", nargs=2, type=float, metavar=("X01", "Y01"), help="normalized [0..1] viewport left-click")
    ac.add_argument("--hover", nargs=2, type=float, metavar=("X01", "Y01"), help="normalized [0..1] viewport hover")
    ac.add_argument("--hold-key", help="hold a single key for --sec seconds")
    ac.add_argument("--tap", help="tap a single key (e.g. e, space, Return)")
    ac.add_argument("--wait", type=float, help="wait F seconds before capturing")
    ac.add_argument("--dry-run", action="store_true")
    ac.add_argument("--json", nargs="?", const="-", default=None)

    nt = sub.add_parser("note", help="append a timestamped playtest observation to journal.jsonl")
    nt.add_argument("--session", required=True, help="session directory")
    nt.add_argument("--severity", required=True, choices=SEVERITIES)
    nt.add_argument("--category", required=True, choices=CATEGORIES)
    nt.add_argument("--text", required=True, help="plain-English observation from the persona's POV")
    nt.add_argument("--frame", default=None, help="optional frame filename (e.g. step_027.png or frames/step_027.png)")
    nt.add_argument("--elapsed-min", type=float, default=None, help="optional explicit elapsed minutes (testing)")
    nt.add_argument("--json", nargs="?", const="-", default=None)

    au = sub.add_parser("audit", help="record one adversarial visual audit check with frame + evidence")
    au.add_argument("--session", required=True, help="session directory")
    au.add_argument("--check", required=True, choices=VISUAL_AUDIT_CHECKS, help="visual audit check ID")
    au.add_argument("--status", required=True, choices=AUDIT_STATUSES, help="pass or fail")
    au.add_argument("--frame", required=True, help="cited frame or contact sheet path")
    au.add_argument("--evidence", required=True, help="concrete visual observation justifying the status")
    au.add_argument("--json", nargs="?", const="-", default=None)

    rp = sub.add_parser("report", help="compile REPORT.md, summary.json, and highlights_sheet.png")
    rp.add_argument("--session", required=True, help="session directory")
    rp.add_argument("--json", nargs="?", const="-", default=None)

    sp = sub.add_parser("stop", help="gracefully close Vinegar/Studio and verify zero lingering instances")
    sp.add_argument("--session", required=True, help="session directory")
    sp.add_argument("--dry-run", action="store_true")
    sp.add_argument("--json", nargs="?", const="-", default=None)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "start":
            res = cmd_start(
                Path(args.place),
                Path(args.persona),
                Path(args.out),
                minutes=args.minutes,
                display_num=args.display,
                dry_run=args.dry_run,
            )
        elif args.command == "look":
            res = cmd_look(Path(args.session), dry_run=args.dry_run)
        elif args.command == "act":
            res = cmd_act(
                Path(args.session),
                move=args.move,
                sec=args.sec,
                jump=args.jump,
                look_drag=tuple(args.look_drag) if args.look_drag else None,
                click=tuple(args.click) if args.click else None,
                hover=tuple(args.hover) if args.hover else None,
                hold_key=args.hold_key,
                tap=args.tap,
                wait=args.wait,
                dry_run=args.dry_run,
            )
        elif args.command == "note":
            res = cmd_note(
                Path(args.session),
                severity=args.severity,
                category=args.category,
                text=args.text,
                elapsed_min_override=args.elapsed_min,
                frame_override=args.frame,
            )
        elif args.command == "audit":
            res = cmd_audit(
                Path(args.session),
                check=args.check,
                status=args.status,
                frame=args.frame,
                evidence=args.evidence,
            )
        elif args.command == "report":
            res = cmd_report(Path(args.session))
        elif args.command == "stop":
            res = cmd_stop(Path(args.session), dry_run=args.dry_run)
        else:
            parser.error(f"unknown command: {args.command}")
            return 2
    except (ValueError, OSError) as exc:
        err = {"ok": False, "error": str(exc)}
        _emit_json(getattr(args, "json", None), err)
        if getattr(args, "json", None) != "-":
            print(f"FAIL {exc}")
        return 1

    _emit_json(args.json, res)
    if args.json != "-":
        status = "OK" if res.get("ok") else "FAIL"
        print(f"{status} [{args.command}] {json.dumps({k: v for k, v in res.items() if k not in ('ok',)})[:180]}")
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
