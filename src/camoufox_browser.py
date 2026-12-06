#!/usr/bin/env python3
"""Open-Ro embedded shared headless Camoufox browser bridge.

Shares a single persistent Camoufox profile across all Open-Ro sessions
(~/.local/share/openro/camoufox-profile by default, override via
OPENRO_CAMOUFOX_PROFILE_DIR) protected by an advisory file lock.

Drives **Tripo Studio Agentic Canvas** (`https://studio.tripo3d.ai/canvas` or a
configured project workspace URL) as the main 3D generation workflow:
  - status       [--profile DIR] [--check-tripo] [--canvas-url URL]
  - login        --url HTTPS_URL [--profile DIR] [--canvas-url URL]
  - canvas-plan  --prompt GOAL [--image IMG ...] [--preset PRESET] [--canvas-url URL]
  - canvas-run   --out GLB [--prompt GOAL] [--image IMG ...] [--retopo-tris N] [--pbr] [--preset PRESET] [--canvas-url URL]
  - canvas-batch --spec JSON_FILE --out-dir DIR [--canvas-url URL]
  - tripo-generate (delegates to canvas-run)

Safety boundaries:
  - Accepts only https:// URLs (and `https://studio.tripo3d.ai/...` for canvas URLs).
  - Never prints cookies, localStorage, or credential secrets.
  - Never attempts to bypass login, 2FA, OTP, or CAPTCHA challenges; stops
    cleanly with status="action_required" so the owner signs in once via UI.
"""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import signal
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import urlparse


TRIPO_STUDIO_URL = "https://studio.tripo3d.ai"
TRIPO_CANVAS_URL = (
    os.environ.get("OPENRO_TRIPO_CANVAS_URL", "").strip()
    or "https://studio.tripo3d.ai/canvas"
)
PRESET_URLS = {
    "tripo": TRIPO_CANVAS_URL,
    "tripo_studio": TRIPO_CANVAS_URL,
    "tripo_canvas": TRIPO_CANVAS_URL,
    "canvas": TRIPO_CANVAS_URL,
    "chatgpt": "https://chatgpt.com",
    "roblox": "https://create.roblox.com/dashboard/creations",
}

PRESET_DIRECTIVES = {
    "roblox_prop": (
        "Stylized Roblox UGC 3D prop asset: chunky clean mid-poly silhouette, "
        "crisp beveled edges, vibrant stylized anime PBR colors, single manifold mesh, "
        "Y=0 bottom pivot facing -Z."
    ),
    "roblox_r6_wearable": (
        "Stylized Roblox R6 modular wearable asset sized cleanly for boxy 2x2x1 torso / 1x2x1 limbs: "
        "crisp simplified trim, hollow interior fit, clean stylized PBR textures without foil shine."
    ),
    "roblox_character_kit": (
        "Stylized Roblox anime hero bust/companion figurine: chunky sculpted chunks, "
        "matte-satin stylized PBR surface, clean quad/tri topology ready for Roblox MeshPart."
    ),
}


def emit(obj: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def resolve_profile_dir(raw: str | None) -> Path:
    if raw and raw.strip():
        p = Path(raw.strip()).expanduser()
    elif os.environ.get("OPENRO_CAMOUFOX_PROFILE_DIR", "").strip():
        p = Path(os.environ["OPENRO_CAMOUFOX_PROFILE_DIR"].strip()).expanduser()
    elif os.environ.get("XDG_DATA_HOME", "").strip():
        p = Path(os.environ["XDG_DATA_HOME"].strip()).expanduser() / "openro" / "camoufox-profile"
    else:
        p = Path.home() / ".local" / "share" / "openro" / "camoufox-profile"
    if str(p) == "/tmp" or str(p).startswith("/tmp/"):
        raise ValueError(f"Camoufox profile directory must not live in /tmp: {p}")
    p.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(p, 0o700)
    except OSError:
        pass
    return p


def validate_https_url(raw: str) -> str:
    key = (raw or "").strip()
    if key.lower() in PRESET_URLS:
        return PRESET_URLS[key.lower()]
    if not key or any(c.isspace() or ord(c) < 32 for c in key):
        raise ValueError("URL must not be empty or contain whitespace/control characters")
    parsed = urlparse(key)
    if parsed.scheme.lower() != "https" or not parsed.netloc:
        raise ValueError("Shared browser URL must use https://")
    if parsed.username or parsed.password:
        raise ValueError("URL must not embed credentials")
    return key


def validate_canvas_url(raw: str | None) -> str:
    candidate = (raw or "").strip() or TRIPO_CANVAS_URL
    checked = validate_https_url(candidate)
    parsed = urlparse(checked)
    host = (parsed.hostname or "").lower()
    if host != "studio.tripo3d.ai":
        raise ValueError("Tripo Agentic Canvas URL must target https://studio.tripo3d.ai/...")
    return checked


def profile_is_initialized(profile_dir: Path) -> bool:
    for marker in ("cookies.sqlite", "places.sqlite", "prefs.js"):
        if (profile_dir / marker).exists():
            return True
    return False


@contextmanager
def profile_lock(profile_dir: Path, blocking: bool = True, timeout_secs: float = 30.0) -> Iterator[None]:
    lock_path = profile_dir.parent / f"{profile_dir.name}.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fh = open(lock_path, "a+", encoding="utf-8")
    try:
        if blocking:
            deadline = time.monotonic() + timeout_secs
            while True:
                try:
                    fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError(
                            "Shared Camoufox browser profile is busy in another session (close any open login window first)."
                        )
                    time.sleep(0.15)
        else:
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise RuntimeError(
                    "Shared Camoufox login window or automation run is already active."
                ) from exc
        yield
    finally:
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        fh.close()


def _import_camoufox() -> Any:
    from camoufox.sync_api import Camoufox  # type: ignore

    return Camoufox


def _detect_tripo_blocker(page: Any, target_url: str = TRIPO_CANVAS_URL) -> dict[str, Any] | None:
    url = (page.url or "").lower()
    try:
        snap = page.evaluate(
            """() => {
                const text = (document.body && document.body.innerText || '').slice(0, 6000);
                const iframes = Array.from(document.querySelectorAll('iframe')).map(f => (f.src || '') + ' ' + (f.title || ''));
                const hasPassword = Boolean(document.querySelector('input[type="password"]'));
                const buttons = Array.from(document.querySelectorAll('button, a'))
                    .slice(0, 60)
                    .map(el => (el.innerText || el.textContent || '').trim())
                    .filter(Boolean);
                return { text, iframes, hasPassword, buttons };
            }"""
        )
    except Exception:
        snap = {"text": "", "iframes": [], "hasPassword": False, "buttons": []}

    text_low = (snap.get("text") or "").lower()
    iframe_low = " ".join(snap.get("iframes") or []).lower()

    captcha_markers = ("turnstile", "challenges.cloudflare.com", "recaptcha", "hcaptcha", "arkoselabs")
    if any(m in iframe_low or m in url for m in captcha_markers) or "verify you are human" in text_low:
        return {
            "ok": False,
            "status": "action_required",
            "blocked_reason": "captcha_required",
            "url": page.url or target_url,
            "message": "Tripo Agentic Canvas showed a human verification challenge. Complete it in Settings -> Shared Browser -> Tripo Canvas, then retry.",
        }

    buttons_low = [b.lower() for b in (snap.get("buttons") or [])]
    explicit_signin_cta = any(
        b in ("sign in", "log in", "login", "sign in / sign up", "continue with google")
        for b in buttons_low
    )
    login_url = any(tok in url for tok in ("/login", "/signin", "/auth", "accounts.google.com"))

    if login_url or snap.get("hasPassword") or explicit_signin_cta:
        return {
            "ok": False,
            "status": "action_required",
            "blocked_reason": "login_required",
            "url": page.url or target_url,
            "message": "Sign in to Tripo Agentic Canvas once via Settings -> Shared Browser -> Sign in: Tripo Canvas, then retry.",
        }
    return None


def _compose_canvas_prompt(
    prompt: str | None,
    preset: str | None,
    retopo_tris: int | None,
    pbr: bool,
    has_images: bool,
) -> str:
    parts: list[str] = []
    if preset and preset in PRESET_DIRECTIVES:
        parts.append(PRESET_DIRECTIVES[preset])
    else:
        parts.append(PRESET_DIRECTIVES["roblox_prop"])
    if prompt and prompt.strip():
        parts.append(prompt.strip())
    elif has_images:
        parts.append("Generate a high-fidelity stylized 3D game asset matching the attached reference image.")
    if retopo_tris and retopo_tris > 0:
        parts.append(f"Build a workflow using high-detail generation -> Retopology (<= {int(retopo_tris)} tris, clean quad/tri topology) -> Smart UV")
    else:
        parts.append("Build a workflow using high-detail generation -> Retopology -> Smart UV")
    if pbr:
        parts.append("with clean PBR textures (albedo, roughness, metallic) and export-ready GLB.")
    return " ".join(parts)


def _find_visible(page: Any, selectors: list[str]) -> Any | None:
    for sel in selectors:
        try:
            loc = page.locator(sel)
            count = loc.count()
            for idx in range(min(count, 8)):
                cand = loc.nth(idx)
                if cand.is_visible():
                    return cand
        except Exception:
            continue
    return None


def _click_by_text(page: Any, phrases: list[str]) -> bool:
    for phrase in phrases:
        try:
            loc = page.get_by_role("button", name=phrase)
            if loc.count() > 0 and loc.first.is_visible() and loc.first.is_enabled():
                loc.first.click(timeout=5000)
                return True
        except Exception:
            pass
    try:
        clicked = page.evaluate(
            """(phrases) => {
                const btns = Array.from(document.querySelectorAll('button, [role="button"]'));
                for (const b of btns) {
                    const txt = (b.innerText || b.textContent || '').trim().toLowerCase();
                    if (!txt || b.disabled) continue;
                    const rect = b.getBoundingClientRect();
                    if (rect.width < 12 || rect.height < 12) continue;
                    if (phrases.some(p => txt === p.toLowerCase() || txt.includes(p.toLowerCase()))) {
                        b.click();
                        return true;
                    }
                }
                return false;
            }""",
            phrases,
        )
        return bool(clicked)
    except Exception:
        return False


def _attach_images_if_any(page: Any, images: list[Path]) -> None:
    if not images:
        return
    file_inputs = page.locator('input[type="file"]')
    if file_inputs.count() == 0:
        _click_by_text(page, ["Upload", "Attach", "Image", "Add Image"])
        time.sleep(0.8)
    if file_inputs.count() == 0:
        raise RuntimeError("Tripo Agentic Canvas did not expose a file upload input for reference image attachment.")
    upload_paths = [str(p.resolve()) for p in images[:4]]
    try:
        file_inputs.first.set_input_files(
            upload_paths if len(upload_paths) > 1 else upload_paths[0],
            timeout=30000,
        )
    except Exception:
        file_inputs.first.set_input_files(upload_paths[0], timeout=30000)
    time.sleep(1.2)


def _submit_canvas_prompt(page: Any, prompt_text: str) -> None:
    box = _find_visible(
        page,
        [
            'textarea[placeholder*="canvas" i]',
            'textarea[placeholder*="workflow" i]',
            'textarea[placeholder*="prompt" i]',
            'textarea[placeholder*="ask" i]',
            "textarea",
            '[contenteditable="true"]',
            'input[placeholder*="prompt" i]',
        ],
    )
    if box is None:
        raise RuntimeError("Could not locate Tripo Agentic Canvas chat/prompt input.")
    try:
        box.fill(prompt_text, timeout=10000)
    except Exception:
        box.click(timeout=5000)
        page.keyboard.type(prompt_text)
    if not _click_by_text(page, ["Send", "Submit", "Plan", "Generate", "Run"]):
        box.press("Enter")


def cmd_status(profile_dir: Path, check_tripo: bool, canvas_url: str) -> dict[str, Any]:
    try:
        Camoufox = _import_camoufox()
        installed = True
        import_err = None
    except Exception as exc:
        Camoufox = None
        installed = False
        import_err = str(exc)

    out: dict[str, Any] = {
        "ok": True,
        "camoufox_installed": installed,
        "python_bin": sys.executable,
        "profile_dir": str(profile_dir),
        "profile_initialized": profile_is_initialized(profile_dir),
        "canvas_url": canvas_url,
    }
    if import_err:
        out["import_error"] = import_err

    if check_tripo and Camoufox is not None:
        try:
            with profile_lock(profile_dir, blocking=True, timeout_secs=15.0):
                with Camoufox(
                    headless=True,
                    persistent_context=True,
                    user_data_dir=str(profile_dir),
                ) as ctx:
                    page = ctx.new_page()
                    try:
                        page.goto(canvas_url, wait_until="domcontentloaded", timeout=45000)
                        try:
                            page.wait_for_load_state("networkidle", timeout=8000)
                        except Exception:
                            pass
                        blocker = _detect_tripo_blocker(page, canvas_url)
                        out["tripo_studio"] = (
                            {
                                "authenticated": False,
                                "blocked_reason": blocker.get("blocked_reason"),
                                "message": blocker.get("message"),
                                "url": blocker.get("url"),
                            }
                            if blocker
                            else {
                                "authenticated": True,
                                "message": "Signed in to Tripo Agentic Canvas on shared headless Camoufox profile.",
                                "url": page.url or canvas_url,
                            }
                        )
                    finally:
                        if not page.is_closed():
                            page.close()
        except Exception as exc:
            out["tripo_studio"] = {
                "authenticated": False,
                "blocked_reason": "probe_error",
                "message": str(exc),
            }
    return out


def cmd_login(profile_dir: Path, raw_url: str) -> dict[str, Any]:
    url = validate_https_url(raw_url)
    Camoufox = _import_camoufox()

    stop_requested = False

    def _on_sig(_signum: int, _frame: Any) -> None:
        nonlocal stop_requested
        stop_requested = True

    signal.signal(signal.SIGTERM, _on_sig)
    signal.signal(signal.SIGINT, _on_sig)

    with profile_lock(profile_dir, blocking=False):
        with Camoufox(
            headless=False,
            persistent_context=True,
            user_data_dir=str(profile_dir),
            accept_downloads=True,
        ) as ctx:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            emit(
                {
                    "ok": True,
                    "status": "login_window_open",
                    "url": url,
                    "profile_dir": str(profile_dir),
                }
            )
            while not stop_requested:
                try:
                    live = [p for p in ctx.pages if not p.is_closed()]
                except Exception:
                    break
                if not live:
                    break
                time.sleep(0.5)
    return {
        "ok": True,
        "status": "login_window_closed",
        "url": url,
        "profile_dir": str(profile_dir),
        "profile_initialized": profile_is_initialized(profile_dir),
    }


def cmd_canvas_plan(
    profile_dir: Path,
    canvas_url: str,
    prompt: str | None,
    images: list[Path],
    preset: str | None,
    timeout_secs: int,
) -> dict[str, Any]:
    if not images and not (prompt and prompt.strip()):
        return {"ok": False, "error": "canvas-plan requires --prompt or --image"}
    for img in images:
        if not img.is_file():
            return {"ok": False, "error": f"input image does not exist: {img}"}

    full_prompt = _compose_canvas_prompt(prompt, preset, None, True, bool(images))
    Camoufox = _import_camoufox()
    with profile_lock(profile_dir, blocking=True, timeout_secs=30.0):
        with Camoufox(
            headless=True,
            persistent_context=True,
            user_data_dir=str(profile_dir),
        ) as ctx:
            page = ctx.new_page()
            try:
                page.goto(canvas_url, wait_until="domcontentloaded", timeout=60000)
                try:
                    page.wait_for_load_state("networkidle", timeout=10000)
                except Exception:
                    pass
                blocker = _detect_tripo_blocker(page, canvas_url)
                if blocker is not None:
                    return blocker

                _attach_images_if_any(page, images)
                _submit_canvas_prompt(page, f"Propose node workflow plan only: {full_prompt}")
                time.sleep(min(12.0, max(4.0, timeout_secs * 0.25)))
                excerpt = page.evaluate(
                    "() => (document.body && document.body.innerText || '').slice(0, 2400)"
                )
                return {
                    "ok": True,
                    "mode": "agentic_canvas_plan",
                    "provider": "tripo_agentic_canvas",
                    "canvas_url": page.url or canvas_url,
                    "prompt": full_prompt,
                    "plan_excerpt": excerpt,
                }
            finally:
                if not page.is_closed():
                    page.close()


def _run_canvas_single(
    ctx: Any,
    canvas_url: str,
    out_glb: Path,
    images: list[Path],
    prompt: str | None,
    retopo_tris: int | None,
    pbr: bool,
    preset: str | None,
    timeout_secs: int,
) -> dict[str, Any]:
    page = ctx.new_page()
    try:
        page.goto(canvas_url, wait_until="domcontentloaded", timeout=60000)
        try:
            page.wait_for_load_state("networkidle", timeout=12000)
        except Exception:
            pass

        blocker = _detect_tripo_blocker(page, canvas_url)
        if blocker is not None:
            return blocker

        _attach_images_if_any(page, images)
        full_prompt = _compose_canvas_prompt(prompt, preset, retopo_tris, pbr, bool(images))
        _submit_canvas_prompt(page, full_prompt)

        deadline = time.monotonic() + max(45, timeout_secs)
        approved_clicked = False
        downloaded = False
        while time.monotonic() < deadline:
            blocker = _detect_tripo_blocker(page, canvas_url)
            if blocker is not None:
                return blocker

            if not approved_clicked:
                if _click_by_text(page, ["Run Workflow", "Approve & Run", "Approve", "Run All", "Execute", "Run", "Generate"]):
                    approved_clicked = True
                    time.sleep(2.0)

            for trigger_label in ("Export GLB", "Export", "Download GLB", "Download"):
                try:
                    with page.expect_download(timeout=4000) as dl_info:
                        if not _click_by_text(page, [trigger_label]):
                            continue
                    dl = dl_info.value
                    suggested = (dl.suggested_filename or "").lower()
                    if suggested.endswith(".glb") or suggested.endswith(".gltf") or not suggested:
                        dl.save_as(str(out_glb))
                        if out_glb.is_file() and out_glb.stat().st_size > 256:
                            downloaded = True
                            break
                except Exception:
                    if trigger_label == "Export":
                        try:
                            with page.expect_download(timeout=4000) as dl_info2:
                                if _click_by_text(page, ["GLB", "Download"]):
                                    dl2 = dl_info2.value
                                    dl2.save_as(str(out_glb))
                                    if out_glb.is_file() and out_glb.stat().st_size > 256:
                                        downloaded = True
                                        break
                        except Exception:
                            pass
            if downloaded:
                break
            time.sleep(3.0)

        if not downloaded:
            return {
                "ok": False,
                "status": "timeout",
                "canvas_url": page.url or canvas_url,
                "error": f"Timed out waiting for Tripo Agentic Canvas GLB export after {timeout_secs}s.",
            }
        return {
            "ok": True,
            "provider": "tripo_agentic_canvas",
            "canvas_url": page.url or canvas_url,
            "glb_path": str(out_glb),
            "bytes": out_glb.stat().st_size,
            "images_used": len(images),
        }
    finally:
        if not page.is_closed():
            page.close()


def cmd_canvas_run(
    profile_dir: Path,
    canvas_url: str,
    out_glb: Path,
    images: list[Path],
    prompt: str | None,
    retopo_tris: int | None,
    pbr: bool,
    preset: str | None,
    timeout_secs: int,
) -> dict[str, Any]:
    if not images and not (prompt and prompt.strip()):
        return {"ok": False, "error": "canvas-run requires --prompt or at least one --image"}
    for img in images:
        if not img.is_file():
            return {"ok": False, "error": f"input image does not exist: {img}"}

    out_glb.parent.mkdir(parents=True, exist_ok=True)
    Camoufox = _import_camoufox()
    with profile_lock(profile_dir, blocking=True, timeout_secs=30.0):
        with Camoufox(
            headless=True,
            persistent_context=True,
            user_data_dir=str(profile_dir),
            accept_downloads=True,
        ) as ctx:
            return _run_canvas_single(
                ctx, canvas_url, out_glb, images, prompt, retopo_tris, pbr, preset, timeout_secs
            )


def cmd_canvas_batch(
    profile_dir: Path,
    canvas_url: str,
    spec_path: Path,
    out_dir: Path,
    timeout_secs: int,
) -> dict[str, Any]:
    if not spec_path.is_file():
        return {"ok": False, "error": f"batch spec not found: {spec_path}"}
    jobs = json.loads(spec_path.read_text(encoding="utf-8"))
    if not isinstance(jobs, list) or not jobs:
        return {"ok": False, "error": "batch spec must be a non-empty JSON array"}
    out_dir.mkdir(parents=True, exist_ok=True)
    Camoufox = _import_camoufox()
    results: list[dict[str, Any]] = []
    with profile_lock(profile_dir, blocking=True, timeout_secs=30.0):
        with Camoufox(
            headless=True,
            persistent_context=True,
            user_data_dir=str(profile_dir),
            accept_downloads=True,
        ) as ctx:
            for idx, item in enumerate(jobs):
                item_id = str(item.get("id") or f"asset_{idx}")
                out_glb = out_dir / f"{item_id}.glb"
                imgs = [Path(item["image"]).expanduser()] if item.get("image") else []
                res = _run_canvas_single(
                    ctx,
                    canvas_url,
                    out_glb,
                    imgs,
                    item.get("prompt"),
                    item.get("retopo_tris"),
                    bool(item.get("pbr", True)),
                    item.get("preset"),
                    timeout_secs,
                )
                results.append({"id": item_id, **res})
                if res.get("status") == "action_required":
                    return {"ok": False, "status": "action_required", "results": results, "message": res.get("message")}
    all_ok = all(r.get("ok") for r in results)
    return {"ok": all_ok, "provider": "tripo_agentic_canvas", "canvas_url": canvas_url, "results": results}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Open-Ro embedded shared Camoufox + Tripo Agentic Canvas helper")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_status = sub.add_parser("status")
    p_status.add_argument("--profile", default=None)
    p_status.add_argument("--canvas-url", default=None)
    p_status.add_argument("--check-tripo", action="store_true")

    p_login = sub.add_parser("login")
    p_login.add_argument("--url", required=True)
    p_login.add_argument("--profile", default=None)

    p_plan = sub.add_parser("canvas-plan")
    p_plan.add_argument("--prompt", default=None)
    p_plan.add_argument("--image", action="append", default=[])
    p_plan.add_argument("--preset", default="roblox_prop")
    p_plan.add_argument("--canvas-url", default=None)
    p_plan.add_argument("--profile", default=None)
    p_plan.add_argument("--timeout", type=int, default=120)

    for cmd_name in ("canvas-run", "tripo-generate"):
        p_run = sub.add_parser(cmd_name)
        p_run.add_argument("--out", required=True)
        p_run.add_argument("--image", action="append", default=[])
        p_run.add_argument("--prompt", default=None)
        p_run.add_argument("--retopo-tris", type=int, default=None)
        p_run.add_argument("--pbr", action="store_true", default=True)
        p_run.add_argument("--preset", default="roblox_prop")
        p_run.add_argument("--canvas-url", default=None)
        p_run.add_argument("--profile", default=None)
        p_run.add_argument("--timeout", type=int, default=300)

    p_batch = sub.add_parser("canvas-batch")
    p_batch.add_argument("--spec", required=True)
    p_batch.add_argument("--out-dir", required=True)
    p_batch.add_argument("--canvas-url", default=None)
    p_batch.add_argument("--profile", default=None)
    p_batch.add_argument("--timeout", type=int, default=300)

    args = parser.parse_args(argv)
    try:
        profile_dir = resolve_profile_dir(getattr(args, "profile", None))
        if args.cmd == "status":
            canvas_url = validate_canvas_url(args.canvas_url)
            res = cmd_status(profile_dir, args.check_tripo, canvas_url)
        elif args.cmd == "login":
            res = cmd_login(profile_dir, args.url)
        elif args.cmd == "canvas-plan":
            canvas_url = validate_canvas_url(args.canvas_url)
            res = cmd_canvas_plan(
                profile_dir,
                canvas_url,
                args.prompt,
                [Path(p).expanduser() for p in args.image],
                args.preset,
                args.timeout,
            )
        elif args.cmd in ("canvas-run", "tripo-generate"):
            canvas_url = validate_canvas_url(args.canvas_url)
            res = cmd_canvas_run(
                profile_dir,
                canvas_url,
                Path(args.out).expanduser(),
                [Path(p).expanduser() for p in args.image],
                args.prompt,
                args.retopo_tris,
                args.pbr,
                args.preset,
                args.timeout,
            )
        elif args.cmd == "canvas-batch":
            canvas_url = validate_canvas_url(args.canvas_url)
            res = cmd_canvas_batch(
                profile_dir,
                canvas_url,
                Path(args.spec).expanduser(),
                Path(args.out_dir).expanduser(),
                args.timeout,
            )
        else:
            res = {"ok": False, "error": f"unknown subcommand: {args.cmd}"}
        emit(res)
        return 0 if res.get("ok") else 1
    except Exception as exc:
        emit({"ok": False, "error": str(exc)})
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
