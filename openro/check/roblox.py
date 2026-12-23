"""What Roblox's own things do to a value: services, events, attributes, saves and purchases. See known.py."""

from __future__ import annotations

import re

from .values import KNOWN, NIL, OWNED, PASS, SAVED, Value
from .working import place

WRITES = {"SetAsync", "UpdateAsync", "IncrementAsync", "RemoveAsync"}
SAVES = re.compile(r"save|commit|persist|flush|write", re.I)  # a function with such a name is taken to save things


def table(names: str, work) -> dict:
    return dict.fromkeys(names.split(), work)


def _service(flow, owner, args, rest):
    return Value(path=f"game.{args[0].const if args else '?'}", moving=True)


def _child(flow, owner, args, rest):
    name = args[0] if args else NIL
    if owner.asked:
        real = {path: frozenset({KNOWN}) for path in owner.asked}
        return Value(asked={place(Value(asked={path: 1}), name): 1 for path in owner.asked}, yes=real)
    return Value(path=place(owner, name), moving=True)


def _connect(flow, owner, args, rest):
    """Runs when the event happens, not now."""
    remote, _, event = owner.path.rpartition(".")
    if event == "OnServerEvent":
        flow.offer("remote", (args[0] if args else NIL).but(path=remote))
    elif event in ("PromptProductPurchaseFinished", "PromptGamePassPurchaseFinished"):
        flow.offer("prompt", (args[0] if args else NIL).but(path=event))
    elif event in ("Triggered", "MouseClick", "Touched"):  # a prompt, a button or a pad in the world
        flow.offer("event", (args[0] if args else NIL).but(path=remote))
    return Value(path="connection", moving=True)


def _attribute(flow, owner, args, rest):
    """An attribute of a thing is the server's own, also when the player picked the thing."""
    real = {path: frozenset({KNOWN}) for path in owner.asked}
    path = place(owner.but(asked={}), args[0] if args else NIL) + "@"
    return Value(path=path, base=frozenset({path}), uses=frozenset({path}), moving=True, yes=real)


def _set_attribute(flow, owner, args, rest):
    name, value = (args + [NIL] * 2)[:2]
    flow.tell("change", place(owner.but(asked={}), name) + "@", name, "=", value, flow.facts)
    return NIL


def _harm(flow, owner, args, rest):
    flow.tell("harm", owner, args)
    return NIL


def _shown(flow, owner, args, rest):
    flow.tell("told", args)
    return NIL


def _write(flow, owner, args, rest):
    """store:SetAsync(key, value). It is only saved when it did not end in an error, so pcall says whether it was."""
    flow.wrote += 1
    for func in [func for arg in args for func in arg.funcs]:  # what UpdateAsync is given to change the save with
        flow.enter(func, [Value(path=param, moving=True) for param in func.node.params])
    return Value(path="written()", moving=True, yes={"": frozenset({SAVED})})


def _add_to_store(flow, owner, args, rest):
    """store:IncrementAsync(key, amount)"""
    flow.tell("change", "save.amount", None, "+=", args[1] if len(args) > 1 else NIL, flow.facts)
    return _write(flow, owner, args, rest)


def _read(flow, owner, args, rest):
    """store:GetAsync(key). When something is kept there under this payment, it was given and saved before."""
    paid = any("PurchaseId" in path for arg in args for path in arg.uses)
    return Value(path="read()", moving=True, yes={"": frozenset({SAVED})} if paid else {})


def _owns(flow, owner, args, rest):
    """Also true for somebody on a free trial."""
    return Value(path="owns()", moving=True, yes={"": frozenset({PASS})})


def _ownership(flow, owner, args, rest):
    of = Value(path="ownership()", moving=True)
    return of.but(parts={name: Value(path=f"ownership().{name}", moving=True, yes={"": frozenset({mark})})
                         for name, mark in (("Owned", OWNED), ("Active", PASS))})


METHODS = {
    **table("Connect Once ConnectParallel", _connect),
    **table("WaitForChild FindFirstChild FindFirstChildOfClass FindFirstChildWhichIsA", _child),
    **table("TakeDamage Destroy ClearAllChildren BreakJoints", _harm),
    **table("SetAsync UpdateAsync RemoveAsync", _write), "IncrementAsync": _add_to_store, "GetAsync": _read,
    "FireAllClients": _shown, "GetService": _service, "GetAttribute": _attribute, "SetAttribute": _set_attribute,
    "UserOwnsGamePassAsync": _owns, "GetPassOwnershipAsync": _ownership,
}
# The core's own, by their last name. core.tell goes to the player who typed it, so only core.tellAll counts.
OURS = {"tellAll": lambda flow, owner, args, rest: _shown(flow, owner, args[1:], rest)}
