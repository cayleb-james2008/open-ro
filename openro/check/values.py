"""What is known about a value while the code is followed, and what is certain about the things a player chose.

A certain thing belongs to a path. That is something the player's device sent, like `count` or `payload.count`, or a
place the server keeps, like `session.save.coins`. `count'2` is count after the code cut it down: it is shown as count,
but it has its own certain things.
"""

from __future__ import annotations

import re

LOW = "low"  # it cannot be negative
HIGH = "high"  # it cannot be endless
HELD = "held"  # it cannot be more than something the server keeps
KNOWN = "known"  # it is one of the names or things the server knows
NEAR = "near"  # it is close to the player
SEEN = "seen"  # code we cannot follow looked at it, and at everything in it
SURE = frozenset({LOW, HIGH, HELD, KNOWN, NEAR, SEEN})
ENOUGH = "enough"  # about a place: it was compared before something is taken from it
GATE = "gate"  # about "", so about getting here at all: something only the server knows decided it
TRUST = "trust"  # about "": so did code that cannot be followed
LUCK = "luck"  # about "": so did chance
SAVED = "saved"  # about "": something was written to the save, and that worked
PASS = "pass"  # about "": Roblox says they have a pass, which is also true during a free trial
OWNED = "owned"  # about "": Roblox says they bought it
NONE: frozenset = frozenset()
NOTHING = object()  # not the same as nil, which is None
ENDLESS = 1e9  # a limit above this is no limit


class Value:
    asked: dict = {}  # what the player chose in it -> 1: grows with it, -1: shrinks with it, 0: something else
    hidden = NONE  # names of player-chosen things that went into code we cannot follow, and came out as this
    path = ""  # where it is kept: session.save.coins
    base = NONE  # the places whose old value is still in it: session.save.coins, for session.save.coins + 5
    step = 0  # 1: something was added to that old value, -1: taken away
    uses = NONE  # the places it was made from
    const = NOTHING  # the value itself, when the code says it
    cases: tuple = ()  # it is one of these: (the value, what was certain where the code chose it)
    parts = None  # what is in it, when it is a table made here
    oneof: tuple = ()  # it is one of these tables, we cannot tell which
    funcs: tuple = ()  # what runs when it is called
    about: tuple = ()  # typeof(x): the paths of x
    true = None  # True or False when it is certain that it counts as true or not
    luck = False  # decided by chance
    sort = ""  # Vector3, Instance and others, for something Roblox cannot put in a save
    moving = False  # it can change while people play (a save, the time), unlike a number in GameConfig
    minus = False  # it was turned negative
    floor = False  # it stops at a lowest number: math.max(0, coins - price)
    yes: dict = {}  # path -> what is certain once it turns out true
    no: dict = {}  # and once it turns out not true

    def __init__(self, **known):
        self.__dict__.update(known)

    def but(self, **changes) -> Value:
        fresh = Value()
        fresh.__dict__.update(self.__dict__)
        if "const" in changes:
            fresh.cases = ()
        fresh.__dict__.update(changes)
        return fresh


NIL = Value(const=None)
NO = Value(const=False)


class Scope:
    """The names a piece of code can see. `home` is the function they were made in."""

    __slots__ = ("vars", "up", "home", "born")

    def __init__(self, up=None, home=None, born: int = 0):
        self.vars, self.up, self.home, self.born = {}, up, home or (up.home if up else None), born

    def find(self, name: str):
        at = self
        while at is not None and name not in at.vars:
            at = at.up
        return at


class Function:
    __slots__ = ("node", "scope", "file")

    def __init__(self, node, scope: Scope, file):
        self.node, self.scope, self.file = node, scope, file


def shown(path: str) -> str:
    """The path as a person wrote it."""
    return re.sub(r"'\d+", "", path)


def number(value: Value) -> bool:
    return isinstance(value.const, (int, float)) and not isinstance(value.const, bool)


def limit(value: Value) -> bool:
    return not value.asked and (not number(value) or value.const < ENDLESS) and value.const is not None


def positive(value: Value) -> bool:
    """Not chosen by the player and not negative. A number from GameConfig or a save is taken to be fine."""
    return not value.asked and not value.minus and (not number(value) or value.const >= 0)


def truth(value: Value):
    if value.true is not None:
        return value.true
    if value.parts is not None or value.funcs:
        return True
    return None if value.const is NOTHING else value.const is not None and value.const is not False


def certain(facts: dict, path: str) -> frozenset:
    """What is certain about this path. A whole packet that was looked at counts for everything in it."""
    marks = facts.get(path, NONE)
    while not SEEN in marks:
        path, dot, _ = re.sub(r"[.\[][^.\[]*$", "\n", path).partition("\n")
        if not dot:
            return marks
        if SEEN in facts.get(path, NONE):
            return marks | SURE
    return marks


def both(one: dict, two: dict) -> dict:
    """Everything that is certain in one or in the other."""
    if not one or not two:
        return one or two
    new = {path: one.get(path, NONE) | marks for path, marks in two.items() if not marks <= one.get(path, NONE)}
    return {**one, **new} if new else one


def shared(ways: list) -> dict:
    """What is certain on every way."""
    first, *rest = {id(way): way for way in ways}.values()
    if not rest:
        return first
    out = {}
    for path, marks in first.items():
        for other in rest:
            marks = marks & other.get(path, NONE)
        if marks:
            out[path] = marks
    return out
