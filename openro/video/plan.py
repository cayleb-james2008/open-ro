"""Reading a plan. Everything that can be wrong with it is said here, before a minute is spent on making the video."""

from __future__ import annotations

import json
from pathlib import Path

from .. import store
from . import about, is_picture, voice, words

SHORTEST, LONGEST = 5, 180  # Shorts and Reels end at three minutes
CARD, BREATH, STORY_BREATH = 2.5, 0.1, 0.04  # seconds: the last card, and the pause after a line that was read
STYLE = {"studio", "storybook-knit", "vinyl-toy", "comic-block"}
CAPTIONS = {"default", "story"}
EXAMPLE = '{"shots": [{"clip": "roll.mp4", "at": 6, "seconds": 2, "say": "I planted it on a hill"}]}'
SCENE = {"in", "light", "weather", "who", "things", "effects", "camera"}
WHO = {"is", "at", "to", "does", "face", "faces", "talks", "head", "up"}
THING = {"is", "image", "name", "at", "to", "up", "high", "shape", "color", "tint", "text", "turn", "does", "held"}
EFFECT = {"is", "on", "from", "color"}
CAMERA = {"shot", "on", "from", "height", "moves"}
LOOKS = {"skin", "hair", "hair color", "shirt", "pants", "hat", "hat color", "wears", "glasses", "eyes", "glow", "high",
         "beard", "coat", "scarf", "freckles", "blush", "flame", "sweater", "plaid"}


def number(of: dict, name: str, low: float, high: float, standard: float, where: str) -> float:
    value = of.get(name, standard)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
        raise store.Stop(f"{where}: \"{name}\" has to be a number from {low:g} to {high:g}.")
    return float(value)


def read(path: Path, style_override: str | None = None) -> dict:
    try:
        plan = json.loads(path.read_text(encoding="utf-8"))
        shots = plan["shots"]
        assert isinstance(shots, list) and shots and all(isinstance(shot, dict) for shot in shots)
    except (ValueError, KeyError, TypeError, AssertionError):
        raise store.Stop(f"{path.name} is not a plan. It looks like this: {EXAMPLE}") from None
    style = style_override or plan.get("style", "studio")
    if style not in STYLE:
        raise store.Stop(f"There is no style {style!r}. There are: {', '.join(sorted(STYLE))}.")
    plan["style"] = style
    captions = plan.get("captions") or ("story" if style != "studio" else "default")
    if captions not in CAPTIONS:
        raise store.Stop(f"There is no captions mode {captions!r}. There are: {', '.join(sorted(CAPTIONS))}.")
    plan["captions"] = captions
    for name in ("picture", "sound", "font"):
        if plan.get(name):
            plan[name] = (path.parent / str(plan[name])).resolve()
            if not plan[name].is_file():
                raise store.Stop(f"There is no file {plan[name]}.")
    if plan.get("end") and not plan.get("picture"):
        raise store.Stop("The last card needs a \"picture\" as well: the game's wide picture.")
    if plan.get("voice") and plan["voice"] not in voice.VOICES:
        raise store.Stop(f"There is no voice {plan['voice']!r}. There are: {', '.join(voice.VOICES)}.")
    speed = number(plan, "speed", 0.7, 1.6, 1, "The plan")
    for name, looks in only(plan.get("cast") or {}, set(plan.get("cast") or {}), "\"cast\"").items():
        only(looks, LOOKS, f"\"cast\", {name}")
    seen: dict[Path, dict] = {}
    for count, shot in enumerate(shots, 1):
        one(shot, f"Shot {count}", path, plan, seen)
    plan["card"] = bool(plan.get("end"))
    if plan["card"]:
        said = " ".join(str(plan["end"]).split())
        shots.append({"file": plan["picture"], "still": True, "sound": False, "fit": "whole", "focus": 0.5, "at": 0.0, "seconds": CARD,
                      "said": said, "lines": words.lines(said, "The last card", bool(plan.get("font")))})
    if plan.get("voice"):  # only now, when everything else is right: reading takes the longest
        for count, shot in enumerate(shots, 1):
            aloud(shot, f"Shot {count}", plan, speed, path.parent / "voice")
    for shot in shots:
        shot["frames"] = round(shot["seconds"] * 30)
    plan["long"] = sum(shot["frames"] for shot in shots) / 30
    if not SHORTEST <= plan["long"] <= LONGEST:
        raise store.Stop(f"The video would be {plan['long']:.0f} seconds. It has to be {SHORTEST} to {LONGEST}. 10 to 20 works best "
                         "for a moment, 30 to 60 for a story.")
    return plan


def only(given, allowed: set, where: str) -> dict:
    if not isinstance(given, dict):
        raise store.Stop(f"{where} has to be written like {{\"{sorted(allowed)[0]}\": ...}}.")
    strange = sorted(set(given) - allowed)
    if strange:
        raise store.Stop(f"{where}: nothing is called \"{strange[0]}\". It can have: {', '.join(sorted(allowed))}.")
    return given


def scene(shot: dict, where: str, cast) -> None:
    """The form of an acted shot. Names of moves, faces and things are checked by the stage, which knows them."""
    given = only(shot["scene"], SCENE, f"{where}, \"scene\"")
    for name, allowed in (("who", WHO), ("things", THING), ("effects", EFFECT)):
        rows = given.get(name, [])
        if not isinstance(rows, list):
            raise store.Stop(f"{where}: \"{name}\" has to be a list, with [ and ] around it.")
        for row in rows:
            only(row, allowed, f"{where}, \"{name}\"")
            for spot in ("at", "to"):
                if spot in row and not (isinstance(row[spot], list) and len(row[spot]) == 2 and all(type(n) in (int, float) for n in row[spot])):
                    raise store.Stop(f"{where}: \"{spot}\" is two numbers, [to the right, away from the camera], for example [-2, 0].")
            if name == "who" and row.get("is") not in (cast if isinstance(cast, dict) else {}):
                raise store.Stop(f"{where}: {row.get('is')!r} is not in \"cast\". Everybody who acts is described there once.")
            if "to" in row and "at" not in row:
                raise store.Stop(f"{where}: whoever walks \"to\" somewhere also needs \"at\", the place where it begins.")
    if not isinstance(given.get("camera", ""), str):
        only(given["camera"], CAMERA, f"{where}, \"camera\"")
    shot["sound"], shot["still"] = False, False


def one(shot: dict, where: str, path: Path, plan: dict, seen: dict) -> None:
    if shot.get("scene") is not None:
        scene(shot, where, plan.get("cast"))
        clip = {"seconds": LONGEST}
    else:
        file = path.parent / str(shot.get("clip") or "?")
        if not file.is_file():
            raise store.Stop(f"{where}: there is no file {file}.")
        seen[file] = clip = seen.get(file) or about(file)
        shot["file"], shot["sound"], shot["still"] = file.resolve(), clip["sound"], is_picture(file)
    shot["said"] = " ".join(str(shot.get("say") or "").split())
    shot["at"] = number(shot, "at", 0, 36_000, 0, where)
    shot["focus"] = number(shot, "focus", 0, 1, 0.5, where)
    shot["given"] = "seconds" in shot or not (plan.get("voice") and shot["said"])
    shot["seconds"] = number(shot, "seconds", 0.5, 15, 3, where)
    if shot["given"]:
        long_enough(shot, where, clip)
    shot["clip seconds"] = clip["seconds"]
    shot["hear"] = [sound(row, where, path.parent) for row in shot.get("hear", [])]
    if plan.get("voice"):
        words.known(shot["said"], where, bool(plan.get("font")))
        shot["lines"] = []
    else:
        shot["lines"] = words.lines(shot["said"], where, bool(plan.get("font")))


def sound(row, where: str, folder: Path) -> dict:
    """A knock, a step, a bang: a small file that is heard at one moment of the shot."""
    only(row, {"file", "from", "loud"}, f"{where}, \"hear\"")
    file = folder / str(row.get("file") or "?")
    if not file.is_file():
        raise store.Stop(f"{where}: there is no sound {file}.")
    return {"file": file.resolve(), "from": number(row, "from", 0, 15, 0, where), "loud": number(row, "loud", 0.05, 3, 0.7, where)}


def long_enough(shot: dict, where: str, clip: dict) -> None:
    if not shot["still"] and shot["at"] + shot["seconds"] > clip["seconds"] + 0.05:
        raise store.Stop(f"{where}: {shot['file'].name} is only {clip['seconds']:.1f} seconds long, and {shot['seconds']:.1f} are needed "
                         f"from second {shot['at']:g}.")


def aloud(shot: dict, where: str, plan: dict, speed: float, folder: Path) -> None:
    """The line as a sound file, and a shot that is long enough for it."""
    if not shot["said"]:
        return
    breath = STORY_BREATH if plan.get("captions") == "story" else BREATH
    shot["voice"], shot["from"], shot["to"] = voice.read(shot["said"], plan["voice"], speed, folder)
    needs = shot["to"] - shot["from"] + breath
    if shot.get("given") and shot["seconds"] < needs - breath:
        raise store.Stop(f"{where}: reading \"{shot['said']}\" takes {needs:.1f} seconds, but the shot has only {shot['seconds']:g}. "
                         "Leave \"seconds\" out, or say less.")
    if "given" not in shot:  # the last card stays a moment after the name was read
        shot["seconds"] = max(CARD, needs + 0.8)
    elif not shot["given"]:
        shot["seconds"] = max(0.5, needs)
        long_enough(shot, where, {"seconds": shot["clip seconds"]})
