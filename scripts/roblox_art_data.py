#!/usr/bin/env python3
"""The game's pictures (listing.art.json) joined to the saved numbers, for roblox_art_stats.py."""
import datetime as dt
import json
from pathlib import Path

import roblox_art_pull as pull
import roblox_art_store as store
import roblox_art_test as art
import roblox_listing

TRAITS = ("kind", "who", "big_number", "words", "colour", "figures", "surface")


def traits_file(listing: Path) -> Path:
    return listing.with_name(listing.stem + ".art.json")


def traits(listing: Path) -> dict:
    """{"yardsticks": [2 pictures], "home_order": [the others], "pictures": {path: traits}}."""
    path = traits_file(listing)
    if not path.is_file():
        raise SystemExit(f"roblox_art_stats: no {path.name} beside the listing; it names each picture's traits "
                         "(playbook/workflows/47-art-testing.md)")
    try:
        data = json.loads(path.read_text())
        problems = check(listing, data)
    except (ValueError, AttributeError, TypeError) as error:
        problems = [f"it cannot be read ({error})"]
    if problems:
        raise SystemExit(f"roblox_art_stats: {path.name}: " + "; ".join(problems))
    return data


def check(listing: Path, data: dict) -> list:
    problems = [f"{name} has no file" for name in data.get("pictures", {}) if not (listing.parent / name).is_file()]
    problems += [f"{name} lacks {', '.join(missing)}" for name, row in data.get("pictures", {}).items()
                 if (missing := [t for t in TRAITS if t not in row])]
    thumbs = [n for n, row in data.get("pictures", {}).items() if row.get("surface") == "thumbnail"]
    yard, order = data.get("yardsticks", []), data.get("home_order", [])
    if not thumbs:
        problems.append("there are no thumbnails in pictures")
    elif len(yard) != 2 or not order or sorted(yard + order) != sorted(thumbs):
        problems.append("yardsticks (2) and home_order (at least 1) together must name every thumbnail once")
    return problems


def name(picture: str) -> str:
    return Path(picture).name


def assets(listing: Path, pictures: dict, rows: list) -> dict:
    """{Roblox asset id: picture}: what this machine uploaded, then Roblox's names, then what was named by hand."""
    by_name = {name(p): p for p in pictures}
    by_stem = {Path(p).stem.lower(): p for p in pictures}
    by_sha = {roblox_listing.digest(listing.parent / p): p for p in pictures}
    found = {asset: by_sha[sha] for sha, asset in roblox_listing.uploaded(listing).items() if sha in by_sha}
    found.update({r["asset"]: by_name[r["file"]] for r in art.uploaded_homes(art.read_log(listing)).values()
                  if r["file"] in by_name})
    for row in rows:
        if row["kind"] == "asset":
            picture = row.get("picture") or by_stem.get(Path(row.get("name", "")).stem.lower())
            if picture in pictures and (row.get("picture") or row["asset"] not in found):
                found[row["asset"]] = picture
    return found


def homepage_ids(listing: Path, pictures: dict) -> dict:
    by_name = {name(p): p for p in pictures}
    return {r["id"]: by_name[r["file"]] for r in art.uploaded_homes(art.read_log(listing)).values()
            if r["file"] in by_name}


def counts(listing: Path, pictures: dict, rows: list, last: dt.date) -> dict:
    """Daily numbers up to `last`: home[picture][day] = {shown, hits, minutes, minute_plays},
    ads[picture][day] = {shown, hits, spend}; a hit is a qualified play on Home and a click in ads."""
    known = assets(listing, pictures, rows)
    shows = {r["ad"]: r["asset"] for r in rows if r["kind"] == "ad"}
    out = {"home": {}, "ads": {}, "segments": {}, "unmatched": {}}
    for (src, day, who), m in sorted(store.merged(rows).items()):
        if src not in ("home", "ads") or dt.date.fromisoformat(day) > last:
            continue
        asset = who if src == "home" else shows.get(who)
        picture = known.get(asset)
        first, second = pull.COUNTED[src]
        if first not in m or second not in m:
            continue  # half a measurement is none
        shown, hits = m[first], m[second]
        if picture is None:
            label = f"asset {asset}" if asset else f"ad {who}"
            total = out["unmatched"].setdefault((src, label), [0, 0])
            total[0] += shown
            total[1] += hits
            continue
        if src == "home" and "ThumbnailWinningSegments" in m:
            out["segments"][picture] = m["ThumbnailWinningSegments"]
        if not shown:
            continue
        cell = out[src].setdefault(picture, {}).setdefault(
            day, {"shown": 0, "hits": 0, "minutes": 0.0, "minute_plays": 0, "spend": 0.0})
        cell["shown"] += shown
        cell["hits"] += hits
        cell["spend"] += m.get("SponsoredAdsSpendUsd", 0)
        if "ThumbnailAverageSessionLengthMinutes" in m and hits:
            cell["minutes"] += m["ThumbnailAverageSessionLengthMinutes"] * hits
            cell["minute_plays"] += hits
    return out
