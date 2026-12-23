"""`./ro studio`: everything an agent does inside Roblox Studio, one short command at a time."""

from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

from .. import store
from . import keep, link, play, screens, scripts, session, things, where

SIDES = {"edit": session.EDIT, "server": session.SERVER, "client": session.CLIENT}
PLAYING = ("start", "screen", "walk", "click", "press", "video")  # these need a running game, so they press Play when it is not


def add_args(parser) -> None:
    parser.add_argument("--game", help="which game; leave out for the one you worked on last")
    verbs = parser.add_subparsers(dest="verb", required=True)
    open_cmd = verbs.add_parser("open", help="build the game and open it in Studio")
    open_cmd.add_argument("game_name", nargs="?", help="which game; leave out for the one you worked on last")
    verbs.add_parser("start", help="press Play; it goes on until ./ro studio stop")
    verbs.add_parser("stop", help="stop playing")
    verbs.add_parser("log", help="errors and warnings of the running game")
    shot = verbs.add_parser("shot", help="take a picture of what Studio shows now")
    shot.add_argument("--camera", nargs=3, type=float, metavar=("X", "Y", "Z"), help="stand here")
    shot.add_argument("--look", nargs=3, type=float, metavar=("X", "Y", "Z"), help="and look there")
    shot.add_argument("--clean", action="store_true", help="hide the screen HUD while taking the picture")
    view = verbs.add_parser("view", help="show the game as another device does")
    view.add_argument("device", choices=[*screens.VIEWS, "normal"])
    verbs.add_parser("screen", help="list what is cut off, too small or in the way on the player's screen now")
    luau = verbs.add_parser("luau", help="run code in Studio; read it from a file or from standard input")
    luau.add_argument("file", nargs="?", help="a .luau file; leave out to read standard input")
    luau.add_argument("--side", choices=list(SIDES), default="edit")
    walk = verbs.add_parser("walk", help="walk the player to a thing or a position")
    walk.add_argument("to", nargs="+", help="Workspace.Shop, or three numbers")
    click = verbs.add_parser("click", help="click a button the way a player does")
    click.add_argument("at", nargs="+", help="LocalPlayer.PlayerGui.Hud.Buttons.Shop, or two numbers")
    press = verbs.add_parser("press", help="press a key, for example E or Space")
    press.add_argument("key")
    press.add_argument("--hold", type=float, default=0.1, help="seconds")
    video = verbs.add_parser("video", help="record the running game")
    video.add_argument("--seconds", type=float, default=8)
    insert = verbs.add_parser("insert", help="put a free model from the store into the game; find one with ./ro find model")
    insert.add_argument("id", type=int)
    insert.add_argument("name", help="what to call it, one word")
    insert.add_argument("--at", nargs=3, type=float, metavar=("X", "Y", "Z"), help="where; it stands on this point")
    insert.add_argument("--high", type=float, help="make it this many studs high (a player is about 5)")
    made = verbs.add_parser("make", help="let Roblox's own generator make a model, or with --scene a piece of landscape")
    made.add_argument("name", help="what to call it, one word")
    made.add_argument("words", help="what it is and what style, in one sentence")
    made.add_argument("--at", nargs=3, type=float, metavar=("X", "Y", "Z"), help="where; it stands on this point")
    made.add_argument("--size", nargs=3, type=float, metavar=("WIDE", "HIGH", "DEEP"), help="in studs")
    made.add_argument("--moving", default="", metavar="NAMES", help="pieces that move by themselves, for example: lid, box")
    made.add_argument("--scene", action="store_true", help="many things together: hills, a village, a beach")
    verbs.add_parser("weight", help="how much has to be drawn for what the camera shows now")
    verbs.add_parser("scripts", help="copy every script of the open game into files, to read and search them")
    verbs.add_parser("save", help="save a game that is kept on Roblox. Players see nothing of it until it is published")
    kept = verbs.add_parser("keep", help="make something built in Studio part of the game's files")
    kept.add_argument("path", help="for example Workspace.Castle")
    tool = verbs.add_parser("tool", help="use any of Studio's own tools: name, then JSON from a file or standard input")
    tool.add_argument("name")
    tool.add_argument("file", nargs="?")
    verbs.add_parser("tools", help="list Studio's own tools")


def _read(file: str | None) -> str:
    return store.given(file) if file else store.decode(sys.stdin.buffer.read())  # Windows takes it for older letters


def _inputs(file: str | None) -> dict:
    text = _read(file).strip()
    try:
        given = json.loads(text or "{}")
        if isinstance(given, dict):
            return given
        error = "it has to be written as {...}"
    except ValueError as problem:
        error = str(problem)
    raise store.Stop(f"Studio's tools take their inputs as JSON, for example {{\"path\": \"Workspace\"}}. This is not that: {error}.")


def _picture_name(slug: str) -> Path:
    return store.game_dir(slug) / "reports" / "pictures" / store.now()[:19].replace(":", "-")


def _numbers(words: list[str], many: int) -> list[float] | None:
    try:
        found = [float(word) for word in words]
    except ValueError:
        return None
    if len(found) != many:
        raise store.Stop(f"Give {many} numbers, or the name of a thing.")
    return found


def _tools() -> int:
    if where.running() is False:
        raise store.Stop("Studio is not open. Open it first: ./ro studio open")
    with link.open_link() as connection:
        for tool in connection.tools():
            print(f"{tool['name']:<28} {tool.get('description', '').splitlines()[0][:150]}")
    print("\nUse one: ./ro studio tool NAME, with its inputs as JSON on standard input.")
    return 0


def _video(studio: session.Studio, slug: str, seconds: float) -> None:
    studio.tool("video_capture", 60, is_start=True, datamodel_type=session.CLIENT)
    time.sleep(max(1, min(seconds, 60)))
    said = studio.say("video_capture", 120, is_start=False, datamodel_type=session.CLIENT)
    try:
        made = Path(str(json.loads(said).get("video") or json.loads(said).get("artifacts", {}).get("video") or ""))
    except (ValueError, AttributeError):
        made = Path()
    if made.is_file():
        target = _picture_name(slug).with_suffix(made.suffix)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(made, target)
        print(f"Recorded {target}")
    else:
        print(f"Studio answered: {said[:1200]}")


def _save(studio: session.Studio, game: dict) -> None:
    if not game.get("theirs"):
        raise store.Stop("This game is built from files, so saving here would be lost at the next build. Keep what you made: "
                         "./ro studio keep Workspace.ITS_NAME")
    studio.stop()
    print(f"Studio says: {studio.save()[:600]}\nPlayers see nothing of it yet. TELL THE PERSON: look at it in Studio. If you "
          "like it, press File, then Publish.")


def _in_studio(args, slug: str, game: dict) -> int:
    with session.need(**play.which(slug, game)) as studio:
        if (args.verb in PLAYING or getattr(args, "side", "edit") != "edit") and not studio.playing():
            studio.play(stay=True)
            if args.verb != "start":
                print("The game was not running, so Play was pressed first. It goes on until: ./ro studio stop")
        if args.verb == "start":
            print("The game is running until you stop it. Walk, click, press and take pictures like a player would.")
        elif args.verb == "stop":
            studio.stop()
            print("Stopped.")
        elif args.verb == "log":
            if not studio.playing():
                print(studio.messages()[-4000:] or "Nothing was written.")
            for row in play.troubles(studio) if studio.playing() else []:
                print(f"{row['kind']} on the {row['side']}, {row['times']} times: {row['say']}")
        elif args.verb == "shot":
            print(f"OPEN and look at it: {studio.picture(_picture_name(slug), args.camera, args.look, args.clean)}")
        elif args.verb == "view":
            if args.device == "normal":
                screens.restore(studio, "default")
            print("Back to normal." if args.device == "normal" else f"Showing {screens.switch(studio, args.device)['name']}.")
        elif args.verb == "screen":
            problems = screens.look_over(studio)["problems"]
            print("\n".join(f"{one['kind']}: {one['where']} ({one['detail']})" for one in problems)
                  or "Nothing on the screen is cut off, too small or in the way.")
        elif args.verb == "luau":
            print(studio.luau(_read(args.file), SIDES[args.side]))
        elif args.verb == "walk":
            spot = _numbers(args.to, 3) if len(args.to) == 3 else None
            goal = dict(zip("xyz", spot)) if spot else {"instance_path": " ".join(args.to)}
            print(studio.say("character_navigation", 90, datamodel_type=session.CLIENT, **goal))
        elif args.verb == "click":
            spot = _numbers(args.at, 2) if len(args.at) == 2 else None
            goal = dict(zip("xy", spot)) if spot else {"instance_path": " ".join(args.at)}
            print(studio.say("user_mouse_input", 60, datamodel_type=session.CLIENT, actions=[
                {"action": "moveTo", **goal}, {"action": "wait", "wait_time_ms": 100},
                {"action": "mouseButtonClick", "mouse_button": "left"}]))
        elif args.verb == "press":
            hold = int(max(0.05, min(args.hold, 10)) * 1000)
            print(studio.say("user_keyboard_input", 60, datamodel_type=session.CLIENT, actions=[
                {"action": "keyDown", "key_code": args.key}, {"action": "wait", "wait_time_ms": hold},
                {"action": "keyUp", "key_code": args.key}]))
        elif args.verb == "insert":
            things.insert(studio, args.id, args.name, args.at, args.high)
        elif args.verb == "make":
            things.make(studio, args.name, args.words, args.at, args.size, args.moving, args.scene)
        elif args.verb == "weight":
            print(play.heavy(play.weigh(studio)))
        elif args.verb == "scripts":
            scripts.pull(studio, slug)
        elif args.verb == "save":
            _save(studio, game)
        elif args.verb == "video":
            _video(studio, slug, args.seconds)
        else:
            answer = studio.tool(args.name, 600, **_inputs(args.file))
            print(link.text_of(answer) or "Done.")
    return 0


def run(args) -> int:
    if args.verb == "tools":
        return _tools()
    slug, game = store.pick(args.game or getattr(args, "game_name", None))
    if args.verb == "open":
        play.open_fresh(slug, game).link.close()
        print(f"{slug} is open in Studio.")
        return 0
    if args.verb == "keep":
        keep.keep(slug, game, args.path)
        return 0
    return _in_studio(args, slug, game)
