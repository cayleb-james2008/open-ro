"""What was meant to be filled in later: names to replace, unfinished texts, sounds and pictures that are not there."""

from __future__ import annotations

import re

from .trees import around, called, label, problem

BLANK = re.compile(r"__GAME_[A-Z_]+?__")
# "TODO: write this", but not an item called CARD-TODO-01.
TODO = re.compile(r"^\W*(?:TODO|FIXME|TBD)\b|\b(?:TODO|FIXME|TBD):"
                  r"|(?i:lorem ipsum|\b(?:your|insert|add) (?:text|title|name|description) here\b)")
HOLDER = re.compile(r"\bplaceholder\b", re.I)
ON_SCREEN = {"text", "title", "label", "description", "subtitle", "message", "tip", "hint", "caption", "say", "about",
             "name", "placeholdertext", "headline"}
SAYS = {"toast", "banner", "text", "button", "counter", "menu", "card", "say", "tell", "tellAll"}
MEDIA = re.compile(r"^(sound|image|icon|texture|picture|decal|animation|music|thumbnail|mesh)(id|s)?$"
                   r"|(sound|image|icon|texture|decal|animation|mesh)id$", re.I)
EMPTY = re.compile(r"^(rbxassetid://|https?://www\.roblox\.com/asset/?\?id=)?0*$", re.I)
PLAYS = {"play", "music"}


def blanks(place, folder) -> list:
    out = []
    texts = [(file.path, file.code) for file in place.files]
    for name in ("default.project.json",):
        try:
            texts.append((name, (folder / name).read_text(encoding="utf-8")))
        except (OSError, UnicodeDecodeError):
            pass
    for path, code in texts:
        for number, line in enumerate(code.splitlines(), 1):
            hit = BLANK.search(line)
            if hit:
                out.append(problem(path, number, 3, f"{hit.group()} was never filled in.", "write the real name "
                                   "there."))
    return out


def gone(place) -> list:
    """Rojo builds the game without a word when one of its folders is not there."""
    return [problem("default.project.json", 0, 0, f'"{path}" is not there, so that part is missing in the game.',
                    "make that file or folder, or write its right name.") for path in place.gone]


def on_screen(node) -> bool:
    """Players can read this text: it is given to a text, a title or a message."""
    if label(node).lower() in ON_SCREEN:
        return True
    call = around(node, "call", "func")
    return call is not None and call.kind == "call" and called(call) in SAYS and any(arg is node for arg in call.args)


def unfinished(place) -> list:
    out = []
    for file in place.live:
        for node in file.nodes if file.owner == "game" else ():
            text = node.value if node.kind == "const" else node.said if node.kind == "text" else None
            if isinstance(text, str) and (TODO.search(text) or HOLDER.search(text) and on_screen(node)
                                          and label(node) != "Name"):
                shown = text if len(text) < 40 else text[:37] + "..."
                out.append(problem(file, node.line, 4, f'Players would read this unfinished text: "{shown}".',
                                   "write what it should say, or take it out."))
    return out


def silent(place) -> list:
    """Sounds and pictures without a number, where the game wants to use them."""
    out: list = []
    used = {node.args[0].value for file in place.live for node in file.nodes if node.kind == "call"
            and called(node) in PLAYS and node.args and node.args[0].kind == "const"}
    used |= {item.value for file in place.live for node in file.nodes if node.kind == "table"
             for key, item in node.items if key is not None and getattr(key, "value", "") in ("sound", "music", "song")
             and item.kind == "const"}
    for file in place.live:
        for node in file.nodes if file.owner != "core" else ():
            name = label(node)
            if node.kind == "table" and name in ("sounds", "songs"):  # GameConfig.sounds = { coins = 0 }
                kind = "sound" if name == "sounds" else "music"
                for key, item in node.items:
                    if item.kind == "table":  # { id = 0, volume = 0.5 }
                        item = next((one for part, one in item.items if getattr(part, "value", "") == "id"), item)
                    if key is not None and key.kind == "const" and empty(item):
                        seen = key.value in used
                        out.append(problem(file, item.line, 5 if seen else 9, f'The {kind} "{key.value}" has no '
                                           "number, so nothing is heard.", "find one that is free to use: ./ro find "
                                           f"{kind} {key.value}", must=seen))
            elif empty(node) and MEDIA.search(name) and node.up.kind not in ("op", "local") and (
                    node.value if isinstance(node.value, str) else name.lower().endswith("id")):
                heard = "sound" in name.lower()
                out.append(problem(file, node.line, 5, f"{name} has no number, so nothing is "
                                   f"{'heard' if heard else 'seen there'}.", "find one that is free to use: "
                                   "./ro find sound door" if heard else "write the number of a picture you uploaded in "
                                   "Studio, or take it out."))
    return out


def empty(node) -> bool:
    """A sound or picture that is not there: 0, "", "rbxassetid://" or "rbxassetid://0"."""
    return node.kind == "const" and (isinstance(node.value, str) and bool(EMPTY.match(node.value)) or (
        isinstance(node.value, (int, float)) and not isinstance(node.value, bool) and node.value == 0))


def check(place, folder) -> list:
    return gone(place) + blanks(place, folder) + unfinished(place) + silent(place)
