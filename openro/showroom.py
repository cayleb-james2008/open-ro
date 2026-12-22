"""`./ro showroom`: effects, models, menus, light, sounds and music on numbered stands, to look at and to copy."""

from __future__ import annotations

import hashlib
import os
import re
import secrets
import subprocess
import time
from pathlib import Path

from . import build, store, toolbox
from .studio import link, play, session

HOME = store.ROOT / "showroom"
NAMES = {"effect": "EFFECTS", "prop": "MODELS", "screen": "MENUS", "mood": "LIGHT", "sound": "SOUNDS", "music": "MUSIC"}
# Where a copy goes in a game's project, and how the game asks for it.
FOLDERS = {"effect": "src/client/Effects", "prop": "src/shared/Props", "screen": "src/client/Screens"}
ASKS = {"effect": 'require("./Effects/{name}")', "screen": 'require("./Screens/{name}")',
        "prop": 'require(game:GetService("ReplicatedStorage").Shared.Props["{name}"])'}
USES = {"effect": "src/client/Game/init.luau", "screen": "src/client/Game/init.luau", "prop": "src/server/Game/init.luau"}
PATIENCE = 25  # seconds until a stand that should show something is given up

WALK = ("TELL THE PERSON: the showroom is open in Roblox Studio. Click into the picture, walk with W, A, S and D, and jump with the "
        "space bar. Hold the right mouse button to look around. Every stand starts when you come close and has a number. "
        "Tell me the numbers you like and I put them into your game.")


def stands() -> list[dict]:
    return store.read_json(HOME / "stands.json", [])


def pick(numbers: list[int]) -> list[dict]:
    known = {row["number"]: row for row in stands()}
    for number in numbers:
        if number not in known:
            raise store.Stop(f"There is no stand {number}. See them all: ./ro showroom")
    return [known[number] for number in dict.fromkeys(numbers)]


def show(rows: list[dict]) -> None:
    for row in rows:
        print(f"{row['number']:>4}  {row['title']:<16} {row['what']}")


# ---------------------------------------------------------------- finding

def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def _alike(one: str, two: str) -> bool:
    """glow and glowing, coin and coins."""
    return one == two or min(len(one), len(two)) > 2 and (one.startswith(two) or two.startswith(one))


def _points(row: dict, word: str) -> int:
    points = 0
    for text, worth in ((f"{row['name']} {row['title']}", 4), (row["words"], 3), (row["what"], 1)):
        words = _words(text)
        points += worth * (2 if word in words else 1 if any(_alike(word, other) for other in words) else 0)
    return points


def matches(wanted: str) -> list[dict]:
    """The stands that fit these words, the best first. A word that fits many of them, such as "player", says little."""
    rows, total = stands(), {}
    for word in set(_words(wanted)):
        points = {row["number"]: _points(row, word) for row in rows}
        many = sum(1 for number in points if points[number])
        for number, some in points.items():
            total[number] = total.get(number, 0) + some / max(many, 1)
    return sorted((row for row in rows if total.get(row["number"])), key=lambda row: (-total[row["number"]], row["number"]))


# ---------------------------------------------------------------- looking

def place_file() -> Path:
    return store.games_home() / ".showroom" / "showroom.rbxl"


def _newest() -> float:
    """When something the showroom is made of was changed last."""
    parts = [HOME, store.ROOT / "starter" / "src"]
    return max(path.stat().st_mtime for part in parts for path in part.rglob("*.*") if "build" not in path.parts)


def _build(place: Path) -> None:
    place.parent.mkdir(parents=True, exist_ok=True)
    done = subprocess.run([toolbox.need("rojo"), "build", "default.project.json", "--output", str(place)], cwd=HOME,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300, check=False)
    if done.returncode or not place.is_file():
        raise store.Stop(f"The showroom could not be built. Fix this and try again:\n{(done.stderr or done.stdout)[-1500:]}")


def running() -> session.Studio:
    """The showroom in Studio with Play pressed. A window that shows an older one is closed first."""
    place = place_file()
    studio = session.find(place.name)
    if studio and place.is_file() and place.stat().st_mtime > _newest():
        studio.play()
        return studio
    if studio:
        with studio:
            studio.stop()
            studio.save()
            studio.close_place()
        os.replace(place, place.with_name("showroom-before.rbxl"))  # somebody may have built something in that window
    _build(place)
    studio = session.open_file(place)
    studio.play()
    return studio


def _say(value: str) -> str:
    return f'game:GetService("Players").LocalPlayer:SetAttribute("See", "{value}")'


def _bring(studio: session.Studio, row: dict, picture: int) -> int:
    """The camera goes to a stand, and everything stands still at a good moment. Returns how many pictures it has."""
    word, end = secrets.token_hex(4), time.monotonic() + PATIENCE
    studio.luau(_say(f"{row['number']} {picture} {word}"), session.CLIENT)
    while time.monotonic() < end:
        said = studio.luau('return game:GetService("Players").LocalPlayer:GetAttribute("Seen") or ""', session.CLIENT).split()
        if said and said[0].strip('"') == word:
            return int(said[1].strip('"'))
        time.sleep(0.15)
    wrong = "\n".join(one["say"] for one in play.troubles(studio) if one["kind"] == "error")
    raise store.Stop(f"Stand {row['number']} did not show anything. " + (f"Fix this first:\n{wrong[-1500:]}" if wrong else
                     "Close the showroom's window in Studio and run the same command again."))


def see(numbers: list[int]) -> int:
    rows, folder = pick(numbers), place_file().parent / "pictures"
    with running() as studio:
        try:
            for row in rows:
                picture, count = 1, 1
                print(f"{row['number']}  {row['title']}: {row['what']}")
                while picture <= count:
                    count = _bring(studio, row, picture)
                    file = folder / f"{row['number']}-{row['name']}-{picture}"
                    print(f"  {studio.picture(file)}")
                    picture += 1
        finally:
            studio.luau(_say(""), session.CLIENT)
    if any(row["kind"] in ("sound", "music") for row in rows):
        print("A picture cannot show how something sounds. TELL THE PERSON to walk there in the showroom and listen.")
    print("OPEN every picture and look at it. Show the person the ones that fit. Copy one: "
          f"./ro showroom copy {rows[0]['number']}")
    return 0


# ---------------------------------------------------------------- copying

def source(row: dict) -> Path:
    return HOME / "stands" / f"{row['kind']}s" / f"{row['name']}.luau"


def how(path: Path) -> list[str]:
    """The first comment of a file: what it is and how to call it."""
    lines = path.read_text(encoding="utf-8").splitlines()
    end = next((index for index, line in enumerate(lines) if not line.startswith("--")), len(lines))
    return [line[2:].removeprefix(" ").rstrip() for line in lines[:end]]


def setting(row: dict) -> str:
    """The line for GameConfig that switches a light, a sound or a song on."""
    first, *more = row["name"].split("-")[1:]
    key = first + "".join(word.capitalize() for word in more)
    if row["kind"] == "mood":
        return f'look = "{key}",  -- or while playing: core.look.set("{key}", 3)'
    config = (HOME / "shared" / "GameConfig.luau").read_text(encoding="utf-8")
    found = re.search(rf"^\s*{key} = (\d+),", config, re.MULTILINE)
    if not found:
        raise store.Stop(f"Stand {row['number']} has no number in showroom/shared/GameConfig.luau. Add it there.")
    if row["kind"] == "sound":
        return f'sounds = {{ {key} = {found[1]} }},  -- and in the game: core.sounds.play("{key}")'
    return f'music = "{key}", songs = {{ {key} = {found[1]} }},  -- or while playing: core.sounds.music("{key}")'


def mark(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def copy(numbers: list[int], game: str | None) -> int:
    rows = pick(numbers)
    slug, _ = store.pick(game)
    project, note = build.project(slug), store.game_dir(slug) / "showroom.json"
    marks, kept = store.read_json(note, {}), []
    for row in rows:
        print(f"\n{row['number']}  {row['title'].upper()}")
        if row["kind"] not in FOLDERS:
            print(f"  In src/shared/GameConfig.luau: {setting(row)}")
            continue
        where, fresh = f"{FOLDERS[row['kind']]}/{row['name']}.luau", source(row).read_text(encoding="utf-8")
        target = project / where
        now = target.read_text(encoding="utf-8") if target.is_file() else None
        if now not in (None, fresh) and mark(now) != marks.get(where):
            kept.append(where)
        else:
            store.write_text(target, fresh)
            marks[where] = mark(fresh)
        about, *calls = how(source(row))
        print(f"  {project / where}\n  {about}\n  In {USES[row['kind']]}:")
        name = "".join(word.capitalize() for word in row["name"].split("-"))
        for line in [f"local {name} = {ASKS[row['kind']].format(name=row['name'])}", *calls]:
            print(f"      {line}")
    store.write_json(note, marks)
    if kept:
        print("\nLEFT ALONE, because somebody changed them in this game. Nothing was overwritten. To get the one from the "
              "showroom too, rename yours first:\n  " + "\n  ".join(kept))
    print(f"\nThen: ./ro check {slug} and ./ro play {slug}")
    return 0


# ---------------------------------------------------------------- the command

def add_args(parser) -> None:
    verbs = parser.add_subparsers(dest="verb", metavar="what to do; leave out to see every stand")
    one = verbs.add_parser("find", help="the stands that fit some words")
    one.add_argument("words", nargs="+")
    verbs.add_parser("open", help="open the showroom in Studio, for the person to walk around in")
    one = verbs.add_parser("see", help="take pictures of stands")
    one.add_argument("numbers", nargs="+", type=int, metavar="number")
    one = verbs.add_parser("copy", help="put stands into a game")
    one.add_argument("numbers", nargs="+", type=int, metavar="number")
    one.add_argument("--game", help="which game; leave out for the one you worked on last")


def _in_studio(args) -> int:
    try:
        if args.verb == "see":
            return see(args.numbers)
        running().link.close()
        print(WALK)
        return 0
    except link.Gone:
        raise store.Stop("Roblox Studio closed or stopped answering. Run the same command again: it opens the showroom by "
                         "itself.") from None


def run(args) -> int:
    if args.verb in ("see", "open"):
        return _in_studio(args)
    if args.verb == "copy":
        return copy(args.numbers, args.game)
    if args.verb == "find":
        words = " ".join(args.words)
        found = matches(words)[:8]
        if not found:
            raise store.Stop(f"Nothing here fits \"{words}\". Try one plain word, for example fire, tree or shop, or see all: ./ro showroom")
        show(found)
        numbers = " ".join(str(row["number"]) for row in found[:3])
    else:
        for kind, name in NAMES.items():
            print(f"\n{name}")
            show([row for row in stands() if row["kind"] == kind])
        numbers = "12 101"
    print(f"\nLook at some: ./ro showroom see {numbers}\nPut one into the game: ./ro showroom copy {numbers.split()[0]}"
          "\nLet the person walk around and choose: ./ro showroom open")
    return 0
