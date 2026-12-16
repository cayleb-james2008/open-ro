#!/usr/bin/env python3
"""Try a game's icons and home thumbnails on real players and report which works best.

    roblox_art_test.py plan       listing.json         check the candidates and preview the schedule; reads only
    roblox_art_test.py thumbnails listing.json --yes   put the home thumbnails into Roblox's personalization
    roblox_art_test.py rotate     listing.json --yes   one turn of the icon rotation; the daily timer runs this
    roblox_art_test.py results    listing.json         what each icon and thumbnail did, and the winner if there is one

The candidates are two fields of the game's listing.json: "iconTest" (2+ square png/jpg) and "homeThumbnails"
(2 to 5 16:9 images under 3 MB). Roblox tests thumbnails itself. It has no icon test, so each icon is worn for
whole UTC days, every icon on every weekday. rotate does nothing until the game is public.
Everything done is appended to <listing>.arttest.jsonl beside the listing.
Method and what the numbers mean: playbook/workflows/47-art-testing.md.
"""
import argparse
import datetime as dt
import json
import math
import os
import statistics
import sys
import time
import urllib.parse
from pathlib import Path

import roblox_analytics
import roblox_listing
import roblox_web

UTC = dt.timezone.utc
DAY = dt.timedelta(days=1)
GRACE = dt.timedelta(hours=1)  # a switch later than this after 00:00 UTC does not give its icon that day
STALLED = dt.timedelta(hours=48)  # a machine that is never on at midnight still rotates, losing the switch day
MIN_IMPRESSIONS = 1000  # per icon, as playbook/workflows/05-ads.md asks of a click-through rate
THUMB_BYTES = 3 * 1024 * 1024


# ---- candidates and log

def log_file(listing: Path) -> Path:
    return listing.with_name(listing.stem + ".arttest.jsonl")


def read_log(listing: Path) -> list:
    path = log_file(listing)
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.is_file() else []


def write_log(listing: Path, row: dict) -> None:
    with log_file(listing).open("a") as out:
        out.write(json.dumps(row) + "\n")


def png_size(path: Path) -> tuple | None:
    head = path.read_bytes()[:24]
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        return None  # jpg: Roblox checks it at upload
    return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")


def candidates(listing: Path, data: dict, field: str) -> list:
    files = [listing.parent / name for name in data.get(field, [])]
    problems = []
    for file in files:
        if not file.is_file() or file.suffix.lower() not in roblox_web.MIME:
            problems.append(f"no png or jpg at {file}")
            continue
        size = png_size(file)
        if field == "iconTest" and size and size[0] != size[1]:
            problems.append(f"{file.name} is {size[0]}x{size[1]}; an icon must be square")
        if field == "homeThumbnails":
            if size and abs(size[0] / size[1] - 16 / 9) > 0.02:
                problems.append(f"{file.name} is {size[0]}x{size[1]}; a thumbnail is 16:9")
            if file.stat().st_size >= THUMB_BYTES:
                problems.append(f"{file.name} is {file.stat().st_size / 1048576:.1f} MB; "
                                "home thumbnails must be under 3 MB")
    if len({f.name for f in files}) != len(files):
        problems.append(f"{field} has two files with one name")
    if files and len(files) < 2:
        problems.append(f"{field} needs at least 2 to compare")
    if field == "homeThumbnails" and len(files) > 5:
        problems.append("Roblox personalizes at most 5 home thumbnails")
    if problems:
        raise SystemExit("roblox_art_test: " + "; ".join(problems))
    return files


# ---- the schedule

def midnight(day: dt.date) -> dt.datetime:
    return dt.datetime.combine(day, dt.time(), UTC)


def when(row: dict) -> dt.datetime:
    return dt.datetime.fromisoformat(row["at"])


def icon_events(log: list) -> list:
    return sorted((r for r in log if r["kind"] == "icon"), key=when)


def worn(events: list, day: dt.date) -> str | None:
    """The asset put on for `day`: what the last turn up to 01:00 UTC left on the game."""
    before = [e for e in events if when(e) <= midnight(day) + GRACE]
    return before[-1]["now"] if before else None


def confirmed(events: list, day: dt.date) -> str | None:
    """The asset worn for the whole of `day`, as far as the log can show: a later turn must have found it
    still there, so a hand change, a late switch or a stopped timer leaves the day out."""
    asset = worn(events, day)
    later = [e for e in events if when(e) > midnight(day) + GRACE]
    if asset is None or not later:
        return None
    for event in later:
        if when(event) >= midnight(day + DAY):
            return asset if event["found"] == asset else None
        if event["found"] != asset or event["now"] != asset:
            return None
    return None  # no turn after the day ended


def pick(history: list, today: dt.date, count: int) -> int:
    """Which icon wears `today`, given [(day, index)] so far: the one that has had this weekday least,
    then the fewest days, then list order. A missed day is made up later by the same rule."""
    def load(index):
        mine = [day for day, i in history if i == index]
        return sum(day.weekday() == today.weekday() for day in mine), len(mine), index

    return min(range(count), key=load)


def preview(start: dt.date, count: int) -> list:
    history = []
    for offset in range(7 * count):
        day = start + offset * DAY
        history.append((day, pick(history, day, count)))
    return history


# ---- icons

def universe_info(key, universe: int) -> dict:
    return key.request("GET", "apis", f"/cloud/v2/universes/{universe}")


def live_icon(key, place: str) -> str:
    return key.request("GET", "apis", f"/assets/v1/assets/{place}?readMask=icon").get("icon", "").rsplit("/", 1)[-1]


def rotate(listing: Path, data: dict, key, now: dt.datetime) -> int:
    universe = data["universeId"]
    files = candidates(listing, data, "iconTest")
    if not files:
        raise SystemExit(f"roblox_art_test: {listing} has no iconTest list")
    info = universe_info(key, universe)
    if info.get("visibility") != "PUBLIC":
        print(f"{universe} is not public yet; nothing changed")
        return 0
    place = str(data.get("placeId") or info.get("rootPlace", "").rsplit("/", 1)[-1])
    group = info.get("group", "").rsplit("/", 1)[-1]
    if not group:
        raise SystemExit("roblox_art_test: icon upload is built for group games")
    # All of them up front, so moderation is over before a switch needs the image.
    assets = [roblox_listing.upload(key, listing, file, group) for file in files]
    events = icon_events(read_log(listing))
    today = now.date()
    found = live_icon(key, place)
    # Only days that count, this look at the game included, so a day lost to a hand change is made up.
    seen = events + [{"at": now.isoformat(), "found": found, "now": found}]
    history = [(day, assets.index(asset))
               for asset, days in icon_days(seen, dict.fromkeys(assets), today - DAY).items() for day in days]
    index = pick(history, today, len(files))
    switches = [when(e) for e in events if e["found"] != e["now"]]
    on_time = now <= midnight(today) + GRACE
    stalled = not switches or now - switches[-1] >= STALLED
    target = assets[index] if on_time or stalled else found
    if target != found:
        key.request("PATCH", "apis", f"/assets/v1/assets/{place}?updateMask=icon",
                    fields={"request": {"assetId": place, "icon": f"assets/{target}"}})
    after = found
    for _ in range(5):
        after = live_icon(key, place)
        if after == target:
            break
        time.sleep(float(os.environ.get("ROBLOX_CLOUD_POLL", "3")))
    name = next((f.name for f, a in zip(files, assets) if a == after), None)
    write_log(listing, {"kind": "icon", "at": now.isoformat(timespec="seconds"), "found": found, "now": after,
                        "file": name})
    if after != target:
        print(f"roblox_art_test: asked for icon {target}, Roblox shows {after}", file=sys.stderr)
        return 1
    if not on_time and not stalled:
        print(f"late turn; {name or after} stays on until the next one at 00:00 UTC")
    else:
        print(f"{today}: icon is {name}" + (" (no change)" if target == found else ""))
    return 0


def icon_days(events: list, assets: dict, last: dt.date) -> dict:
    """{asset: [whole days it was worn]} up to `last`."""
    days = {asset: [] for asset in assets}
    if events:
        day = when(events[0]).date()
        while day <= last:
            if (asset := confirmed(events, day)) in days:
                days[asset].append(day)
            day += DAY
    return days


def balance(days: dict) -> dict:
    """The same number of each weekday for every icon (the newest ones), so no icon gets more weekends."""
    kept = {asset: [] for asset in days}
    for weekday in range(7):
        each = {asset: [d for d in mine if d.weekday() == weekday] for asset, mine in days.items()}
        count = min(map(len, each.values()), default=0)
        for asset, mine in each.items():
            kept[asset] += mine[len(mine) - count:]
    return {asset: sorted(mine) for asset, mine in kept.items()}


def window(days: list) -> dict:
    return {"startTime": f"{min(days)}T00:00:00Z", "endTime": f"{max(days) + DAY}T00:00:00Z"}


def source_filter(universe: int, times: dict, wanted: str) -> list | None:
    """The acquisition-source filter for the surfaces that show an icon; None if there is no such traffic."""
    if wanted == "all":
        return []
    body = {"metric": "UniqueUsersWithImpressions", "dimensions": ["AcquisitionSource"], **times}
    seen = [v for d in roblox_analytics.query(universe, "dimension-values", body)
            if d["dimension"] == "AcquisitionSource" for v in d["values"]]
    words = [w.strip().lower() for w in wanted.split(",") if w.strip()]
    values = [v["value"] for v in seen
              if any(w in f"{v['value']} {v.get('displayValue', '')}".lower() for w in words)]
    if not values:
        print(f"no traffic from '{wanted}' in this window; Roblox has: "
              f"{', '.join(v.get('displayValue') or v['value'] for v in seen) or 'nothing'}")
        return None
    return [{"dimension": "AcquisitionSource", "values": values, "operation": "In"}]


def daily(universe: int, metric: str, times: dict, filters: list) -> dict:
    body = {"metric": metric, "granularity": "OneDay", **times}
    if filters:
        body["filter"] = filters
    return {point["time"][:10]: point["value"]
            for series in roblox_analytics.query(universe, "metrics", body)
            for point in series.get("dataPoints", []) if isinstance(point.get("value"), (int, float))}


def verdict(rows: list) -> tuple[str | None, str]:
    """(winning file or None, why). rows: {file, days, users, qualified, rates: [one per day]}."""
    short = [r["file"] for r in rows if len(r["days"]) < 7]
    if short:
        return None, f"not every weekday yet for: {', '.join(short)}"
    few = [f"{r['file']} {r['users']}" for r in rows if r["users"] < MIN_IMPRESSIONS]
    if few:
        return None, f"under {MIN_IMPRESSIONS} impression users: {', '.join(few)}"
    first, second = sorted(rows, key=lambda r: r["qualified"] / r["users"], reverse=True)[:2]
    p1, p2 = first["qualified"] / first["users"], second["qualified"] / second["users"]
    pooled = (first["qualified"] + second["qualified"]) / (first["users"] + second["users"])
    spread = math.sqrt(max(pooled * (1 - pooled), 0) * (1 / first["users"] + 1 / second["users"]))
    needed = statistics.NormalDist().inv_cdf(1 - 0.025 / (len(rows) - 1))  # stricter with more icons
    if not spread or (p1 - p2) / spread < needed:
        return None, f"{first['file']} leads {second['file']} by less than chance could; keep rotating"
    if statistics.median(first["rates"]) <= statistics.median(second["rates"]):
        return None, f"{first['file']} leads only through a few big days; keep rotating"
    return first["file"], f"{p1:.2%} against {p2:.2%} for the next best"


def icon_results(listing: Path, data: dict, today: dt.date, args) -> None:
    files = candidates(listing, data, "iconTest")
    if not files:
        return
    log = read_log(listing)
    known = roblox_listing.uploaded(listing)
    names = {known[roblox_listing.digest(f)]: f.name for f in files if roblox_listing.digest(f) in known}
    print(f"Icons (worn whole days up to {today - (args.lag + 1) * DAY}; sources: {args.sources})")
    if len(names) < len(files):
        print("  not rotating yet: some candidates were never uploaded")
        return
    days = balance(icon_days(icon_events(log), names, today - (args.lag + 1) * DAY))
    every = [d for mine in days.values() for d in mine]
    if not every:
        print("  no winner: every icon needs the same weekdays behind it, and some have none yet")
        return
    universe, times = data["universeId"], window(every)
    filters = source_filter(universe, times, args.sources)
    if filters is None:
        return
    users = daily(universe, "UniqueUsersWithImpressions", times, filters)
    qualified = daily(universe, "QualifiedUniqueUsersWithPlaySessions", times, filters)
    rows = []
    for asset, mine in days.items():
        keys = [d.isoformat() for d in mine]
        rows.append({"file": names[asset], "days": mine, "users": int(sum(users.get(k, 0) for k in keys)),
                     "qualified": int(sum(qualified.get(k, 0) for k in keys)),
                     "rates": [qualified.get(k, 0) / users[k] for k in keys if users.get(k)] or [0]})
    print(f"  {'icon':<32} {'days':>4} {'saw it':>8} {'played':>7} {'rate':>7}")
    for row in rows:
        rate = f"{row['qualified'] / row['users']:.2%}" if row["users"] else "-"
        print(f"  {row['file']:<32} {len(row['days']):>4} {row['users']:>8} {row['qualified']:>7} {rate:>7}")
    winner, why = verdict(rows)
    print(f"  winner: {winner} ({why})" if winner else f"  no winner: {why}")


# ---- home thumbnails (Roblox does the testing)

PERSONAL = "/thumbnail-personalization-api/v1/universes/{}"


def uploaded_homes(log: list) -> dict:
    return {r["sha"]: r for r in log if r["kind"] == "thumbnail"}


def upload_home(key, listing: Path, universe: int, file: Path) -> dict:
    """The homepage thumbnail for these bytes, uploading them once."""
    sha = roblox_listing.digest(file)
    if known := uploaded_homes(read_log(listing)).get(sha):
        return known
    base = PERSONAL.format(universe) + "/thumbnails/uploads"
    operation = key.request("POST", "apis", base, files={"files": file})["fileToOperationIdDict"]
    operation = next(iter(operation.values()))
    for _ in range(60):
        status = key.request("GET", "apis", f"{base}/status?operationIds={urllib.parse.quote(operation)}")
        if done := (status.get("uploadThumbnailStatusDict") or {}).get(operation):
            break
        time.sleep(float(os.environ.get("ROBLOX_CLOUD_POLL", "3")))
    else:
        raise SystemExit(f"roblox_art_test: {file.name} is still processing; run again later")
    if not done.get("homepageThumbnailId") or done.get("moderationStatus") == "Rejected":
        raise SystemExit(f"roblox_art_test: Roblox refused {file.name}: {json.dumps(done)[:200]}")
    row = {"kind": "thumbnail", "sha": sha, "file": file.name, "id": done["homepageThumbnailId"],
           "asset": str(done.get("assetId"))}
    write_log(listing, row)
    return row


def thumbnails(listing: Path, data: dict, key, yes: bool) -> int:
    universe = data["universeId"]
    files = candidates(listing, data, "homeThumbnails")
    if not files:
        raise SystemExit(f"roblox_art_test: {listing} has no homeThumbnails list")
    if not yes:
        print(f"would upload and activate {', '.join(f.name for f in files)}; run again with --yes", file=sys.stderr)
        return 2
    ids = [upload_home(key, listing, universe, file)["id"] for file in files]
    base = PERSONAL.format(universe) + "/personalization"
    active = key.request("GET", "apis", base + "?status=Active").get("personalizedConfigs") or []
    if not active:
        key.request("POST", "apis", base + "/create", body={"homepageThumbnailIds": ids})
    else:
        now = {t["homepageThumbnailId"] for t in active[0].get("thumbnails", [])
               if t.get("personalizedThumbnailStatus", "Active") == "Active"}
        if now == set(ids):
            print("personalization already runs these")
            return 0
        # update, not create: create would start the statistics over
        key.request("POST", "apis", base + "/update", body={"id": active[0]["id"], "homepageThumbnailIds": ids})
    print(f"personalization is on with {len(ids)} thumbnails")
    return 0


def thumbnail_results(listing: Path, data: dict, today: dt.date, args) -> None:
    rows = list(uploaded_homes(read_log(listing)).values())
    print("Home thumbnails (Roblox's own test, last 29 days at most)")
    if not rows:
        print("  none uploaded by this tool yet")
        return
    times = window([today - 29 * DAY, today - DAY])  # Roblox keeps these 30 days
    totals = {}
    for metric in ("ThumbnailImpressions", "ThumbnailQualifiedPlays"):
        body = {"metric": metric, "granularity": "None", "breakdown": ["ThumbnailAsset"], **times}
        for series in roblox_analytics.query(data["universeId"], "metrics", body):
            asset = next((str(b["value"]).rsplit("/", 1)[-1] for b in series.get("breakdowns", [])
                          if b["dimension"] == "ThumbnailAsset"), None)
            values = roblox_analytics.numbers(series.get("dataPoints", []))
            totals.setdefault(asset, {})[metric] = int(sum(values))
    names = {r["asset"]: r["file"] for r in rows}
    table = sorted(((names.get(asset, f"asset {asset}"), t.get("ThumbnailImpressions", 0),
                     t.get("ThumbnailQualifiedPlays", 0)) for asset, t in totals.items()),
                   key=lambda r: r[2] / r[1] if r[1] else 0, reverse=True)
    if not table:
        print("  no data yet")
        return
    for name, seen, played in table:
        print(f"  {name:<32} shown {seen:>8} played {played:>7} {f'{played / seen:.2%}' if seen else '-':>7}")
    print("  Roblox serves each audience its best one: keep them all active, swap out the weakest for a new idea.\n"
          "  Roblox confirmed (23 Oct 2026) that this per-thumbnail data can miss some mobile impressions and plays.")


# ---- commands

def main(argv=None, now: dt.datetime | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode", choices=["plan", "thumbnails", "rotate", "results"])
    parser.add_argument("listing", type=Path)
    # --yes: owner 2026-12-09 "request approval before other publishing". Enabling the timer is that yes.
    parser.add_argument("--yes", action="store_true", help="the owner has approved changing the live page")
    parser.add_argument("--asset-key", type=Path, help="key that may write assets, for icons (default: the universe's)")
    parser.add_argument("--thumbnail-key", type=Path,
                        help="key with universe.thumbnail read and write (default: the universe's)")
    parser.add_argument("--sources", default="chart",
                        help="traffic the icon is judged on: words matched in Roblox's source names, or all")
    parser.add_argument("--lag", type=int, default=2, help="newest days left out while Roblox is still counting")
    args = parser.parse_args(argv)
    now = now or dt.datetime.now(UTC)
    for name in ("asset_key", "thumbnail_key"):
        path = getattr(args, name)
        if path is not None and len(path.parts) == 1:
            setattr(args, name, Path.home() / ".config/openro-cloud/secrets" / path)
    data = roblox_listing.load(args.listing)

    if args.mode == "plan":
        icons = candidates(args.listing, data, "iconTest")
        homes = candidates(args.listing, data, "homeThumbnails")
        print(f"home thumbnails ({len(homes)}): {', '.join(f.name for f in homes) or 'none'}")
        print(f"icons ({len(icons)}): {', '.join(f.name for f in icons) or 'none'}")
        if icons:
            print(f"one UTC day each, {7 * len(icons)} days for every icon on every weekday:")
            for day, index in preview(now.date() + DAY, len(icons)):
                print(f"  {day} {day:%a} {icons[index].name}")
        return 0
    if args.mode == "thumbnails":
        key = roblox_web.Key(data["universeId"], args.thumbnail_key) if args.yes else None
        return thumbnails(args.listing, data, key, args.yes)
    if args.mode == "rotate":
        if not args.yes:
            print("rotate changes the live icon: run it again with --yes", file=sys.stderr)
            return 2
        return rotate(args.listing, data, roblox_web.Key(data["universeId"], args.asset_key), now)
    icon_results(args.listing, data, now.date(), args)
    if data.get("homeThumbnails"):
        thumbnail_results(args.listing, data, now.date(), args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
