"""`./ro studio keep`: make something built in Studio part of the game's files, so the next build has it too."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from .. import build, by_hand, store, toolbox
from . import session

LUNE = Path(__file__).with_name("keep.luau")


def _take(slug: str, home: str, rest: str, out: str, code: Path) -> dict:
    """In the window as it is now, else in a copy that was put aside before a build."""
    place, request = build.place_file(slug), Path(out) / "request.json"
    places = [{"file": str(place), "what": "window"}, *by_hand.where(place, f"{home}.{rest}")]
    if not place.is_file() and len(places) == 1:
        raise store.Stop("The game has not been opened in Studio yet: ./ro studio open")
    store.write_json(request, {"home": home, "rest": rest, "project": str(build.project(slug)), "out": out, "code": str(code),
                               "made": str(by_hand.as_made(place)), "places": places})
    done = subprocess.run([toolbox.need("lune"), "run", str(LUNE), str(request)], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=600, check=False)
    try:
        said = json.loads(done.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise store.Stop(f"That could not be kept: {(done.stderr or done.stdout)[-600:]}") from None
    if "files" not in said:
        raise store.Stop(_why_not(said, f"{home}.{rest}"))
    said["copy"] = Path(places[said["place"] - 1]["file"]) if said["place"] > 1 else None
    return said


def _why_not(said: dict, path: str) -> str:
    if "missing" in said:
        there = said["there"] if isinstance(said["there"], list) else []
        return f"There is no {said['missing']} there. There is: {', '.join(there[:40]) or 'nothing'}."
    if "code" in said:
        return "That is a script. Write code as a file in project/src, so it can be checked and undone."
    if "same" in said:
        return f"{path} was not changed in Studio, so there is nothing to keep. It is in the game's files the way it is now."
    if "folder" in said:
        return f"{path} is made of several files. Say which thing in it, for example ./ro studio keep {path}.SIGN"
    if "written" in said:
        return f"{path} is written in {said['written']}. Change it there."
    return f"{path} is made by the game's own files. Change it there: in project/default.project.json, or in the code in project/src."


def _map(folder: Path, home: str) -> None:
    """A new game has no folder for the rarer places. From now on the build looks there too."""
    file = folder / "default.project.json"
    project = store.read_facts(file)
    project["tree"].setdefault(home, {"$className": home})["$path"] = {"optional": f"assets/{home}"}
    store.write_json(file, project)


def keep(slug: str, game: dict, path: str) -> Path:
    if game.get("theirs"):
        raise store.Stop("This game is kept on Roblox, so what you make in Studio already is in it. Save it: ./ro studio save")
    place = build.place_file(slug)
    asked = re.match(r"(?:game[./])?(\w+)[./](.+)", path.strip(), re.DOTALL)
    home = next((one for one in by_hand.KEEPS if asked and one.lower() == asked[1].lower()), None)
    if not home:
        raise store.Stop(f"Say where it is, for example Workspace.Castle. It has to be inside {', '.join(by_hand.KEEPS)}.")
    studio = session.find(place.name)
    if studio:
        with studio:
            studio.stop()
            studio.save()
    place.parent.mkdir(exist_ok=True)
    with build.alone(place), tempfile.TemporaryDirectory(dir=place.parent, prefix=".keep-") as out:
        aside, name = by_hand.free_spot(place)
        said = _take(slug, home, asked[2], out, aside / f"{name}-code")
        for one in said["files"]:
            target = Path(one["to"])
            if target.exists():
                one["before"] = aside / f"{name}-{target.name}"
                shutil.copyfile(target, one["before"])
            target.parent.mkdir(parents=True, exist_ok=True)
            store.patiently(lambda one=one, target=target: os.replace(one["from"], target))
        if said["unmapped"]:
            _map(build.project(slug), home)
        by_hand.kept(place, said["path"])
    _tell(said, aside / f"{name}-code", f"{home}.{asked[2]}")
    return Path(said["files"][0]["to"])


def _tell(said: dict, code: Path, asked: str) -> None:
    files = said["files"]
    if len(files) > 1:
        print(f"Kept {len(files)} things with the name {files[0]['name']}, each in a file of its own.")
    for one in files[:8]:
        print(f"Kept {one['class']} {one['name']} ({one['parts']} parts) in {one['to']}."
              + (f" What was in that file before is in {one['before']}." if one.get("before") else "")
              + (f" From the next build on it is {one['now']} in the game." if one["now"] != asked else ""))
    if len(files) > 8:
        print(f"And so on, up to {files[-1]['to']}, which is {files[-1]['now']} from the next build on.")
    if said["path"] != asked:
        print(f"{asked} is a part of {said['path']}. That is one file, so all of it was kept.")
    if said["copy"]:
        print(f"It is not in Studio like that any more, so it was taken from the copy {said['copy'].name}.")
    scripts = said["scripts"] if isinstance(said["scripts"], list) else []
    if scripts:
        print(f"{len(scripts)} scripts were inside it and were left out, because code in free models is how games get broken "
              f"into: {', '.join(scripts[:8])}. What they say is in {code}. If it needs to do something, write that in "
              "project/src yourself.")