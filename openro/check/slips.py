"""Code that works while you try it and not for the people who play."""

from __future__ import annotations

from .saves import Writes
from .trees import called, dotted, problem

OLD = {"wait": "task.wait", "spawn": "task.spawn", "delay": "task.delay"}
# Only work in Studio so far (December 2026). Players see the effect without them; a game with the class cannot go live.
TRYOUT = set("DetailEnabled DetailContent DetailScrollSpeedX DetailScrollSpeedY DetailRotSpeed WarpEnabled "
             "WarpContent BaseWarpStrength DetailWarpStrength WarpScrollSpeedX WarpScrollSpeedY WarpRotSpeed "
             "AlphaErosion".split())
TRYOUT_CLASS = "ParticleEmitter2D"


def old_ways(file) -> list:
    own = {name for node in file.nodes if node.kind in ("local", "func") for name in
           (node.names if node.kind == "local" else [node.name, *node.params])}
    return [problem(file, node.line, 7, f"{node.to.name}() is the old way. On a busy server it waits longer than it "
                    "says.", f"write {OLD[node.to.name]}( instead of {node.to.name}(", must=False)
            for node in file.nodes
            if node.kind == "call" and node.to.kind == "name" and node.to.name in OLD and node.to.name not in own]


def tryouts(place) -> list:
    out, writes = [], None
    for file in place.live:
        if TRYOUT_CLASS not in file.code and not any(name in file.code for name in TRYOUT):
            continue
        writes = writes or Writes(place.live)
        for node in file.nodes:
            name = ""
            if node.kind == "const" and node.value == TRYOUT_CLASS:
                name = TRYOUT_CLASS
            elif node.kind == "index" and node.key.kind == "const" and node.key.value in TRYOUT:
                name = node.key.value
            elif node.kind == "table":
                name = next((key.value for key, _ in node.items if key is not None and key.kind == "const"
                             and key.value in TRYOUT), "")
            if name == TRYOUT_CLASS and not writes.safe(node):
                out.append(problem(file, node.line, 2, f"{name} only works in Studio so far. Roblox does not let a "
                                   "game with it go live yet.", "take it out, and move a few small pictures instead."))
            elif name and not writes.safe(node):
                out.append(problem(file, node.line, 7, f"{name} only works in Studio so far. Players see the effect "
                                   "without it.", "make it look good without it too, and set it inside pcall.",
                                   must=False))
    return out


def in_studio(place) -> list:
    spots = [(file, node.line) for file in place.live if file.owner == "game" for node in file.nodes
             if node.kind == "call" and called(node) == "IsStudio"]
    if not spots:
        return []
    others = list(dict.fromkeys(file.path for file, _ in spots if file is not spots[0][0]))
    more = f" (also in {', '.join(others[:3])}{' and more' if len(others) > 3 else ''})" if others else ""
    return [problem(*spots[0], 8, f"Studio does something else here than the real game{more}, so trying it out does "
                    "not show what players get.", "keep it only if the difference is meant, and try that part in the "
                    "real game too.", must=False)]


def whole(file, name: str) -> str:
    """Where in the game it is: game.ReplicatedStorage.Buy, for `remote` after local remote = Storage.Buy."""
    stands = {one: dotted(value) for step in file.nodes if step.kind == "local"
              for one, value in zip(step.names, step.values) if one not in file.changed}
    for _ in range(5):  # one name can stand for another
        first, dot, rest = name.partition(".")
        if "." not in stands.get(first, ""):
            break
        name = stands[first] + dot + rest
    return name


def twice(place) -> list:
    """Two pieces of code that answer the same remote."""
    seen: dict = {}
    for file in place.live:
        for node in file.nodes:
            if node.kind == "call" and node.method and called(node) in ("Connect", "Once"):
                remote, wanted, asks = node.to.of, "OnServerEvent", False
            elif node.kind == "assign":
                remote, wanted, asks = node.targets[0], "OnServerInvoke", True
            else:
                continue
            name = whole(file, dotted(remote.of)) if remote.kind == "index" and called(remote) == wanted else "?"
            if name.startswith("game.") and "?" not in name:
                seen.setdefault((name, asks), []).append((file, node))
    out = []
    for (name, asks), places in seen.items():
        if len(places) < 2:
            continue
        (first, at), (file, node) = places[0], places[-1]
        so = "Only the last one counts, so the other never runs." if asks else (
            "Both run, so what both of them give or take happens twice.")
        out.append(problem(file, node.line, 1 if asks else 7, f"{name.rpartition('.')[2]} is answered in two places "
                           f"(also {first.path}:{at.line}). {so}", "keep one of the two.", must=asks))
    return out


def own_remotes(place) -> list:
    out = []
    for file in place.on("server", "shared") if place.has_core else []:
        for node in file.nodes if file.owner == "game" else ():
            if node.kind == "const" and node.value in ("RemoteEvent", "RemoteFunction", "UnreliableRemoteEvent") and (
                    node.up.kind == "call" and dotted(node.up.to) == "Instance.new"):
                out.append(problem(file, node.line, 7, "The game makes its own way for players to reach the server. "
                                   "The core checks what comes in through requests, and nothing checks this.", "use "
                                   "requests in src/server/Game for what players ask, and core.tell for what the "
                                   "server says.", must=False))
    return out


def check(place) -> list:
    out = tryouts(place) + twice(place) + own_remotes(place) + in_studio(place)
    for file in place.live:
        out += old_ways(file)
    return out
