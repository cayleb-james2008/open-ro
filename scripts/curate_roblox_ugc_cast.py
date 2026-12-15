#!/usr/bin/env python3
"""Curate real public Roblox Marketplace Classic Clothing + UGC Accessories for all 21 cast units.

Uses a 2-query-per-character broad search strategy (`Category=3` Classic Clothing
for Shirts+Pants, and `v2` All Accessories for Hair/Hats/Back/Waist) with 2.4s
polite pacing, keyword relevance scoring, persistent local caching, thumbnail sheet
rendering (`ugc_catalog_sheet.png`), and clean IP-free `CatalogOutfits.luau` output.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

CAST_SPECS: list[dict[str, Any]] = [
    {
        "key": "TidelineThief", "fly": True, "skin": (251, 216, 188), "face": "nami_happy", "scale": 1.0,
        "hero_q": "nami one piece", "match_tokens": ["nami"],
        "hair_q": "nami hair", "extra_q": [("back", "clima tact"), ("waist", "gold belt")],
        "need_hat": False, "need_hair": True,
    },
    {
        "key": "TinyDoctor", "fly": True, "skin": (230, 164, 112), "face": "tiny_doctor.png", "scale": 0.78,
        "hero_q": "tony tony chopper one piece", "match_tokens": ["chopper"],
        "hat_q": "chopper hat one piece", "extra_q": [("back", "brown backpack")],
        "need_hat": True, "need_hair": False,
    },
    {
        "key": "WindScout", "fly": True, "skin": (250, 214, 188), "face": "wind_scout.png", "scale": 1.0,
        "hero_q": "izuku midoriya deku", "match_tokens": ["deku", "midoriya", "izuku"],
        "hair_q": "deku hair", "extra_q": [],
        "need_hat": False, "need_hair": True,
    },
    {
        "key": "StoneApprentice", "fly": True, "skin": (244, 202, 176), "face": "stone_apprentice.png", "scale": 1.0,
        "hero_q": "rock lee naruto", "match_tokens": ["rock lee", "lee"],
        "hair_q": "rock lee hair", "extra_q": [],
        "need_hat": False, "need_hair": True,
    },
    {
        "key": "TideRunner", "fly": False, "skin": (246, 204, 170), "face": "tide_runner.png", "scale": 1.0,
        "hero_q": "naruto shippuden", "match_tokens": ["naruto"],
        "hair_q": "naruto spiky blonde hair", "extra_q": [("hat", "hidden leaf headband")],
        "need_hat": False, "need_hair": True,
    },
    {
        "key": "ThreeBladeRover", "fly": True, "skin": (240, 202, 168), "face": "three_blade_rover.png", "scale": 1.0,
        "hero_q": "roronoa zoro timeskip", "match_tokens": ["zoro"],
        "hair_q": "zoro green hair", "extra_q": [("waist", "three katana"), ("back", "three katana")],
        "need_hat": False, "need_hair": True,
    },
    {
        "key": "GaleChef", "fly": True, "skin": (248, 212, 184), "face": "gale_chef.png", "scale": 1.0,
        "hero_q": "sanji vinsmoke one piece", "match_tokens": ["sanji"],
        "hair_q": "sanji blonde hair", "extra_q": [],
        "need_hat": False, "need_hair": True,
    },
    {
        "key": "FrostDancer", "fly": True, "skin": (252, 224, 212), "face": "frost_dancer.png", "scale": 1.0,
        "hero_q": "rukia kuchiki bleach", "match_tokens": ["rukia", "soul reaper"],
        "hair_q": "rukia hair", "extra_q": [("back", "white katana back")],
        "need_hat": False, "need_hair": True,
    },
    {
        "key": "ForestHunter", "fly": False, "skin": (242, 198, 166), "face": "forest_hunter.png", "scale": 1.0,
        "hero_q": "gon freecss hunter", "match_tokens": ["gon"],
        "hair_q": "gon spiky black hair", "extra_q": [("back", "green backpack")],
        "need_hat": False, "need_hair": True,
    },
    {
        "key": "WaveSwordsman", "fly": True, "skin": (246, 210, 182), "face": "wave_swordsman.png", "scale": 1.0,
        "hero_q": "tanjiro kamado demon slayer", "match_tokens": ["tanjiro"],
        "hair_q": "tanjiro kamado hair", "extra_q": [("back", "tanjiro sword"), ("face", "hanafuda earrings")],
        "need_hat": False, "need_hair": True,
    },
    {
        "key": "StrawCaptain", "fly": True, "skin": (246, 204, 168), "face": "straw_captain.png", "scale": 1.0,
        "hero_q": "luffy one piece", "match_tokens": ["luffy"],
        "hair_q": "luffy hair", "hat_q": "luffy straw hat", "extra_q": [("waist", "yellow luffy sash")],
        "need_hat": True, "need_hair": True,
    },
    {
        "key": "MetalAlchemist", "fly": True, "skin": (250, 224, 198), "face": "metal_alchemist.png", "scale": 1.0,
        "hero_q": "edward elric fullmetal", "match_tokens": ["edward elric", "edward", "fullmetal"],
        "hair_q": "edward elric hair", "extra_q": [("back", "red coat cape")],
        "need_hat": False, "need_hair": True,
    },
    {
        "key": "HollowReaper", "fly": False, "skin": (246, 210, 186), "face": "hollow_reaper.png", "scale": 1.0,
        "hero_q": "ichigo kurosaki bleach", "match_tokens": ["ichigo"],
        "hair_q": "ichigo orange hair", "extra_q": [("back", "zangetsu sword")],
        "need_hat": False, "need_hair": True,
    },
    {
        "key": "SparkHopper", "fly": True, "skin": (248, 208, 178), "face": "spark_hopper.png", "scale": 1.0,
        "hero_q": "zenitsu agatsuma demon slayer", "match_tokens": ["zenitsu"],
        "hair_q": "zenitsu hair", "extra_q": [("back", "zenitsu sword")],
        "need_hat": False, "need_hair": True,
    },
    {
        "key": "BlindfoldSensei", "fly": True, "skin": (252, 228, 216), "face": "blindfold_sensei.png", "scale": 1.0,
        "hero_q": "satoru gojo jjk", "match_tokens": ["gojo"],
        "hair_q": "gojo spiky white hair", "extra_q": [],
        "need_hat": False, "need_hair": True,
    },
    {
        "key": "SolarStriker", "fly": True, "skin": (244, 204, 168), "face": "solar_striker.png", "scale": 1.0,
        "hero_q": "goku super saiyan", "match_tokens": ["goku"],
        "hair_q": "super saiyan goku hair", "extra_q": [("back", "golden ki aura")],
        "need_hat": False, "need_hair": True,
    },
    {
        "key": "ProudPrince", "fly": False, "skin": (242, 202, 168), "face": "proud_prince.png", "scale": 1.0,
        "hero_q": "vegeta dragon ball", "match_tokens": ["vegeta"],
        "hair_q": "vegeta hair", "extra_q": [("back", "purple ki aura")],
        "need_hat": False, "need_hair": True,
    },
    {
        "key": "CursedKing", "fly": True, "skin": (244, 198, 178), "face": "cursed_king.png", "scale": 1.0,
        "hero_q": "sukuna jjk", "match_tokens": ["sukuna"],
        "hair_q": "sukuna spiky pink hair", "extra_q": [("back", "red aura")],
        "need_hat": False, "need_hair": True,
    },
    {
        "key": "SurgeonCaptain", "fly": True, "skin": (242, 204, 176), "face": "surgeon_captain.png", "scale": 1.0,
        "hero_q": "trafalgar law one piece", "match_tokens": ["law", "trafalgar"],
        "hat_q": "trafalgar law hat", "extra_q": [("back", "trafalgar law sword")],
        "need_hat": True, "need_hair": False,
    },
    {
        "key": "ShadowMonarch", "fly": True, "skin": (238, 228, 234), "face": "shadow_monarch.png", "scale": 1.0,
        "hero_q": "sung jinwoo solo leveling", "match_tokens": ["jinwoo", "jin woo", "solo leveling", "monarch"],
        "hair_q": "sung jinwoo hair", "extra_q": [("back", "purple shadow aura"), ("waist", "purple dagger")],
        "need_hat": False, "need_hair": True,
    },
    {
        "key": "CapedPuncher", "fly": False, "skin": (251, 212, 186), "face": "caped_puncher.png", "scale": 1.0,
        "hero_q": "saitama one punch man", "match_tokens": ["saitama"],
        "extra_q": [("back", "white cape")],
        "need_hat": False, "need_hair": False,
    },
]

ASSET_TYPE_MAP = {
    "shirt": 11,
    "pants": 12,
    "hair": 41,
    "hat": 8,
    "face": 42,
    "neck": 43,
    "back": 46,
    "waist": 47,
}


def _http_get_json(url: str, cache: dict[str, Any], pause: float = 2.4) -> dict[str, Any]:
    if url in cache and cache[url].get("data"):
        return cache[url]
    for attempt in range(5):
        time.sleep(pause + attempt * 2.5)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64)"})
            with urllib.request.urlopen(req, timeout=14) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            if data.get("data"):
                cache[url] = data
            return data
        except urllib.error.HTTPError as e:
            if e.code == 429:
                wait_s = 5.0 * (2 ** attempt)
                print(f"  [429] rate-limit on {url[:72]}... sleep {wait_s:.1f}s")
                time.sleep(wait_s)
                continue
            print(f"  [HTTP {e.code}] {url[:72]}")
            return {"data": []}
        except Exception as e:
            print(f"  [ERR] {e} on {url[:72]}")
            return {"data": []}
    return {"data": []}


def _best_match(items: list[dict[str, Any]], target_type: int, tokens: list[str], extra_kw: list[str] | None = None) -> dict[str, Any] | None:
    cands = []
    for x in items:
        at = x.get("assetType")
        if at is None or int(at) != target_type:
            continue
        if x.get("itemStatus") and "Deleted" in x["itemStatus"]:
            continue
        name = str(x.get("name", "")).strip()
        nl = name.lower()
        score = 0
        if any(tok in nl for tok in tokens):
            score += 10
        if extra_kw and any(ek in nl for ek in extra_kw):
            score += 4
        if "gear 5" in nl or "female" in nl:
            score -= 2
        if "aura" in nl and target_type in (11, 12, 41):
            score -= 4
        cands.append((score, int(x["id"]), name))
    if not cands:
        return None
    cands.sort(key=lambda t: t[0], reverse=True)
    _, aid, aname = cands[0]
    return {"id": aid, "name": aname, "assetType": target_type}


def fetch_thumbnails(asset_ids: list[int], thumbs_dir: Path) -> dict[int, Path]:
    thumbs_dir.mkdir(parents=True, exist_ok=True)
    missing = [aid for aid in asset_ids if not (thumbs_dir / f"{aid}.png").is_file()]
    for start in range(0, len(missing), 60):
        batch = missing[start : start + 60]
        ids_str = ",".join(str(x) for x in batch)
        url = f"https://thumbnails.roblox.com/v1/assets?assetIds={ids_str}&size=420x420&format=Png&isCircular=false"
        time.sleep(1.0)
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                rows = json.loads(r.read()).get("data", [])
        except Exception as e:
            print(f"Thumb batch error: {e}")
            continue
        for row in rows:
            aid = int(row.get("targetId", 0))
            img_url = row.get("imageUrl")
            if aid and img_url and row.get("state") == "Completed":
                try:
                    with urllib.request.urlopen(urllib.request.Request(img_url, headers={"User-Agent": "Mozilla/5.0"}), timeout=12) as ir:
                        (thumbs_dir / f"{aid}.png").write_bytes(ir.read())
                except Exception:
                    pass
    return {aid: thumbs_dir / f"{aid}.png" for aid in asset_ids if (thumbs_dir / f"{aid}.png").is_file()}


def render_sheet(curated: list[dict[str, Any]], thumb_map: dict[int, Path], faces_dir: Path, nami_face: Path, out_png: Path) -> None:
    cols = 6
    cell = 180
    rows = len(curated)
    canvas = Image.new("RGBA", (cols * cell, rows * cell), (22, 26, 36, 255))
    draw = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 14)
        small = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 11)
    except Exception:
        font = ImageFont.load_default()
        small = font

    for r_idx, entry in enumerate(curated):
        y0 = r_idx * cell
        draw.rectangle([0, y0, cols * cell, y0 + cell - 2], fill=(28, 34, 46, 255), outline=(56, 66, 86, 255))
        f_rel = entry["face_file"]
        f_path = nami_face if f_rel == "nami_happy" else (faces_dir / f_rel)
        if f_path.is_file():
            skin_bg = Image.new("RGBA", (cell - 32, cell - 42), (*entry["skin"], 255))
            fim = Image.open(f_path).convert("RGBA").resize((cell - 32, cell - 42), Image.Resampling.LANCZOS)
            skin_bg.alpha_composite(fim)
            canvas.alpha_composite(skin_bg, (16, y0 + 28))
        draw.text((8, y0 + 6), f"{entry['key']} ({entry['scale']:.2f}x)", fill=(255, 232, 120, 255), font=font)

        slots_ordered: list[tuple[str, dict[str, Any] | None]] = [
            ("Shirt", entry.get("shirt")),
            ("Pants", entry.get("pants")),
            ("Hair", entry.get("hair")),
            ("Hat", entry.get("hat")),
            ("Extra", (entry.get("extras") or [None])[0]),
        ]
        for c_i, (slabel, item) in enumerate(slots_ordered, start=1):
            x0 = c_i * cell
            if not item:
                draw.text((x0 + 10, y0 + 10), f"{slabel}: -", fill=(120, 130, 148, 255), font=small)
                continue
            p = thumb_map.get(item["id"])
            if p and p.is_file():
                im = Image.open(p).convert("RGBA").resize((cell - 28, cell - 44), Image.Resampling.LANCZOS)
                canvas.alpha_composite(im, (x0 + 14, y0 + 26))
            draw.text((x0 + 6, y0 + 5), f"{slabel} #{item['id']}", fill=(150, 224, 255, 255), font=small)
            draw.text((x0 + 6, y0 + cell - 18), item["name"][:22], fill=(230, 236, 245, 255), font=small)

    out_png.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_png)


def emit_luau(entries: list[dict[str, Any]]) -> str:
    """Emit IP-free CatalogOutfits.luau containing only original keys, skin RGB, AssetIds, face URIs."""
    lines = [
        "--!strict",
        "-- Curated public Roblox Marketplace AssetIds for Blocky R15 + UGC character assembly.",
        "",
        "export type CatalogOutfit = {",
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
    for e in entries:
        buckets: dict[str, list[int]] = {"hair": [], "hat": [], "face": [], "neck": [], "back": [], "waist": []}
        if e.get("hair"):
            buckets["hair"].append(e["hair"]["id"])
        if e.get("hat"):
            buckets["hat"].append(e["hat"]["id"])
        for ex in e.get("extras", []):
            buckets[ex["slot"]].append(ex["id"])

        def join_ids(k: str) -> str:
            return ",".join(str(x) for x in buckets[k])

        r, g, b = e["skin"]
        shirt_id = e["shirt"]["id"] if e.get("shirt") else 0
        pants_id = e["pants"]["id"] if e.get("pants") else 0
        lines.extend([
            f"\t{e['key']} = {{",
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


def main() -> int:
    p = argparse.ArgumentParser(description="Curate real Roblox Marketplace UGC outfits for all 21 cast units")
    p.add_argument("--cache", type=Path, default=Path.home() / "Work" / "scratch" / "ugc_catalog_cache.json")
    p.add_argument("--thumbs-dir", type=Path, default=Path.home() / "Work" / "scratch" / "ugc_thumbs")
    p.add_argument("--faces-dir", type=Path, default=Path.home() / "Work" / "projects" / "seal-an-anime" / "art" / "faces")
    p.add_argument("--nami-face", type=Path, default=Path.home() / "Work" / "projects" / "seal-an-anime" / "art" / "nami" / "faces" / "happy.png")
    p.add_argument("--sheet", type=Path, default=Path.home() / "Work" / "scratch" / "ugc_catalog_sheet.png")
    p.add_argument("--out-all", type=Path, default=Path.home() / "Work" / "scratch" / "CatalogOutfits_all21.luau")
    p.add_argument("--out-fly", type=Path, default=Path.home() / "Work" / "scratch" / "CatalogOutfits_fly16.luau")
    args = p.parse_args()

    cache: dict[str, Any] = json.loads(args.cache.read_text()) if args.cache.is_file() else {}
    curated: list[dict[str, Any]] = []
    all_ids: list[int] = []

    try:
        for spec in CAST_SPECS:
            key = spec["key"]
            toks = spec["match_tokens"]
            eq = urllib.parse.quote_plus(spec["hero_q"])

            # Query 1: Classic Clothing bulk search (handles BOTH Shirt=11 and Pants=12 cleanly!)
            cloth_res = _http_get_json(f"https://catalog.roblox.com/v1/search/items/details?Category=3&Keyword={eq}&Limit=30", cache)
            cloth_items = cloth_res.get("data") or []
            shirt = _best_match(cloth_items, 11, toks, ["shirt", "coat", "vest", "gi", "haori", "suit"])
            pants = _best_match(cloth_items, 12, toks, ["pants", "shorts", "hakama"])

            if not shirt:
                sub_s = _http_get_json(f"https://catalog.roblox.com/v1/search/items/details?Category=3&Subcategory=56&Keyword={eq}&Limit=10", cache)
                shirt = _best_match(sub_s.get("data") or [], 11, toks, ["shirt"])
            if not pants:
                sub_p = _http_get_json(f"https://catalog.roblox.com/v1/search/items/details?Category=3&Subcategory=57&Keyword={eq}&Limit=10", cache)
                pants = _best_match(sub_p.get("data") or [], 12, toks, ["pants"])

            # Query 2: All Accessories bulk search (v2 returns Hair=41, Hat=8, Back=46, Waist=47!)
            acc_res = _http_get_json(f"https://catalog.roblox.com/v2/search/items/details?Keyword={eq}&Limit=60", cache)
            acc_items = acc_res.get("data") or []

            hair = None
            if spec.get("need_hair"):
                hair = _best_match(acc_items, 41, toks, ["hair"])
                if not hair and spec.get("hair_q"):
                    hq = urllib.parse.quote_plus(spec["hair_q"])
                    h_res = _http_get_json(f"https://catalog.roblox.com/v2/search/items/details?Keyword={hq}&Limit=30", cache)
                    hair = _best_match(h_res.get("data") or [], 41, toks, ["hair"])

            hat = None
            if spec.get("need_hat"):
                hat = _best_match(acc_items, 8, toks, ["hat", "cap", "straw"])
                if not hat and spec.get("hat_q"):
                    tq = urllib.parse.quote_plus(spec["hat_q"])
                    t_res = _http_get_json(f"https://catalog.roblox.com/v1/search/items/details?Category=11&Subcategory=54&Keyword={tq}&Limit=10", cache)
                    hat = _best_match(t_res.get("data") or [], 8, toks, ["hat"])

            extras: list[dict[str, Any]] = []
            for slot_name, q_str in spec.get("extra_q", []):
                atype = ASSET_TYPE_MAP[slot_name]
                found = _best_match(acc_items, atype, toks, q_str.split())
                if not found:
                    xq = urllib.parse.quote_plus(q_str)
                    if slot_name == "back":
                        x_res = _http_get_json(f"https://catalog.roblox.com/v1/search/items/details?Category=11&Subcategory=25&Keyword={xq}&Limit=10", cache)
                    else:
                        x_res = _http_get_json(f"https://catalog.roblox.com/v2/search/items/details?Keyword={xq}&Limit=30", cache)
                    found = _best_match(x_res.get("data") or [], atype, toks, q_str.split())
                if found and all(found["id"] != ex["id"] for ex in extras):
                    found_copy = dict(found)
                    found_copy["slot"] = slot_name
                    extras.append(found_copy)

            entry = {
                "key": key,
                "fly": spec["fly"],
                "skin": spec["skin"],
                "face_file": spec["face"],
                "scale": spec["scale"],
                "shirt": shirt,
                "pants": pants,
                "hair": hair,
                "hat": hat,
                "extras": extras,
            }
            curated.append(entry)
            for item in [shirt, pants, hair, hat, *extras]:
                if item:
                    all_ids.append(item["id"])
            s_id = shirt["id"] if shirt else 0
            p_id = pants["id"] if pants else 0
            h_id = hair["id"] if hair else 0
            t_id = hat["id"] if hat else 0
            print(f"CURATED {key:18s}: shirt={s_id} pants={p_id} hair={h_id} hat={t_id} extras={[x['id'] for x in extras]}")
    finally:
        args.cache.parent.mkdir(parents=True, exist_ok=True)
        args.cache.write_text(json.dumps(cache, indent=2), encoding="utf-8")

    dedup_ids = sorted(set(all_ids))
    thumb_map = fetch_thumbnails(dedup_ids, args.thumbs_dir)
    render_sheet(curated, thumb_map, args.faces_dir, args.nami_face, args.sheet)

    args.out_all.write_text(emit_luau(curated), encoding="utf-8")
    fly_entries = [e for e in curated if e["fly"]]
    args.out_fly.write_text(emit_luau(fly_entries), encoding="utf-8")
    (args.thumbs_dir / "curated_summary.json").write_text(json.dumps(curated, indent=2), encoding="utf-8")
    print(f"Saved sheet -> {args.sheet} ({len(curated)} heroes, {len(thumb_map)}/{len(dedup_ids)} thumbs)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
