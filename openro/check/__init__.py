"""`./ro check`: finds mistakes in a game's code before a player or a cheater does.

It reads the code the way Roblox would run it and gives every request the worst a cheater can send. It follows names and
sums, not real values, and trusts code it cannot follow. So it can miss things: nothing found is a good sign, not a
promise that nobody can cheat.
"""

from __future__ import annotations

import gc
from pathlib import Path

from .. import build, store
from . import amounts, asks, danger, deadlines, leftovers, saves, selling, slips, story, tools
from .flow import Flow
from .place import Place
from .trees import problem

MOST = 40  # lines in all
LIMIT = ("It reads the code and follows names, not real values. Nothing found is a good sign, not a promise that "
         "nobody can cheat.")


def rules(folder: Path) -> tuple:
    """(what our own rules find, the files they could not read)."""
    collecting = gc.isenabled()
    gc.disable()  # there is little to clean up, and looking for it takes more time than the checks
    try:
        place = Place(folder)
        if not place.live:
            return [problem("src", 0, 0, "There is no code here, so nothing was checked.", "make the game first: "
                            "./ro new. For a game that is in Roblox: ./ro studio scripts")], {}
        flow, watch = Flow(place), saves.Watch(place)
        flow.everything(place.on("server", "shared"), watch)
        told = story.stories(flow)
        out = [*amounts.check(told), *saves.check(place, watch), *selling.check(place, flow, told),
               *asks.check(place, flow), *danger.check(place), *deadlines.check(place),
               *leftovers.check(place, folder), *slips.check(place)]
        out += [problem(file, line, 7, "This is too long to follow, so nobody looked for ways to cheat in it.",
                        "split it into smaller functions.", must=False)
                for file, line in flow.lost if file.side == "server"]
        return out, {file.path: file.problem for file in place.files if file.problem}
    finally:
        if collecting:
            gc.enable()


def in_order(rows: list) -> list:
    """Most serious first. The same thing in several lines of one file becomes one row."""
    out: dict = {}
    serious = {(row["file"], row["line"]) for row in rows if row["must"] and row["line"]}
    for row in sorted(rows, key=lambda row: (not row["must"], row["rank"], row["file"], row["line"])):
        if not row["must"] and (row["file"], row["line"]) in serious:
            continue  # this line has to change anyway
        same = out.setdefault((row["file"], row["say"], row["fix"]), {**row, "also": []})
        if row["line"] not in (same["line"], *same["also"]):
            same["also"].append(row["line"])
    for row in out.values():
        also = row.pop("also")
        if also:
            row["say"] += f" (Also in line {', '.join(map(str, also[:8]))}{' and more' if len(also) > 8 else ''}.)"
    return [{key: row[key] for key in ("file", "line", "say", "fix", "must")} for row in out.values()]


def problems(project_folder) -> list:
    """What the rules find, most serious first: [{file, line, say, fix, must}]. Runs no other program."""
    found, unread = rules(Path(project_folder))
    return in_order(found + [tools.unreadable(path, line, why) for path, (line, why) in unread.items()])


# ---------------------------------------------------------------- the command

def ours(game: dict, folder: Path) -> bool:
    """Only code that was started here, with its own layout rules, is ever tidied."""
    return not game.get("brought") and any((folder / name).is_file() for name in ("stylua.toml", ".stylua.toml"))

def look(slug: str, game: dict) -> tuple:
    """(every problem, lines to say first)."""
    theirs, said, out = bool(game.get("theirs")), [], []
    if theirs:
        folder = store.game_dir(slug) / "scripts"
        if not folder.is_dir():
            raise store.Stop(f"The scripts of {slug} are in Roblox. Open it in Studio and copy them here first: "
                             "./ro studio scripts")
    else:
        folder = build.project(slug)
        changed, notes = tools.tidy(folder) if ours(game, folder) else (0, [])
        out += notes
        if not ours(game, folder):
            said.append("No file of theirs was changed: this only reports.")
        if changed:
            said.append(f"Tidied {changed} file{'s' * (changed != 1)}.")
    code = [path for path in sorted(folder.rglob("*.luau")) if "build" not in path.relative_to(folder).parts]
    models = [path for path in sorted((folder / "assets").rglob("*")) if path.suffix.lower() in (".rbxm", ".rbxmx")]
    found, broken, tried = tools.read(folder, code, models)
    out += found + tools.names(folder, ["."] if theirs else ["src"])
    found, unread = rules(folder)
    out += found
    for path, (line, why) in unread.items():
        if not tried:
            out.append(tools.unreadable(path, line, why))
        elif path not in broken:
            out.append(problem(path, line, 7, "This file could not be followed, so nobody looked for ways to cheat "
                               "in it.", "split it into smaller files.", must=False))
    if broken:
        said.append("It was not built or tested, because Roblox cannot read all of the code yet.")
    elif not theirs:
        out += tools.builds(slug) + tools.tests(folder)
    return in_order(out), said


def show(slug: str, rows: list, first: list) -> int:
    must = sum(row["must"] for row in rows)
    for line in first:
        print(line)
    room = MOST - len(first) - 3
    for row in rows[:room]:
        spot = f"{row['file']}:{row['line']}" if row["line"] else row["file"]
        said = row["say"] if row["say"][-1:] in ".!?)" else row["say"] + "."
        print(f"{'' if row['must'] else 'Note: '}{spot}: {said} Fix: {row['fix']}")
    if len(rows) > room:
        print(f"... and {len(rows) - room} more. The worst are above.")
    if must:
        print(f"{must} problem{'s' * (must != 1)} left. Fix {'them from the top' if must > 1 else 'it'}, then look "
              f"again: ./ro check {slug}")
        return 1
    print(LIMIT)
    print(f"Nothing {'has to be fixed' if rows else 'found'}. Now look at it: ./ro play {slug}")
    return 0


def add_args(parser) -> None:
    parser.add_argument("game", nargs="?", help="which game; leave out for the one you worked on last")
    parser.add_argument("--test", metavar="NAME", help="only run the test files with this in their name")
    parser.epilog = LIMIT


def run(args) -> int:
    slug, game = store.pick(args.game)
    if args.test:
        return one_test(slug, game, args.test)
    return show(slug, *look(slug, game))


def one_test(slug: str, game: dict, name: str) -> int:
    folder = build.project(slug)
    if game.get("theirs") or not any(name in path.name for path in folder.glob("tests/**/*.spec.luau")):
        raise store.Stop(f"There is no test file with {name} in its name. Tests are files like tests/{name}.spec.luau.")
    found = tools.tests(folder, name)
    for row in found:
        print(f"{row['file']}: {row['say']}")
    if not found:
        print(f"The tests with {name} in their name pass. Before you go on: ./ro check {slug}")
    return 1 if found else 0
