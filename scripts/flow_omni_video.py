#!/usr/bin/env python3
"""Google Flow (Omni 1.2 Flash) 9:16 / 16:9 video clip driver over Chromium CDP.

Connects to the shared Chromium profile on CDP (default http://127.0.0.1:9222),
dismisses Flow welcome overlays, selects `Omni 1.2 Flash` (or another exact Flow
model label), attaches Start/End keyframes or Ingredients, verifies prompt
readback, enforces a per-clip credit ceiling before clicking Start generation,
downloads the generated MP4, probes it via ffprobe, and closes its tab on exit.

Usage:
  python3 scripts/flow_omni_video.py "Prompt..." -o clip.mp4 \
    --mode frames --start-image k1.png --end-image k2.png \
    --model omni --aspect 9:16 --resolution 720p --dry-run
"""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)
from cdp_quiet_tab import open_quiet_page  # noqa: E402

DEFAULT_MODEL = "Omni 1.2 Flash"
MODEL_ALIASES = {
    "omni": "Omni 1.2 Flash",
    "omni-1.2": "Omni 1.2 Flash",
    "omni-1.2-flash": "Omni 1.2 Flash",
    "veo-lite": "Veo 3.1 - Lite",
    "veo-lite-lp": "Veo 3.1 - Lite [Lower Priority]",
}
CREDIT_RE = re.compile(r"Generating\s+will\s+use\s+(\d+)\s+credits?", re.I)
SUPPORTED_MEDIA_EXTS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".gif",
    ".heif",
    ".heic",
    ".mp4",
    ".m4v",
    ".mov",
    ".3gp",
    ".avi",
}


def parse_credit_cost(notice: str) -> int | None:
    """Extract integer credit cost from Flow's 'Generating will use N credits' banner."""
    if not notice:
        return None
    m = CREDIT_RE.search(notice)
    return int(m.group(1)) if m else None


def resolve_model_label(model: str) -> str:
    return MODEL_ALIASES.get(model.strip().lower(), model.strip())


def tile_aria_selector(name: str) -> str:
    """Build a CSS attribute selector keeping literal UTF-8 (e.g. '…' rather than '\\u2026')."""
    return f"flow-grid-tile-container[aria-label={json.dumps(name, ensure_ascii=False)}]"


_TICK_MS = 150  # poll interval while waiting on Flow's page state


def _wait_until(page: Any, cond: Any, timeout_ms: int, tick_ms: int = _TICK_MS) -> bool:
    """Poll cond() until it is true (returns True at once) or timeout_ms passes (returns False).
    Replaces fixed sleeps: a fast page moves on immediately, a slow one gets the whole timeout."""
    waited = 0
    while True:
        try:
            if cond():
                return True
        except Exception:  # noqa: BLE001 - element detached mid-render; look again next tick
            pass
        if waited >= timeout_ms:
            return False
        page.wait_for_timeout(tick_ms)
        waited += tick_ms


def _shown(loc: Any) -> bool:
    return loc.count() > 0 and loc.first.is_visible()


def _picker_open(page: Any) -> bool:
    return _shown(page.locator("button", has_text="Upload media"))


def _dismiss_overlays(page: Any) -> None:
    """Dismiss Flow promo/welcome dialogs or rights modals if blocking the composer."""
    picker = page.locator("h2", has_text="Select a frame image")
    if picker.count() > 0 and picker.first.is_visible():
        return  # the Start/End frame picker is itself a cdk overlay; dismissing it strands the slot fill
    for label in ("I agree, do not show again", "I agree", "Got it", "Dismiss", "Skip"):
        btn = page.locator("button", has_text=label)
        if btn.count() > 0 and btn.last.is_visible() and btn.last.is_enabled():
            btn.last.click()
            _wait_until(page, lambda: not _shown(page.locator("button", has_text=label)), 2000)
            return
    if page.locator(".cdk-overlay-backdrop-showing").count() > 0:
        close_btn = page.locator(".cdk-overlay-pane button", has_text="close").or_(
            page.locator(".cdk-overlay-pane button[aria-label*='Close' i]")
        )
        if close_btn.count() > 0 and close_btn.first.is_visible():
            close_btn.first.click()
        else:
            page.keyboard.press("Escape")
        _wait_until(page, lambda: page.locator(".cdk-overlay-backdrop-showing").count() == 0, 2000)


def _wait_upload_idle(page: Any, timeout_s: int = 90) -> None:
    page.wait_for_timeout(1000)  # settle: the spinner may not be drawn yet right after set_files

    def idle() -> bool:
        _dismiss_overlays(page)
        if page.locator("flow-add-menu-asset-item mat-spinner").count() > 0:
            return False
        return "Uploading" not in page.evaluate("() => (document.body ? document.body.innerText : '')")

    _wait_until(page, idle, timeout_s * 1000, tick_ms=500)


def _click_uploaded_asset(page: Any, file_path: Path) -> None:
    _dismiss_overlays(page)
    pane = page.locator(".cdk-overlay-pane, div[role='dialog'], mat-dialog-container").first
    stem = file_path.stem
    card = pane.locator(
        f"flow-add-menu-asset-item:not(:has(mat-spinner)):has-text('{file_path.name}')"
    ).or_(pane.locator(f"flow-add-menu-asset-item:not(:has(mat-spinner)):has-text('{stem}')"))
    _wait_until(page, lambda: card.count() > 0, 5000)
    if card.count() == 0:
        card = pane.locator(f":text('{file_path.name}')").or_(pane.locator(f":text('{stem}')"))
    add_btn = page.locator("button", has_text="Add to prompt")
    if card.count() > 0:
        card.first.click()
        _wait_until(page, lambda: _shown(add_btn), 3000)
    else:
        tiles = pane.locator("img")
        if tiles.count() > 0:
            tiles.first.click()
            _wait_until(page, lambda: _shown(add_btn), 3000)

    _dismiss_overlays(page)
    if add_btn.count() > 0 and add_btn.first.is_visible() and add_btn.first.is_enabled():
        add_btn.first.click()
        _wait_until(page, lambda: not _shown(add_btn), 3000)
    if page.locator("button", has_text="Upload media").count() > 0:
        page.keyboard.press("Escape")
        _wait_until(page, lambda: not _picker_open(page), 2000)


def _attach_ingredient(page: Any, file_path: Path) -> None:
    if not file_path.exists():
        raise FileNotFoundError(f"Ingredient file not found: {file_path}")
    if file_path.suffix.lower() not in SUPPORTED_MEDIA_EXTS:
        raise ValueError(f"Unsupported Flow ingredient extension: {file_path.suffix}")
    trigger = page.locator("button[aria-label='Add ingredients to the prompt box']").first
    if trigger.count() == 0:
        trigger = page.locator("button:has-text('add'):visible").last
    trigger.click()
    _wait_until(page, lambda: _picker_open(page), 8000)
    with page.expect_file_chooser(timeout=15000) as fc_info:
        page.locator("button", has_text="Upload media").first.click()
    fc_info.value.set_files(str(file_path))
    _wait_upload_idle(page, timeout_s=60)
    _click_uploaded_asset(page, file_path)


def _poll_expired(started: float, timeout_s: float, now: float | None = None) -> bool:
    """Wall-clock deadline for the tile poll (reloads and hovers make poll counts meaningless)."""
    return (time.time() if now is None else now) - started >= timeout_s


class SlotNotFilled(RuntimeError):
    """The key image did not land in Flow's Start or End frame slot. Nothing was generated."""


_SLOT_RECT_JS = """(label) => {
    const re = new RegExp('^\\s*' + label + '\\s*$');
    const btns = Array.from(document.querySelectorAll('button')).filter(b => re.test(b.innerText || ''));
    const b = btns[btns.length - 1];
    if (!b) return null;
    const r = b.getBoundingClientRect();
    return {x: r.x, y: r.y, w: r.width, h: r.height};
}"""

_IMG_IN_RECT_JS = """(r) => {
    const pad = 12;
    return Array.from(document.querySelectorAll('img')).some(img => {
        const q = img.getBoundingClientRect();
        if (q.width < 8 || q.height < 8) return false;
        const cx = q.x + q.width / 2, cy = q.y + q.height / 2;
        return cx >= r.x - pad && cx <= r.x + r.w + pad && cy >= r.y - pad && cy <= r.y + r.h + pad;
    });
}"""


def _pick_card_by_name(page: Any, file_path: Path, wait_ms: int = 0) -> bool:
    """Click the library card for exactly this file. Never falls back to another image: picking
    'the first thumbnail' is how an unrelated old asset ended up in the slot. Waits up to wait_ms
    for the card, so a library that is still drawing isn't mistaken for 'not uploaded yet' (that
    mistake uploads the same key again)."""
    _dismiss_overlays(page)
    pane = page.locator(".cdk-overlay-pane, div[role='dialog'], mat-dialog-container").first
    card = pane.locator(f"flow-add-menu-asset-item:not(:has(mat-spinner)):has-text('{file_path.name}')").or_(
        pane.locator(f"flow-add-menu-asset-item:not(:has(mat-spinner)):has-text('{file_path.stem}')"))
    if not _wait_until(page, lambda: card.count() > 0, wait_ms):
        return False
    try:
        card.first.click()
    except Exception:
        return False
    _wait_until(page, lambda: not _picker_open(page), 3000)
    return True


def _attach_frame_slot(page: Any, slot_label: str, image_path: Path, attempts: int = 2,
                       evidence: Path | None = None) -> None:
    """Put one key image into Flow's Frames-mode Start or End slot and prove it is there.

    The slot is filled only from the picker that the slot itself opens, with the card named
    after this file (reused if it was uploaded before, uploaded once if not). 'Add to prompt'
    is never pressed here: that adds the image as an ingredient, not as the frame, and Flow
    then generates with no start frame. After each try the slot must show a thumbnail; after
    `attempts` failed tries this raises SlotNotFilled and nothing is generated or retried."""
    if not image_path.exists():
        raise FileNotFoundError(f"Frame image not found: {image_path}")
    for attempt in range(1, attempts + 1):
        # a mode switch rebuilds the Start/End boxes; give the composer up to 5 s to draw them
        _wait_until(page, lambda: page.evaluate(_SLOT_RECT_JS, slot_label) is not None, 5000)
        rect = page.evaluate(_SLOT_RECT_JS, slot_label)
        if rect is None:
            raise SlotNotFilled(f"no '{slot_label}' frame slot on the page: is the composer in Frames mode?")
        page.locator("button", has_text=re.compile(rf"^\s*{re.escape(slot_label)}\s*$")).last.click()
        if not _wait_until(page, lambda: _picker_open(page), 8000):
            continue  # the slot's picker never opened: counts as a failed try
        if not _pick_card_by_name(page, image_path, wait_ms=4000):
            try:
                with page.expect_file_chooser(timeout=15000) as fc_info:
                    page.locator("button", has_text="Upload media").first.click()
                fc_info.value.set_files(str(image_path))
                _wait_upload_idle(page, timeout_s=60)
                _pick_card_by_name(page, image_path, wait_ms=15000)
            except Exception:
                pass  # slot proof below decides; two failed tries stop with exit 4, never a driver crash
        if _picker_open(page):
            page.keyboard.press("Escape")
            _wait_until(page, lambda: not _picker_open(page), 2000)
        if _wait_until(page, lambda: page.evaluate(_IMG_IN_RECT_JS, rect), 8000):
            if evidence is not None:
                evidence.parent.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(evidence), clip={"x": max(0, rect["x"] - 12), "y": max(0, rect["y"] - 12),
                                                          "width": rect["w"] + 24, "height": rect["h"] + 24})
            return
    raise SlotNotFilled(
        f"{image_path.name} did not land in the {slot_label} frame slot after {attempts} tries; stopped before "
        "generating so no credits went on a clip without its key. Put it in the slot by hand (click the "
        f"{slot_label} box itself, pick the file there) or report it.")


def _ensure_video_mode(page: Any) -> None:
    """In Flow Dec-15 Agent UI, Settings trigger stays hidden until `/video` is selected."""
    settings_btn = page.locator("button[aria-label='Settings trigger']").first
    if _shown(settings_btn):
        return
    tb = page.locator(_COMPOSER).first
    if not _shown(tb):
        return
    tb.click()
    page.keyboard.type("/video", delay=25)
    opt = page.locator("[role='option'], [role='menuitem'], .cdk-overlay-pane button", has_text="/video").first
    if _wait_until(page, lambda: _shown(opt), 5000, tick_ms=150):
        opt.click()
        _wait_until(page, lambda: _shown(page.locator("button[aria-label='Settings trigger']").first), 8000, tick_ms=150)


def configure_composer(page: Any, *, mode: str, model: str, aspect: str, resolution: str,
                       seconds: int | None = None) -> str:
    """Open Flow Settings trigger and configure Video, mode, aspect, resolution, x1, and model."""
    _dismiss_overlays(page)
    _ensure_video_mode(page)
    settings_btn = page.locator("button[aria-label='Settings trigger']").first
    if not _shown(settings_btn):
        settings_btn = (
            page.locator("button", has_text="720p")
            .or_(page.locator("button", has_text="360p"))
            .or_(page.locator("button", has_text="1080p"))
            .first
        )
    settings_btn.click(timeout=12000)
    _wait_until(page, lambda: _shown(page.locator(".cdk-overlay-pane")), 8000)

    vid_btn = page.locator(".cdk-overlay-pane button", has_text="Video")
    if vid_btn.count() > 0:
        vid_btn.first.click()
        page.wait_for_timeout(250)  # settle: the menu re-draws its toggles

    mode_label = "Ingredients" if mode == "ingredients" else "Frames"
    # the Video tab re-renders its mode buttons after the click; a silent skip here strands Ingredients mode
    _wait_until(page, lambda: page.locator(".cdk-overlay-pane button", has_text=mode_label).count() > 0, 5000)
    mode_btn = page.locator(".cdk-overlay-pane button", has_text=mode_label)
    if mode_btn.count() > 0:
        mode_btn.first.click()
        page.wait_for_timeout(250)  # settle: the menu re-draws its toggles

    ar_btn = page.locator(".cdk-overlay-pane button", has_text=aspect)
    if ar_btn.count() == 0:
        raise RuntimeError(f"Aspect option '{aspect}' not found in Flow settings")
    ar_btn.first.click()
    page.wait_for_timeout(250)  # settle: the menu re-draws its toggles

    res_btn = page.locator(".cdk-overlay-pane button", has_text=resolution)
    if res_btn.count() > 0:
        res_btn.first.click()
        page.wait_for_timeout(250)  # settle: the menu re-draws its toggles

    x1_btn = page.locator(".cdk-overlay-pane button", has_text="x1")
    if x1_btn.count() == 0:
        raise RuntimeError("Output-count option 'x1' not found in Flow settings")
    x1_btn.first.click()
    page.wait_for_timeout(250)  # settle: the menu re-draws its toggles

    if seconds:
        # A clip much longer than the move lets the model reach the End pose and keep going.
        length_btn = page.locator(".cdk-overlay-pane button, .cdk-overlay-pane [role='option'], "
                                  ".cdk-overlay-pane [role='menuitem']",
                                  has_text=re.compile(rf"^\s*{seconds}\s*(s|sec|secs|seconds)\s*$", re.I))
        if length_btn.count() == 0:
            # Omni's length is a slider, not buttons: Home is its shortest length, each right arrow adds a second.
            slider = page.locator("input[type=range][aria-label='Length']").first
            if slider.count() == 0:
                shown = " ".join(page.locator(".cdk-overlay-pane").inner_text().split())[:300]
                raise RuntimeError(f"Clip length '{seconds}s' not found in Flow settings (nothing generated). "
                                   f"The settings menu shows: {shown!r}")
            readout = page.locator(".duration-slider-value").first

            def _shown_seconds() -> int | None:
                m = re.search(r"(\d+)", readout.inner_text() or "")
                return int(m.group(1)) if m else None

            slider.focus()
            page.keyboard.press("Home")
            page.wait_for_timeout(300)
            shortest = _shown_seconds()
            if shortest is None or seconds < shortest:
                raise RuntimeError(f"Clip length '{seconds}s' is below Flow's shortest length "
                                   f"({shortest}s) (nothing generated).")
            for _ in range(seconds - shortest):
                page.keyboard.press("ArrowRight")
                page.wait_for_timeout(120)
            page.wait_for_timeout(300)
            if _shown_seconds() != seconds:
                raise RuntimeError(f"Clip length '{seconds}s' could not be set on Flow's length slider "
                                   f"(it shows {_shown_seconds()}s) (nothing generated).")
        else:
            length_btn.first.click()
            page.wait_for_timeout(300)

    target_model = resolve_model_label(model)
    pane_text = page.locator(".cdk-overlay-pane").inner_text() if page.locator(".cdk-overlay-pane").count() > 0 else ""
    if target_model not in pane_text:
        model_btn = page.locator(".cdk-overlay-pane button[aria-label='Select model family']").last
        if model_btn.count() == 0:
            model_btn = (
                page.locator(".cdk-overlay-pane button", has_text="Omni")
                .or_(page.locator(".cdk-overlay-pane button", has_text="Veo"))
                .last
            )
        if model_btn.count() == 0:
            raise RuntimeError("Flow model selector button not found")
        model_btn.click()
        opt = page.locator("[role='menuitem'], [role='option']", has_text=target_model).first
        _wait_until(page, lambda: opt.count() > 0, 5000)
        if opt.count() == 0:
            raise RuntimeError(f"Model option '{target_model}' not found in Flow menu")
        opt.click()
        _wait_until(page, lambda: target_model in page.locator(".cdk-overlay-pane").inner_text(), 3000)

    credit_js = "() => ((document.body ? document.body.innerText : '').match(/Generating will use[^\\n]+/i) || [''])[0]"
    _wait_until(page, lambda: bool(page.evaluate(credit_js)), 3000)
    credit_line = page.evaluate(credit_js)
    page.keyboard.press("Escape")
    _wait_until(page, lambda: not _shown(page.locator(".cdk-overlay-pane")), 3000)
    if mode == "frames":
        if not _wait_until(page, lambda: page.evaluate(_SLOT_RECT_JS, "Start") is not None, 5000):
            raise SlotNotFilled("composer did not switch to Frames mode: no Start frame slot after switching")
    return str(credit_line)


_COMPOSER = "div[role='textbox'].ProseMirror"


def _wait_composer(page: Any) -> None:
    _wait_until(page, lambda: _shown(page.locator(_COMPOSER)), 30000, tick_ms=300)
    _dismiss_overlays(page)


def _ensure_all_media_view(page: Any) -> bool:
    """Switch Flow's Dec-15 Agent chat view to the All media grid when no grid tiles exist in chat."""
    if page.locator("flow-grid-tile-container[aria-label]").count() > 0:
        return True
    all_media = page.locator("button, a, div", has_text=re.compile(r"^All media$", re.I)).last
    if all_media.count() == 0:
        all_media = page.locator("button, a, div", has_text="All media").last
    if all_media.count() > 0 and all_media.is_visible():
        all_media.click()
        _wait_until(page, lambda: page.locator("flow-grid-tile-container[aria-label]").count() > 0, 5000, tick_ms=200)
        return True
    return False


def _open_or_create_project(page: Any, project_url: str | None) -> str:
    if project_url:
        page.goto(project_url, wait_until="domcontentloaded", timeout=30000)
        _wait_composer(page)
        return page.url.split("?")[0]
    page.goto("https://flow.google.com/", wait_until="domcontentloaded", timeout=30000)
    new_btn = page.locator("button", has_text="New project").first
    first_proj = page.locator("a[href*='/project/']").first
    _wait_until(page, lambda: _shown(new_btn) or first_proj.count() > 0, 20000, tick_ms=300)
    _dismiss_overlays(page)
    if new_btn.count() > 0 and new_btn.is_visible():
        new_btn.click()
        _wait_until(page, lambda: "/project/" in page.url, 20000, tick_ms=250)
        _wait_composer(page)
        return page.url.split("?")[0]
    if first_proj.count() > 0:
        first_proj.click()
        _wait_until(page, lambda: "/project/" in page.url, 20000, tick_ms=250)
        _wait_composer(page)
        return page.url.split("?")[0]
    raise RuntimeError("No Flow project URL provided and could not open a Flow project automatically")


def probe_media(path: Path) -> list[dict[str, Any]]:
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,codec_name,width,height,r_frame_rate,duration",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return []
    return list(json.loads(proc.stdout).get("streams", []))


def _extract_previz_endpoints(video_path: Path, out_dir: Path) -> tuple[Path, Path]:
    """Extract first and last frames from a Stage-1 previz MP4 for chained Frames enhancement."""
    out_dir.mkdir(parents=True, exist_ok=True)
    start_png = out_dir / f"{video_path.stem}_previz_start.png"
    end_png = out_dir / f"{video_path.stem}_previz_end.png"
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(video_path), "-vframes", "1", str(start_png)],
        capture_output=True,
        check=True,
    )
    subprocess.run(
        ["ffmpeg", "-y", "-sseof", "-0.1", "-i", str(video_path), "-update", "1", "-vframes", "1", str(end_png)],
        capture_output=True,
        check=True,
    )
    return start_png, end_png


def generate_flow_clip(
    *,
    prompt: str,
    out_path: Path,
    cdp_url: str = "http://127.0.0.1:9222",
    project_url: str | None = None,
    mode: str = "frames",
    ingredients: list[Path] | None = None,
    video_ref: Path | None = None,
    start_image: Path | None = None,
    end_image: Path | None = None,
    model: str = DEFAULT_MODEL,
    aspect: str = "9:16",
    resolution: str = "720p",
    seconds: int | None = None,
    max_clip_credits: int = 30,
    dry_run: bool = False,
    timeout_s: int = 300,
) -> dict[str, Any]:
    from playwright.sync_api import TimeoutError as PlaywrightTimeoutError, sync_playwright

    one_line_prompt = " ".join(prompt.split())
    if not one_line_prompt:
        raise ValueError("Prompt cannot be empty")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    resolved_model = resolve_model_label(model)
    ing_list = list(ingredients or [])
    if video_ref is not None:
        if not video_ref.exists():
            raise FileNotFoundError(f"Video reference not found: {video_ref}")
        if mode == "ingredients":
            if video_ref not in ing_list:
                ing_list = [video_ref, *ing_list]
        elif start_image is None and end_image is None:
            start_image, end_image = _extract_previz_endpoints(video_ref, out_path.parent)

    lock_path = Path(tempfile.gettempdir()) / "openro-flow-omni-cdp.lock"
    with open(lock_path, "w", encoding="utf-8") as lock_fh:
        if not os.environ.get("OPENRO_FLOW_NO_LOCK"):
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)  # parallel runs set OPENRO_FLOW_NO_LOCK=1 (one tab/project per clip, slot proof still per clip)
        with sync_playwright() as p:
            browser = p.chromium.connect_over_cdp(cdp_url)
            ctx = browser.contexts[0]
            page = open_quiet_page(browser, ctx, group="Flow Omni")
            try:
                active_url = _open_or_create_project(page, project_url)
                credit_notice = configure_composer(
                    page,
                    mode=mode,
                    model=resolved_model,
                    aspect=aspect,
                    resolution=resolution,
                    seconds=seconds,
                )
                credit_cost = parse_credit_cost(credit_notice)
                if credit_cost is not None and credit_cost > max_clip_credits:
                    raise RuntimeError(
                        f"Flow clip credit cost ({credit_cost}) exceeds --max-clip-credits ({max_clip_credits})"
                    )

                if dry_run:
                    return {
                        "ok": True,
                        "dry_run": True,
                        "project_url": active_url,
                        "mode": mode,
                        "model": resolved_model,
                        "aspect": aspect,
                        "resolution": resolution,
                        "seconds": seconds,
                        "credit_notice": credit_notice,
                        "credit_cost": credit_cost,
                        "start_image": str(start_image) if start_image else None,
                        "end_image": str(end_image) if end_image else None,
                        "video_ref": str(video_ref) if video_ref else None,
                        "ingredients": [str(x) for x in ing_list],
                        "prompt": one_line_prompt,
                    }

                if mode == "ingredients":
                    for ing in ing_list:
                        _attach_ingredient(page, ing)
                else:
                    if mode == "frames" and not start_image:
                        raise SlotNotFilled("frames mode needs --start-image: a clip with no start frame draws "
                                            "a character of its own")
                    if start_image:
                        _attach_frame_slot(page, "Start", start_image,
                                           evidence=out_path.with_name(out_path.stem + "_start_slot.png"))
                    if end_image:
                        _attach_frame_slot(page, "End", end_image,
                                           evidence=out_path.with_name(out_path.stem + "_end_slot.png"))

                uploaded_names = {p.name for p in ing_list}
                for p in (start_image, end_image, video_ref):
                    if p:
                        uploaded_names.add(p.name)

                baseline_cards = list(
                    page.evaluate(
                        "() => Array.from(document.querySelectorAll('flow-grid-tile-container[aria-label]')).map(e => e.getAttribute('aria-label') || '')"
                    )
                )
                baseline_set = set(baseline_cards)

                tb = page.locator(_COMPOSER).first
                tb.evaluate(
                    """(el, text) => {
                        el.focus();
                        document.execCommand('selectAll', false, null);
                        document.execCommand('insertText', false, text);
                    }""",
                    one_line_prompt,
                )
                _wait_until(page, lambda: tb.inner_text().strip() == one_line_prompt, 3000)
                entered = tb.inner_text().strip()
                if entered != one_line_prompt:
                    raise RuntimeError(f"Flow prompt readback mismatch: {entered[:160]!r}")

                send_btn = page.locator("button[aria-label='Start generation']").first
                if send_btn.count() == 0:
                    send_btn = page.locator("button", has_text="arrow_forward").last
                if not send_btn.is_enabled():
                    # a project with earlier clips ignores insertText; a real keystroke wakes the button
                    tb.press("End")
                    tb.press("Space")
                    tb.press("Backspace")
                    _wait_until(page, send_btn.is_enabled, 5000)
                if not send_btn.is_enabled():
                    raise RuntimeError("Start generation remained disabled after prompt entry")
                send_btn.evaluate("(el) => el.click()")

                new_tile_name = None
                poll_started = time.time()
                poll = 0
                while not new_tile_name and not _poll_expired(poll_started, timeout_s):
                    poll += 1
                    page.wait_for_timeout(4000 if poll == 1 else 3000)
                    if poll >= 10 and poll % 10 == 0 and not _poll_expired(poll_started, max(0, timeout_s - 20)):
                        page.reload(wait_until="domcontentloaded", timeout=45000)
                        _wait_until(
                            page,
                            lambda: page.locator("flow-grid-tile-container[aria-label]").count() > 0
                            or _shown(page.locator(_COMPOSER)),
                            20000,
                            tick_ms=300,
                        )
                        _dismiss_overlays(page)
                    _ensure_all_media_view(page)
                    cur_cards = page.evaluate(
                        "() => Array.from(document.querySelectorAll('flow-grid-tile-container[aria-label]')).map(e => e.getAttribute('aria-label') || '')"
                    )
                    prefix_count = max(0, len(cur_cards) - len(baseline_cards))
                    candidates = [
                        n
                        for n in cur_cards[:prefix_count]
                        if n and n not in uploaded_names and n not in baseline_set
                    ]
                    for name in candidates:
                        record = page.evaluate(
                            """(name) => {
                                const tile = Array.from(document.querySelectorAll('flow-grid-tile-container[aria-label]'))
                                    .find(e => e.getAttribute('aria-label') === name);
                                if (!tile) return null;
                                tile.dispatchEvent(new MouseEvent('mouseover', {bubbles: true}));
                                const video = tile.querySelector("video[aria-label='Generated video']") || tile.querySelector("video");
                                return {text: (tile.innerText || '').trim(), src: video ? video.getAttribute('src') : null};
                            }""",
                            name,
                        )
                        if record is None:
                            continue
                        low_text = record["text"].lower()
                        if "failed" in low_text and "refunded" in low_text:
                            raise RuntimeError(f"Flow tile {name!r} failed with refund: {record['text'][:400]}")
                        src = record["src"]
                        if not src:
                            try:
                                tile = page.locator(tile_aria_selector(name)).first
                                tile.hover(force=True, timeout=2500)
                                src_js = """(name) => {
                                        const tile = Array.from(document.querySelectorAll('flow-grid-tile-container[aria-label]'))
                                            .find(e => e.getAttribute('aria-label') === name);
                                        const video = tile && (tile.querySelector("video[aria-label='Generated video']") || tile.querySelector("video"));
                                        return video ? video.getAttribute('src') : null;
                                    }"""
                                _wait_until(page, lambda: bool(page.evaluate(src_js, name)), 3000)
                                src = page.evaluate(src_js, name)
                            except PlaywrightTimeoutError:
                                continue
                        if not src:
                            continue
                        response = ctx.request.get(src, timeout=180000)
                        if response.status != 200:
                            raise RuntimeError(f"Flow media HTTP {response.status} for {name}")
                        tmp_out = out_path.with_suffix(".tmp.mp4")
                        tmp_out.write_bytes(response.body())
                        tmp_out.replace(out_path)
                        new_tile_name = name
                        break
                    if new_tile_name:
                        break

                if not new_tile_name:
                    raise RuntimeError(f"Timed out after {timeout_s}s waiting for Flow tile")

                raw = out_path.read_bytes()
                return {
                    "ok": True,
                    "out": str(out_path),
                    "project_url": active_url,
                    "tile_name": new_tile_name,
                    "bytes": len(raw),
                    "sha256": hashlib.sha256(raw).hexdigest(),
                    "mode": mode,
                    "model": resolved_model,
                    "aspect": aspect,
                    "resolution": resolution,
                    "credit_notice": credit_notice,
                    "credit_cost": credit_cost,
                    "streams": probe_media(out_path),
                    "prompt": one_line_prompt,
                }
            finally:
                page.close()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Generate a 9:16/16:9 video clip with Google Flow Omni 1.2 Flash")
    ap.add_argument("prompt", help="Single-line motion, camera, dialogue, and sound prompt")
    ap.add_argument("-o", "--out", required=True, type=Path, help="Output MP4 path")
    ap.add_argument("--mode", choices=["frames", "ingredients"], default="frames")
    ap.add_argument("--start-image", type=Path, help="Start keyframe PNG/JPG (frames mode)")
    ap.add_argument("--end-image", type=Path, help="Optional End keyframe PNG/JPG (frames mode)")
    ap.add_argument("--cinematic", type=Path, help="Cutscene/team-up/ultimate/background job: folder from "
                    "`cinematic_frames.py split`; refuses to run unless its start and end came from one image")
    ap.add_argument("--ingredient", action="append", default=[], type=Path, help="Reference ingredient (repeatable)")
    ap.add_argument("--video-ref", type=Path, help="Stage-1 previz MP4 reference (attaches directly in ingredients mode, or extracts Start/End frames in frames mode)")
    ap.add_argument("--model", default=DEFAULT_MODEL, help=f"Flow model label or alias (default: {DEFAULT_MODEL})")
    ap.add_argument("--aspect", choices=["9:16", "16:9"], default="9:16")
    ap.add_argument("--resolution", choices=["360p", "720p"], default="720p")
    ap.add_argument("--max-clip-credits", type=int, default=30, help="Hard per-clip credit cap (default: 30)")
    ap.add_argument("--cdp-url", default=os.environ.get("OPENRO_CDP_URL", "http://127.0.0.1:9222"))
    ap.add_argument("--project-url", default=os.environ.get("OPENRO_FLOW_PROJECT_URL"))
    ap.add_argument("--seconds", type=int, help="Clip length to pick in Flow's settings (Omni offers 3-15 s); "
                    "fails before generating if Flow shows no such option")
    ap.add_argument("--timeout", type=int, default=300)
    ap.add_argument("--dry-run", action="store_true", help="Preflight composer and credit cost without clicking Generate")
    args = ap.parse_args(argv)

    if args.cinematic:
        # owner(2026-12-11): cinematics only work with the start and end frames drawn together in one shot
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import cinematic_frames
        probs = cinematic_frames.check(args.cinematic)
        if probs:
            print(json.dumps({"ok": False, "generated": False, "problem": "; ".join(probs)}, indent=2))
            return 4
        meta = json.loads((args.cinematic / "frames.json").read_text())
        args.mode = "frames"
        args.start_image = args.cinematic / meta["start"]
        args.end_image = args.cinematic / meta["end"]

    try:
        res = generate_flow_clip(
            prompt=args.prompt,
            out_path=args.out,
            cdp_url=args.cdp_url,
            project_url=args.project_url,
            mode=args.mode,
            ingredients=args.ingredient,
            video_ref=args.video_ref,
            start_image=args.start_image,
            end_image=args.end_image,
            model=args.model,
            aspect=args.aspect,
            resolution=args.resolution,
            seconds=args.seconds,
            max_clip_credits=args.max_clip_credits,
            dry_run=args.dry_run,
            timeout_s=args.timeout,
        )
    except SlotNotFilled as exc:
        print(json.dumps({"ok": False, "generated": False, "problem": str(exc)}, indent=2))
        return 4  # callers stop here: no retry loop, no credits spent on an unreferenced clip
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())