#!/usr/bin/env python3
"""Pull a game's real onboarding funnel from Roblox's official Analytics Query API and record it.

    roblox_analytics.py <game> [--days 7] [--end YYYY-MM-DD] [--version N] [--funnel NAME] [--json]

Tries ~/.config/openro-cloud/secrets/analytics_key_<game folder> (roblox_art_key.py), then analytics_key
(roblox_analytics_key.py), then the game's key; each needs universe.analytics:read for the experience.
roblox_cloud.py loads keys and never prints them.
The observation is stored for `factory.py status/next`. D1 retention and first-play bounce are shown
as Roblox returns them and are not stored: Roblox does not document their unit.
Exit 1: Roblox refused or there is nothing to measure; nothing is recorded.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import time

import factory
import factory_metrics
import roblox_cloud

CONTEXT = ("ForwardD1Retention", "RFYDuration0To60")
POLL_LIMIT_SEC = 180


def game_folder(universe: int) -> str | None:
    """The folder name of the registered game with this universe."""
    try:
        games = factory.load_games()
        return next((factory.game_dir(game).name for game in games.values()
                     if game.get("universeId") == universe), None)
    except (OSError, ValueError, KeyError):
        return None


def key_paths(universe: int, game: str | None = None) -> list:
    """Key files to try, in order: the game's own analytics_key_<game folder>, the shared analytics_key, then
    None for the key roblox_cloud.py picks for the universe."""
    if "ROBLOX_CLOUD_KEY_FILE" in os.environ:
        return [None]
    secrets = roblox_cloud.CONFIG / "secrets"
    game = game or game_folder(universe)
    named = [secrets / name for name in ([f"analytics_key_{game}"] if game else []) + ["analytics_key"]]
    return [path for path in named if path.is_file()] + [None]


def call(universe: int, method: str, path: str, body: bytes | None = None, game: str | None = None) -> dict:
    """With the first key Roblox accepts."""
    refused = None
    for key_path in key_paths(universe, game):
        try:
            return roblox_cloud.call(universe, method, path, body, key_path=key_path)
        except SystemExit as error:
            if not re.search(r"-> 40[13] ", str(error)):
                raise
            refused = error
        except FileNotFoundError:
            if refused is None:
                raise
    raise refused


def query(universe: int, path: str, body: dict, game: str | None = None) -> list:
    out = call(universe, "POST", f"/analytics-query-api/v1/universes/{universe}/{path}", json.dumps(body).encode(),
               game)
    deadline = time.monotonic() + POLL_LIMIT_SEC
    while not out.get("done"):
        if time.monotonic() > deadline:
            raise ValueError(f"Roblox is still computing {path} after {POLL_LIMIT_SEC}s; run it again")
        time.sleep(float(os.environ.get("ROBLOX_CLOUD_POLL", "3")))
        out = call(universe, "GET", f"/analytics-query-api/{out['path']}", game=game)
    if out.get("error"):
        raise ValueError(f"{path}: {out['error'].get('message')}")
    return out["response"]["values"]


def dimension(universe: int, name: str, times: dict, filters: list | None = None) -> list:
    body = {"metric": "FunnelUserTotalCount", "dimensions": [name], **times}
    if filters:
        body["filter"] = filters
    return [v for d in query(universe, "dimension-values", body) if d["dimension"] == name for v in d["values"]]


def numbers(points: list) -> list:
    return [p["value"] for p in points if isinstance(p.get("value"), (int, float))]


def points(universe: int, body: dict) -> list:
    return [n for series in query(universe, "metrics", body) for n in numbers(series.get("dataPoints", []))]


def funnel(universe: int, times: dict, wanted: str | None) -> list:
    """[[step_name, users], ...] in funnel order, from the onboarding funnel unless one is named."""
    names = [v["value"] for v in dimension(universe, "FunnelName", times)]
    matches = [n for n in names if n == wanted] if wanted else [n for n in names if "onboard" in n.lower()]
    if len(matches) != 1:
        raise ValueError(f"no funnel chosen; Roblox has {names or 'no funnel events'} for this window (use --funnel)")
    filters = [{"dimension": "FunnelName", "values": matches, "operation": "In"}]
    labels = {v["value"]: v.get("displayValue") or v["value"] for v in dimension(universe, "FunnelStep", times, filters)}
    body = {"metric": "FunnelUserTotalCount", "granularity": "None", "breakdown": ["FunnelStep"],
            "filter": filters, **times}
    counts = {}
    for series in query(universe, "metrics", body):
        step = next(b["value"] for b in series["breakdowns"] if b["dimension"] == "FunnelStep")
        if values := numbers(series.get("dataPoints", [])):
            counts[step] = int(round(sum(values)))
    if len(counts) < 2:
        raise ValueError(f"no funnel data to compare in {matches[0]} for this window")

    def order(step):
        number = re.match(r"\s*(\d+)", step) or re.match(r"\s*(\d+)", labels.get(step, ""))
        return (int(number[1]), 0) if number else (float("inf"), -counts[step])

    rows, seen = [], set()
    for position, step in enumerate(sorted(counts, key=order), 1):
        label = re.sub(r"^\s*\d+\s*[.):-]?\s*", "", str(labels.get(step, step)))
        name = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")[:60]
        if not name or not name[0].isalpha() or name in seen:
            name = f"step_{position}" if not name else f"step_{position}_{name}"[:64]
        seen.add(name)
        rows.append([name, counts[step]])
    return rows


def published_version(key: str) -> int | None:
    row = factory.read_publish_log(key)
    version = row.get("version") if row else None
    return version if type(version) is int and version > 0 else None


def live_days(key: str, version: int, start: dt.date, end: dt.date) -> tuple[dt.date, dt.date, str | None]:
    """The part of the window when only this version was live, or a note that this cannot be known."""
    published, unconfirmed = {}, []
    rows, damaged = factory.publish_rows(key)
    for row in rows:
        try:
            when = dt.datetime.fromisoformat(row["at"]).astimezone(dt.timezone.utc).date()
        except (KeyError, TypeError, ValueError):
            continue
        if type(row.get("version")) is int:
            published[row["version"]] = when
        else:  # Roblox never confirmed this publish: it may have gone live
            unconfirmed.append(when)
    if version not in published:
        return start, end, "The publish date of this version is not logged, so this window may include other versions."
    day = dt.timedelta(days=1)
    start = max(start, published[version] + day)  # the publish day itself mixes versions
    later = [when for number, when in published.items() if number > version]
    if later := later + [when for when in unconfirmed if when >= published[version]]:
        end = min(end, min(later) - day)
    if start > end:
        raise ValueError(f"version {version} has no full day of data in this window yet "
                         f"(published {published[version]})")
    note = "A damaged publish log line may hide a newer version, so this window may include it." if damaged else None
    return start, end, note


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("game")
    ap.add_argument("--days", type=int, default=7, help="length of the window (default 7)")
    ap.add_argument("--end", type=dt.date.fromisoformat, help="last day of the window (default: yesterday, UTC)")
    ap.add_argument("--version", type=int, help="published place version (default: latest in game-runs.jsonl)")
    ap.add_argument("--funnel", help="funnel name (default: the onboarding funnel)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    games = factory.load_games()
    key = factory.game_key(args.game, games)
    universe = games[key].get("universeId")
    version = args.version or published_version(key)
    try:
        if not universe:
            raise ValueError(f"{key} has no universeId in playbook/games.json")
        if not version or version < 1:
            raise ValueError("unknown published version; pass --version (Creator Hub > Version History, "
                             "or the 'place version' live_diff.py prints)")
        end = args.end or dt.datetime.now(dt.timezone.utc).date() - dt.timedelta(days=1)
        start, end, note = live_days(key, version, end - dt.timedelta(days=max(args.days, 1) - 1), end)
        times = {"startTime": f"{start}T00:00:00Z", "endTime": f"{end + dt.timedelta(days=1)}T00:00:00Z"}
        row = {"game": key, "version": version, "source": "Open Cloud Analytics", "start": start.isoformat(),
               "end": end.isoformat(), "funnel": funnel(universe, times, args.funnel)}
        if note:
            row["note"] = note
        revenue = points(universe, {"metric": "DailyRevenue", "granularity": "OneDay", **times})
        if revenue:  # no data points is "unknown", not zero
            row["earned_robux"] = int(round(sum(revenue)))
        context = {name: points(universe, {"metric": name, "granularity": "OneDay", **times}) for name in CONTEXT}
        observed = factory.HOME / "observed" / f"{key}-{start}-{end}.json"
        factory.atomic_write(observed, json.dumps(row, indent=2) + "\n")
        report = factory_metrics.record(factory.HOME, key, observed, factory.atomic_write)
    except SystemExit as error:  # roblox_cloud exits with Roblox's answer, key masked
        hint = ("\nAdd universe-analytics > universe.analytics:read for this experience to its API key "
                "(Creator Hub > API keys)." if "403" in str(error) or "401" in str(error) else "")
        print(f"roblox_analytics: {error}{hint}", file=sys.stderr)
        return 1
    except (ValueError, OSError, KeyError) as error:
        print(f"roblox_analytics: {error}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps({**report, "context": context}, indent=2))
    else:
        factory.print_observation(key, report)
        for name, values in context.items():
            print(f"{name} (raw from Roblox, unit unchecked): {values or 'no data'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())