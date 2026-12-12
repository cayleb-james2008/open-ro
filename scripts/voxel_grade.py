#!/usr/bin/env python3
"""Automatic voxel-model grader: objective measures + a fresh vision judge.

Why this exists (owner, 2026-12-12): our own model routes were scored by fresh
agents at 4-8/10 and we kept going. This grader is harsh on purpose, anchored
on owner-approved examples, and runs with no person in the loop so every
variant can be scored the same way.

Rubric (owner's words, first gate first):
  1. recognizable    - reads as the named character from the pin and sheet
  2. game_distance   - still reads at game size (small on screen)
  3. face            - face readable: eyes/mouth land, symmetric, not smeared
  4. hands_blocks    - hands are solid Roblox blocks: no fingers, no grooves
  5. silhouette_black- silhouette readable in pure black
  6. flat_clean_colour - flat clean colours, no banding/speckle/stray voxels
  7. proportions     - head about 1/3 of height, body not a slab (real depth)
  8. shipped_quality - would this pass in a shipped Roblox game?

Anchors: SHIP examples are the owner-confirmed Ember Warden and Glowcap
renders (skills/openro-quality/voxel-model-from-sheet/example/). The
owner-liked sheet-r6big.png references are the identity standard a model
must match. Our current carve outputs are the known-bad band (see
--calibrate and research/auto-grader-calibration.md).

Usage:
  voxel_grade.py MODEL_FOLDER [--pin PIN.jpg] [--sheet SHEET.png]
  voxel_grade.py IMAGE.png [...] [--pin ...] [--sheet ...]
  voxel_grade.py --calibrate [--json-out OUT.json]
  voxel_grade.py --no-vision ...     objective measures only (verdict capped)

Vision judge: spawns a fresh `opencode run` session (default model
opencode-go/muse-ember-1.1-free, the standing subagent model) with one
contact board attached: pin, sheet panels, model front/side/back,
black-silhouette strip, game-size strip, and the SHIP anchor strip.
The judge only scores; this script applies the verdict gates so scores
cannot drift into a SHIP by politeness.

Verdict gates (deterministic, script-side):
  SLOP     recognizable < 5, or combined < 5
  SHIP     combined >= 7.0, recognizable >= 8, no criterion below 5, model kind only
           (gate calibrated 2026-12-12: owner-confirmed anchors land 7.28-7.48,
           current models land <=4.97; sheets are 2D refs and never SHIP)
  ITERATE  everything else (including objective-only runs: never SHIP)
combined = 0.75 * vision_mean + 0.25 * objective_score when vision ran.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

CRITERIA = (
    "recognizable",
    "game_distance",
    "face",
    "hands_blocks",
    "silhouette_black",
    "flat_clean_colour",
    "proportions",
    "shipped_quality",
)

OPEN_RO = Path(__file__).resolve().parent.parent
EXAMPLE_DIR = OPEN_RO / "skills/openro-quality/voxel-model-from-sheet/example"
SHIP_ANCHORS = (EXAMPLE_DIR / "ember-warden", EXAMPLE_DIR / "glowcap")
SNIPE_REFS = Path("/home/cayleb/Work/projects/snipe-for-anime-pixel/refs/characters")

# folder-name fragment -> refs/characters/<dir> for pin/sheet auto lookup
AUTO_REF_KEYS = {
    "nami": "nami",
    "tony-tony-chopper": "tony-tony-chopper",
    "roronoa-zoro": "roronoa-zoro",
    "sanji": "sanji",
    "ichigo": "ichigo-kurosaki",
    "sung-jinwoo": "sung-jinwoo",
}

RUBRIC_TEXT = """You are a harsh grader for voxel character models destined for a shipped Roblox game.
Score ONLY the model panels. Be harsh: 8+ means shippable as-is next to polished
Roblox games; 5 means "recognizable but visibly amateur"; below 5 means slop.
Do not be polite. Do not average away a fatal flaw.

Board layout, left to right: [pin reference] [sheet front/side/back] [model front,
model side, model back] [model silhouette in black] [model at game size] then a
SHIP anchor strip (owner-confirmed good examples: Ember Warden, Glowcap).

Criteria (0-10 each):
1. recognizable - FIRST GATE. From the model panels alone, is this obviously the
   named character (hair, outfit, signature props/colours from pin+sheet)? If a
   player could not name the character, score <=4 no matter how tidy it is.
2. game_distance - shrink it mentally to ~48px tall on a phone: does identity and
   the face survive? Blurry speckle detail fails here.
3. face - readable FOR THIS STYLE. The SHIP anchors have minimal faces (two dot
   or bar eyes, sometimes no mouth) and that passes when the eyes are symmetric,
   visible and clean. Smeared, lopsided, one-eye-bigger, eyes hidden under hair,
   or a face from the back view fails.
4. hands_blocks - hands must be solid Roblox-style blocks. Finger separations,
   grooves, claws, or melted mitts fail. Missing/blob hands fail.
5. silhouette_black - in the pure-black strip, can you still tell the character,
   pose and props? Compare with the anchors: a simple chunky figure passes; a
   featureless rectangle where head, torso and legs merge into one slab fails.
6. flat_clean_colour - flat clean colour areas. Banding, noisy speckle clusters,
   stray floating voxels, random light/dark single voxels fail.
7. proportions - head about 1/3 of total height (unless pin/sheet show a chibi
   character), limbs distinct, legs separated. The SIDE view must read as a
   figure in depth like the anchors' sides (head/hair, torso, arms or props at
   visibly different depths). A sheer rectangle with one front-back line for
   the whole body scores <=3 here; a simple but readable side scores 6-7.
8. shipped_quality - overall: would this pass in a shipped Roblox game next to
   the SHIP anchors? A model as clean and readable as the anchors scores 7-8
   even if simple; below the anchors' cleanliness is 5 or less.
Reply with ONLY one JSON object, no prose:
{"recognizable":0,"game_distance":0,"face":0,"hands_blocks":0,
 "silhouette_black":0,"flat_clean_colour":0,"proportions":0,
 "shipped_quality":0,"named_character_guess":"max 4 words",
 "worst_flaw":"one line"}"""


# --------------------------------------------------------------------------- io

def _need_pil():
    try:
        import numpy  # noqa: F401
        from PIL import Image  # noqa: F401
    except ImportError as e:  # pragma: no cover
        sys.exit(f"voxel_grade needs Pillow and numpy ({e})")


def load_json(path: Path):
    try:
        return json.loads(path.read_text())
    except Exception:
        return {}


def folder_measures(folder: Path) -> dict:
    """Structural numbers already recorded next to a built model, if any."""
    out = {}
    check = load_json(folder / "check.json")
    m = check.get("measures", {}) if isinstance(check, dict) else {}
    for key in ("triangles", "head_fraction_fbx", "silhouette_iou", "size_studs", "height_studs"):
        if key in m:
            out[key] = m[key]
    if "part_depth_fbx" in m:
        out["part_depth_fbx"] = m["part_depth_fbx"]
    for cand in list(folder.glob("build/*.json")) + [folder / "build.json"]:
        build = load_json(cand)
        if isinstance(build, dict) and "palette" in build:
            out.setdefault("palette", build.get("palette"))
            out.setdefault("voxels", build.get("voxels"))
            break
    return out


def panel_crops(image):
    """Split a compare sheet into fg column-clusters (sheet/model panels)."""
    import numpy as np
    from PIL import Image

    rgb = np.asarray(image.convert("RGB")).astype(int)
    border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
    bg = np.median(border, axis=0)
    # panels alternate white/grey backgrounds; fg = far from BOTH panel bgs
    far_white = np.abs(rgb - np.array([255, 255, 255])).max(axis=2) > 40
    far_grey = np.abs(rgb - np.array([225, 229, 232])).max(axis=2) > 40
    fg = far_white & far_grey
    cols = fg.any(axis=0)
    runs, start, last = [], None, None
    gap = max(8, image.width // 60)
    for i, f in enumerate(cols):
        if f:
            if start is None:
                start = i
            elif i - last - 1 > gap:
                runs.append((start, last + 1))
                start = i
            last = i
    if start is not None:
        runs.append((start, last + 1))
    panels = []
    for x0, x1 in runs:
        sub = fg[:, x0:x1]
        rows = np.where(sub.any(axis=1))[0]
        if len(rows) == 0 or sub.sum() < 200:
            continue
        y0, y1 = int(rows.min()), int(rows.max()) + 1
        panels.append(image.crop((int(x0), y0, int(x1), y1)))
    return panels


def find_panels_for(target: Path):
    """Return (sheet_panels, model_panels) PIL images, either may be []."""
    from PIL import Image

    if target.is_file():
        panels = panel_crops(Image.open(target))
        return [], panels[:3] if len(panels) >= 2 else [Image.open(target)]
    compare = target / "renders/compare_views.png"
    if not compare.is_file():
        compare = target / "compare_views.png"
    if compare.is_file():
        panels = panel_crops(Image.open(compare))
        if len(panels) >= 6:
            return panels[0::2][:3], panels[1::2][:3]  # sheet, model alternating
        if panels:
            return [], panels[:3]
    renders = target / "renders"
    model = []
    for name in ("front_ortho.png", "side_ortho.png", "back_ortho.png"):
        p = renders / name
        if p.is_file():
            model.append(Image.open(p))
    if not model:
        for name in ("front.png", "side.png", "back.png"):
            p = target / "views" / name
            if p.is_file():
                model.append(Image.open(p))
    return [], model


def auto_refs(target: Path):
    name = target.name.lower()
    for key, refdir in AUTO_REF_KEYS.items():
        if key in name:
            base = SNIPE_REFS / refdir
            pins = sorted(base.glob("pin-*.jpg")) or sorted(base.glob("*.jpg"))
            sheet = base / "sheet-r6big.png"
            return (pins[0] if pins else None, sheet if sheet.is_file() else None)
    return None, None


# --------------------------------------------------------------------- measures

def fg_mask(rgb):
    import numpy as np

    border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
    bg = np.median(border, axis=0)
    return np.abs(rgb - bg).max(axis=2) > 28


def label_components(mask):
    """Run-length two-pass labelling. Returns (labels, count)."""
    import numpy as np

    h, w = mask.shape
    labels = np.zeros((h, w), dtype=int)
    parent = [0]

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    nxt = 1
    for y in range(h):
        row = mask[y]
        x = 0
        while x < w:
            if not row[x]:
                x += 1
                continue
            x0 = x
            while x < w and row[x]:
                x += 1
            lab = prev = 0
            for xx in range(x0, x):
                for yy, ll in ((y - 1, labels[y - 1, xx] if y else 0),):
                    if ll:
                        if lab == 0:
                            lab = ll
                        else:
                            union(lab, ll)
                labels[y, xx] = lab or 0
            if lab == 0:
                lab = nxt
                parent.append(nxt)
                nxt += 1
                for xx in range(x0, x):
                    labels[y, xx] = lab
            else:
                for xx in range(x0, x):
                    labels[y, xx] = lab
    roots = {}
    for v in np.unique(labels):
        if v:
            roots[int(v)] = find(int(v))
    remap = {r: i + 1 for i, r in enumerate(sorted(set(roots.values())))}
    out = np.zeros_like(labels)
    for v, r in roots.items():
        out[labels == v] = remap[r]
    return out, len(remap)


def crop_to_fg(image):
    import numpy as np

    rgb = np.asarray(image.convert("RGB")).astype(int)
    fg = fg_mask(rgb)
    ys, xs = np.where(fg)
    if len(ys) == 0:
        return image, fg
    box = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
    return image.crop(box), fg[box[1]:box[3], box[0]:box[2]]


def band_width(mask, lo, hi):
    import numpy as np

    h = mask.shape[0]
    band = mask[int(h * lo):max(int(h * hi), int(h * lo) + 1)]
    if band.size == 0 or not band.any():
        return 0
    cols = np.where(band.any(axis=0))[0]
    return int(cols.max() - cols.min() + 1)


def objective_measures(front, side, folder_json):
    import numpy as np
    from PIL import Image

    m = {}
    if front is None:
        m["error"] = "no front render/panel found"
        return m, 0.0, ["no-front-render"]
    crop, fg = crop_to_fg(front)
    rgb = np.asarray(crop.convert("RGB")).astype(int)
    h, w = fg.shape
    m["front_size_px"] = [int(w), int(h)]
    m["fill_ratio"] = round(float(fg.mean()), 3) if fg.size else 0
    m["aspect_w_h"] = round(w / max(h, 1), 3)

    # colour count + near-duplicates (significant colours only)
    pix = rgb[fg]
    if len(pix):
        uniq, counts = np.unique(pix, axis=0, return_counts=True)
        m["colours_exact"] = int(len(uniq))
        keep = counts >= max(8, len(pix) // 2000)
        sig = uniq[keep].astype(float)
        m["colours_significant"] = int(len(sig))
        reps = []
        for c in sig:
            if not any(np.abs(c - r).max() <= 20 for r in reps):
                reps.append(c)
        m["colour_clusters_near20"] = int(len(reps))
        m["near_duplicate_ratio"] = round(1 - len(reps) / max(len(sig), 1), 3)

    # banding / speckle proxies from neighbour colour steps
    if w > 2 and h > 2:
        right = np.abs(rgb[:, :-1] - rgb[:, 1:]).max(axis=2)
        both_r = fg[:, :-1] & fg[:, 1:]
        denom = max(int(both_r.sum()), 1)
        m["soft_step_frac"] = round(float(((right > 2) & (right <= 24) & both_r).sum() / denom), 4)
        m["hard_edge_frac"] = round(float(((right > 24) & both_r).sum() / denom), 4)
        down = np.abs(rgb[:-1] - rgb[1:]).max(axis=2)
        both_d = fg[:-1] & fg[1:]
        iso = ((right[:-1] > 24) & both_r[:-1]) & ((down[:, :-1] > 24) & both_d[:, :-1])
        m["speckle_frac"] = round(float(iso.sum() / max(int(fg.sum()), 1)), 5)

    # stray components at reduced height (<=256px), main component excluded
    small_h = min(h, 256)
    small_w = max(1, round(w * small_h / max(h, 1)))
    small_mask = np.asarray(Image.fromarray((fg * 255).astype("uint8")).resize((small_w, small_h), Image.NEAREST)) > 0
    if small_mask.any():
        labels, _ = label_components(small_mask)
        sizes = np.bincount(labels.ravel())[1:]
        if len(sizes):
            main = int(sizes.max())
            strays = int(((sizes < main * 0.02) & (sizes >= 2)).sum())
            m["stray_components_small"] = strays
            m["components_total_small"] = int(len(sizes))
    # game-size silhouette survival at 32px tall
    g32 = np.asarray(Image.fromarray((fg * 255).astype("uint8")).resize((max(1, round(w / max(h, 1) * 32)), 32), Image.NEAREST)) > 0
    if g32.any():
        glabels, _ = label_components(g32)
        gsizes = np.bincount(glabels.ravel())[1:]
        m["game32_largest_share"] = round(float(gsizes.max() / g32.sum()), 3) if len(gsizes) else 0
        m["game32_fill"] = round(float(g32.mean()), 3)

    # side depth: torso-band width ratio side/front (slab detector)
    if side is not None:
        _, sfg = crop_to_fg(side)
        fw = band_width(fg, 0.35, 0.65)
        sw = band_width(sfg, 0.35, 0.65)
        m["depth_ratio_torso_band"] = round(sw / max(fw, 1), 3)
        m["side_front_width_ratio"] = round(sfg.shape[1] / max(w, 1), 3)

    # merged robe/legs: fraction of bottom-band rows with a real gap between legs
    bot = fg[int(h * 0.62):int(h * 0.92)]
    if bot.size:
        gap_rows = 0
        for row in bot:
            idx = np.where(row)[0]
            if len(idx) and (np.diff(idx) > 3).any():
                gap_rows += 1
        m["leg_gap_rows_frac"] = round(gap_rows / max(bot.shape[0], 1), 3)

    # head height estimate: rows until the span narrows below 55% of head width
    spans = []
    for row in fg:
        idx = np.where(row)[0]
        spans.append(int(idx.max() - idx.min() + 1) if len(idx) else 0)
    head_w = max(spans[:max(h // 3, 1)]) if spans else 0
    head_end = h // 3
    for i, s in enumerate(spans):
        if i > h // 6 and s < 0.55 * head_w:
            head_end = i
            break
    m["head_height_ratio_est"] = round(head_end / max(h, 1), 3)

    # face: dark runs (eyes) and bright-on-dark runs in the eye band
    head_h = max(int(h * 0.38), 1)
    lum = rgb[:head_h].mean(axis=2)
    ey0, ey1 = int(head_h * 0.30), max(int(head_h * 0.68), int(head_h * 0.30) + 1)
    face_fg = fg[:head_h][ey0:ey1]
    band_lum = lum[ey0:ey1]

    def runs_of(mask2d):
        cols = mask2d.any(axis=0)
        out, run = [], 0
        for c in cols:
            if c:
                run += 1
            elif run:
                out.append(run)
                run = 0
        if run:
            out.append(run)
        return [r for r in out if r >= max(2, w // 60)]

    dark_runs = runs_of(face_fg & (band_lum < 80))
    bright_runs = runs_of(face_fg & (band_lum > 190))
    m["eye_dark_runs"] = dark_runs[:6]
    m["eye_bright_runs"] = bright_runs[:6]
    if len(dark_runs) >= 2:
        a, b = sorted(dark_runs, reverse=True)[:2]
        m["eye_symmetry_ratio"] = round(min(a, b) / max(a, b), 2)

    m.update({k: v for k, v in folder_json.items() if k not in m})

    # ---- transparent objective score (supporting evidence, capped weight) --
    score, flags = 10.0, []
    dr = m.get("depth_ratio_torso_band")
    if dr is not None:
        if dr < 0.32:
            score -= 2.5; flags.append(f"slab-side depth_ratio={dr}")
        elif dr < 0.48:
            score -= 1.2; flags.append(f"thin-side depth_ratio={dr}")
    hf = m.get("head_fraction_fbx", m.get("head_height_ratio_est"))
    if hf is not None and not (0.22 <= float(hf) <= 0.45):
        score -= 1.5; flags.append(f"head_fraction={hf}")
    if len(dark_runs) < 2 and len(bright_runs) < 2:
        score -= 1.0; flags.append("no readable eye pair (dark or bright)")
    sp = m.get("speckle_frac", 0)
    if sp > 0.015:
        score -= 2.0; flags.append(f"speckle={sp}")
    elif sp > 0.008:
        score -= 1.0; flags.append(f"speckle={sp}")
    if m.get("stray_components_small", 0) >= 3:
        score -= 1.0; flags.append(f"strays={m['stray_components_small']}")
    if m.get("near_duplicate_ratio", 0) > 0.92 and m.get("colours_significant", 0) > 150:
        score -= 1.0; flags.append("near-duplicate colour soup")
    hs = m.get("height_studs")
    if hs is not None and not (4.0 <= float(hs) <= 7.0):
        score -= 1.5; flags.append(f"height_studs={hs} (scale anomaly)")
    if m.get("leg_gap_rows_frac", 1) < 0.25:
        score -= 1.5; flags.append(f"merged robe/legs leg_gap_rows={m.get('leg_gap_rows_frac')}")
    if m.get("game32_largest_share", 1) < 0.9:
        score -= 1.0; flags.append(f"game32 splits share={m['game32_largest_share']}")
    return m, max(0.0, min(10.0, score)), flags


# ---------------------------------------------------------------------- vision

def fit(im, height):
    from PIL import Image

    if im is None:
        return None
    w, h = im.size
    if h == 0:
        return None
    nw = max(1, round(w * height / h))
    return im.convert("RGB").resize((nw, height), Image.LANCZOS)


def silhouette_panel(front, height=420):
    import numpy as np
    from PIL import Image, ImageOps

    if front is None:
        return None
    crop, fg = crop_to_fg(front)
    black = np.where(fg[:, :, None], np.array([10, 10, 10]), np.array([255, 255, 255])).astype("uint8")
    return fit(Image.fromarray(black), height)


def game_panel(front, height=64):
    if front is None:
        return None
    crop, _ = crop_to_fg(front)
    return fit(crop, height)


def anchor_front(folder: Path):
    panels = find_panels_for(folder)[1]
    return panels[0] if panels else None


def build_board(target, pin, sheet, sheet_panels, model_panels, kind="model"):
    from PIL import Image, ImageDraw

    H = 420
    items = []  # (label, image)
    if pin and Path(pin).is_file():
        items.append(("PIN", fit(Image.open(pin), H)))
    if kind != "sheet" and sheet and Path(sheet).is_file():
        sp = panel_crops(Image.open(sheet))
        for lab, p in zip(("SHEET front", "SHEET side", "SHEET back"), sp[:3]):
            items.append((lab, fit(p, H)))
    for lab, p in zip(("MODEL front", "MODEL side", "MODEL back"), (sheet_panels and model_panels) or model_panels):
        items.append((lab, fit(p, H)))
    if model_panels:
        sil = silhouette_panel(model_panels[0], H)
        if sil:
            items.append(("MODEL silhouette", sil))
    items = [(l, i) for l, i in items if i is not None]
    anchors = []
    for a in SHIP_ANCHORS:
        f = anchor_front(a)
        if f is not None:
            anchors.append(fit(f, 300))
    anchors = [a for a in anchors if a]

    label_h, pad = 26, 12
    main_w = sum(i.width for _, i in items) + pad * (len(items) + 1)
    main_h = H + label_h + pad * 2
    anchor_h = (300 + label_h + pad * 2) if anchors else 0
    board = Image.new("RGB", (max(main_w, 800), main_h + anchor_h), (235, 235, 235))
    draw = ImageDraw.Draw(board)
    x = pad
    for lab, im in items:
        draw.rectangle([x, pad, x + im.width, pad + label_h], fill=(30, 30, 30))
        draw.text((x + 4, pad + 6), lab, fill=(255, 255, 255))
        board.paste(im, (x, pad + label_h))
        x += im.width + pad
    if anchors:
        y = main_h + pad
        draw.rectangle([0, main_h, board.width, main_h + label_h], fill=(20, 80, 20))
        draw.text((8, main_h + 6), "SHIP ANCHORS (owner-confirmed good): Ember Warden | Glowcap", fill=(255, 255, 255))
        x = pad
        for im in anchors:
            board.paste(im, (x, y))
            x += im.width + pad
    # game-size strip in the empty right end of the anchor row (96px tall)
    if model_panels and anchors:
        g = game_panel(model_panels[0], 96)
        if g:
            board.paste(g, (board.width - g.width - pad, main_h + label_h + pad))
    return board


def vision_judge(board_path: Path, name: str, kind: str, model: str, timeout: int):
    prompt = (
        f"{RUBRIC_TEXT}\n\nTarget name: {name}. Target kind: {kind}. "
        + ("This target is the 2D reference SHEET itself, used as the standard; "
           "score it as the identity/quality standard a model must match.\n"
           if kind == "sheet" else
           "Score the MODEL panels against the pin/sheet identity.\n")
    )
    for attempt in (1, 2):
        try:
            proc = subprocess.run(
                ["opencode", "run", "--format", "json", "--model", model,
                 "--auto", "-f", str(board_path), prompt],
                capture_output=True, text=True, timeout=timeout,
            )
        except Exception as e:
            if attempt == 2:
                return None, f"vision spawn failed: {e}"
            continue
        texts = []
        for line in proc.stdout.splitlines():
            try:
                ev = json.loads(line)
            except Exception:
                continue
            if ev.get("type") == "text":
                texts.append(ev.get("part", {}).get("text", ""))
        blob = "\n".join(texts)
        start, end = blob.find("{"), blob.rfind("}")
        if start >= 0 and end > start:
            try:
                data = json.loads(blob[start:end + 1])
                scores = {c: float(data[c]) for c in CRITERIA if c in data}
                if len(scores) == len(CRITERIA):
                    return {"scores": scores, "guess": str(data.get("named_character_guess", ""))[:60],
                            "worst_flaw": str(data.get("worst_flaw", ""))[:160], "model": model}, None
            except Exception:
                pass
        if attempt == 2:
            return None, f"vision unparseable (exit={proc.returncode}): {blob[:200]!r}"
    return None, "vision failed"


# ----------------------------------------------------------------------- grade

def grade_one(target: Path, pin, sheet, kind, use_vision, model, keep_board=False):
    sheet_panels, model_panels = find_panels_for(target)
    folder_json = folder_measures(target) if target.is_dir() else {}
    front = model_panels[0] if model_panels else None
    side = model_panels[1] if len(model_panels) > 1 else None
    measures, obj_score, flags = objective_measures(front, side, folder_json)
    result = {
        "target": str(target), "kind": kind, "pin": str(pin) if pin else None,
        "sheet": str(sheet) if sheet else None, "measures": measures,
        "objective_score": round(obj_score, 2), "objective_flags": flags,
        "vision": None, "vision_error": None,
    }
    if use_vision:
        board = build_board(target, pin, sheet, sheet_panels, model_panels, kind)
        with tempfile.TemporaryDirectory(prefix="voxel-grade-") as td:
            bp = Path(td) / "board.png"
            board.save(bp)
            if keep_board:
                keep = Path("/home/cayleb/Work/scratch/voxel-grade-boards")
                keep.mkdir(parents=True, exist_ok=True)
                board.save(keep / (target.name.replace("/", "_") + "-board.png"))
            v, err = vision_judge(bp, target.name, kind, model, timeout=300)
        result["vision"] = v
        result["vision_error"] = err
    # combined + verdict gates
    if result["vision"]:
        vs = result["vision"]["scores"]
        vmean = sum(vs.values()) / len(vs)
        combined = 0.75 * vmean + 0.25 * obj_score
        result["vision_mean"] = round(vmean, 2)
    else:
        combined = obj_score
        result["vision_mean"] = None
    result["combined"] = round(combined, 2)
    rec = result["vision"]["scores"]["recognizable"] if result["vision"] else None
    vmin = min(result["vision"]["scores"].values()) if result["vision"] else None
    if rec is not None and rec < 5:
        verdict, why = "SLOP", f"first gate recognizable={rec:g} <5"
    elif combined < 5:
        verdict, why = "SLOP", f"combined={combined:.2f} <5"
    elif (result["vision"] and combined >= 7.0 and rec >= 8 and vmin >= 5 and kind != "sheet"):
        verdict, why = "SHIP", f"combined={combined:.2f}, recognizable={rec:g}, min criterion={vmin:g}"
    elif not result["vision"]:
        verdict, why = "ITERATE", "objective-only run: SHIP needs the vision judge"
    else:
        vmin_s = f"{vmin:g}" if vmin is not None else "-"
        verdict, why = "ITERATE", f"combined={combined:.2f} (vision min={vmin_s}, recognizable={rec:g})"
    result["verdict"] = verdict
    result["verdict_reason"] = why
    return result


def print_result(r):
    vs = r["vision"]["scores"] if r["vision"] else {}
    cells = " ".join(f"{c[:4]}={vs[c]:g}" if c in vs else f"{c[:4]}=-" for c in CRITERIA)
    print(f"{r['target']}")
    print(f"  verdict={r['verdict']} combined={r['combined']:.2f} objective={r['objective_score']:.2f} "
          f"vision_mean={r['vision_mean']}  [{cells}]")
    print(f"  reason: {r['verdict_reason']}")
    if r["vision"]:
        print(f"  guess={r['vision']['guess']!r} worst: {r['vision']['worst_flaw']}")
    if r["vision_error"]:
        print(f"  vision_error: {r['vision_error']}")
    if r["objective_flags"]:
        print(f"  objective flags: {'; '.join(r['objective_flags'])}")
    m = r["measures"]
    keys = ("depth_ratio_torso_band", "head_height_ratio_est", "head_fraction_fbx",
            "colours_significant", "near_duplicate_ratio", "speckle_frac",
            "stray_components_small", "eye_dark_runs", "eye_bright_runs",
            "triangles", "palette", "height_studs")
    print("  measures: " + ", ".join(f"{k}={m[k]}" for k in keys if k in m))


CALIBRATE_TARGETS = [
    # (label, path, kind)
    ("GOOD ember-warden", EXAMPLE_DIR / "ember-warden", "model"),
    ("GOOD glowcap", EXAMPLE_DIR / "glowcap", "model"),
    ("REF sheet nami", SNIPE_REFS / "nami/sheet-r6big.png", "sheet"),
    ("REF sheet roronoa-zoro", SNIPE_REFS / "roronoa-zoro/sheet-r6big.png", "sheet"),
    ("REF sheet sanji", SNIPE_REFS / "sanji/sheet-r6big.png", "sheet"),
    ("REF sheet ichigo-kurosaki", SNIPE_REFS / "ichigo-kurosaki/sheet-r6big.png", "sheet"),
]
BAD_TARGETS = [
    "/home/cayleb/Work/projects/snipe-for-anime-pixel/art/3d/nami-face-edit",
    "/home/cayleb/Work/projects/snipe-for-anime-pixel/art/3d/tony-tony-chopper-voxel",
    "/home/cayleb/Work/projects/snipe-for-anime-pixel/art/3d/roronoa-zoro-voxel",
    "/home/cayleb/Work/projects/snipe-for-anime-pixel/art/3d/sanji-voxel",
    "/home/cayleb/Work/projects/snipe-for-anime-pixel/art/3d/ichigo-voxel",
    "/home/cayleb/Work/projects/snipe-for-anime-pixel/art/3d/sung-jinwoo-voxel",
    "/home/cayleb/Work/projects/snipe-for-anime-pixel/art/3d/nami-r6",
    "/home/cayleb/Work/scratch/look-nami-v4",
    "/home/cayleb/Work/scratch/look-nami-v4-h128",
]
BAD_TARGETS = [(f"BAD {Path(p).name}", Path(p), "model") for p in BAD_TARGETS]


def refs_for(target: Path, kind: str):
    if kind == "sheet":
        pins = sorted(target.parent.glob("pin-*.jpg")) or sorted(target.parent.glob("*.jpg"))
        return (pins[0] if pins else None), target
    pin, sheet = auto_refs(target)
    return pin, sheet


def main(argv=None):
    ap = argparse.ArgumentParser(description="Harsh automatic voxel-model grader")
    ap.add_argument("targets", nargs="*", help="model folders or render/sheet images")
    ap.add_argument("--pin", default=None)
    ap.add_argument("--sheet", default=None)
    ap.add_argument("--kind", choices=("model", "sheet"), default="model")
    ap.add_argument("--no-vision", action="store_true", help="objective measures only")
    ap.add_argument("--model", default="opencode-go/muse-ember-1.1-free", help="vision judge model (opencode run -m)")
    ap.add_argument("--json-out", default=None)
    ap.add_argument("--calibrate", action="store_true", help="grade all anchors: good, sheet refs, known-bad")
    ap.add_argument("--keep-boards", action="store_true")
    args = ap.parse_args(argv)
    _need_pil()

    results = []
    if args.calibrate:
        labelled = [(lab, p, k) for lab, p, k in CALIBRATE_TARGETS + BAD_TARGETS]
        for lab, path, kind in labelled:
            pin, sheet = refs_for(path, kind)
            r = grade_one(path, pin, sheet, kind, not args.no_vision, args.model, args.keep_boards)
            r["label"] = lab
            results.append(r)
            print_result(r)
            print()
        # objective band for ALL owner-liked sheets (2D refs, not ship candidates)
        sheet_scores = []
        for sheet_path in sorted(SNIPE_REFS.glob("*/sheet-r6big.png")):
            _, panels = find_panels_for(sheet_path)
            if panels:
                _, sc, _ = objective_measures(panels[0], panels[1] if len(panels) > 1 else None, {})
                sheet_scores.append(sc)
        if sheet_scores:
            band = (min(sheet_scores), sorted(sheet_scores)[len(sheet_scores) // 2], max(sheet_scores))
            print(f"ALL {len(sheet_scores)} sheet-r6big refs (objective only, 2D): min={band[0]:.1f} median={band[1]:.1f} max={band[2]:.1f}")
        good = [r["combined"] for r in results if r.get("label", "").startswith("GOOD")]
        bad = [r["combined"] for r in results if r.get("label", "").startswith("BAD")]
        if good and bad:
            sep = min(good) > max(bad)
            print(f"SEPARATION good_min={min(good):.2f} bad_max={max(bad):.2f} separated={sep}")
            bad_verdicts_ok = all(r["verdict"] in ("ITERATE", "SLOP") for r in results if r.get("label", "").startswith("BAD"))
            print(f"BAD all ITERATE/SLOP: {bad_verdicts_ok}")
    else:
        if not args.targets:
            ap.error("give a target folder/image, or --calibrate")
        for t in args.targets:
            path = Path(t)
            if not path.exists():
                print(f"missing target: {t}", file=sys.stderr)
                continue
            pin = Path(args.pin) if args.pin else None
            sheet = Path(args.sheet) if args.sheet else None
            if pin is None and sheet is None:
                pin, sheet = (refs_for(path, args.kind) if args.kind == "sheet" else auto_refs(path))
            r = grade_one(path, pin, sheet, args.kind, not args.no_vision, args.model, args.keep_boards)
            results.append(r)
            print_result(r)
            print()
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(results, indent=1, default=str))
        print(f"wrote {args.json_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
