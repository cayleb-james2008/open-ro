"""`./ro publish`: put the built game on Roblox as a new version, or put the version from before back."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .. import build, rounds, store
from . import api, first, page, placefile, restart, state, versions
from .answers import Refused, Unsure, whole

PLAY = "https://www.roblox.com/games/{place}"
RESTORE = (
    f"TELL THE PERSON: open {first.WHERE} and click your game. Click Configurations, then Places, then the place, then "
    "Version History. Click Restore next to {which}. That does not put it live yet: open the game in Roblox Studio and "
    "click File, then Publish.")


# ---------------------------------------------------------------- what may not be sent

def kept_there(game: dict, going_back: bool) -> None:
    """A game that is kept on Roblox is published in Studio. From here it could only be replaced."""
    if game.get("theirs"):
        raise store.Stop("This game is kept on Roblox, and so are its older versions. "
                         + RESTORE.format(which="the version you want back") if going_back else
                         "This game is kept on Roblox and not in files here. Publishing from here would replace it, so "
                         "nothing was sent.\nSave the work first: ./ro studio save. Then TELL THE PERSON: in Roblox "
                         "Studio, with your game open, click File, then Publish.\nPeople who are playing keep the old "
                         "version until their server is empty. To move them after that: ./ro publish --restart")


def built(slug: str) -> Path:
    """The built game, as long as it is exactly what the game's files make now. The same files always build the same."""
    place = build.place_file(slug)
    if place.is_file():
        fresh = build.build(slug)
        same = fresh.read_bytes() == place.read_bytes()
        fresh.unlink(missing_ok=True)
        if not same:
            raise store.Stop("The built game is not what its files make now: they changed after it was built, or "
                             "something was saved in Studio. Players would not get what you made last. Build it and "
                             f"look at it first: ./ro play {slug}")
    return place


def protect(slug: str, game: dict, newest: int, replace: bool) -> None:
    """What is on Roblox now may be somebody's work that is nowhere else. It is never replaced by accident."""
    known = {row["version"] for row in versions.ours(slug, game, live=False)}
    if not newest or newest in known:
        return
    if not state.made_here(game) and not replace:
        raise store.Stop(
            f"Roblox has version {newest} of this game, and it was not published from here. Publishing now would "
            "replace their whole game with the one built here. Nothing was sent.\n"
            "Ask the person. Only after they said yes to losing what is there now, run the same command again with "
            "--replace. If they want to keep their game and make it better: ./ro publish --keep")
    if known:
        print(f"LOOK: version {newest} was not published from here, so somebody made it in Studio. This version "
              "replaces it. If something was made only there, it is not in the game's files, but Roblox still has "
              f"version {newest}.")


# ---------------------------------------------------------------- sending it

def put(slug: str, game: dict, file: Path, note: str, copy_of: int = 0, replace: bool = False,
        move: str = "") -> int:
    """`move` says when the people who are playing go to this version: "soon", "now", or when their server is empty."""
    numbers, data = state.ids(game), file.read_bytes()
    mark = hashlib.sha256(data).hexdigest()
    late = versions.settle(slug, game)
    if late and late["sha256"] == mark:
        return tell(slug, game, late["version"], move)
    there = versions.on_roblox(numbers, live=False)
    newest = there[0]["number"] if there else 0
    protect(slug, game, newest, replace)
    facts = {"game": game["universeId"], "sha256": mark, "note": note, "ending": file.suffix, "before": newest,
             "copy_of": copy_of, "how": f"./ro publish{' --undo' if copy_of else ''} --game {slug}"}
    state.start(slug, "upload", **facts)
    print("Sending it to Roblox. This can take some minutes. If it is cut off, run the same command again: it looks "
          "first, so nothing is sent twice.", flush=True)
    about = {"assetId": numbers["place"], "assetType": "Place", "published": True}
    try:
        sent = api.call("publish", numbers, seconds=900, form=[
            ("request", json.dumps(about)), ("fileContent", (placefile.content_type(data), data))])
        state.add(slug, "upload", job=api.job(sent))
        made = api.finish(sent)
    except Refused:
        state.done(slug, "upload")
        raise
    except Unsure:
        made = {}
    version = whole(made.get("revisionId"))
    if version and made.get("isPublished") is False:
        versions.record(slug, game, facts, version, live=False)
        raise store.Stop(f"Roblox saved this as version {version} but did not put it live, so players still have the "
                         "old one. TELL THE PERSON: open the game in Roblox Studio and click File, then Publish. "
                         "Studio says what Roblox still wants, like the age check.")
    if version and made.get("isPublished"):
        versions.record(slug, game, facts, version)
        return tell(slug, game, version, move)
    state.add(slug, "upload", lost=store.now())  # no answer, or one that does not say what happened: look
    api.sleep(20)
    found = versions.settle(slug, game)
    if not found:
        raise store.Stop("What was sent is not live on Roblox. Publish it again.")
    return tell(slug, game, found["version"], move)


def tell(slug: str, game: dict, version: int, move: str) -> int:
    play, name = PLAY.format(place=game["placeId"]), game.get("name") or slug
    print(f"PUBLISHED: {name} is on Roblox as version {version}.")
    state.done(slug, "restart")  # an older try says nothing about this version
    if move:
        restart.players(slug, game, at_once=move == "now", published=True)
    elif len(versions.ours(slug, game)) > 1 or not state.made_here(game):
        print("People who are playing right now keep the old version until their server is empty. To move them within "
              f"{restart.MINUTES} minutes: ./ro publish --restart{state.which(slug)}")
    try:
        found = api.call("read game", state.ids(game))
        state.save(slug, game, page={"public": found.get("visibility") == "PUBLIC"})
        print(f"Who can play: {page.who(found)}")
        if found.get("displayName") != name:
            print(f'Its name on Roblox is "{found.get("displayName")}". To change it: ./ro page set --name NAME')
    except store.Stop as problem:
        print(f"Who can play now could not be read. {problem}")
    print(f"TELL THE PERSON: it is ready to play. Sign in to Roblox, open {play} and press the play button.")
    state.done(slug, "undo")  # only now: whoever runs --undo once more wants to go back one more
    return 0


def undo(slug: str, game: dict, replace: bool) -> int:
    late, cut = versions.settle(slug, game), state.find(slug, "undo")
    logged, live = versions.ours(slug, game), versions.on_roblox(state.ids(game))
    last, newest = logged[-1] if logged else {}, live[0]["number"] if live else 0
    if last.get("copy_of") and (late or cut and cut.get("copy_of") == last["copy_of"] and newest == last["version"]):
        return tell(slug, game, last["version"], "now")  # it went back already and was cut off before it could say so
    version = versions.before_this(logged, newest)
    if not version:
        rest = "" if state.made_here(game) or not logged else " " + RESTORE.format(
            which=f"the newest version before version {logged[0]['version']}: that is the game that was there first")
        raise store.Stop("There is no version from before that was published from here." + rest)
    known = next(row for row in logged if row["version"] == version)
    kept = [path for path in versions.copies(slug).glob(f"{version}.rbxl*")
            if hashlib.sha256(path.read_bytes()).hexdigest() == known["sha256"]]
    if not kept:
        raise store.Stop(f"The copy of version {version} is not on this computer any more, but Roblox still has it. "
                         + RESTORE.format(which=f"version {version}"))
    print(f"Going back to version {version}{': ' + known['note'] if known.get('note') else ''}.")
    state.start(slug, "undo", copy_of=version, how=f"./ro publish --undo --game {slug}")
    try:
        return put(slug, game, kept[0], f"back to version {version}", copy_of=version, replace=replace, move="now")
    except store.Stop:
        if not state.find(slug, "upload"):  # it is certain that nothing changed
            state.done(slug, "undo")
        raise


# ---------------------------------------------------------------- the command

def add_args(parser) -> None:
    state.game_option(parser)
    parser.add_argument("--file", help="publish this .rbxl or .rbxlx instead of the built game")
    parser.add_argument("--note", default="", help="what is new, in a few words")
    parser.add_argument("--replace", action="store_true",
                        help="the person said yes to losing the game that is on Roblox now")
    parser.add_argument("--keep", action="store_true",
                        help="the person wants to keep the game that is on Roblox and go on with it in Studio")
    parser.add_argument("--restart", action="store_true",
                        help=f"move people who are playing to the newest version within {restart.MINUTES} minutes; "
                             "also when there is nothing new to publish")
    only = parser.add_mutually_exclusive_group()
    only.add_argument("--undo", action="store_true", help="put the version from before back")
    only.add_argument("--found", metavar="UNIVERSE_ID", help="the game is already on Roblox; this is its Universe ID")
    only.add_argument("--not-made", action="store_true", help="the person looked, and the new game was not made")


def run(args) -> int:
    if args.replace:  # only the person can say that their game may be replaced
        rounds.refuse_in_round("replacing a game on Roblox")
    slug, game = state.pick(args.game)
    if not args.restart or args.undo or args.file or args.found:  # only moving people replaces nothing
        kept_there(game, args.undo)
    store.key("roblox")  # says how to connect when there is no key yet
    with state.alone(slug) as game:
        if args.found is not None:
            something_there = first.link(slug, game, args.found.strip())
            if not args.keep:
                first.what_next(slug, game, something_there)
        if args.keep:
            first.keep(slug, game)
        if args.keep or args.found is not None:
            return 0
        if args.restart and not args.undo and restart.is_all(slug, game, args.file, args.note):
            return 0 if restart.players(slug, game) else 1
        kept_there(game, args.undo)  # another run may have settled that just now
        if args.undo:
            return undo(slug, game, args.replace)
        with versions.held(slug, placefile.read(state.path_of(args.file) if args.file else built(slug))) as copy:
            placefile.check(copy)
            if args.not_made or game.get("universeId"):
                state.done(slug, "new-game")
            if not game.get("universeId"):
                first.make(slug, game)
            return put(slug, game, copy, " ".join(args.note.split()), replace=args.replace,
                       move="soon" if args.restart else "")