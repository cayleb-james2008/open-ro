#!/usr/bin/env python3
"""Which store picture brings players in: save Roblox's numbers every day, report them, turn the Home rounds.

    roblox_art_stats.py save   listing.json          keep yesterday and any missing day, up to 29 back
    roblox_art_stats.py report listing.json          write report.html and report.txt and print the text
    roblox_art_stats.py daily  listing.json          save, then report; the daily timer runs this
    roblox_art_stats.py rounds listing.json          which round Home is in and whether it is ready to turn
    roblox_art_stats.py turn   listing.json --yes    put the next five into Roblox's Home test
                                                     (--anyway: although the round is not ready)
    roblox_art_stats.py name   listing.json ASSET PICTURE   say which picture an unmatched asset is

The numbers live in ~/.local/share/openro/art-stats/<universe id>/, outside git, and the report beside them.
listing.art.json beside the listing gives each picture's traits and the rounds. Only `turn` changes anything on
Roblox. Exit 1: something could not be read (the line says which permission), and everything else was kept.
Method: playbook/workflows/47-art-testing.md.
"""
import argparse
import datetime as dt
import sys
from pathlib import Path

import roblox_art_data as data_
import roblox_art_hints as hints
import roblox_art_math as math_
import roblox_art_page as page
import roblox_art_pull as pull
import roblox_art_rounds as rounds
import roblox_art_store as store
import roblox_art_test as art
import roblox_cloud
import roblox_listing
import roblox_web


def state(listing: Path, game: dict, traits: dict, today: dt.date) -> tuple[dict, dict]:
    """(the round's state, the daily counts with every saved day)."""
    rows = store.read(game["universeId"])
    every = data_.counts(listing, traits["pictures"], rows, today)
    scores = math_.judge(every["home"], traits["yardsticks"] + traits["home_order"], traits["yardsticks"])
    ids = data_.homepage_ids(listing, traits["pictures"])
    return rounds.status(traits, rows, ids, every["home"], scores, today), every


def build(listing: Path, game: dict, today: dt.date, lag: int) -> dict:
    traits = data_.traits(listing)
    pictures, rows = traits["pictures"], store.read(game["universeId"])
    last = today - (lag + 1) * art.DAY
    counted = data_.counts(listing, pictures, rows, last)
    thumbs = traits["yardsticks"] + traits["home_order"]
    results = {place: math_.judge(counted[place], thumbs, traits["yardsticks"], place == "home")
               for place in ("home", "ads")}
    found = {place: hints.hints(results[place], pictures) for place in results}
    run, icons = store.latest(rows, "run"), store.latest(rows, "icons")
    now, _ = state(listing, game, traits, today)
    return {"game": game.get("name") or listing.resolve().parent.name, "last": last.isoformat(),
            "saved": run["at"][:10] if run else None, "problems": run["problems"] if run else [],
            "empty": not (counted["home"] or counted["ads"] or counted["unmatched"]), **results,
            "hints": found, "advice": hints.advice(results, found["home"] + found["ads"],
                                                   {p: pictures[p] for p in thumbs}),
            "rounds": rounds.lines(now, traits), "icons": icons["text"] if icons else "", "traits": pictures,
            "segments": counted["segments"], "unmatched": counted["unmatched"]}


def report(listing: Path, game: dict, today: dt.date, args) -> tuple[str, Path]:
    built = build(listing, game, today, args.lag)
    out = args.out or store.folder(game["universeId"])
    out.mkdir(parents=True, exist_ok=True)
    text = page.text(built)
    (out / "report.txt").write_text(text)
    (out / "report.html").write_text(page.page(built, listing))
    return text, out / "report.html"


def turn(listing: Path, game: dict, now: dt.datetime, args) -> int:
    traits, universe = data_.traits(listing), game["universeId"]
    folder, at, problems = listing.resolve().parent.name, now.isoformat(timespec="seconds"), pull.Problems()
    # what Home runs this minute, not what it ran at the last save
    store.append(universe, pull.home_test(universe, folder, store.read(universe), at, problems))
    if problems:
        print(f"roblox_art_stats: {problems[0]}\nNothing turned.", file=sys.stderr)
        return 1
    current, _ = state(listing, game, traits, now.date())
    said = "\n".join(rounds.lines(current, traits))
    if not (current["next"] and (current["ready"] or args.anyway)):
        print(said + "\nNothing turned.")
        return 1
    if not args.yes:
        print(said + "\nTurning changes the live page: run it again with --yes.", file=sys.stderr)
        return 2
    secrets = roblox_cloud.CONFIG / "secrets"
    own = secrets / f"thumbnail_key_{folder}"
    given = args.thumbnail_key
    if given is not None and len(given.parts) == 1:
        given = secrets / given  # a bare name, as roblox_art_test takes it
    key = roblox_web.Key(universe, given or (own if own.is_file() else None))
    art.thumbnails(listing, {"universeId": universe, "homeThumbnails": current["next"]}, key, True)
    store.append(universe, [{"kind": "round", "n": current["number"] + 1, "files": current["next"], "at": at}])
    print(f"Home is on round {current['number'] + 1}.")
    return 0


def main(argv=None, now: dt.datetime | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode", choices=["save", "report", "daily", "rounds", "turn", "name"])
    parser.add_argument("listing", type=Path)
    parser.add_argument("extra", nargs="*", help="name: the asset id and the picture file")
    # --yes: owner 2026-12-09 "request approval before other publishing".
    parser.add_argument("--yes", action="store_true", help="turn: the owner has approved changing the live page")
    parser.add_argument("--anyway", action="store_true",
                        help="turn: move on although the round is not ready or Home runs another set")
    parser.add_argument("--thumbnail-key", type=Path, help="turn: key with universe.thumbnail read and write")
    parser.add_argument("--out", type=Path, help="folder for the report (default: beside the saved numbers)")
    parser.add_argument("--lag", type=int, default=2, help="newest days left out while Roblox is still counting")
    args = parser.parse_args(argv)
    try:
        return run(args, now or dt.datetime.now(dt.timezone.utc))
    except (OSError, ValueError) as error:
        print(f"roblox_art_stats: {error}", file=sys.stderr)
        return 1


def run(args, now: dt.datetime) -> int:
    game = roblox_listing.load(args.listing)

    if args.mode == "rounds":
        traits = data_.traits(args.listing)
        print("\n".join(rounds.lines(state(args.listing, game, traits, now.date())[0], traits)))
        return 0
    if args.mode == "turn":
        return turn(args.listing, game, now, args)
    if args.mode == "name":
        pictures = data_.traits(args.listing)["pictures"]
        match = [p for p in pictures if len(args.extra) == 2 and args.extra[1] in (p, data_.name(p))]
        if len(match) != 1:
            raise SystemExit("roblox_art_stats: name takes an asset id and one picture from listing.art.json")
        store.append(game["universeId"], [{"kind": "asset", "asset": args.extra[0], "picture": match[0],
                                           "at": now.isoformat(timespec="seconds")}])
        print(f"asset {args.extra[0]} is {data_.name(match[0])}")
        return 0
    problems = []
    if args.mode in ("save", "daily"):
        problems = pull.save(args.listing, game, now)
        for line in problems:
            print(f"roblox_art_stats: {line}", file=sys.stderr)
        print(f"saved to {store.folder(game['universeId']) / 'numbers.jsonl'}")
    if args.mode in ("report", "daily"):
        text, where = report(args.listing, game, now.date(), args)
        print(text if args.mode == "report" else f"report: {where}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
