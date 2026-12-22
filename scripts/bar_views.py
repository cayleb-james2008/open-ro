#!/usr/bin/env python3
"""Reference-matched view gate: every screen beside its reference view, with numbers that can fail.

    bar_views.py MANIFEST --ours CAPTURE_DIR -o sheet.jpg [--json report.json] [--only name,name]

MANIFEST (JSON): {"defaults": {limits}, "views": [{"name", "ref", "ours", "ref_crop"?, "ours_crop"?, limits}]}
  ref        image path (~ and paths relative to the manifest are allowed); ours is relative to --ours.
  *_crop     [x0, y0, x1, y1] fractions, to cut HUD, facecams and letterboxes out of the comparison.
  limits     min_saturation, max_brightness, min_brightness, min_detail_ratio (ours detail / ref detail).

Exit 0 only if every view passes; a missing capture or reference fails. Calibrate every manifest on a
build the owner rejected: a gate that passes it is not a gate (playbook 33-comparable-bar-loop.md).
The numbers never replace a fresh judge: give the sheet to a reviewer who did not build the screens.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bar_check  # noqa: E402  (reuse its look() so both gates measure the same thing)

CELL_W, CELL_H, PAD, BAR = 640, 360, 8, 44


def load(path: Path, crop: list[float] | None) -> Image.Image:
    image = Image.open(path).convert("RGB")
    if crop:
        width, height = image.size
        x0, y0, x1, y1 = crop
        image = image.crop((int(x0 * width), int(y0 * height), int(x1 * width), int(y1 * height)))
    return image


def resolve(raw: str, base: Path) -> Path:
    path = Path(raw).expanduser()
    return path if path.is_absolute() else base / path


def judge_view(view: dict, limits: dict, ref: Image.Image, ours: Image.Image) -> dict:
    ref_m, our_m = bar_check.look([ref]), bar_check.look([ours])
    failures = []
    if our_m["saturation"] < limits.get("min_saturation", 0.0):
        failures.append(f"saturation {our_m['saturation']:.2f} < {limits['min_saturation']:.2f}")
    if our_m["brightness"] > limits.get("max_brightness", 1.0):
        failures.append(f"brightness {our_m['brightness']:.2f} > {limits['max_brightness']:.2f}")
    if our_m["brightness"] < limits.get("min_brightness", 0.0):
        failures.append(f"brightness {our_m['brightness']:.2f} < {limits['min_brightness']:.2f}")
    ratio = our_m["detail"] / max(ref_m["detail"], 1e-6)
    if ratio < limits.get("min_detail_ratio", 0.0):
        failures.append(f"detail {ratio:.2f}x ref < {limits['min_detail_ratio']:.2f}x")
    return {"name": view["name"], "ref": ref_m, "ours": our_m, "detail_ratio": ratio, "failures": failures}


def fit(image: Image.Image) -> Image.Image:
    cell = Image.new("RGB", (CELL_W, CELL_H), (16, 16, 16))
    copy = image.copy()
    copy.thumbnail((CELL_W, CELL_H), Image.LANCZOS)
    cell.paste(copy, ((CELL_W - copy.width) // 2, (CELL_H - copy.height) // 2))
    return cell


def draw_sheet(rows: list[tuple[dict, Image.Image | None, Image.Image | None]], out: Path) -> None:
    sheet = Image.new("RGB", (CELL_W * 2 + PAD * 3, (CELL_H + BAR + PAD) * len(rows) + PAD), (28, 28, 28))
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 17)
    except OSError:
        font = ImageFont.load_default()
    for index, (result, ref, ours) in enumerate(rows):
        top = PAD + index * (CELL_H + BAR + PAD)
        verdict = "PASS" if not result["failures"] else "FAIL: " + "; ".join(result["failures"])
        draw.text((PAD, top), f"{result['name']}  (left = reference, right = ours)", fill=(235, 235, 235), font=font)
        draw.text((PAD, top + 21), verdict, fill=(90, 230, 110) if verdict == "PASS" else (255, 120, 90), font=font)
        for column, image in enumerate((ref, ours)):
            if image is not None:
                sheet.paste(fit(image), (PAD + column * (CELL_W + PAD), top + BAR))
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, quality=90)


def run(manifest_path: Path, ours_dir: Path, out: Path, only: set[str] | None = None) -> dict:
    manifest = json.loads(manifest_path.read_text())
    base = manifest_path.resolve().parent
    rows, results = [], []
    for view in manifest["views"]:
        if only and view["name"] not in only:
            continue
        limits = {**manifest.get("defaults", {}), **view}
        ref_path, our_path = resolve(view["ref"], base), ours_dir / view["ours"]
        missing = [f"missing {label} {path}" for label, path in (("reference", ref_path), ("capture", our_path))
                   if not path.is_file()]
        if missing:
            result = {"name": view["name"], "failures": missing}
            rows.append((result, None, None))
        else:
            ref, ours = load(ref_path, view.get("ref_crop")), load(our_path, view.get("ours_crop"))
            result = judge_view(view, limits, ref, ours)
            rows.append((result, ref, ours))
        results.append(result)
    if not results:
        raise SystemExit("no views selected")
    draw_sheet(rows, out)
    return {"views": results, "passed": all(not r["failures"] for r in results), "sheet": str(out)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--ours", type=Path, required=True)
    parser.add_argument("-o", "--out", type=Path, required=True)
    parser.add_argument("--json", type=Path)
    parser.add_argument("--only", help="comma-separated view names")
    args = parser.parse_args(argv)
    only = set(args.only.split(",")) if args.only else None
    report = run(args.manifest, args.ours, args.out, only)
    if args.json:
        args.json.write_text(json.dumps(report, indent=1))
    for result in report["views"]:
        print(f"{'PASS' if not result['failures'] else 'FAIL'} {result['name']}: {'; '.join(result['failures'])}")
    print(("PASS" if report["passed"] else "FAIL") + f" bar_views -> {report['sheet']}")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
