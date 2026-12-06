"""Strict Programmatic Visual, Contrast, Layout, and Mesh QA Audit.

Enforces the Open-Ro S-Tier Craft Bar fail-closed:
  1. Image Render Audit: rejects flat solid/void renders (requires luminance std,
     edge gradient energy, and non-background visual variance).
  2. WCAG Luminance Contrast >= 5.25:1 on all HUD foreground/background pairs.
  3. Desktop (1920x1080) & Mobile (844x390) HUD Layout Audit:
     - Zero sibling overlap
     - Zero viewport clipping
     - >= 44x44 tap targets for interactive widgets
     - 58px TopBar safe inset (y0 >= 58)
     - Zero owner-banned terminology (#155), zero Light/Dark toggle outside Settings (#67).
  4. Mesh v2.00 & Scene Sightline Audit: <= 20,000 tris, non-zero bounds, >= 35-stud sightline.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import mesh_v2_io as MESH_IO  # noqa: E402

MIN_CONTRAST_RATIO = 5.25
TOPBAR_SAFE_INSET = 58
MIN_TAP_TARGET = 44


def _hex_to_rgb01(hex_str: str) -> tuple[float, float, float]:
    h = hex_str.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0)


def _srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def relative_luminance(hex_str: str) -> float:
    r, g, b = (_srgb_to_linear(x) for x in _hex_to_rgb01(hex_str))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(fg_hex: str, bg_hex: str) -> float:
    l1 = relative_luminance(fg_hex)
    l2 = relative_luminance(bg_hex)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def audit_render_image(png_path: Path) -> dict[str, Any]:
    """Reject flat solid, blank, or void renders via luminance std and gradient energy."""
    defects: list[dict[str, str]] = []
    if not png_path.exists():
        return {
            "ok": False,
            "path": str(png_path),
            "defects": [{"code": "VISUAL.MISSING_RENDER", "detail": f"missing image {png_path}"}],
        }

    arr = np.asarray(Image.open(png_path).convert("RGB"), dtype=np.float32) / 255.0
    lum = 0.2126 * arr[:, :, 0] + 0.7152 * arr[:, :, 1] + 0.0722 * arr[:, :, 2]
    lum_std = float(np.std(lum))
    lum_mean = float(np.mean(lum))
    gx = np.abs(np.diff(lum, axis=1))
    gy = np.abs(np.diff(lum, axis=0))
    grad_energy = float(np.mean(gx) + np.mean(gy))

    # Detect solid-void or flat plastic render
    if lum_std < 0.045:
        defects.append({
            "code": "VISUAL.FLAT_SOLID_RENDER",
            "detail": f"{png_path.name}: luminance std {lum_std:.4f} < 0.045",
        })
    if grad_energy < 0.008:
        defects.append({
            "code": "VISUAL.LOW_DETAIL_ENERGY",
            "detail": f"{png_path.name}: gradient energy {grad_energy:.5f} < 0.008",
        })
    if lum_mean < 0.03:
        defects.append({
            "code": "VISUAL.BLACK_VOID_RENDER",
            "detail": f"{png_path.name}: mean luminance {lum_mean:.4f} < 0.03",
        })

    # Detect empty solid-void sky/background on world overview renders
    lname = png_path.name.lower()
    if "world_overview" in lname or "world_plaza" in lname or "world_shrine" in lname:
        top_band = arr[: max(8, arr.shape[0] // 8), :, :]
        left_band = arr[:, : max(8, arr.shape[1] // 12), :]
        right_band = arr[:, -max(8, arr.shape[1] // 12) :, :]
        border_px = np.concatenate([top_band.reshape(-1, 3), left_band.reshape(-1, 3), right_band.reshape(-1, 3)], axis=0)
        border_std = float(np.mean(np.std(border_px, axis=0)))
        if border_std < 0.012:
            defects.append({
                "code": "WORLD.VOID_BACKGROUND",
                "detail": f"{png_path.name}: perimeter background is flat void (rgb std {border_std:.4f} < 0.012)",
            })

    return {
        "ok": len(defects) == 0,
        "path": str(png_path),
        "width": int(arr.shape[1]),
        "height": int(arr.shape[0]),
        "lum_mean": round(lum_mean, 4),
        "lum_std": round(lum_std, 4),
        "grad_energy": round(grad_energy, 5),
        "defects": defects,
    }


def _character_fg_mask(arr: np.ndarray) -> np.ndarray:
    """Segment character foreground from dark studio grid background in studio renders."""
    # Grid lines and charcoal floor sit below lum~0.24 with near-neutral chroma; skin/hair/armor stand out,
    # while dark velvet cloaks still have visible RGB > 0.04 or silhouette edge contrast against floor cells.
    border_med = np.median(
        np.concatenate([arr[:12, :, :].reshape(-1, 3), arr[:, :12, :].reshape(-1, 3)], axis=0),
        axis=0,
    )
    diff = np.linalg.norm(arr - border_med[None, None, :], axis=2)
    return (diff > 0.065) | (np.max(arr, axis=2) > 0.24)


def audit_character_quality(images: list[Path]) -> list[dict[str, str]]:
    """Strict visual checks catching back hallucinations, foil specular blowout, and hollow hair crowns."""
    defects: list[dict[str, str]] = []
    fb_img = next((p for p in images if "studio_front_back" in p.name and p.exists()), None)
    sh_img = next((p for p in images if ("showcase_grade" in p.name or p.name == "char_showcase.png") and p.exists()), None)

    if fb_img is not None:
        arr = np.asarray(Image.open(fb_img).convert("RGB"), dtype=np.float32) / 255.0
        h, w, _ = arr.shape
        back_half = arr[:, : w // 2, :]
        front_half = arr[:, w // 2 :, :]
        back_fg = _character_fg_mask(back_half)
        front_fg = _character_fg_mask(front_half)
        if int(np.sum(back_fg)) > 500 and int(np.sum(front_fg)) > 500:
            back_lum = 0.2126 * back_half[:, :, 0] + 0.7152 * back_half[:, :, 1] + 0.0722 * back_half[:, :, 2]
            front_lum = 0.2126 * front_half[:, :, 0] + 0.7152 * front_half[:, :, 1] + 0.0722 * front_half[:, :, 2]
            b_dark = float(np.mean(back_lum[back_fg] < 0.12))
            f_dark = float(np.mean(front_lum[front_fg] < 0.12))
            b_mean = float(np.mean(back_lum[back_fg]))
            f_mean = float(np.mean(front_lum[front_fg]))
            if (b_dark > 0.62 and f_dark < 0.35) or b_mean < f_mean * 0.48:
                defects.append({
                    "code": "VISUAL.BACK_HALLUCINATION_COLLAPSE",
                    "detail": (
                        f"{fb_img.name}: back panel collapsed/dark (back_dark={b_dark:.2f}, front_dark={f_dark:.2f}, "
                        f"back_lum={b_mean:.3f}, front_lum={f_mean:.3f})"
                    ),
                })

            # Crown gap check on upper central head band of Front panel (hollow blonde/light crown only, never dark anime hair)
            ys, xs = np.where(front_fg)
            y0, y1 = int(ys.min()), int(ys.max())
            x0, x1 = int(xs.min()), int(xs.max())
            fg_h = max(1, y1 - y0)
            fg_w = max(1, x1 - x0)
            cy0 = y0 + int(fg_h * 0.06)
            cy1 = y0 + int(fg_h * 0.15)
            cx0 = x0 + int(fg_w * 0.42)
            cx1 = x0 + int(fg_w * 0.58)
            lx0, lx1 = x0 + int(fg_w * 0.28), x0 + int(fg_w * 0.40)
            rx0, rx1 = x0 + int(fg_w * 0.60), x0 + int(fg_w * 0.72)
            band = front_lum[cy0:cy1, cx0:cx1]
            left_side = front_lum[cy0:cy1, lx0:lx1]
            right_side = front_lum[cy0:cy1, rx0:rx1]
            if band.size > 0 and left_side.size > 0 and right_side.size > 0:
                dark_gap = float(np.mean(band < 0.14))
                side_bright = 0.5 * (float(np.mean(left_side)) + float(np.mean(right_side)))
                center_mean = float(np.mean(band))
                if dark_gap > 0.25 and (side_bright - center_mean) > 0.18:
                    defects.append({
                        "code": "VISUAL.HAIR_CROWN_GAP",
                        "detail": (
                            f"{fb_img.name}: hollow dark cavity in upper hair crown "
                            f"(dark_gap={dark_gap:.2f}, side_lum={side_bright:.2f}, center_lum={center_mean:.2f})"
                        ),
                    })

    if sh_img is not None:
        arr = np.asarray(Image.open(sh_img).convert("RGB"), dtype=np.float32) / 255.0
        fg = _character_fg_mask(arr)
        if int(np.sum(fg)) > 500:
            lum = 0.2126 * arr[:, :, 0] + 0.7152 * arr[:, :, 1] + 0.0722 * arr[:, :, 2]
            sat = np.max(arr, axis=2) - np.min(arr, axis=2)
            clipped_spec = float(np.mean((lum[fg] > 0.96) & (sat[fg] < 0.08)))
            fg_lum_mean = float(np.mean(lum[fg]))
            if clipped_spec > 0.065 and fg_lum_mean < 0.65:
                defects.append({
                    "code": "VISUAL.SPECULAR_FOIL_BLOWOUT",
                    "detail": (
                        f"{sh_img.name}: clipped mirror/foil specular highlights "
                        f"({clipped_spec * 100:.1f}% > 6.5% at fg_lum={fg_lum_mean:.3f})"
                    ),
                })
    return defects


def _rects_overlap(wa: dict[str, Any], wb: dict[str, Any]) -> bool:
    ax0, ay0, ax1, ay1 = wa["rect"]
    bx0, by0, bx1, by1 = wb["rect"]
    if ax1 <= bx0 or bx1 <= ax0 or ay1 <= by0 or by1 <= ay0:
        return False
    # Allow parent container panels to contain child widgets, never allowing sibling text/preview/button overlaps
    a_in_b = ax0 >= bx0 and ay0 >= by0 and ax1 <= bx1 and ay1 <= by1 and wb.get("kind") == "panel"
    b_in_a = bx0 >= ax0 and by0 >= ay0 and bx1 <= ax1 and by1 <= ay1 and wa.get("kind") == "panel"
    return not (a_in_b or b_in_a)


def audit_hud_layout(layout_json: Path) -> dict[str, Any]:
    """Audit HUD widget rects at 1920x1080 or 844x390 for contrast, tap targets, inset, clipping & overlaps."""
    defects: list[dict[str, str]] = []
    data = json.loads(layout_json.read_text(encoding="utf-8"))
    vw, vh = int(data["width"]), int(data["height"])
    widgets: list[dict[str, Any]] = data.get("widgets", [])

    min_contrast = 99.0
    for w in widgets:
        wid = w["id"]
        x0, y0, x1, y1 = w["rect"]
        ww, wh = x1 - x0, y1 - y0
        lbl = str(w.get("label", ""))

        # Clipping & viewport bounds
        if x0 < 0 or y0 < 0 or x1 > vw or y1 > vh or ww <= 0 or wh <= 0:
            defects.append({"code": "UI.CLIPPED_OUTSIDE_VIEWPORT", "detail": f"{wid} rect {w['rect']} outside {vw}x{vh}"})

        # 58px TopBar safe inset
        if y0 < TOPBAR_SAFE_INSET:
            defects.append({"code": "UI.TOPBAR_INSET_VIOLATION", "detail": f"{wid} y0={y0} < {TOPBAR_SAFE_INSET}px"})

        # >= 44x44 tap target on interactive elements
        if w.get("interactive", False) and (ww < MIN_TAP_TARGET or wh < MIN_TAP_TARGET):
            defects.append({"code": "UI.TAP_TARGET_TOO_SMALL", "detail": f"{wid} size {ww}x{wh} < {MIN_TAP_TARGET}x{MIN_TAP_TARGET}"})

        # WCAG Contrast >= 5.25:1
        cr = contrast_ratio(w["fg_hex"], w["bg_hex"])
        min_contrast = min(min_contrast, cr)
        if cr < MIN_CONTRAST_RATIO:
            defects.append({"code": "UI.LOW_CONTRAST", "detail": f"{wid} contrast {cr:.2f}:1 < {MIN_CONTRAST_RATIO}:1 ({w['fg_hex']} on {w['bg_hex']})"})

        # Law 1: ban any raster-baked button/modal/bar/card-frame asset reference
        raster_src = str(w.get("raster_asset", "")).lower()
        banned_tokens = ("btn_tile_", "btn_cta_", "btn_pill_", "modal_frame_9slice", "xp_bar_frame", "currency_pill", "card_common", "card_uncommon", "card_rare", "card_epic", "card_legendary", "card_secret")
        if any(tok in raster_src for tok in banned_tokens):
            defects.append({
                "code": "UI.RASTER_BUTTON_BANNED",
                "detail": f"{wid} uses banned raster button/modal/card asset {raster_src!r} (violates Law 1 native Roblox UI)",
            })

        # #155 banned terms, #67 no Light/Dark toggle on main HUD
        low = lbl.lower()
        if "rune" in low or "r" + "hl" in low:
            defects.append({"code": "CRAFT.FORBIDDEN_TERM", "detail": f"{wid} contains forbidden label {lbl!r}"})
        if "light/dark" in low or "theme toggle" in low:
            defects.append({"code": "UI.THEME_TOGGLE_OUTSIDE_SETTINGS", "detail": f"{wid} exposes theme toggle on main HUD"})

    # Law 1: Single-source-of-truth UIStroke consistency across sibling chrome
    stroke_widths = [float(w["stroke_px"]) for w in widgets if isinstance(w.get("stroke_px"), (int, float)) and float(w["stroke_px"]) > 0]
    if stroke_widths:
        s_min, s_max = min(stroke_widths), max(stroke_widths)
        if s_max / max(s_min, 0.5) > 1.5:
            defects.append({
                "code": "UI.STROKE_INCONSISTENT",
                "detail": f"UIStroke widths vary from {s_min}px to {s_max}px (> 1.5x variance across HUD)",
            })

    for i in range(len(widgets)):
        for j in range(i + 1, len(widgets)):
            if _rects_overlap(widgets[i], widgets[j]):
                defects.append({
                    "code": "UI.WIDGET_OVERLAP",
                    "detail": f"{widgets[i]['id']} {widgets[i]['rect']} overlaps {widgets[j]['id']} {widgets[j]['rect']}",
                })

    # Enforce generous >= 14px border padding inside panels + check image aspect ratio distortion <= 1.35x
    panels = [w for w in widgets if w.get("kind") == "panel"]
    for w in widgets:
        wid = w["id"]
        x0, y0, x1, y1 = w["rect"]
        ww, wh = x1 - x0, y1 - y0
        nat = w.get("asset_natural_size")
        if isinstance(nat, list) and len(nat) == 2 and not w.get("slice_9", False):
            nw, nh = float(nat[0]), float(nat[1])
            if nw > 0 and nh > 0 and ww > 0 and wh > 0:
                ar_widget = ww / wh
                ar_nat = nw / nh
                ratio_diff = max(ar_widget / ar_nat, ar_nat / ar_widget)
                if ratio_diff > 1.35:
                    defects.append({
                        "code": "UI.ASPECT_DISTORTION",
                        "detail": f"{wid} stretched {ratio_diff:.2f}x ({ww}x{wh} vs natural {int(nw)}x{int(nh)}) without 9-slice",
                    })

        if w.get("kind") != "panel":
            for p in panels:
                px0, py0, px1, py1 = p["rect"]
                if x0 >= px0 and y0 >= py0 and x1 <= px1 and y1 <= py1:
                    min_pad = min(x0 - px0, y0 - py0, px1 - x1, py1 - y1)
                    if min_pad < 14:
                        defects.append({
                            "code": "UI.PANEL_SQUEEZED",
                            "detail": f"{wid} sits {min_pad}px from {p['id']} border (< 14px padding)",
                        })

    return {
        "ok": len(defects) == 0,
        "viewport": f"{vw}x{vh}",
        "widget_count": len(widgets),
        "min_contrast_ratio": round(min_contrast, 2),
        "defects": defects,
    }


def _check_grey_opaque_preview(png_path: Path, layout_json: Path) -> list[dict[str, str]]:
    """Reject solid opaque grey rectangular hero preview boxes inside HUD renders."""
    if not png_path.exists() or not layout_json.exists():
        return []
    data = json.loads(layout_json.read_text(encoding="utf-8"))
    vw, vh = int(data.get("width", 0)), int(data.get("height", 0))
    hero_w = next((w for w in data.get("widgets", []) if w.get("id") == "banner_hero_preview"), None)
    if hero_w is None:
        return []
    im = Image.open(png_path).convert("RGB")
    if im.size != (vw, vh):
        return []
    x0, y0, x1, y1 = (int(v) for v in hero_w["rect"])
    if (x1 - x0) < 24 or (y1 - y0) < 24:
        return []
    arr = np.asarray(im, dtype=np.float32) / 255.0
    p = 6
    corners = [
        arr[y0 + 1 : y0 + 1 + p, x0 + 1 : x0 + 1 + p],
        arr[y0 + 1 : y0 + 1 + p, x1 - 1 - p : x1 - 1],
        arr[y1 - 1 - p : y1 - 1, x0 + 1 : x0 + 1 + p],
        arr[y1 - 1 - p : y1 - 1, x1 - 1 - p : x1 - 1],
    ]
    means = [np.mean(c, axis=(0, 1)) for c in corners]
    stds = [float(np.std(c)) for c in corners]
    is_grey_flat = all(
        0.24 < float(np.mean(m)) < 0.62 and float(np.max(m) - np.min(m)) < 0.045 and s < 0.015
        for m, s in zip(means, stds)
    )
    if is_grey_flat and float(np.std(means)) < 0.025:
        return [{
            "code": "UI.GREY_OPAQUE_PREVIEW",
            "detail": f"{png_path.name}: banner_hero_preview corners form a flat opaque grey box",
        }]
    return []


def run_full_audit(
    *,
    images: list[Path] | None = None,
    layouts: list[Path] | None = None,
    meshes: list[Path] | None = None,
    scene_graph: Path | None = None,
) -> dict[str, Any]:
    """Run full visual, UI layout, mesh v2.00, and sightline QA audit."""
    all_defects: list[dict[str, str]] = []
    image_reports = []
    for p in images or []:
        r = audit_render_image(p)
        image_reports.append(r)
        all_defects.extend(r["defects"])

    layout_reports = []
    for p in layouts or []:
        r = audit_hud_layout(p)
        layout_reports.append(r)
        all_defects.extend(r["defects"])

    for img_p in images or []:
        for lay_p in layouts or []:
            all_defects.extend(_check_grey_opaque_preview(img_p, lay_p))

    all_defects.extend(audit_character_quality(images or []))

    mesh_reports = []
    for p in meshes or []:
        r = MESH_IO.validate_mesh_v2(p)
        mesh_reports.append({"path": str(p), **r})
        for err in r["errors"]:
            all_defects.append({"code": "MESH.VALIDATION_FAILED", "detail": f"{p.name}: {err}"})

    sg_report: dict[str, Any] | None = None
    if scene_graph and scene_graph.exists():
        sg = json.loads(scene_graph.read_text(encoding="utf-8"))
        sight = float(sg.get("clear_sightline_studs", 0.0))
        overlaps = int(sg.get("aabb_overlaps", 0))
        sg_defects: list[dict[str, str]] = []
        if sight < 35.0:
            sg_defects.append({"code": "WORLD.SHORT_SIGHTLINE", "detail": f"clear_sightline_studs={sight} < 35.0"})
        if overlaps > 0:
            sg_defects.append({"code": "WORLD.AABB_OVERLAP", "detail": f"aabb_overlaps={overlaps} > 0"})
        sg_report = {"ok": len(sg_defects) == 0, "clear_sightline_studs": sight, "aabb_overlaps": overlaps, "defects": sg_defects}
        all_defects.extend(sg_defects)

    score = max(0, 100 - len(all_defects) * 25)
    if all_defects:
        score = min(score, 88)
        grade = "B" if score >= 75 else "C" if score >= 50 else "F"
    else:
        grade = "S" if score >= 95 else "A" if score >= 85 else "B" if score >= 70 else "C" if score >= 50 else "F"
    return {
        "ok": len(all_defects) == 0,
        "craft_score": score,
        "craft_grade": grade,
        "defect_count": len(all_defects),
        "defects": all_defects,
        "images": image_reports,
        "layouts": layout_reports,
        "meshes": mesh_reports,
        "scene_graph": sg_report,
    }


def _discover_project_targets(project_dir: Path) -> tuple[list[Path], list[Path], list[Path], Path | None]:
    images: list[Path] = []
    layouts: list[Path] = []
    meshes: list[Path] = []
    scene_graph: Path | None = None

    for qa_root in (project_dir / ".openro" / "qa", project_dir / "qa"):
        if qa_root.is_dir():
            images.extend(sorted(qa_root.glob("*.png")))
            layouts.extend(sorted(qa_root.glob("hud_layout_*.json")))
    for p in sorted(project_dir.rglob("*.mesh")):
        meshes.append(p)
    for sg in (project_dir / "scene" / "scene_graph.json", project_dir / ".openro" / "scene_graph.json"):
        if sg.exists():
            scene_graph = sg
            break
    return images, layouts, meshes, scene_graph


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Strict visual, HUD layout, and mesh v2.00 QA audit")
    parser.add_argument("project_dir_pos", nargs="?", default=None, help="Optional project directory to auto-discover QA assets")
    parser.add_argument("--project-dir", default=None, help="Optional project directory to auto-discover QA assets")
    parser.add_argument("--images", nargs="*", default=[])
    parser.add_argument("--layouts", nargs="*", default=[])
    parser.add_argument("--meshes", nargs="*", default=[])
    parser.add_argument("--scene-graph", default=None)
    args = parser.parse_args(argv)

    images = [Path(p) for p in args.images]
    layouts = [Path(p) for p in args.layouts]
    meshes = [Path(p) for p in args.meshes]
    scene_graph = Path(args.scene_graph) if args.scene_graph else None

    pdir_arg = args.project_dir or args.project_dir_pos
    if pdir_arg:
        d_img, d_lay, d_mesh, d_sg = _discover_project_targets(Path(pdir_arg))
        if not images:
            images = d_img
        if not layouts:
            layouts = d_lay
        if not meshes:
            meshes = d_mesh
        if scene_graph is None:
            scene_graph = d_sg

    rep = run_full_audit(
        images=images,
        layouts=layouts,
        meshes=meshes,
        scene_graph=scene_graph,
    )
    print(json.dumps(rep, indent=2))
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
