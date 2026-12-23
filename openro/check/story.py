"""What happens in the game when a player does something: every request is run with values a cheater made up.

A Story is one such run: what was given, taken, changed or shown, where, and what was certain at that moment. The rules
in amounts.py and selling.py read the stories.
"""

from __future__ import annotations

import re
from collections import namedtuple

from .flow import Flow
from .values import HELD, HIGH, KNOWN, LUCK, NEAR, NIL, NONE, TRUST, Value, certain, shown

MONEY = set("coin coins gold gem gems cash money yen token tokens point points balance xp exp score wins rebirth "
            "rebirths credit credits diamond diamonds ticket tickets shard shards essence ore ores currency amount "
            "bucks star stars crystal crystals key keys".split())
RECORDS = MONEY | set("best highest record level stage rank kills streak power strength".split())
SAVED = re.compile(r"(^|[^A-Za-z])(save|saved|saves|data|profiles?|inventory|leaderstats|stats|bank|wallet)"
                   r"([^A-Za-z]|$)|(Data|Profile|Save|Stats)([^A-Za-z]|$)")
GIVES = ("gain", "set", "insert")  # the events in which somebody gets something
Event = namedtuple("Event", "what path where asked value loose luck facts")


def words(name: str) -> list:
    return [word.lower() for word in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])", name)]


def last(path: str) -> str:
    """The name of the thing itself: coins, for player.leaderstats.Coins.Value or session.save.coins."""
    while "[" in path:
        shorter = re.sub(r"\[[^\[\]]*\]", "", path)
        path = shorter if shorter != path else path.replace("[", "")
    names = [name for name in path.replace("@", "").split(".") if name and name != "Value"]
    return names[-1] if names else "it"


def kept(path: str) -> bool:
    return bool(SAVED.search(path)) and ".temp" not in path


def money(path: str, more=frozenset()) -> bool:
    name = last(path)
    return name in more or any(word in MONEY for word in words(name))


class Story:
    """What one request did. Flow tells it as it goes."""

    def __init__(self, kind: str, name: str, names: dict):
        self.kind, self.name, self._names = kind, name, names
        self.events: list = []
        self.loose: set = set()  # player-chosen things that went into code we cannot follow
        self.answer, self.sure = NIL, {}  # what it gave back, and what was certain at the end

    def named(self, name: str) -> tuple:
        """A function we could not reach by following: the only ones with that name will do."""
        found = self._names.get(name, ())
        return tuple(found) if 0 < len(found) < 4 else ()

    def add(self, flow: Flow, what: str, path: str, asked: dict, value: Value, loose: tuple = (), luck=False) -> None:
        luck = luck or lucky(value) or LUCK in flow.facts.get("", NONE)
        self.events.append(Event(what, path, flow.where(), asked, value, loose, luck, flow.facts))

    def change(self, flow, path, by, op, value, early) -> None:
        """`by` is the name something is kept under, `early` what was certain before this step."""
        if op in ("insert", "remove"):
            return self.add(flow, op, path, value.asked, value)
        # save.hats[hat] += 1 stops with an error when there is no such hat. save[name] += 1 works for coins too.
        sure = early if op == "=" or re.search(r"save\[[^\]]*\]$", path) else flow.facts
        luck = by is not None and by.luck
        by = tuple(shown(one) for one in (by.asked if by else ()) if not sure.get(one, NONE) & {KNOWN, HIGH, HELD})
        turn = -1 if op == "-=" else 1
        if op == "=" and path not in value.base or op not in ("=", "+=", "-="):
            return self.add(flow, "set", path, value.asked, value, by, luck)
        up = {one: sign for one, sign in value.asked.items() if sign * turn >= 0}
        down = {one: sign for one, sign in value.asked.items() if sign * turn < 0}
        step = value.step if op == "=" else turn * (-1 if value.minus else 1)
        if up or not down and step > 0:
            self.add(flow, "gain", path, up, value, by, luck)
        if down or not up and step < 0:
            self.add(flow, "take", path, down, value, by, luck)

    def repeat(self, flow, value) -> None:
        self.add(flow, "repeat", "", value.asked, value)

    def harm(self, flow, owner, args) -> None:
        self.add(flow, "harm", owner.path, owner.asked, args[0] if args else NIL)

    def told(self, flow, values) -> None:
        self.add(flow, "told", "", {}, Value(parts=dict(enumerate(values))))

    def passed(self, flow, names) -> None:
        self.loose |= names


def lucky(value: Value, deep: int = 0) -> bool:
    return value.luck or deep < 3 and any(lucky(part, deep + 1) for part in (value.parts or {}).values())


def marks(event: Event, path: str) -> frozenset:
    """What was certain about it at that moment."""
    return certain(event.facts, path)


def near(event: Event, path: str) -> bool:
    name = re.split(r"[.\[']", path)[0]
    return TRUST in marks(event, "") or any(
        re.split(r"[.\[']", one)[0] == name and (NEAR in found or HIGH in found and "Magnitude" in one)
        for one, found in event.facts.items())


def texts(event: Event, value: Value, deep: int = 0):
    """Every text the player typed or picked that sits in this value, unchecked."""
    for path in value.asked:
        if "string" in marks(event, path) and KNOWN not in marks(event, path):
            yield shown(path)
    for part in (value.parts or {}).values() if deep < 3 else ():
        yield from texts(event, part, deep + 1)


def follow(flow: Flow, kind: str, run: Value, name: str, asks: dict, names: dict) -> Story:
    """Runs one request, product, remote or event with everything a player's device could send."""
    story = Story(kind, name, names)
    func = run.funcs[0]
    params = func.node.params
    kinds = [part.const for part in (asks["args"].parts or {}).values()] if "args" in asks else []
    given, facts = [Value(path="session" if kind in ("requests", "products") else params[0] if params else "player",
                          moving=True)], {}
    if kind in ("receipt", "prompt"):  # Roblox sends these, not the player's device
        given = flow.handed(func)
    for number, param in enumerate(params[1:] if kind in ("requests", "remote") else []):
        many = [f"value {n + 1}" for n in range(max(1, len(kinds) - number))] if param == "..." else [param]
        for offset, one in enumerate(many):
            given.append(Value(asked={one: 1}))
            told = str(kinds[number + offset]).rstrip("?") if number + offset < len(kinds) else ""
            facts[one] = frozenset({"number" if told == "integer" else told} - {""})

    def work():
        flow.facts, flow.story = facts, story
        values, rest = flow.enter(func, given, Value(asked={"value": 1}) if kind == "remote" else NIL)
        story.answer = values[0] if values else rest
        story.sure = flow.facts
    whole = flow.quietly(work, func.file, func.node.line)
    flow.story = None
    if not whole:
        story.events, story.answer = [], NIL
    return story


def stories(flow: Flow) -> list:
    """(the story, what the request says about itself, its function) for everything a player can set off."""
    names: dict = {}
    for func in flow.made.values():
        if func.node.name:
            names.setdefault(func.node.name, []).append(func)
    return [(follow(flow, kind, run, name, asks, names), asks, run.funcs[0])
            for kind, name, run, asks in list(flow.offers.values())]
