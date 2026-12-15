#!/usr/bin/env python3
"""Extract top layered full-body UGC suit candidates (`assetType in 65,67,68,72`) from cached Catalog queries,
render `~/Work/scratch/ugc_layered_suits_sheet.png` for visual inspection, and emit verified
hybrid (fullSuit layered + Classic R15 fallback) `CatalogOutfits.luau` modules with ZERO anime IP strings.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import curate_roblox_ugc_cast as base  # reuse CAST_SPECS, fetch_thumbnails, etc.

BORED_HEAD_ID = 18441475523  # KarkelKane Bored - Dynamic Head (from Bundle 405535 per Cosplay Forge)

PINNED_FULL_SUITS: dict[str, dict[str, Any]] = {
    "BlindfoldSensei": {"id": 100076928776528, "assetType": 65, "name": "Gojo (Pinned User Ref)"},
    "CursedKing": {"id": 138389064685206, "assetType": 65, "name": "Sukuna Heian Form (Pinned User Ref)"},
}

LAYERED_TYPES = {65, 67, 68, 72}


def _score_suit(item: dict[str, Any], tokens: list[str]) -> int:
    name = str(item.get("name", "")).strip()
    nl = name.lower()
    score = 0
    if any(t in nl for t in tokens):
        score += 20
    if int(item.get("assetType", 0)) == 65:
        score += 8  # Most full-body anime skins in Roblox UGC are ShirtAccessory (65) or JacketAccessory (67)
    elif int(item.get("assetType", 0)) == 67:
        score += 6
    if any(w in nl for w in ("aura", "sword", "katana", "shoes", "sandal", "pants", "shorts", "mask", "band")):
        score -= 12
    if any(w in nl for w in ("full", "suit", "form", "cosplay", "bundle", "avatar")):
        score += 5
    # Shorter names like "Luffy" or "Zoro (⛩️)" or "Goku (🔥)" are almost always the full-body character suits!
    if len(nl) <= 22:
        score += 4
    return score


def gather_layered_candidates(cache_path: Path) -> dict[str, list[dict[str, Any]]]:
    cache: dict[str, Any] = json.loads(cache_path.read_text()) if cache_path.is_file() else {}
    out: dict[str, list[dict[str, Any]]] = {}
    for spec in base.CAST_SPECS:
        key = spec["key"]
        toks = spec["match_tokens"]
        eq = urllib.parse.quote_plus(spec["hero_q"])
        url = f"https://catalog.roblox.com/v1/search/items/details?Category=3&Keyword={eq}&Limit=30"
        items = (cache.get(url) or {}).get("data") or []
        cands = []
        seen = set()
        if key in PINNED_FULL_SUITS:
            p = dict(PINNED_FULL_SUITS[key])
            cands.append(p)
            seen.add(p["id"])
        scored = []
        for x in items:
            at = x.get("assetType")
            if at is None or int(at) not in LAYERED_TYPES:
                continue
            aid = int(x["id"])
            if aid in seen:
                continue
            if x.get("itemStatus") and "Deleted" in x["itemStatus"]:
                continue
            scored.append((_score_suit(x, toks), aid, int(at), str(x.get("name", "")).strip()))
        scored.sort(key=lambda t: t[0], reverse=True)
        for _, aid, at, name in scored[:3]:
            if len(cands) < 3:
                cands.append({"id": aid, "assetType": at, "name": name})
                seen.add(aid)
        out[key] = cands
    return out


def render_layered_sheet(cands_by_key: dict[str, list[dict[str, Any]]], thumb_map: dict[int, Path], out_png: Path) -> None:
    cols = 4  # Label, Cand 1, Cand 2, Cand 3
    cell = 200
    rows = len(base.CAST_SPECS)
    canvas = Image.new("RGBA", (cols * cell, rows * cell), (20, 24, 34, 255))
    draw = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 14)
        small = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 11)
    except Exception:
        font = ImageFont.load_default()
        small = font

    for r_i, spec in enumerate(base.CAST_SPECS):
        key = spec["key"]
        y0 = r_i * cell
        draw.rectangle([0, y0, cols * cell, y0 + cell - 2], fill=(26, 32, 44, 255), outline=(56, 66, 86, 255))
        draw.text((10, y0 + 16), key, fill=(255, 230, 120, 255), font=font)
        draw.text((10, y0 + 40), f"scale: {spec['scale']:.2f}", fill=(180, 200, 230, 255), font=small)
        cands = cands_by_key.get(key, [])
        for c_i in range(3):
            x0 = (c_i + 1) * cell
            if c_i >= len(cands):
                draw.text((x0 + 12, y0 + 12), "None", fill=(110, 120, 138, 255), font=small)
                continue
            item = cands[c_i]
            tp = thumb_map.get(item["id"])
            if tp and tp.is_file():
                im = Image.open(tp).convert("RGBA").resize((cell - 28, cell - 46), Image.Resampling.LANCZOS)
                canvas.alpha_composite(im, (x0 + 14, y0 + 26))
            draw.text((x0 + 6, y0 + 5), f"C{c_i+1} [T{item['assetType']}] {item['id']}", fill=(130, 226, 255, 255), font=small)
            draw.text((x0 + 6, y0 + cell - 18), item["name"][:26], fill=(235, 240, 248, 255), font=small)

    out_png.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_png)


def emit_hybrid_luau(
    curated_summary: list[dict[str, Any]],
    cands_by_key: dict[str, list[dict[str, Any]]],
    full_suit_keys: set[str],
    chosen_idx: dict[str, int] | None = None,
    classic_override_extras: dict[str, dict[str, Any]] | None = None,
) -> tuple[str, str]:
    chosen_idx = chosen_idx or {}
    classic_override_extras = classic_override_extras or {}
    by_key = {e["key"]: e for e in curated_summary}

    def build_for(fly_only: bool) -> str:
        lines = [
            "--!strict",
            "-- Curated public Roblox Marketplace AssetIds (full-body layered UGC + Classic Blocky R15).",
            "",
            "export type CatalogOutfit = {",
            "\tfullSuit: boolean,",
            "\tlayeredSuitId: number,",
            "\tlayeredAssetType: number,",
            "\theadId: number,",
            "\tshirtId: number,",
            "\tpantsId: number,",
            "\thairAccessory: string,",
            "\thatAccessory: string,",
            "\tfaceAccessory: string,",
            "\tneckAccessory: string,",
            "\tbackAccessory: string,",
            "\twaistAccessory: string,",
            "\tskinColor: Color3,",
            "\tfaceFile: string,",
            "\tscale: number,",
            "}",
            "",
            "local CatalogOutfits: { [string]: CatalogOutfit } = {",
        ]
        for spec in base.CAST_SPECS:
            if fly_only and not spec["fly"]:
                continue
            key = spec["key"]
            e = by_key[key]
            ov = classic_override_extras.get(key, {})
            is_full = key in full_suit_keys and bool(cands_by_key.get(key))
            cands = cands_by_key.get(key, [])
            idx = chosen_idx.get(key, 0)
            suit = cands[idx] if is_full and idx < len(cands) else None

            buckets: dict[str, list[int]] = {"hair": [], "hat": [], "face": [], "neck": [], "back": [], "waist": []}
            if not is_full:
                if e.get("hair"):
                    buckets["hair"].append(e["hair"]["id"])
                if e.get("hat"):
                    buckets["hat"].append(e["hat"]["id"])
                for ex in e.get("extras", []):
                    buckets[ex["slot"]].append(ex["id"])
            for k_b, v_b in ov.items():
                if k_b in buckets:
                    buckets[k_b] = list(v_b)

            def join_ids(k: str) -> str:
                return ",".join(str(x) for x in buckets[k])

            r, g, b = e["skin"]
            shirt_id = ov.get("shirtId", e["shirt"]["id"] if e.get("shirt") else 0)
            pants_id = ov.get("pantsId", e["pants"]["id"] if e.get("pants") else 0)
            lines.extend([
                f"\t{key} = {{",
                f"\t\tfullSuit = {'true' if is_full and suit else 'false'},",
                f"\t\tlayeredSuitId = {suit['id'] if suit else 0},",
                f"\t\tlayeredAssetType = {suit['assetType'] if suit else 0},",
                f"\t\theadId = {BORED_HEAD_ID if (is_full and suit) else 0},",
                f"\t\tshirtId = {shirt_id},",
                f"\t\tpantsId = {pants_id},",
                f"\t\thairAccessory = {json.dumps(join_ids('hair'))},",
                f"\t\thatAccessory = {json.dumps(join_ids('hat'))},",
                f"\t\tfaceAccessory = {json.dumps(join_ids('face'))},",
                f"\t\tneckAccessory = {json.dumps(join_ids('neck'))},",
                f"\t\tbackAccessory = {json.dumps(join_ids('back'))},",
                f"\t\twaistAccessory = {json.dumps(join_ids('waist'))},",
                f"\t\tskinColor = Color3.fromRGB({r}, {g}, {b}),",
                f"\t\tfaceFile = {json.dumps(e['face_file'])},",
                f"\t\tscale = {e['scale']},",
                "\t},",
            ])
        lines.extend(["}", "", "return table.freeze(CatalogOutfits)", ""])
        return "\n".join(lines)

    return build_for(False), build_for(True)


def main() -> int:
    p = argparse.ArgumentParser(description="Inspect and select layered full-body UGC suits")
    p.add_argument("--cache", type=Path, default=Path.home() / "Work" / "scratch" / "ugc_catalog_cache.json")
    p.add_argument("--thumbs-dir", type=Path, default=Path.home() / "Work" / "scratch" / "ugc_thumbs")
    p.add_argument("--sheet", type=Path, default=Path.home() / "Work" / "scratch" / "ugc_layered_suits_sheet.png")
    p.add_argument("--config", type=Path, default=None, help="JSON override with full_suit_keys and chosen_idx")
    p.add_argument("--out-all", type=Path, default=Path.home() / "Work" / "scratch" / "CatalogOutfits_all21.luau")
    p.add_argument("--out-fly", type=Path, default=Path.home() / "Work" / "scratch" / "CatalogOutfits_fly16.luau")
    args = p.parse_args()

    cands = gather_layered_candidates(args.cache)
    ids = sorted({item["id"] for lst in cands.values() for item in lst})
    thumb_map = base.fetch_thumbnails(ids, args.thumbs_dir)
    render_layered_sheet(cands, thumb_map, args.sheet)
    summary_path = args.thumbs_dir / "layered_candidates.json"
    summary_path.write_text(json.dumps(cands, indent=2), encoding="utf-8")
    print(f"Saved layered sheet -> {args.sheet} ({len(ids)} candidate IDs, {len(thumb_map)} thumbs)")

    if args.config and args.config.is_file():
        cfg = json.loads(args.config.read_text())
        curated = json.loads((args.thumbs_dir / "curated_summary.json").read_text())
        all_luau, fly_luau = emit_hybrid_luau(
            curated,
            cands,
            set(cfg.get("full_suit_keys", [])),
            cfg.get("chosen_idx"),
            cfg.get("classic_override_extras"),
        )
        args.out_all.write_text(all_luau, encoding="utf-8")
        args.out_fly.write_text(fly_luau, encoding="utf-8")
        print(f"Wrote {args.out_all} and {args.out_fly}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
