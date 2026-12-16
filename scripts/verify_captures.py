#!/usr/bin/env python3
"""Real-PNG verification for Studio playtest captures.

A capture is proof only if it is a real PNG of the expected viewport showing
actual rendered pixels. This gate rejects renamed files, truncated or corrupt
chunks, blank or single-colour frames and wrong viewport sizes, so a failed or
placeholder capture cannot pass as a desktop/mobile screenshot.

    python3 scripts/verify_captures.py check shot.png --viewport desktop
    python3 scripts/verify_captures.py check phone.png --viewport mobile
    python3 scripts/verify_captures.py check captures/*_844x390.png --viewport mobile --json

Viewports: desktop is 1920x1080. mobile is 844x390 (Roblox phone landscape) or
844x448 (taller phone). Pass --viewport NAME, or --width/--height for an exact
custom size. The signature, IHDR and chunk-CRC checks need only the standard
library; the pixel checks need Pillow. Exit 0 only when every capture passes.
"""

from __future__ import annotations

import argparse
import json
import struct
import sys
import zlib
from pathlib import Path
from typing import Any

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
VIEWPORTS: dict[str, tuple[tuple[int, int], ...]] = {
    "desktop": ((1920, 1080),),
    "mobile": ((844, 390), (844, 448)),
}
MIN_UNIQUE_COLORS = 8
MIN_STDDEV = 2.0


def parse_chunks(data: bytes) -> tuple[list[tuple[str, bytes]], list[str]]:
    """Split a PNG into (type, payload) chunks, verifying every chunk CRC."""
    problems: list[str] = []
    chunks: list[tuple[str, bytes]] = []
    if not data.startswith(PNG_SIGNATURE):
        return chunks, ["not a PNG: signature missing (a renamed JPEG/WebP is not a capture)"]
    pos = len(PNG_SIGNATURE)
    while pos + 8 <= len(data):
        (length,) = struct.unpack(">I", data[pos : pos + 4])
        ctype = data[pos + 4 : pos + 8]
        payload = data[pos + 8 : pos + 8 + length]
        crc_bytes = data[pos + 8 + length : pos + 12 + length]
        if len(payload) != length or len(crc_bytes) != 4:
            problems.append(f"truncated chunk {ctype.decode('latin-1', 'replace')!r}")
            break
        (crc,) = struct.unpack(">I", crc_bytes)
        if zlib.crc32(ctype + payload) & 0xFFFFFFFF != crc:
            problems.append(f"bad CRC in chunk {ctype.decode('latin-1', 'replace')!r} (corrupt)")
        chunks.append((ctype.decode("latin-1"), payload))
        pos += 12 + length
        if ctype == b"IEND":
            break
    if pos != len(data):
        problems.append(f"{len(data) - pos} trailing bytes after the last chunk")
    return chunks, problems


def read_ihdr(chunks: list[tuple[str, bytes]]) -> tuple[int, int, dict[str, Any]]:
    meta: dict[str, Any] = {}
    for ctype, payload in chunks:
        if ctype != "IHDR":
            continue
        if len(payload) != 13:
            raise ValueError(f"IHDR is {len(payload)} bytes, expected 13")
        width, height, bit_depth, color_type, comp, filt, interlace = struct.unpack(">IIBBBBB", payload)
        meta = {
            "bit_depth": bit_depth,
            "color_type": color_type,
            "compression": comp,
            "filter": filt,
            "interlace": interlace,
        }
        return width, height, meta
    raise ValueError("no IHDR chunk")


def pixel_problems(path: Path) -> tuple[list[str], dict[str, Any]]:
    """Blank/flat-frame detection. Needs Pillow; reports a clear error without it."""
    try:
        from PIL import Image, ImageStat
    except ImportError:
        return ["pixel check skipped: Pillow is not installed (pip install pillow)"], {}
    try:
        with Image.open(path) as opened:
            opened.load()
            rgb = opened.convert("RGB")
    except Exception as exc:  # Pillow raises several types for a broken stream
        return [f"Pillow cannot decode it: {exc}"], {}
    colors = rgb.getcolors(maxcolors=1_000_000)
    unique = len(colors) if colors is not None else 1_000_000
    stat = ImageStat.Stat(rgb)
    spread = max(stat.stddev) if stat.stddev else 0.0
    info = {"unique_colors": unique, "max_channel_stddev": round(spread, 2)}
    problems: list[str] = []
    if unique < MIN_UNIQUE_COLORS:
        problems.append(f"only {unique} unique colour(s): blank or placeholder frame")
    if spread <= MIN_STDDEV:
        problems.append(f"flat frame (channel stddev {spread:.2f} <= {MIN_STDDEV}): nothing rendered")
    return problems, info


def check_capture(path: Path, allowed_sizes: tuple[tuple[int, int], ...] | None) -> dict[str, Any]:
    result: dict[str, Any] = {"path": str(path), "ok": False, "problems": [], "meta": {}}
    if not path.is_file():
        result["problems"].append("file does not exist")
        return result
    data = path.read_bytes()
    chunks, problems = parse_chunks(data)
    result["problems"].extend(problems)
    try:
        width, height, meta = read_ihdr(chunks)
    except ValueError as exc:
        result["problems"].append(str(exc))
        return result
    meta["width"], meta["height"] = width, height
    if not any(ctype == "IDAT" for ctype, _ in chunks):
        result["problems"].append("no IDAT chunk: no image data")
    if not any(ctype == "IEND" for ctype, _ in chunks):
        result["problems"].append("no IEND chunk: truncated file")
    if allowed_sizes is not None and (width, height) not in allowed_sizes:
        expected = " or ".join(f"{w}x{h}" for w, h in allowed_sizes)
        result["problems"].append(f"viewport {width}x{height} is not {expected}")
    px_problems, px_meta = pixel_problems(path)
    result["problems"].extend(px_problems)
    meta.update(px_meta)
    result["meta"] = meta
    result["ok"] = not result["problems"]
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    chk = sub.add_parser("check", help="verify captures are real non-blank PNGs")
    chk.add_argument("captures", nargs="+", help="PNG capture paths")
    chk.add_argument("--viewport", choices=sorted(VIEWPORTS), help="expected viewport preset")
    chk.add_argument("--width", type=int, help="exact expected width (with --height)")
    chk.add_argument("--height", type=int, help="exact expected height (with --width)")
    chk.add_argument("--json", action="store_true", help="machine-readable report")
    args = parser.parse_args()

    allowed: tuple[tuple[int, int], ...] | None = None
    if args.viewport:
        allowed = VIEWPORTS[args.viewport]
    if args.width is not None or args.height is not None:
        if args.width is None or args.height is None:
            parser.error("--width and --height go together")
        allowed = ((args.width, args.height),)
    if allowed is None:
        parser.error("say which screen this is: --viewport desktop|mobile, or --width and --height")

    results = [check_capture(Path(p), allowed) for p in args.captures]
    if args.json:
        print(json.dumps(results, indent=2))
    else:
        for result in results:
            status = "PASS" if result["ok"] else "FAIL"
            meta = result["meta"]
            dims = f" {meta['width']}x{meta['height']}" if "width" in meta else ""
            print(f"{status} {result['path']}{dims}")
            for problem in result["problems"]:
                print(f"  - {problem}")
    return 0 if all(result["ok"] for result in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
