#!/usr/bin/env python3
"""Cheap pre-flight for a pixel-art game project, run BEFORE packing or Studio.

The Anime Pixel X takeover paid for these checks late (see
playbook/workflows/02b-pixel-fast-path.md): clip-scale/cell mismatch found after
a full repack (K4), stale Studio staging found from wrong captures (G1/E4),
review receipts silently stale after a repack changed sha256 (B/K lanes).
This script runs the same facts in seconds, before any of that work:

  1. frames exist     every image in .openro/art-manifest.json, and every clip
                      in PixelSprites.luau resolved through AssetIds.luau,
                      exists on disk; a recorded sha256 that no longer
                      matches the file is "manifest hash drift".
  2. cell/scale       per clip in PixelSprites.luau: PNG size == sheetSize,
                      cell height and scale agree across idle/attack/hit of a
                      kit, and the first frame's drawn height share
                      (alpha bbox height / cell height) matches idle within
                      --max-scale-drift (default 0.08, the K4 gate floor;
                      target was 0.03).
  3. staged assets    if a staged acl/ tree is found (or --staged-dir given):
                      every staged file hashes equal to its repo counterpart,
                      and every repo sprite under assets/ui/sprites is staged.
  4. review receipts  .openro/art-reviews/<sha>.json: the receipt must name
                      the file's current sha256, else it is stale and the
                      changed image needs a fresh cold grade.

Exit 1 with one plain line per problem, 0 when clean. Read-only: writes nothing.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from pathlib import Path

from PIL import Image

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}
STAGED_SUFFIXES = IMAGE_SUFFIXES | {".wav", ".ogg"}
CLIP_SUFFIXES = ("_attack2fx", "_attackfx", "_ultfx", "_codeartfx", "_attack",
                 "_idle", "_hit", "_fx1", "_fx2", "_fx", "_vfx")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _find(project: Path, name: str) -> Path | None:
    hits = sorted(p for p in project.rglob(name) if "build" not in p.parts)
    return hits[0] if hits else None


def asset_map(project: Path) -> dict[str, str]:
    """AssetIds name -> project-relative path, for rbxasset://<game>/... URIs."""
    path = _find(project, "AssetIds.luau")
    if not path:
        return {}
    out = {}
    for name, rel in re.findall(r'([A-Za-z0-9_]+)\s*=\s*"rbxasset://[^"/]+/([^"]+)"',
                                path.read_text(encoding="utf-8", errors="replace")):
        if rel.startswith("cards/"):
            out[name] = "assets/images/" + rel
        elif rel.startswith("ui/"):
            out[name] = "assets/" + rel
    return out


def parse_clips(project: Path) -> list[dict]:
    """PixelSprites.luau clips: asset name, scale, sheetSize, first frame geometry."""
    path = _find(project, "PixelSprites.luau")
    if not path:
        return []
    text = path.read_text(encoding="utf-8", errors="replace")
    clips = []
    starts = [m.start() for m in re.finditer(r"assetId\s*=", text)]
    for i, start in enumerate(starts):
        block = text[start:(starts[i + 1] if i + 1 < len(starts) else len(text))]
        head = re.search(r"assetId\s*=\s*(?:[A-Za-z0-9_.]+\.)?([A-Za-z0-9_]+)", block)
        sheet_m = re.search(r"sheetSize[^\n]*Vector2\.new\((\d+)\s*,\s*(\d+)\)", block)
        frame_m = re.search(r"offset\s*=\s*Vector2\.new\((-?\d+)\s*,\s*(-?\d+)\)\s*,\s*"
                            r"size\s*=\s*Vector2\.new\((\d+)\s*,\s*(\d+)\)", block, re.S)
        scale_m = re.search(r"\bscale\s*=\s*([0-9.]+)", block)
        if not (head and sheet_m and frame_m):
            continue
        clips.append({
            "asset": head.group(1),
            "scale": float(scale_m.group(1)) if scale_m else None,
            "sheet": (int(sheet_m.group(1)), int(sheet_m.group(2))),
            "offset": (int(frame_m.group(1)), int(frame_m.group(2))),
            "cell": (int(frame_m.group(3)), int(frame_m.group(4))),
        })
    return clips


def kit_of(asset: str) -> tuple[str, str]:
    for suffix in CLIP_SUFFIXES:
        if asset.endswith(suffix) and len(asset) > len(suffix):
            return asset[:-len(suffix)], suffix[1:]
    return asset, "other"


def drawn_share(png: Path, offset: tuple[int, int], cell: tuple[int, int]) -> float | None:
    ox, oy = offset
    with Image.open(png) as img:
        crop = img.convert("RGBA").crop((ox, oy, ox + cell[0], oy + cell[1]))
        bbox = crop.getchannel("A").getbbox()
    return None if bbox is None else (bbox[3] - bbox[1]) / cell[1]


def find_staged_dir(explicit: str | None = None) -> Path | None:
    if explicit:
        return Path(explicit).expanduser()
    env = os.environ.get("VINEGAR_CONTENT_DIR")
    roots = [Path(env).expanduser()] if env else []
    roots += [Path.home() / ".var/app/org.vinegarhq.Vinegar/data/vinegar/versions",
              Path.home() / ".local/share/vinegar/versions"]
    candidates = []
    for root in roots:
        if (root / "acl").is_dir():
            candidates.append(root / "acl")
        candidates += [p / "content/acl" for p in sorted(root.glob("version-*"))] if root.is_dir() else []
    candidates = [c for c in candidates if c.is_dir()]
    return max(candidates, key=lambda p: p.stat().st_mtime) if candidates else None


def repo_counterpart(project: Path, rel: Path) -> Path | None:
    for cand in (project / rel, project / "assets" / rel, project / "assets/images" / rel):
        if cand.is_file():
            return cand
    return None


def collect_problems(project: Path, staged_dir: str | Path | None = None,
                     max_scale_drift: float = 0.08) -> list[str]:
    project = Path(project)
    problems: list[str] = []
    if not project.is_dir():
        return [f"project dir missing: {project}"]

    # 1. manifest frames exist, recorded hashes still match the files
    manifest_path = project / ".openro/art-manifest.json"
    if manifest_path.is_file():
        try:
            artifacts = json.loads(manifest_path.read_text()).get("artifacts", {})
        except (ValueError, OSError) as exc:
            problems.append(f"unreadable art manifest {manifest_path}: {exc}")
            artifacts = {}
        for rel in sorted(artifacts):
            if Path(rel).suffix.lower() not in IMAGE_SUFFIXES:
                continue
            file = project / rel
            if not file.is_file():
                problems.append(f"missing frame file in manifest: {rel}")
            elif artifacts[rel].get("sha256") and sha256(file) != artifacts[rel]["sha256"]:
                problems.append(f"manifest hash drift: {rel} recorded "
                                f"{artifacts[rel]['sha256'][:12]} != file {sha256(file)[:12]} "
                                "(image changed since record; re-record and re-grade)")

    # 2. PixelSprites clips: files, sheetSize, per-kit cell height/scale, drawn share
    assets = asset_map(project)
    kits: dict[str, dict[str, dict]] = {}
    for clip in parse_clips(project):
        rel = assets.get(clip["asset"], f"assets/ui/sprites/{clip['asset']}.png")
        file = project / rel
        kit, clip_name = kit_of(clip["asset"])
        kits.setdefault(kit, {})[clip_name] = {**clip, "file": file, "rel": rel}
        if not file.is_file():
            problems.append(f"missing frame file for clip {clip['asset']}: {rel}")
            continue
        with Image.open(file) as img:
            size = img.size
        if size != clip["sheet"]:
            problems.append(f"sheetSize mismatch for {clip['asset']}: config "
                            f"{clip['sheet'][0]}x{clip['sheet'][1]} != PNG size {size[0]}x{size[1]} ({rel})")
    for kit in sorted(kits):
        by_clip = kits[kit]
        body = {name: c for name, c in by_clip.items() if name in ("idle", "attack", "hit")}
        heights = {c["cell"][1] for c in body.values()}
        if len(heights) > 1:
            problems.append(f"cell height differs within kit {kit}: "
                            + ", ".join(f"{n}={c['cell'][1]}" for n, c in sorted(body.items())))
        if "idle" in body:
            for name in ("attack", "hit"):
                if name in body and body["idle"]["scale"] is not None \
                        and body[name]["scale"] != body["idle"]["scale"]:
                    problems.append(f"scale differs within kit {kit}: idle={body['idle']['scale']} "
                                    f"{name}={body[name]['scale']}")
            idle = body["idle"]
            if idle["file"].is_file():
                idle_share = drawn_share(idle["file"], idle["offset"], idle["cell"])
                for name in ("attack", "hit"):
                    other = body.get(name)
                    if not other or not other["file"].is_file():
                        continue
                    share = drawn_share(other["file"], other["offset"], other["cell"])
                    if share is None:
                        problems.append(f"empty first frame in kit {kit} {name}: {other['rel']}")
                    elif idle_share and abs(share / idle_share - 1) > max_scale_drift:
                        problems.append(f"clip scale drift in kit {kit}: {name} drawn share "
                                        f"{share:.3f} vs idle {idle_share:.3f} "
                                        f"(>{max_scale_drift:.0%} apart; the K4 scale pop)")

    # 3. staged assets hash-equal repo files, repo sprites all staged
    staged = find_staged_dir(str(staged_dir) if staged_dir else None)
    if staged_dir and not Path(staged_dir).expanduser().is_dir():
        problems.append(f"staged dir not found: {staged_dir}")
    elif staged:
        for file in sorted(p for p in staged.rglob("*")
                           if p.is_file() and p.suffix.lower() in STAGED_SUFFIXES
                           and not p.name.startswith("_")):
            rel = file.relative_to(staged)
            repo = repo_counterpart(project, rel)
            if repo is None:
                problems.append(f"staged file has no repo counterpart: {rel}")
            elif sha256(file) != sha256(repo):
                problems.append(f"staged hash != repo hash: {rel} (repo {repo.relative_to(project)})")
        sprites_dir = project / "assets/ui/sprites"
        if sprites_dir.is_dir():
            for file in sorted(sprites_dir.glob("*.png")):
                if not (staged / "ui/sprites" / file.name).is_file():
                    problems.append(f"staged missing repo sprite: assets/ui/sprites/{file.name}")

    # 4. review receipts still name the current bytes of the file they graded
    reviews_dir = project / ".openro/art-reviews"
    if reviews_dir.is_dir():
        for receipt in sorted(reviews_dir.glob("*.json")):
            try:
                data = json.loads(receipt.read_text())
            except (ValueError, OSError) as exc:
                problems.append(f"unreadable review receipt {receipt.name}: {exc}")
                continue
            sha = data.get("sha256")
            if sha and sha != receipt.stem:
                problems.append(f"review receipt mismatch: {receipt.name} names {str(sha)[:12]}")
            path = data.get("path")
            if path and sha:
                file = project / path
                if not file.is_file():
                    problems.append(f"review receipt for missing file: {path} ({receipt.name})")
                elif sha256(file) != sha:
                    problems.append(f"stale review receipt for {path}: receipt {str(sha)[:12]} "
                                    f"!= current file {sha256(file)[:12]} (re-grade the changed image)")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--project", required=True, help="game project dir")
    parser.add_argument("--staged-dir", help="staged acl/ tree (default: Vinegar content discovery)")
    parser.add_argument("--max-scale-drift", type=float, default=0.08,
                        help="allowed idle-vs-attack/hit drawn-share drift (default 0.08)")
    args = parser.parse_args(argv)
    problems = collect_problems(Path(args.project), staged_dir=args.staged_dir,
                                max_scale_drift=args.max_scale_drift)
    if not args.staged_dir and find_staged_dir() is None:
        print("note: staged check skipped (no staged dir found; pass --staged-dir)")
    for problem in problems:
        print(f"- {problem}")
    if problems:
        print(f"pixel fast check: {len(problems)} problem(s) in {args.project}")
        return 1
    print(f"pixel fast check OK: {args.project}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
