"""What Luau's own functions do to a value, as far as the checks care. Roblox's things are in roblox.py.

Each one gets (flow, owner, args, rest) and gives one value, or (values, what comes after them). `owner` is what stands
before the colon.
"""

from __future__ import annotations

from . import roblox
from .roblox import table
from .values import (ENOUGH, HELD, HIGH, KNOWN, LOW, NIL, NONE, NOTHING, SAVED, Value, both, limit, positive, truth)
from .working import place

ROBLOX = ("math.", "string.", "table.", "task.", "os.", "debug.", "coroutine.", "utf8.", "bit32.", "buffer.", "Enum.",
          "Instance.", "game.", "workspace.", "script.")
# They look something up or do something. None of them says whether a player may have or do it.
PLAIN = set("IsA FindFirstChild FindFirstChildOfClass FindFirstChildWhichIsA FindFirstAncestor WaitForChild GetTagged "
            "FindFirstAncestorOfClass GetAttribute HasTag IsDescendantOf IsAncestorOf GetChildren GetDescendants "
            "GetPlayers GetPlayerFromCharacter GetPlayerByUserId GetPivot Clone near get now time each changed tell "
            "tellAll log fire on print warn tick clock IsStudio Raycast GetPartsInPart GetPartBoundsInBox".split())


def _first(args: list) -> Value:
    return args[0] if args else NIL


def _same(flow, owner, args, rest):
    """Hands back what it got, in another shape: math.floor(count), tonumber(text), string.lower(name)."""
    value = owner if owner is not None else _first(args)
    if value.asked or value.uses or value.luck:
        return value.but(const=NOTHING, true=None, yes={}, no={})
    return Value(path=value.path)


def _looked(flow, owner, args, rest):
    """A look at a text: string.match(code, "^%a+$")."""
    text = owner if owner is not None else _first(args)
    seen = {path: frozenset({KNOWN}) for path in text.asked}
    return flow.mixed([text]).but(yes=seen)


def _mix(flow, owner, args, rest):
    return flow.mixed([owner, *args] if owner is not None else args)


def _thing(sort: str):
    """Something Roblox cannot put in a save."""
    return lambda flow, owner, args, rest: flow.mixed(args).but(sort=sort)


def _abs(flow, owner, args, rest):
    return flow.cut(_first(args), frozenset({LOW}))


def _smallest(flow, owner, args, rest):
    caps = [arg for arg in args if limit(arg)]
    held = [HELD] if any(cap.moving for cap in caps) else []
    return _bounded(flow, args, frozenset({HIGH, *held}) if caps else NONE)


def _biggest(flow, owner, args, rest):
    return _bounded(flow, args, frozenset({LOW}) if any(positive(arg) for arg in args) else NONE).but(floor=True)


def _clamp(flow, owner, args, rest):
    value, low, high = (args + [NIL] * 3)[:3]
    marks = {LOW} if positive(low) else set()
    if limit(high):
        marks |= {HIGH, HELD} if high.moving else {HIGH}
    spare = [high] if value.asked else [flow.cut(high, frozenset({HIGH, HELD}))]
    return _bounded(flow, [value, *spare], frozenset(marks)).but(floor=True)


def _bounded(flow, args: list, marks: frozenset) -> Value:
    """One of these numbers. math.max(0, coins - price) still has the old coins in it, math.max(best, score) has not."""
    lead = next((arg for arg in args if arg.base), _first(args))
    signs = {path: sign for arg in args for path, sign in arg.asked.items()}
    base = NONE if any(arg.asked for arg in args if arg is not lead) else lead.base
    return flow.cut(flow.mixed(args).but(asked=signs, base=base, step=lead.step, minus=lead.minus), marks)


def _luck(flow, owner, args, rest):
    return flow.mixed(args).but(luck=True)


def _type(flow, owner, args, rest):
    return Value(about=tuple(_first(args).asked))


def _clock(flow, owner, args, rest):
    return Value(path="time()", moving=True)


def _wait(flow, owner, args, rest):
    """Other code runs meanwhile, so a balance that was checked before may be gone."""
    flow.facts = {path: marks - {ENOUGH} for path, marks in flow.facts.items()}
    return Value(path="time()", moving=True)


def _assert(flow, owner, args, rest):
    value = _first(args)
    flow.facts = both(flow.facts, flow.sides(value)[0])
    flow.dead = flow.dead or truth(value) is False
    return args, rest


def _error(flow, owner, args, rest):
    flow.dead = True
    return NIL


def _safely(flow, args: list, rest: Value, skip: int = 0) -> tuple:
    """pcall, task.spawn and others that run a function. `skip` is how many values come between it and what it gets."""
    if not args:
        return [], NIL
    to, passed = args[0], args[1 + skip:]
    name = to.path.rpartition(".")[2]
    if to.funcs:
        values, more = flow.run(to, name, None, passed, rest)
    else:
        work, owner = CALLS.get(to.path), None
        if work is None and name in METHODS and passed:  # pcall(store.SetAsync, store, key, value)
            work, owner, passed = METHODS[name], passed[0], passed[1:]
        done = work(flow, owner, passed, rest) if work else flow.run(to, name, None, passed, rest)
        values, more = ([done], NIL) if isinstance(done, Value) else done
    flow.dead = False
    return values, more


def _later(skip: int):
    """task.spawn(fn, ...) and task.delay(seconds, fn, ...)"""
    return lambda flow, owner, args, rest: _safely(flow, args[skip:], rest)


def _tried(skip: int):
    """pcall(fn, ...) and xpcall(fn, handler, ...). The first answer is whether it ran without an error."""
    def work(flow, owner, args, rest):
        before = flow.wrote
        values, more = _safely(flow, args, rest, skip)
        ran = Value(path="ran", yes={"": frozenset({SAVED})} if flow.wrote > before else {})
        return [ran, *values], more
    return work


def _next(flow, owner, args, rest):
    return args, rest


def _require(flow, owner, args, rest):
    asked = _first(args)
    where = asked.const if isinstance(asked.const, str) else asked.path
    file = flow.place.module(flow.frames[-1][0], where) if where else None
    return flow.module(file) if file else Value(path=(where or "require").rpartition(".")[2], moving=True)


def _find(flow, owner, args, rest):
    """table.find(list, name): the name is in a list the server has."""
    of, item = (args + [NIL] * 2)[:2]
    seen = {} if of.asked else {path: frozenset({KNOWN}) for path in item.asked}
    return Value(path=place(of, item), moving=of.moving, yes=seen, uses=of.uses)


def _insert(flow, owner, args, rest):
    of, item = _first(args), args[-1] if args else NIL
    if of.path:
        flow.tell("change", f"{of.path}[]", None, "insert", item, flow.facts)
    if of.parts is not None and len(of.parts) < 12:
        flow.put(of.parts, len(of.parts) + 1, item)
    return NIL


def _remove(flow, owner, args, rest):
    of = _first(args)
    if of.path:
        flow.tell("change", f"{of.path}[]", None, "remove", args[1] if len(args) > 1 else NIL, flow.facts)
    return Value(path=f"{of.path}[]", moving=True)


def _copy(flow, owner, args, rest):
    of = _first(args)
    return of.but(path="", parts=dict(of.parts)) if of.parts is not None else of.but(path="copy", base=NONE)


def _unpack(flow, owner, args, rest):
    of = _first(args)
    values = [value for key, value in (of.parts or {}).items() if isinstance(key, int)]
    return (values, NIL) if values else ([], flow.index(of, Value(path="?")))


def _select(flow, owner, args, rest):
    return (args[1:], rest) if _first(args).const != "#" else Value()


CALLS = {
    **table("math.floor math.ceil math.round math.sqrt math.sign math.log tonumber tostring string.lower string.upper "
            "string.sub string.gsub string.reverse table.freeze setmetatable ipairs pairs coroutine.wrap", _same),
    **table("string.match string.find utf8.len", _looked),
    **table("string.format string.rep string.split table.concat table.pack", _mix),
    **table("Vector3.new Vector2.new Vector3.one Vector3.zero", _thing("Vector3")),
    **table("CFrame.new CFrame.lookAt CFrame.Angles CFrame.lookAlong CFrame.fromEulerAnglesYXZ", _thing("CFrame")),
    **table("Color3.new Color3.fromRGB Color3.fromHSV Color3.fromHex BrickColor.new", _thing("Color3")),
    **table("UDim2.new UDim2.fromScale UDim2.fromOffset UDim.new", _thing("UDim2")),
    "Instance.new": _thing("Instance"),
    **table("math.random math.noise", _luck),
    **table("type typeof", _type),
    **table("os.time os.clock tick time os.date DateTime.now", _clock),
    **table("task.wait wait", _wait),
    **table("task.spawn task.defer spawn", _later(0)), **table("task.delay delay", _later(1)),
    "math.abs": _abs, "math.min": _smallest, "math.max": _biggest, "math.clamp": _clamp, "assert": _assert,
    "error": _error, "pcall": _tried(0), "xpcall": _tried(1), "next": _next, "require": _require, "table.find": _find,
    "table.insert": _insert, "table.remove": _remove, "table.clone": _copy, "table.unpack": _unpack, "unpack": _unpack,
    "select": _select,
}
METHODS = {
    **roblox.METHODS, **table("lower upper sub gsub reverse Clone", _same), **table("match find", _looked),
    **table("format rep split", _mix), **table("NextInteger NextNumber NextUnitVector Shuffle", _luck),
}
OURS = roblox.OURS
