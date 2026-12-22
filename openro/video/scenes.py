"""Scenes: Roblox characters act a shot on a small stage in Studio, and every frame of it is taken one after the other.

A frame is worked out from its time, so the film runs smoothly on a slow computer too. It only takes longer. Everything that was
filmed is kept in media/scenes: after a change only the changed shots are filmed again, and a stopped film goes on where it was.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from math import cos, sin
from pathlib import Path

from .. import store, toolbox
from ..studio import session
from . import ffmpeg, frame

HOME = Path(__file__).with_name("stage")
FRAMES = 30  # in a second
CALL = 'return require(game:GetService("ServerStorage").Stage).%s'
LIGHT = 3.6, 0.7  # seconds until lamps and shadows stand still: after something new was put up, and else
LOOKS = (0.08, 0.5, 0.92)  # the moments of a shot to look at before it is filmed


# ------------------------------------------------ the stage in Studio

def _made_of(slug: str) -> list[Path]:
    showroom, starter = store.ROOT / "showroom", store.ROOT / "starter"
    parts = [HOME, showroom / "stands" / "props", starter / "src" / "shared" / "Core" / "Moods.luau"]
    own = store.game_dir(slug) / "project" / "assets"
    return parts + ([own] if own.is_dir() else [])


def _project(slug: str) -> dict:
    stage, props, moods, *own = _made_of(slug)
    light = store.read_json(store.ROOT / "starter" / "default.project.json")["tree"]["Lighting"]
    return {"name": "Story", "tree": {"$className": "DataModel", "Lighting": {k: v for k, v in light.items() if k != "$path"}, "ServerStorage": {
        "$className": "ServerStorage", "Stage": {"$path": str(stage)}, "Props": {"$path": str(props)}, "Moods": {"$path": str(moods)},
        "Own": {"$path": str(own[0])} if own else {"$className": "Folder"}}}}


def _mark(slug: str) -> str:
    """Changes when anything the stage is made of changes."""
    mark = hashlib.sha256()
    for part in _made_of(slug):
        for path in [part] if part.is_file() else sorted(part.rglob("*")):
            if path.is_file():
                mark.update(path.name.encode() + b"\0" + path.read_bytes())
    return mark.hexdigest()


def opened(slug: str) -> session.Studio:
    """The stage in Studio, in a window of its own."""
    place = store.games_home() / ".story" / f"story-{slug}.rbxl"
    note, mark = place.with_suffix(".txt"), _mark(slug)
    studio = session.find(place.name)
    if studio and note.is_file() and note.read_text(encoding="utf-8") == mark:
        return studio
    if studio:
        with studio:
            studio.close_place()
    place.parent.mkdir(parents=True, exist_ok=True)
    plan = place.with_suffix(".project.json")
    store.write_json(plan, _project(slug))
    done = subprocess.run([toolbox.need("rojo"), "build", str(plan), "--output", str(place)], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=300, check=False)
    if done.returncode:
        raise store.Stop(f"The stage could not be built. Fix this and try again:\n{(done.stderr or done.stdout)[-1500:]}")
    store.write_text(note, mark)
    return session.open_file(place)


# ------------------------------------------------ one shot

def _act(shot: dict, cast: dict) -> str:
    who = {one.get("is") for one in shot["scene"].get("who", [])}
    return json.dumps({"cast": {name: looks for name, looks in cast.items() if name in who}, "seconds": shot["frames"] / FRAMES,
                       "scene": shot["scene"]}, sort_keys=True)


def _put_up(studio: session.Studio, act: str, where: str) -> tuple[float, float]:
    """Everything of the shot stands on the stage. Returns the size of Studio's window."""
    ends = "=" * next(n for n in range(1, 20) if f"]{'=' * n}]" not in act)
    try:
        said = studio.luau(CALL % f"set([{ends}[{act}]{ends}])")
    except session.link.Gone:
        raise
    except store.Stop as stop:  # Studio puts a long path before what the stage says
        raise store.Stop(f"{where}: {re.sub(r'^.*CommandExecution:[0-9]+: ', '', str(stop), flags=re.S).strip()}") from None
    time.sleep(LIGHT[0] if "new" in said else LIGHT[1])
    return _window(studio)


def _window(studio: session.Studio) -> tuple[float, float]:
    return tuple(json.loads(studio.luau(CALL % "show(0)"))["window"])


def _take(studio: session.Studio, tiles: frame.Tiles, at: float, name: Path) -> bool:
    """The pieces of one frame. False when Studio's window has another size now."""
    seen = json.loads(studio.luau(CALL % f"show({at:.4f},{tiles.angle:.4f})"))
    if tuple(seen["window"]) != tuple(tiles.window):
        return False
    for n, up in enumerate(tiles.ups):
        look = [spot + 10 * (ahead * cos(up) + above * sin(up)) for spot, ahead, above in zip(seen["at"], seen["look"], seen["up"])]
        fresh = studio.picture(name.with_name(f"new-{n}"), seen["at"], look)
        os.replace(fresh, name.with_name(f"{name.name}-{n}{fresh.suffix}"))
    return True


def _film(studio: session.Studio, shot: dict, act: str, where: str, folder: Path) -> None:
    """All frames of a shot. The ones that are there already are not taken again."""
    window = _put_up(studio, act, where)
    while True:
        tiles = frame.best(window)
        home = folder / f"{shot['file'].stem}-{window[0]:.0f}x{window[1]:.0f}"
        home.mkdir(parents=True, exist_ok=True)
        _take(studio, tiles, 0, home / "first")  # what is new shows only in the second picture
        for count in range(shot["frames"]):
            if any(home.glob(f"{count:05}-{tiles.count - 1}.*")):
                continue
            if not _take(studio, tiles, count / FRAMES, home / f"{count:05}"):
                window = _window(studio)
                break
        else:
            clip = home / "clip.mp4"
            frame.join(tiles, home, shot["frames"], clip)
            os.replace(clip, shot["file"])
            shutil.rmtree(home, ignore_errors=True)
            return


# ------------------------------------------------ all shots

def _acted(slug: str, plan: dict, folder: Path) -> list[tuple[str, dict, str]]:
    """The shots with a scene, each with the clip it becomes. The name of the clip says what is in it."""
    mark, out = _mark(slug), []
    for count, shot in enumerate(plan["shots"], 1):
        if shot.get("scene"):
            act = _act(shot, plan.get("cast") or {})
            shot["file"] = folder / f"{hashlib.sha256((mark + act).encode()).hexdigest()[:20]}.mp4"
            out.append((f"Shot {count}", shot, act))
    return out


def film(slug: str, plan: dict, folder: Path) -> None:
    acted = _acted(slug, plan, folder)
    todo = [one for one in acted if not one[1]["file"].is_file()]
    if not todo:
        return
    long = sum(shot["frames"] for _, shot, _ in todo) / FRAMES
    print(f"Filming {len(todo)} shots, {long:.0f} seconds. That takes about {max(1, round(long / 2))} minutes. Leave Studio's window open "
          "and do not make it smaller. If this stops, run it again: it goes on where it was.", flush=True)
    fell = 0
    while todo:
        try:
            with opened(slug) as studio:
                while todo:
                    where, shot, act = todo[0]
                    start = time.monotonic()
                    _film(studio, shot, act, where, folder)
                    todo.pop(0)
                    print(f"  {where}: {shot['frames'] / FRAMES:.1f} seconds filmed in {time.monotonic() - start:.0f}", flush=True)
        except session.link.Gone:  # Studio crashed: the frames are kept, so it only has to be opened again
            fell += 1
            if fell > 3:
                raise
            print("  Studio closed. Opening it again.", flush=True)


def look(slug: str, plan: dict, folder: Path, sheet: Path) -> list[str]:
    """Three moments of every acted shot in one picture, before the time is spent on filming. Returns what nobody could see."""
    acted, wrong = _acted(slug, plan, folder), []
    if not acted:
        raise store.Stop("This plan has no \"scene\", so there is nothing to look at before the video is made.")
    with tempfile.TemporaryDirectory() as temp:
        home = Path(temp)
        with opened(slug) as studio:
            for row, (where, shot, act) in enumerate(acted):
                tiles = frame.Tiles(1, _put_up(studio, act, where))
                for n, part in enumerate(LOOKS):
                    piece = home / f"{row}-{n}"
                    piece.mkdir()
                    for _ in range(1 if n else 2):  # what is new shows only in the second picture
                        _take(studio, tiles, part * shot["frames"] / FRAMES, piece / "00000")
                    frame.join(tiles, piece, 1, home / f"look-{row * len(LOOKS) + n:03}.png")
                    wrong += [f"{where}: {one}" for one in json.loads(studio.luau(CALL % "look()"))["wrong"]]
        wide = 2 if len(acted) > 3 else 1
        ffmpeg("-v", "error", "-y", "-framerate", "1", "-i", "look-%03d.png", "-vf", f"scale=270:480,tile={wide * len(LOOKS)}x{-(-len(acted) // wide)}:padding=6",
               "-frames:v", "1", str(sheet.resolve()), folder=home)
    return list(dict.fromkeys(wrong))