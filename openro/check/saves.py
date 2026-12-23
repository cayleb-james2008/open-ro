"""What players own has to be there tomorrow. Looks for ways the save is written twice, not at all, or thrown away."""

from __future__ import annotations

import re

from .luau import Node, walk
from .roblox import WRITES
from .story import kept, last
from .trees import around, called, constants, dotted, problem
from .values import NONE, OWNED, PASS, Value, both

IN_SAVE = re.compile(r"(^|\.)save(\.|\[|$)")
HAS_IT = re.compile(r"owned|owns|passes|gamepass|robuxpass|entitle|(^|\.)(has|is)?(vip|premium|pass)$", re.I)
IN_USE = re.compile(r"(^|\.)(owned\w*|passes|gamepasses)[.\[]", re.I)  # who has which pass, looked up and not saved
PLACES = {"Position", "CFrame", "GetPivot()", "LookVector"}
CORE_SAVES = ("Core.Saves", "Core.Sessions")
SPLIT = {"Vector3": "{ x = place.X, y = place.Y, z = place.Z }", "CFrame": "{ x = place.X, y = place.Y, z = place.Z }",
         "Color3": "color:ToHex()", "Enum": "its name: thing.Name"}


# ---------------------------------------------------------------- writes that are not protected

class Writes:
    """Follows who calls what by name, up to a pcall."""

    def __init__(self, files: list):
        self.uses: dict = {}  # name -> every place where it is called, or handed to somebody to call
        self.many: dict = {}  # name -> how many functions have it
        self.guards = {"pcall", "xpcall"}
        self.calls = [node for file in files for node in file.nodes if node.kind == "call"]
        for node in self.calls:
            for one in (node.to, *node.args):
                if one.kind in ("name", "index") and called(one):
                    self.uses.setdefault(called(one), []).append((node, one is node.to))
        for file in files:
            for func in file.nodes:
                if func.kind == "func" and func.name:
                    self.many[func.name] = self.many.get(func.name, 0) + 1
                    if self.guarding(func):
                        self.guards.add(func.name)

    def guarding(self, func: Node) -> bool:
        """It runs what it is given inside pcall, like retry(function() ... end)."""
        for node in walk(func.body):
            if node.kind == "call" and called(node) in ("pcall", "xpcall"):
                for one in walk(node.args):
                    if one.kind == "name" and one.name in func.params:
                        return True
        return False

    def guarded(self, call: Node) -> bool:
        """What this call is given runs inside pcall. task.spawn(pcall, save) counts."""
        names = {called(one) for one in (call.to, *call.args) if one.kind in ("name", "index")}
        return bool(names & self.guards) or dotted(call.to).startswith("Promise.")

    def safe(self, node: Node, seen: frozenset = NONE) -> bool:
        func = around(node, "func")
        while func is not None:
            if func.up is not None and func.up.kind == "call" and self.guarded(func.up):
                return True
            uses = self.uses.get(func.name, ()) if func.name and func.name not in seen else ()
            enough = any if self.many.get(func.name, 0) > 1 else all  # that name twice: we cannot tell who is meant
            if uses and enough((not direct and self.guarded(call)) or self.safe(call, seen | {func.name})
                               for call, direct in uses):
                return True
            func = around(func, "func")
        return False


def only_a_list(file) -> bool:
    """It opens ordered stores and no other: a list of the best, as in playbook/2-build/systems/top-lists.md."""
    opens = {called(node) for node in file.nodes if node.kind == "call"}
    return "GetOrderedDataStore" in opens and not opens & {"GetDataStore", "GetGlobalDataStore"}


def unprotected(place) -> list:
    files = place.on("server", "shared")
    writes, out = Writes(files), []
    for file in files:
        if place.has_core and file.owner == "game" and not only_a_list(file):
            continue  # it may not save by itself at all, see below
        if "MemoryStoreService" in file.code and "DataStoreService" not in file.code:
            continue  # nothing in there is meant to be kept
        for node in file.nodes:
            if node.kind == "call" and node.method and called(node) in WRITES and not writes.safe(node):
                out.append(problem(file, node.line, 0, "Nothing catches it when Roblox cannot save right now. Then "
                                   "this progress is lost and the code behind it stops.",
                                   f"local ok = pcall(function() ... {called(node)} ... end), and try again when ok is "
                                   "false."))
    return out


# ---------------------------------------------------------------- the core saves, the game does not

def own_saving(place) -> list:
    out: list = []
    for file in place.on("server", "shared", "client") if place.has_core else []:
        if file.owner != "game":
            continue
        names = constants(file)
        for node in file.nodes if not only_a_list(file) else []:
            if node.kind == "call" and called(node) == "GetService" and node.args:
                one = node.args[0]
                if (one.value if one.kind == "const" else names.get(getattr(one, "name", ""))) == "DataStoreService":
                    lists = "GetOrderedDataStore" in file.code
                    out.append(problem(
                        file, node.line, 0, "The game's own code opens the saves at Roblox. The core already saves "
                        "session.save by itself, and two that write lose what players have.",
                        "for a list of the best players do it as in playbook/2-build/systems/top-lists.md" if lists else "take this out. Keep it in "
                        "session.save and call core.changed(session): that is all it takes to save it."))
                    break
        for target in file.targets:
            if target.kind == "index" and called(target) == "ProcessReceipt":
                out.append(problem(file, target.line, 0, "ProcessReceipt is set here, but Roblox keeps only one and "
                                   "the core has it. People would pay and get nothing.",
                                   "take this out and put it in products in src/server/Game: products = "
                                   "{ coinPack = function(session) session.save.coins += 500 end }"))
        for node in file.nodes:
            if called(node) == "require" and node.kind == "call" and node.args and dotted(
                    node.args[0]).endswith(CORE_SAVES):
                out.append(problem(file, node.line, 1, "The game's own code reaches into the part of the core that "
                                   "saves.", "take this out. Change session.save and call core.changed(session). The "
                                   "core saves it by itself, also when they leave."))
                break
    return out


def thrown_away(place) -> list:
    """fixSave gets the save of somebody who comes back. If it does not look at it, everybody starts over every time."""
    for file in place.on("server"):
        for func in file.nodes if file.owner == "game" and "core" not in file.path.lower() else ():
            if func.kind != "func" or func.name != "fixSave":
                continue
            save = func.params[0] if func.params else None
            if not any(node.kind == "name" and node.name == save for node in walk(func.body)):
                return [problem(file, func.line, 0, "fixSave does not use the save it gets, so everybody who comes "
                                "back has lost everything.", "change the save it is given and return that: "
                                "function(save) save.gems = save.gems or 0 return save end")]
    return []


# ---------------------------------------------------------------- what is put into a save, whoever does it

def _strip_keys(path: str) -> str:
    """Drop bracketed index expressions so indexing a world table by saved data is not mistaken for writing the save."""
    out: list[str] = []
    depth = 0
    for ch in path:
        if ch == "[":
            depth += 1
        elif ch == "]" and depth:
            depth -= 1
        elif not depth:
            out.append(ch)
    return "".join(out)


def cannot_save(value: Value, deep: int = 0) -> str:
    """What kind of thing in it Roblox cannot save, or nothing."""
    if value.sort:
        return value.sort
    end = value.path.rpartition(".")[2]
    if end in PLACES and not kept(value.path) and value.parts is None:
        return "Vector3" if end in ("Position", "LookVector") else "CFrame"
    parts = (value.parts or {}).values() if deep < 3 else ()
    return next((found for part in parts if (found := cannot_save(part, deep + 1))), "")


class Watch:
    """Looks along while every function runs once, for what is wrong whoever starts it."""

    def __init__(self, place):
        self.out: dict = {}
        self.owned = any(".Owned" in file.code for file in place.live)

    def named(self, name: str) -> tuple:
        return ()

    def change(self, flow, path, by, op, value, early) -> None:
        file, line = flow.where()
        if op in ("=", "insert") and IN_SAVE.search(_strip_keys(path)) and "@" not in path:  # an attribute may hold a Vector3
            sort = cannot_save(value)
            if sort:
                self.out[file.path, line, "sort"] = problem(
                    file, line, 0, f"This puts a {sort} in the save. Roblox cannot save that, so it refuses the whole "
                    "save and the player loses everything since the last one.",
                    f"save numbers and texts only, like {SPLIT.get(sort, 'its name')}.")
        if op != "=" or not kept(path) or "trial" in path.lower():
            return
        held = [one for one in (value.path, *flow.facts) if IN_USE.search(one) and not kept(one) and (
            flow.place.has_core or not self.owned)]
        own, sure = value.yes.get("", NONE), both(flow.facts, value.yes).get("", NONE)
        if held:
            sure = sure | {PASS}
        if not HAS_IT.search(path) and last(path) not in {last(one) for one in held}:
            return
        if (value.const is True or PASS in own or value.path in held) and PASS in sure and OWNED not in sure:
            self.out[file.path, line, "pass"] = problem(
                file, line, 1, "This keeps a pass in the save for good. Roblox also says yes during a free trial and "
                "before a refund, so people keep what they never paid for.",
                "do not save it. session.passes.NAME is always up to date." if flow.place.has_core else
                "save it only when MarketplaceService:GetPassOwnershipAsync(player, id).Owned is true.")

    def nothing(self, *_) -> None:
        pass

    repeat = harm = told = passed = nothing


def check(place, watch: Watch) -> list:
    return unprotected(place) + own_saving(place) + thrown_away(place) + list(watch.out.values())
