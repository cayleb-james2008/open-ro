#!/usr/bin/env python3
"""Today's Roblox charts, new games breaking out, and how crowded a game idea is. Public API, no sign-in.

    roblox_charts.py snapshot [--days 45] [--out FILE]
        every chart sort, plus the games under --days old on them, ranked by players
    roblox_charts.py competitors "steal anime" [--json] [--pages 10]
        what Roblox search returns for the phrase: how many games carry all its words, their players, the biggest

The charts come from the same explore-api the Charts page calls (country "all", computer). Search stops after
--pages pages (40 results each), and says so when more were left.
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

import roblox_web

SNAPSHOTS = Path.home() / "Work/scratch/openro-charts"
EXTRA_SORTS = ["top-earning", "top-trending", "up-and-coming", "top-playing-now", "top-rated", "top-paid-access",
               "fun-with-friends", "top-revisited"]


def get(host: str, path: str, query: dict) -> dict:
    """One public GET, waiting out Roblox's rate limit."""
    target = f"{roblox_web.url(host, path)}?{urllib.parse.urlencode(query)}"
    request = urllib.request.Request(target, headers={"User-Agent": "openro-research/1.0"})
    for attempt in range(1, 7):
        try:
            with urllib.request.urlopen(request, timeout=60) as reply:
                return json.load(reply)
        except urllib.error.HTTPError as error:
            if error.code != 429 and error.code < 500:
                raise SystemExit(f"roblox_charts: GET {path} -> {error.code}") from None
            if attempt == 6:
                raise SystemExit(f"roblox_charts: GET {path} -> {error.code} after {attempt} tries") from None
            time.sleep(roblox_web.wait_seconds(error.headers, attempt))
    raise AssertionError("unreachable")


def pause() -> None:
    time.sleep(float(os.environ.get("ROBLOX_CHARTS_PAUSE", "0.3")))


def age_days(created: str) -> float:
    stamp = datetime.fromisoformat(re.sub(r"(\.\d{6})\d+", r"\1", created.replace("Z", "+00:00")))
    return (datetime.now(timezone.utc) - stamp).total_seconds() / 86400


def details(universe_ids: list) -> dict:
    found = {}
    for start in range(0, len(universe_ids), 50):
        chunk = ",".join(str(i) for i in universe_ids[start:start + 50])
        for game in get("games", "/v1/games", {"universeIds": chunk})["data"]:
            found[game["id"]] = game
        pause()
    return found


def sort_ids(session: str) -> list:
    query = {"sessionId": session, "device": "computer", "country": "all"}
    ids, token = [], None
    for _ in range(10):
        page = get("apis", "/explore-api/v1/get-sorts", query | ({"sortsPageToken": token} if token else {}))
        ids += [s["sortId"] for s in page.get("sorts", []) if s.get("contentType") == "Games"]
        token = page.get("nextSortsPageToken")
        pause()
        if not token:
            break
    return list(dict.fromkeys(ids + EXTRA_SORTS))


def snapshot(days: float) -> dict:
    session = str(uuid.uuid4())
    sorts = {}
    for sort in sort_ids(session):
        page = get("apis", "/explore-api/v1/get-sort-content",
                   {"sessionId": session, "sortId": sort, "device": "computer", "country": "all"})
        if page.get("games"):
            sorts[sort] = page["games"]
        pause()
    on = {}
    for sort, games in sorts.items():
        for game in games:
            on.setdefault(game["universeId"], []).append(sort)
    info = details(list(on))
    breakouts = []
    for universe, listed in on.items():
        game = info.get(universe)
        if not game or not game.get("created") or age_days(game["created"]) > days:
            continue
        seen = next(g for g in sorts[listed[0]] if g["universeId"] == universe)
        votes = seen.get("totalUpVotes", 0) + seen.get("totalDownVotes", 0)
        breakouts.append({"universeId": universe, "placeId": game.get("rootPlaceId"), "name": game["name"],
                          "playing": game["playing"], "visits": game.get("visits"),
                          "daysOld": round(age_days(game["created"]), 1), "genre": game.get("genre_l1"),
                          "likeRatio": round(seen.get("totalUpVotes", 0) / votes, 2) if votes else None,
                          "maxPlayers": game.get("maxPlayers"), "sorts": listed})
    breakouts.sort(key=lambda g: g["playing"], reverse=True)
    return {"taken": datetime.now(timezone.utc).isoformat(timespec="seconds"), "days": days,
            "sorts": sorts, "details": {str(k): v for k, v in info.items()}, "breakouts": breakouts}


def words(text: str) -> list:
    return re.findall(r"[a-z0-9]+", text.lower())


def competitors(phrase: str, pages: int) -> dict:
    wanted = words(phrase)
    if not wanted:
        raise SystemExit("roblox_charts: give a phrase with at least one word")
    session, token, found = str(uuid.uuid4()), "", {}
    for _ in range(pages):
        page = get("apis", "/search-api/omni-search",
                   {"searchQuery": phrase, "pageToken": token, "sessionId": session, "pageType": "all"})
        for group in page.get("searchResults", []):
            if group.get("contentGroupType") == "Game":
                for game in group.get("contents", []):
                    found.setdefault(game["universeId"], game)
        token = page.get("nextPageToken") or ""
        pause()
        if not token:
            break
    matches = [g for g in found.values() if all(w in words(g["name"]) for w in wanted)]
    matches.sort(key=lambda g: g.get("playerCount", 0), reverse=True)
    info = details([g["universeId"] for g in matches])
    top = [{"universeId": g["universeId"], "placeId": g.get("rootPlaceId"), "name": g["name"],
            "playing": g.get("playerCount", 0), "sponsored": g.get("isSponsored", False),
            "daysOld": round(age_days(info[g["universeId"]]["created"]))
            if info.get(g["universeId"], {}).get("created") else None} for g in matches]
    return {"phrase": phrase, "results": len(found), "capped": bool(token), "matches": len(matches),
            "matchPlayers": sum(g["playing"] for g in top),
            "newMatches": sum(1 for g in top if g["daysOld"] is not None and g["daysOld"] <= 30), "top": top[:10]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    modes = parser.add_subparsers(dest="mode", required=True)
    snap = modes.add_parser("snapshot")
    snap.add_argument("--days", type=float, default=45)
    snap.add_argument("--out", type=Path)
    search = modes.add_parser("competitors")
    search.add_argument("phrase")
    search.add_argument("--pages", type=int, default=10)
    search.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if args.mode == "snapshot":
        data = snapshot(args.days)
        out = args.out or SNAPSHOTS / f"{data['taken'][:10]}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(data) + "\n")
        print(f"{len(data['sorts'])} chart sorts, {len(data['details'])} games, saved to {out}")
        print(f"under {args.days:g} days old, by players now:")
        for game in data["breakouts"][:25]:
            liked = f"{game['likeRatio']:.0%} liked" if game["likeRatio"] is not None else "no votes"
            print(f"  {game['playing']:>7} playing  {game['daysOld']:>5} days  {liked:>9}  {game['name']}  "
                  f"[{', '.join(game['sorts'][:3])}]")
        return 0
    data = competitors(args.phrase, args.pages)
    if args.json:
        print(json.dumps(data, indent=2))
        return 0
    more = " (more pages left)" if data["capped"] else ""
    print(f"'{data['phrase']}': {data['matches']} of {data['results']} search results{more} carry every word; "
          f"{data['matchPlayers']} playing across them, {data['newMatches']} made in the last 30 days")
    for game in data["top"]:
        print(f"  {game['playing']:>7} playing  {game['daysOld']} days old  {game['name']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
