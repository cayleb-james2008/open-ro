"""`./ro play`: build the game, press Play in Studio, and bring back what a player would see.

It runs once as a phone and once as a computer: pictures, script errors, and everything on the screen that is cut
off, too small or in the way of a thumb.
"""

from __future__ import annotations

import time
from pathlib import Path

from .. import build, store
from . import link, screens, session

SETTLE = 6  # seconds for the world, the menus and the first messages to appear

LOG = """
local rows = {}
for _, row in game:GetService("LogService"):GetLogHistory() do
	if row.messageType == Enum.MessageType.MessageError or row.messageType == Enum.MessageType.MessageWarning then
		table.insert(rows, { kind = row.messageType == Enum.MessageType.MessageError and "error" or "warning", say = row.message:sub(1, 400) })
	end
end
return game:GetService("HttpService"):JSONEncode({ rows = rows })
"""

WEIGHT = """
local stats = game:GetService("Stats")
return game:GetService("HttpService"):JSONEncode({ triangles = stats.SceneTriangleCount, calls = stats.SceneDrawcallCount })
"""
AIM, MOST = {"triangles": 500_000, "calls": 500}, {"triangles": 1_000_000, "calls": 1_000}  # what a weaker phone can draw

# Lines Studio itself writes in every playtest. They say nothing about the game.
NOISE = ("DataStore request was added to queue", "Studio access to APIs", "infinite yield possible on 'CoreGui",
         "Requiring asset", "HttpError: InvalidUrl", "Ad unit")


def troubles(studio: session.Studio) -> list[dict]:
    """Every script error and warning since Play was pressed, each once, errors first."""
    seen: dict[tuple, dict] = {}
    for side in (session.SERVER, session.CLIENT):
        rows = studio.data(LOG, side).get("rows") or []
        for row in rows.values() if isinstance(rows, dict) else rows:
            if not any(noise in row["say"] for noise in NOISE):
                known = seen.setdefault((row["kind"], row["say"]), {**row, "side": side.lower(), "times": 0})
                known["times"] += 1
    return sorted(seen.values(), key=lambda row: row["kind"] != "error")


def weigh(studio: session.Studio) -> dict:
    """How much has to be drawn for what the camera shows now. Studio is quick on a strong computer, so nobody would notice."""
    found = studio.data(WEIGHT, session.CLIENT if studio.playing() else session.EDIT)
    return {name: int(found.get(name) or 0) for name in AIM}


def heavy(weight: dict) -> str:
    said = f"{weight['triangles']:,} triangles and {weight['calls']:,} draw calls"
    if any(weight[name] > MOST[name] for name in MOST):
        return f"fix: too heavy for a phone: {said}. See playbook/3-check/phones.md"
    if any(weight[name] > AIM[name] for name in AIM):
        return f"weight: getting heavy for a phone: {said}. See playbook/3-check/phones.md"
    return f"weight: light enough for a phone: {said}"


def one_view(studio: session.Studio, view: str, folder: Path) -> dict:
    """A fresh join on this device, so the menus are laid out for it from the start."""
    studio.stop()
    before, found = screens.switch(studio, view), None
    try:
        studio.play()
        time.sleep(SETTLE)
        picture = studio.picture(folder / view)
        found = {"view": view, "device": before["name"], "picture": picture, "weight": weigh(studio),
                 "screen": screens.look_over(studio), "troubles": troubles(studio)}
    finally:
        try:
            studio.stop()
            screens.restore(studio, before["before"])
        except link.Gone:
            if not found:
                raise
    return found


def every_view(slug: str, game: dict, views: list[str], folder: Path) -> list[dict]:
    """Studio sometimes crashes by itself. Then it is opened again and only the view it was busy with is repeated."""
    found, studio, crashed = [], open_fresh(slug, game), False
    try:
        while len(found) < len(views):
            try:
                found.append(one_view(studio, views[len(found)], folder))
            except link.Gone:
                if crashed:
                    raise
                print("Studio closed by itself. Opening it again and carrying on.")
                crashed = True
                studio.link.close()
                studio = open_fresh(slug, game)
    finally:
        studio.link.close()
    return found


def which(slug: str, game: dict) -> dict:
    """How to know this game's window: by the file we built, or by its number when the game is kept on Roblox."""
    return {"place": game["placeId"]} if game.get("theirs") else {"file_name": build.place_file(slug).name}


def open_fresh(slug: str, game: dict) -> session.Studio:
    """The newest build of this game, open in Studio. What was made by hand in the window is saved and kept as a copy."""
    if game.get("theirs"):
        studio = session.open_cloud(game["placeId"], game["universeId"])
        studio.stop()
        return studio
    place = build.place_file(slug)
    studio = session.find(place.name)
    if studio:
        with studio:
            studio.stop()
            fresh = build.build(slug)
            studio.save()
            studio.close_place()
            build.move_in(fresh, place)
    else:
        build.move_in(build.build(slug), place)
    return session.open_file(place)


def report(found: list[dict]) -> int:
    bad = 0
    for one in found:
        screen = one["screen"]
        print(f"\n{one['view'].upper()} ({one['device']}, {screen['screen'][0]} x {screen['screen'][1]})")
        print(f"  picture: {one['picture']}")
        print(f"  {heavy(one['weight'])}")
        for problem in screen["problems"]:
            print(f"  fix: {problem['kind']}: {problem['where']} ({problem['detail']})")
        bad += len(screen["problems"])
    seen = {(row["kind"], row["say"]): row for one in found for row in one["troubles"]}
    errors = [row for row in seen.values() if row["kind"] == "error"]
    for row in sorted(seen.values(), key=lambda row: row["kind"] != "error")[:20]:
        print(f"  {row['kind']} on the {row['side']}, {row['times']} times: {row['say']}")
    print()
    if errors or bad:
        print(f"NOT READY: {len(errors)} script errors and {bad} screen problems. Fix them, then play again.")
    else:
        print("No script errors, and nothing on the screen is cut off or in the way.")
    print("Now OPEN every picture and look at it the way a player would: is it clear what to do, does it look good, "
          "is anything ugly or empty? Then show the person the best one.")
    return 1 if errors else 0


def add_args(parser) -> None:
    parser.add_argument("game", nargs="?", help="which game; leave out for the one you worked on last")
    parser.add_argument("--view", action="append", choices=list(screens.VIEWS), help="only this device (repeatable)")
    parser.add_argument("--players", type=int, metavar="2", help="several players at once instead, to find what goes wrong between them")
    parser.add_argument("--check", metavar="FILE", help="with --players: a .luau file that returns function(players), run on the server")


def run(args) -> int:
    slug, game = store.pick(args.game)
    if args.players:
        from . import players
        store.given(args.check) if args.check else None  # before Studio opens, so a wrong name is said at once
        return players.run(slug, game, args.players, args.check)
    folder = store.game_dir(slug) / "reports" / f"play-{store.now()[:19].replace(':', '-')}"
    found = every_view(slug, game, args.view or ["phone", "computer"], folder)
    code = report(found)
    try:  # minutes have passed since the game was read, so only this one fact is written
        store.change_game(slug, lastPlay={"at": store.now(), "pictures": [str(one["picture"]) for one in found],
                                          "errors": sum(row["kind"] == "error" for one in found for row in one["troubles"])})
    except (store.Stop, OSError) as problem:
        print(f"\nOnly the day of this test could not be written down ({problem}). ./ro today may ask for it again.")
    return code
