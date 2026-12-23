"""`./ro today`: everything that needs doing now, most important first. Each part of Open-Ro says what it needs."""

from __future__ import annotations

import importlib
import os

from . import build, limits, rounds, store, update

PARTS = {"Roblox": "openro.roblox", "Discord": "openro.discord", "ads": "openro.ads"}
SHOWN = 8


def item(who: str, do: str, why: str, how: str, rank: int) -> dict:
    return {"who": who, "do": do, "why": why, "how": how, "rank": rank}


def newest_file(slug: str) -> float:
    folder = build.project(slug)
    return max((path.stat().st_mtime for name in ("src", "assets") for path in (folder / name).rglob("*") if path.is_file()),
               default=0)


# The lines of the score table in playbook/3-check/polish.md.
AREAS = ("Main action", "First minute", "Coming back", "Together", "Look", "Sound", "Feel", "Phones", "Shop", "Icon and pictures")


def as_good_as_the_best(slug: str) -> bool:
    """Every line of the score table in notes.md says pass. An older table above a newer one does not count."""
    path = store.game_dir(slug) / "notes.md"
    text = store.decode(path.read_bytes()) if path.is_file() else ""
    newest = {}
    for line in text.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        for area in AREAS:
            if len(cells) > 1 and cells[0].lstrip("[").startswith(area):
                newest[area] = cells[-1].lower().lstrip("* ")
    return len(newest) == len(AREAS) and all(said.startswith("pass") for said in newest.values())


def making(slug: str, game: dict) -> list[dict]:
    """What the game itself needs before anything around it matters."""
    last = game.get("lastPlay")
    if game.get("theirs"):
        if not last:
            return [item("agent", "See their game run, on a phone screen and on a computer screen", "You cannot help with what you have not "
                         "seen. Then follow playbook/5-grow/existing-game.md.", f"./ro play {slug}", 10)]
        changed = 0
    else:
        try:
            changed = newest_file(slug)
        except store.Stop:
            return [item("agent", "Give this game its project folder", "It has none yet.", f"./ro new --game {slug}", 3)]
    if not last:
        return [item("agent", "Build the first minute and look at it", "Nobody has seen it run yet.", f"./ro play {slug}", 10)]
    if last.get("errors"):
        return [item("agent", f"Fix {last['errors']} script errors", "Something in the game is broken.", f"./ro play {slug}", 4)]
    if store.stamp(last["at"]) < changed:
        return [item("agent", "Play the newest version and look at the pictures", "It changed since it was last played.",
                     f"./ro play {slug}", 12)]
    online = game.get("stage") == "live" or game.get("universeId")
    if not game.get("theirs") and not online and not as_good_as_the_best(slug):
        return [item("agent", "Make it as good as the best games of its kind: work through playbook/3-check/polish.md",
                     "A game that runs is a first draft. The score table in its notes does not pass yet.",
                     "playbook/3-check/polish.md", 20)]
    return []


def closed() -> bool:
    return os.environ.get("OPENRO_ROUND") == "closed"


def gather(slug: str, game: dict) -> list[dict]:
    found = making(slug, game)
    # A round without the keys cannot see an account, and would take a locked folder for a damaged one.
    for name, module in ({} if closed() else PARTS).items():
        try:
            found += importlib.import_module(module).todo(slug, game)
        except store.Stop as problem:
            found.append(item("agent", f"Look at {name}", str(problem), "", 30))
        except Exception as problem:  # one broken part must never hide what the others need
            found.append(item("agent", f"Find out why {name} could not be checked", f"{type(problem).__name__}: {problem}",
                              "", 30))
    if game.get("lastPlay") and not store.person().get("daily"):
        found.append(item("person", "Ask if you may look after the game every day", "Then it gets better while they sleep.",
                          "./ro schedule", 70))
    failing = None if closed() else rounds.trouble()
    if failing:
        found.append(item("agent", f"Tell the person: {failing}", "They think the game is looked after every day.",
                          "./ro schedule", 1))
    return sorted(found, key=lambda one: one["rank"])


def show(title: str, items: list[dict]) -> None:
    print(f"\n{title}")
    for number, one in enumerate(items[:SHOWN], 1):
        print(f"{number}. {one['do']}\n   why: {one['why']}" + (f"\n   how: {one['how']}" if one["how"] else ""))
    if len(items) > SHOWN:
        print(f"   and {len(items) - SHOWN} more after these")


def write_note(slug: str, game: dict, note: str) -> int:
    path = store.game_dir(slug) / "notes.md"
    text = store.decode(path.read_bytes()) if path.is_file() else f"# {game.get('name') or slug}\n"
    if "\n## Log\n" not in text:
        text = text.rstrip() + "\n\n## Log\n"
    store.write_text(path, text.rstrip() + f"\n\n**{store.today()}** {' '.join(note.split())}\n")
    store.change_game(slug, lastRound=store.today())
    print(f"Saved in {path}. Tell the person the same thing.")
    return 0


def add_args(parser) -> None:
    parser.add_argument("game", nargs="?", help="which game; leave out for the one you worked on last")
    parser.add_argument("--note", help="finish the round: what changed, what players did, the one thing you need from them")


def run(args) -> int:
    slug, game = store.pick(args.game)
    if args.note:
        return write_note(slug, game, args.note)
    found = gather(slug, game)
    mine = [one for one in found if one["who"] == "agent"]
    theirs = [one for one in found if one["who"] == "person"]
    print(f"{game.get('name') or slug}, {store.today()}. Last round: {game.get('lastRound') or 'never'}. "
          f"Money: {'nothing can be spent in this round' if closed() else limits.summary()}")
    newer = None if closed() else update.waiting()
    if newer:
        print(f"A newer Open-Ro is ready ({newer}). Get it first, games are not touched: ./ro update")
    if mine:
        show("FOR YOU, in this order", mine)
    else:
        print("\nNothing is broken or waiting. Make the game better: read its numbers (./ro stats), pick the one place where "
              "most players stop, and fix that. See playbook/5-grow.")
    if theirs:
        show("ONLY THE PERSON CAN DO THIS. Ask for the first one and leave the rest for another day", theirs)
    print('\nWhen you are done: ./ro today --note "what changed. What players did. The one thing I need from you."')
    return 0
