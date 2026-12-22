"""Look inside a place file before it goes to Roblox: is it a whole game, and can it be published from here at all?

Roblox does not update a few kinds of things when a game is published with a key. Its own page says to publish those
from Studio: https://create.roblox.com/docs/cloud/guides/usage-place-publishing
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from .. import store, toolbox

READER = Path(__file__).with_name("classes.luau")
BIGGEST = 100 * 1024 * 1024  # Roblox's own limit for a place
SERVICES = {"Workspace", "ServerScriptService", "ReplicatedStorage", "StarterGui", "StarterPlayer", "Lighting"}
UNIONS, CLOTHES = "unions (shapes cut or glued together in Studio)", "layered clothing"
ONLY_STUDIO = {
    "PartOperation": UNIONS, "UnionOperation": UNIONS, "NegateOperation": UNIONS, "IntersectOperation": UNIONS,
    "SurfaceAppearance": "detailed surface pictures (SurfaceAppearance)",
    "EditableImage": "pictures made by code (EditableImage)", "EditableMesh": "shapes made by code (EditableMesh)",
    "BaseWrap": CLOTHES, "WrapLayer": CLOTHES, "WrapTarget": CLOTHES, "WrapDeformer": CLOTHES,
}


def read(path: Path) -> bytes:
    """The file, once it is clear that it is a place and not too big."""
    try:
        with path.open("rb") as file:
            size, start = path.stat().st_size, file.read(8)
            rest = file.read() if size <= BIGGEST else b""
    except OSError:
        raise store.Stop(f"There is no file at {path}. Build the game first: ./ro build") from None
    if not start.startswith((b"<roblox!", b"<roblox ")):
        raise store.Stop(f"{path.name} is not a Roblox place file. It should end in .rbxl or .rbxlx.")
    if size > BIGGEST:
        raise store.Stop(f"{path.name} is {size // 1024 // 1024} MB. Roblox takes at most 100 MB. Take out what the "
                         "game does not use, or use smaller models, then build again.")
    return start + rest


def kinds(path: Path) -> dict:
    """Every kind of thing in the file: {"Part": {"count": 12, "first": "Workspace.Floor"}}."""
    done = subprocess.run([toolbox.need("lune"), "run", str(READER), str(path.resolve())], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=600, check=False)
    try:
        found = json.loads(done.stdout.strip().splitlines()[-1]) if done.returncode == 0 else None
    except (ValueError, IndexError):
        found = None
    if found is None:
        raise store.Stop("This game cannot be read as a Roblox place. Build it again: ./ro build")
    return found if isinstance(found, dict) else {}


def check(path: Path) -> None:
    """Stops with the reason and the way out when this game should not be uploaded."""
    found = kinds(path)
    if not SERVICES & set(found):
        raise store.Stop("This is a single model, not a whole game. Build the game: ./ro build")
    held = {}
    for kind, words in ONLY_STUDIO.items():
        if kind in found:
            count, first = held.get(words, (0, found[kind]["first"]))
            held[words] = (count + found[kind]["count"], first)
    if held:
        what = "; ".join(f"{count} x {words}, the first is {first}" for words, (count, first) in held.items())
        raise store.Stop(
            f"This game has {what}. Roblox does not update these when a game is published from here, so they could be "
            "missing or old for players. Nothing was sent. Two ways on:\n"
            "1. Swap them for normal parts, or for a mesh made in Blender, then build and publish again.\n"
            "2. TELL THE PERSON: in Roblox Studio, with the game open, click File, then Publish As, click your game, "
            "pick the place that is there, and click Overwrite.\n"
            "If the game is new and not on Roblox yet, they click File, then Publish, and fill in the name. Then they "
            "open https://create.roblox.com/dashboard/creations, point at the game, click the three dots, click Copy "
            "Universe ID and send you that number: ./ro publish --found THE_NUMBER")


def content_type(data: bytes) -> str:
    return "application/octet-stream" if data.startswith(b"<roblox!") else "application/xml"