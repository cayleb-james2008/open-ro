#!/usr/bin/env python3
"""Batch runner for the voxel pipeline: many sheets in, checked models out, one command.

A character used to take several separate commands (cut, carve, edit, build, check,
render, sheet) plus looking between them, and a sheet with its views packed too
tightly wasted a whole run before anyone noticed. This script wraps the one-command
route in scripts/voxel_forge.py ("run", which already sequences cut, carve, edit,
build, check, render and sheet) and adds, per job:

  pre-check  the sheet, before any Blender work: exactly three separated views on a
             near-white background, feet on one shared baseline, nothing cropped at
             the edges. The views are then re-laid with 48 px white gutters into
             <out>/sheet-split.png and the forge runs on that copy, so the model is
             identical to running the forge on the original sheet. An unusable
             sheet fails fast, in seconds, with the reason.
  record     <out>/batch.json: pass/fail, fingerprint, triangles, silhouette IoU,
             per-step and total timings, and the hashes the skip rule below uses.
  skip       a rebuild is skipped when the sheet hash, the settings and the edits
             hash are unchanged and the output folder already holds files whose
             hashes match the recorded fingerprint. Use --force to rebuild anyway.
  parallel   --jobs N runs N jobs at once (default 2); each build is its own
             Blender process inside the forge, so jobs do not interact.

One labelled contact sheet (<out-dir>/contact-sheet.png, or --contact-sheet PATH)
stacks every model's renders/compare_views.png, so a whole batch is reviewed in
one picture.

Jobs come from a JSON file or the command line. The JSON file is a list of jobs
(or {"defaults": {...}, "jobs": [...]}; defaults merge under each job):

  [{"sheet": "nami.png", "name": "Nami", "studs": 5, "height": 96,
    "edits": "nami-edits.json", "out": "nami"},
   {"sheet": "ichigo.png", "name": "Ichigo", "studs": 5, "height": 96, "out": "ichigo"}]

Job keys: sheet (required), name (default: the sheet's file name), studs (5),
height (96), colors (24), edits, parts, look (per-character voxel_look config
JSON, passed to the forge as --look-config), glow, views ("front,side,back"),
side_faces (left), texture (atlas), flip_forward (false), size (480), out,
preview (threejs|blender, default threejs: the forge's --preview), idle (false:
also run the Blender render for idle grading with a threejs preview). preview
and idle ride in settings, hence in the inputs hash, but are excluded from the
model-settings match in _settings_match (like size), so changing only the
preview does not force a model rebuild.
A relative sheet/edits/parts/look path resolves against the jobs file's folder; a
relative out resolves against --out-dir when given, else the jobs file's folder;
with no out at all it is <out-dir>/<name>.

Examples:

  python3 scripts/voxel_batch.py jobs.json --jobs 2 --out-dir art/3d/batch1
  python3 scripts/voxel_batch.py --sheet sheet.png --name Nami --studs 5 --height 96 --out art/3d/nami
  python3 scripts/voxel_batch.py --job '{"sheet": "a.png", "name": "A", "out": "a"}' --jobs 2

Exit 0 when every job passes, 1 when any job fails, 2 on a usage error (no jobs,
duplicate output folders, bad job JSON). The forge and the check are not modified;
this script only drives them.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

GUTTER = 48          # white space around and between the views in sheet-split.png
MIN_GUTTER = 16      # least white between two views on the incoming sheet, in px
EDGE_PX = 4          # a view this close to (or on) an edge counts as cropped
WHITE_MIN = 240      # least channel value for the sheet background to count as white
TOL = 28             # background tolerance, the same default the forge cut uses


def _sha(path) -> str | None:
    p = Path(path)
    if not p.is_file():
        return None
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_json(path):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return None


def _write_json(path, data) -> None:
    Path(path).write_text(json.dumps(data, indent=1))


# --------------------------------------------------------------------------- pre-check

def precheck_sheet(sheet, out) -> dict:
    """Three separated views on white, one baseline, nothing cropped; re-lay at 48 px.

    Returns the pre-check record. Sheet-split.png is written whenever three panels
    were found, even if another check then fails, so the sheet can be inspected.
    """
    import voxel_forge as vf

    sheet, out = Path(sheet), Path(out)
    t0 = time.time()
    rep = {"pass": False, "problems": [], "sheet": str(sheet), "panels": [],
           "gutters_px": [], "baseline_bottoms": [], "background_rgb": None,
           "size": None, "sheet_split": None, "sheet_split_sha256": None}
    if not sheet.is_file():
        rep["problems"].append(f"sheet not found: {sheet}")
        rep["seconds"] = round(time.time() - t0, 2)
        return rep
    try:
        from PIL import Image

        img = Image.open(sheet).convert("RGB")
    except Exception as e:
        rep["problems"].append(f"cannot read the sheet as an image: {e}")
        rep["seconds"] = round(time.time() - t0, 2)
        return rep
    w, h = img.size
    rep["size"] = [w, h]
    if w < 200 or h < 200:
        rep["problems"].append(f"sheet is only {w}x{h}; a reference sheet needs room for three full-body views")
    fg, bg = vf.foreground(img, TOL)
    rep["background_rgb"] = [int(v) for v in bg]
    if min(bg) < WHITE_MIN:
        rep["problems"].append(
            f"background is not white (border colour {[int(v) for v in bg]}); "
            f"the sheet needs a flat near-white background (every channel >= {WHITE_MIN})")
    panels = vf.find_panels(fg)
    rep["panels"] = [list(p) for p in panels]
    if len(panels) != 3:
        rep["problems"].append(
            f"found {len(panels)} separated view(s), need exactly 3 (front, side, back); "
            "the views are packed too tightly or missing — redraw the sheet with clear "
            "white space between the views")
        rep["seconds"] = round(time.time() - t0, 2)
        return rep
    gutters = [panels[i + 1][0] - panels[i][2] for i in range(len(panels) - 1)]
    rep["gutters_px"] = gutters
    rep["baseline_bottoms"] = [p[3] for p in panels]
    for i, g in enumerate(gutters):
        if g < MIN_GUTTER:
            rep["problems"].append(
                f"views {i + 1} and {i + 2} are only {g} px apart; packed views merge "
                f"into one when cut, so leave at least {MIN_GUTTER} px of white between views")
    spread = max(rep["baseline_bottoms"]) - min(rep["baseline_bottoms"])
    tol = max(8, round(0.015 * h))
    if spread > tol:
        rep["problems"].append(
            f"feet are not on one baseline (view bottoms at y={rep['baseline_bottoms']}, "
            f"spread {spread} px over the {tol} px allowed); redraw with all three feet on one line")
    for i, (x0, y0, x1, y1) in enumerate(panels):
        margins = {"left": x0, "top": y0, "right": w - x1, "bottom": h - y1}
        near = [f"{side} edge ({px}px)" for side, px in margins.items() if px <= EDGE_PX]
        if near:
            rep["problems"].append(
                f"view {i + 1} is cropped at the {', '.join(near)}; keep every view inside the sheet")
        if y1 - y0 < max(40, 0.35 * h) or x1 - x0 < 32:
            rep["problems"].append(
                f"view {i + 1} is only {x1 - x0}x{y1 - y0} px, too small for a full-body view")
    # re-lay: the same tight crops, 48 px of white around and between, feet aligned
    out.mkdir(parents=True, exist_ok=True)
    split = out / "sheet-split.png"
    cw = sum(p[2] - p[0] for p in panels) + GUTTER * (len(panels) + 1)
    ch = max(p[3] - p[1] for p in panels) + GUTTER * 2
    canvas = Image.new("RGB", (cw, ch), (255, 255, 255))
    x = GUTTER
    for x0, y0, x1, y1 in panels:
        canvas.paste(img.crop((x0, y0, x1, y1)), (x, ch - GUTTER - (y1 - y0)))
        x += (x1 - x0) + GUTTER
    canvas.save(split)
    rep["sheet_split"] = str(split)
    rep["sheet_split_sha256"] = _sha(split)
    rep["pass"] = not rep["problems"]
    rep["seconds"] = round(time.time() - t0, 2)
    return rep


# --------------------------------------------------------------------------- jobs

def _resolve(rel, base: Path) -> Path:
    p = Path(rel)
    return p if p.is_absolute() else base / p


def normalize_job(raw, *, base_dir: Path, batch_out_dir: Path | None, index: int) -> dict:
    if not isinstance(raw, dict):
        raise ValueError(f"job {index + 1} is not a JSON object")
    sheet_raw = raw.get("sheet") or raw.get("sheet_path")
    if not sheet_raw:
        raise ValueError(f"job {index + 1} has no sheet path (key 'sheet')")
    sheet = _resolve(sheet_raw, base_dir)
    name = str(raw.get("name") or sheet.stem)
    if not all(c.isalnum() or c in "-_" for c in name):
        raise ValueError(f"job {index + 1}: name {name!r} must be letters, digits, '-' or '_' (it becomes the model file name)")
    side_faces = raw.get("side_faces", "left")
    if side_faces not in ("left", "right"):
        raise ValueError(f"job {index + 1} ({name}): side_faces must be 'left' or 'right'")
    texture = raw.get("texture", "atlas")
    if texture not in ("atlas", "palette"):
        raise ValueError(f"job {index + 1} ({name}): texture must be 'atlas' or 'palette'")
    preview = str(raw.get("preview", "threejs")).lower()
    if preview not in ("threejs", "blender"):
        raise ValueError(f"job {index + 1} ({name}): preview must be 'threejs' or 'blender'")
    out_raw = raw.get("out") or raw.get("output_dir") or raw.get("output") or raw.get("dir")
    if out_raw:
        out = Path(out_raw)
        if not out.is_absolute():
            out = (batch_out_dir or base_dir) / out
    else:
        out = (batch_out_dir or base_dir) / name
    edits = _resolve(raw["edits"], base_dir) if raw.get("edits") else None
    parts = _resolve(raw["parts"], base_dir) if raw.get("parts") else None
    look = _resolve(raw["look"], base_dir) if raw.get("look") else None
    settings = {"name": name, "studs": float(raw.get("studs", 5.0)), "height": int(raw.get("height", 96)),
                "colors": int(raw.get("colors", 24)), "views": str(raw.get("views", "front,side,back")),
                "side_faces": side_faces, "texture": texture, "glow": raw.get("glow"),
                "flip_forward": bool(raw.get("flip_forward", False)), "size": int(raw.get("size", 480)),
                "preview": preview, "idle": bool(raw.get("idle", False))}
    return {"sheet": sheet, "name": name, "out": out, "edits": edits, "parts": parts, "look": look,
            "settings": settings}


def load_jobs(args) -> list:
    raw_jobs, base_dir = [], Path.cwd()
    if args.jobs_file:
        data = _load_json(args.jobs_file)
        if data is None:
            raise ValueError(f"cannot read jobs file {args.jobs_file} as JSON")
        base_dir = Path(args.jobs_file).resolve().parent
        if isinstance(data, dict) and isinstance(data.get("jobs"), list):
            defaults = data.get("defaults") or {}
            raw_jobs = [{**defaults, **j} if isinstance(j, dict) else j for j in data["jobs"]]
        elif isinstance(data, list):
            raw_jobs = data
        elif isinstance(data, dict):
            raw_jobs = [data]
        else:
            raise ValueError(f"jobs file {args.jobs_file} must be a list of jobs or an object with a 'jobs' list")
    for text in args.job or []:
        try:
            raw_jobs.append(json.loads(text))
        except ValueError as e:
            raise ValueError(f"--job is not valid JSON: {e}")
    if args.sheet:
        raw_jobs = [{"sheet": args.sheet, "name": args.name, "studs": args.studs, "height": args.height,
                     "colors": args.colors, "edits": args.edits, "parts": args.parts, "glow": args.glow,
                     "look": getattr(args, "look_config", None),
                     "views": args.views_opt, "side_faces": args.side_faces, "out": args.out,
                     "size": args.render_size, "flip_forward": args.flip_forward,
                     "preview": getattr(args, "preview", None), "idle": getattr(args, "idle", False)}]
        raw_jobs = [{k: v for k, v in raw_jobs[0].items() if v is not None}]
    if args.jobs_file and (args.job or args.sheet):
        raise ValueError("give jobs either as a JSON file, or as --job/--sheet on the command line, not both")
    if not raw_jobs:
        raise ValueError("no jobs: pass a jobs JSON file, a --job '{...}' per job, or --sheet/--name/--out for one job")
    batch_out = Path(args.out_dir) if args.out_dir else None
    jobs = [normalize_job(j, base_dir=base_dir, batch_out_dir=batch_out, index=i) for i, j in enumerate(raw_jobs)]
    outs = [str(j["out"]) for j in jobs]
    if len(set(outs)) != len(outs):
        raise ValueError("two jobs share the same output folder; give each job its own out folder")
    return jobs


# --------------------------------------------------------------------------- one job

def _fingerprint_now(out: Path, name: str):
    return {"model": _sha(out / "model.vox.json"),
            "texture": _sha(out / "build" / f"{name}_atlas.png")}


def _settings_match(run: dict, job: dict) -> bool:
    # Model-building settings only: size/preview/idle change renders, not the
    # model fingerprint, so they are deliberately not compared here (they are
    # still in settings, hence in inputs_sha256, via run_job's payload).
    s = run.get("settings") or {}
    want = job["settings"]
    keys = ("height", "colors", "views", "side_faces", "texture", "glow", "flip_forward")
    if any(s.get(k) != want[k] for k in keys) or float(s.get("studs", -1)) != want["studs"]:
        return False
    for key, path in (("edits", job["edits"]), ("parts", job["parts"])):
        if path is None:
            if run.get(key) is not None:
                return False
        elif _load_json(path) != run.get(key):
            return False
    look = job.get("look")
    want_look_sha = _sha(look) if look is not None else None
    if s.get("look_config_sha256") != want_look_sha:
        return False
    return True



def _fp_equal(a, b) -> bool:
    """The forge records fingerprints truncated to 16 hex chars; a full hash matches its prefix."""
    if not isinstance(a, dict) or not isinstance(b, dict):
        return False
    for k in ("model", "texture"):
        x, y = a.get(k), b.get(k)
        if x is None or y is None:
            if x is not y:
                return False
        elif x != y and not (x.startswith(y) or y.startswith(x)):
            return False
    return True


def _reusable(job: dict, inputs_sha: str, split_sha: str | None):
    """(fingerprint, triangles, iou, steps) from a previous run, or None to rebuild."""
    out, name = job["out"], job["name"]
    fp = _fingerprint_now(out, name)
    if fp["model"] is None or not (out / "build" / f"{name}.fbx").is_file() \
            or not (out / "renders" / "compare_views.png").is_file():
        return None
    batch = _load_json(out / "batch.json") or {}
    if batch.get("inputs_sha256") == inputs_sha and _fp_equal(batch.get("fingerprint"), fp) and batch.get("pass"):
        return fp, batch.get("triangles"), batch.get("silhouette_iou"), (batch.get("timings") or {}).get("steps", [])
    run = _load_json(out / "run.json") or {}
    if run.get("sheet_sha") == split_sha and _fp_equal(run.get("fingerprint"), fp) and run.get("pass") \
            and _settings_match(run, job):
        return fp, run.get("triangles"), run.get("silhouette_iou"), run.get("steps", [])
    return None


def run_job(job: dict, *, blender, force: bool) -> dict:
    t0 = time.time()
    out, name, s = job["out"], job["name"], job["settings"]
    out.mkdir(parents=True, exist_ok=True)
    sheet_sha = _sha(job["sheet"])
    edits_sha = _sha(job["edits"]) if job["edits"] else None
    parts_sha = _sha(job["parts"]) if job["parts"] else None
    look_sha = _sha(job["look"]) if job.get("look") else None
    rec = {"name": name, "sheet": str(job["sheet"]), "sheet_sha256": sheet_sha, "out": str(out),
           "settings": s, "edits": str(job["edits"]) if job["edits"] else None, "edits_sha256": edits_sha,
           "parts": str(job["parts"]) if job["parts"] else None, "parts_sha256": parts_sha,
           "look": str(job["look"]) if job.get("look") else None, "look_sha256": look_sha,
           "pass": False, "status": "failed", "problems": [], "fingerprint": None,
           "triangles": None, "silhouette_iou": None, "timings": {}}
    missing = [f"{label} not found: {p}" for label, p in
               (("edits file", job["edits"]), ("parts file", job["parts"]),
                ("look config file", job.get("look"))) if p is not None and not p.is_file()]
    if missing:
        rec["problems"] = missing
        rec["timings"] = {"total": round(time.time() - t0, 2)}
        _write_json(out / "batch.json", rec)
        return rec
    pre = precheck_sheet(job["sheet"], out)
    rec["precheck"] = {k: pre[k] for k in ("pass", "problems", "seconds", "panels", "gutters_px",
                                           "baseline_bottoms", "background_rgb", "size", "sheet_split")}
    rec["sheet_split"] = pre["sheet_split"]
    if not pre["pass"]:
        rec["problems"] = pre["problems"]
        rec["status"] = "failed"
        rec["timings"] = {"precheck": pre["seconds"], "total": round(time.time() - t0, 2)}
        _write_json(out / "batch.json", rec)
        return rec
    payload = {"sheet_sha256": sheet_sha, "sheet_split_sha256": pre["sheet_split_sha256"],
               "settings": s, "edits_sha256": edits_sha, "parts_sha256": parts_sha,
               "look_sha256": look_sha}
    inputs_sha = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    rec["inputs_sha256"] = inputs_sha
    if not force:
        reused = _reusable(job, inputs_sha, pre["sheet_split_sha256"])
        if reused:
            fp, tris, iou, steps = reused
            rec.update({"pass": True, "status": "skipped", "fingerprint": fp, "triangles": tris,
                        "silhouette_iou": iou,
                        "timings": {"precheck": pre["seconds"], "forge": 0.0,
                                    "total": round(time.time() - t0, 2), "steps": steps}})
            _write_json(out / "batch.json", rec)
            return rec
    cmd = [sys.executable, str(HERE / "voxel_forge.py"), "run", pre["sheet_split"],
           "--out", str(out), "--name", name, "--studs", str(s["studs"]), "--height", str(s["height"]),
           "--colors", str(s["colors"]), "--views", s["views"], "--side-faces", s["side_faces"],
           "--texture", s["texture"], "--size", str(s["size"])]
    if job["edits"]:
        cmd += ["--edits", str(job["edits"])]
    if job["parts"]:
        cmd += ["--parts", str(job["parts"])]
    if job.get("look"):
        cmd += ["--look-config", str(job["look"])]
    if s["glow"]:
        cmd += ["--glow", str(s["glow"])]
    if s.get("preview"):
        cmd += ["--preview", str(s["preview"])]
    if s.get("idle"):
        cmd += ["--idle"]
    if s["flip_forward"]:
        cmd += ["--flip-forward"]
    if blender:
        cmd += ["--blender", blender]
    tf = time.time()
    r = subprocess.run(cmd, capture_output=True, text=True)
    forge_secs = round(time.time() - tf, 2)
    run = _load_json(out / "run.json") or {}
    check = _load_json(out / "check.json") or {}
    rec["fingerprint"] = run.get("fingerprint") or _fingerprint_now(out, name)
    rec["triangles"] = run.get("triangles") or (check.get("measures") or {}).get("triangles")
    rec["silhouette_iou"] = run.get("silhouette_iou", (check.get("measures") or {}).get("silhouette_iou"))
    rec["problems"] = run.get("problems") or check.get("problems") or []
    rec["pass"] = bool(r.returncode == 0 and run.get("pass", check.get("pass", False)))
    rec["status"] = "built" if rec["pass"] else "failed"
    if not rec["pass"] and not rec["problems"]:
        rec["problems"] = [f"forge run failed (exit {r.returncode})"]
        tail = (r.stdout + r.stderr)[-1500:].strip()
        if tail:
            rec["problems"].append(tail)
    rec["timings"] = {"precheck": pre["seconds"], "forge": forge_secs,
                      "total": round(time.time() - t0, 2), "steps": run.get("steps", [])}
    _write_json(out / "batch.json", rec)
    return rec


# --------------------------------------------------------------------------- contact sheet

def build_contact_sheet(records, target: Path):
    """One labelled PNG stacking every model's compare_views.png. None when there are none."""
    from PIL import Image, ImageDraw, ImageFont

    rows = []
    for rec in records:
        p = Path(rec["out"]) / "renders" / "compare_views.png"
        if not p.is_file():
            continue
        im = Image.open(p).convert("RGB")
        if im.width > 1800:
            im = im.resize((1800, round(im.height * 1800 / im.width)), Image.LANCZOS)
        label = f"{rec['name']}  -  {'PASS' if rec['pass'] else 'FAIL'}"
        if rec.get("triangles") is not None:
            label += f"  -  {rec['triangles']} tris"
        if rec.get("silhouette_iou") is not None:
            label += f"  -  silhouette {rec['silhouette_iou']:.0%}"
        rows.append((label, im))
    if not rows:
        return None
    try:
        font = ImageFont.load_default(size=22)
    except (TypeError, ValueError):
        font = ImageFont.load_default()
    bar = 34
    width = max(im.width for _, im in rows)
    sheet = Image.new("RGB", (width, sum(im.height + bar for _, im in rows)), (255, 255, 255))
    d = ImageDraw.Draw(sheet)
    y = 0
    for label, im in rows:
        d.text((10, y + 7), label, fill=(20, 20, 20), font=font)
        sheet.paste(im, (0, y + bar))
        y += im.height + bar
    target.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(target)
    return target


# --------------------------------------------------------------------------- cli

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("jobs_file", nargs="?", help="JSON file with the job list (see the module docstring)")
    ap.add_argument("--job", action="append", help="one job as a JSON object; repeat for several jobs (instead of a jobs file)")
    ap.add_argument("--sheet", help="single-job shorthand: the sheet path (instead of a jobs file)")
    ap.add_argument("--name", help="single-job shorthand: model name")
    ap.add_argument("--studs", type=float, help="single-job shorthand: model height in studs (default 5)")
    ap.add_argument("--height", type=int, help="single-job shorthand: voxels tall (default 96)")
    ap.add_argument("--colors", type=int, help="single-job shorthand: palette size (default 24)")
    ap.add_argument("--edits", help="single-job shorthand: edits JSON file")
    ap.add_argument("--parts", help="single-job shorthand: parts overrides JSON file")
    ap.add_argument("--look-config", help="single-job shorthand: per-character voxel_look config JSON file")
    ap.add_argument("--glow", help="single-job shorthand: comma-separated hex colours that glow")
    ap.add_argument("--views-opt", dest="views_opt", default="front,side,back")
    ap.add_argument("--side-faces", choices=["left", "right"], default="left")
    ap.add_argument("--flip-forward", action="store_true")
    ap.add_argument("--preview", choices=["threejs", "blender"], default="threejs",
                    help="single-job shorthand: forge preview (default threejs)")
    ap.add_argument("--idle", action="store_true",
                    help="single-job shorthand: also run the Blender render for idle grading")
    ap.add_argument("--render-size", type=int,
                    help="single-job shorthand: render size in px (default 480)")
    ap.add_argument("--out", help="single-job shorthand: output folder")
    ap.add_argument("--out-dir", help="batch root: relative job outs resolve here, and the contact sheet is written here")
    ap.add_argument("--contact-sheet", help="where to write the labelled contact sheet (default <out-dir>/contact-sheet.png)")
    ap.add_argument("--jobs", type=int, default=2, help="jobs to run in parallel (default 2; each build is its own Blender process)")
    ap.add_argument("--force", action="store_true", help="rebuild even when the sheet, settings and edits are unchanged")
    ap.add_argument("--blender", help="Blender binary to pass to the forge (default: the forge finds it)")
    a = ap.parse_args(argv)
    try:
        jobs = load_jobs(a)
    except ValueError as e:
        ap.error(str(e))
    t0 = time.time()
    records = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, a.jobs)) as ex:
        futures = [ex.submit(run_job, job, blender=a.blender, force=a.force) for job in jobs]
        records = [f.result() for f in futures]
    wall = round(time.time() - t0, 1)
    if a.contact_sheet:
        target = Path(a.contact_sheet)
    elif a.out_dir:
        target = Path(a.out_dir) / "contact-sheet.png"
    else:
        parents = [Path(r["out"]).resolve().parent for r in records]
        root = Path(os.path.commonpath([str(p) for p in parents])) if parents else Path.cwd()
        target = root / "contact-sheet.png"
    contact = build_contact_sheet(records, target)
    summary = {"pass": all(r["pass"] for r in records), "jobs": len(records), "parallel": max(1, a.jobs),
               "seconds": wall, "contact_sheet": str(contact) if contact else None,
               "results": [{"name": r["name"], "pass": r["pass"], "status": r["status"], "out": r["out"],
                            "fingerprint": r["fingerprint"], "triangles": r["triangles"],
                            "silhouette_iou": r["silhouette_iou"],
                            "seconds": (r.get("timings") or {}).get("total"),
                            "problems": r["problems"]} for r in records]}
    print(json.dumps(summary, indent=1))
    return 0 if summary["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
