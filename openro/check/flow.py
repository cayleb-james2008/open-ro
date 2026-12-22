"""Follows what a function does with the values it is given, the way Luau would run it, without running it.

Where the code can go two ways both are followed, and only what is certain on both stays certain. Code that cannot be
followed, or that is too long, is taken to do its job properly: these checks would rather miss something than cry wolf.
"""

from __future__ import annotations

import itertools

from .calls import Calls, TooLong
from .luau import Node
from .place import File, Place
from .steps import Steps
from .values import LUCK, NIL, NONE, NOTHING, PASS, Function, Value, both, shared
from .working import Working


class Flow(Steps, Calls, Working):
    def __init__(self, game: Place):
        self.place = game
        self.facts: dict = {}  # path -> what is certain about it here
        self.log: list = []  # every change to a variable or a table, so a way can be taken back
        self.exits: list = []  # where the function we are in gives back something
        self.leaves: list = []  # where the loop we are in is left early
        self.start = self.inner = (0, 0)  # where in the log that function and that loop began
        self.frames: list = []  # [file, line, function] for every call we are in
        self.loops: list = []  # for every loop we are in: what the player chose about how often it runs
        self.globals: dict = {}
        self.modules: dict = {}
        self.made: dict = {}  # every function we have seen being made
        self.ran: set = set()
        self.offers: dict = {}  # what a player can set off: requests, products, remotes, pads and prompts
        self.numbers = itertools.count(1)
        self.steps, self.deep, self.dead, self.story = 0, 0, False, None
        self.wrote = 0  # how often something was written to a save so far
        self.vague = False  # some requests have names we cannot tell
        self.nothing = NIL
        self.watch = None  # who looks along while everything runs once
        self.lost: dict = {}  # (file, line) of what was too long to follow

    # ---------------------------------------------------------------- ways the code can go

    def mark(self) -> tuple:
        return len(self.log), next(self.numbers)

    def way(self, since: tuple) -> tuple:
        """How things are now: what is certain, and every change since then to something that was there before."""
        return self.facts, {(id(box), key): (box, key, box.get(key, NIL), born)
                            for box, key, _, born in self.log[since[0]:] if born < since[1]}

    def undo(self, since: tuple) -> None:
        for box, key, old, _ in reversed(self.log[since[0]:]):
            if old is NOTHING:
                box.pop(key, None)
            else:
                box[key] = old
        del self.log[since[0]:]

    def put(self, box: dict, key, value: Value, born: int = 0) -> None:
        self.log.append((box, key, box.get(key, NOTHING), born))
        box[key] = value

    def settle(self, ways: list) -> list:
        """Goes on from all of these ways at once. Gives back what each way knows that the others do not."""
        self.facts = shared([facts for facts, _ in ways])
        news = [self.beyond(facts) for facts, _ in ways]
        for one in dict.fromkeys(one for _, changed in ways for one in changed):
            box, key, _, born = next(changed[one] for _, changed in ways if one in changed)
            now = box.get(key, NIL)
            values = [changed[one][2] if one in changed else now for _, changed in ways]
            self.put(box, key, self.either([(facts, value) for (facts, _), value in zip(ways, values)], news), born)
        return news

    def fork(self, arms: list) -> bool:
        """Follows each arm from here. True when none of them goes on."""
        before, since, ways = self.facts, self.mark(), []
        for facts, arm in arms:
            self.facts = both(before, facts)
            if not arm():
                ways.append(self.way(since))
            self.undo(since)
        if ways:
            self.settle(ways)
            if len(ways) > 1 and LUCK not in before.get("", NONE):  # both ways go on here, so luck decides no longer
                self.facts = {**self.facts, "": self.facts.get("", NONE) - {LUCK}}
        else:
            self.facts = before
        return not ways

    def once(self, body) -> bool:
        """The inside of a loop, one time. After `break` and `continue` we go on behind it."""
        saved, since = (self.leaves, self.inner), self.mark()
        self.leaves, self.inner = [], since
        ways = [] if body() else [self.way(since)]
        ways += self.leaves
        self.leaves, self.inner = saved
        self.undo(since)
        if ways:
            self.settle(ways)
        return not ways

    def loop(self, body, asked: dict | None = None, each: tuple = ()) -> None:
        """Not at all, once, or more often: the second time sees what the first one changed.

        `each` are the paths of what it goes through. What every turn makes sure of is certain for all of them after it.
        """
        self.loops.append(asked or {})
        sure: dict = {}

        def turn():
            ended = self.once(body)
            sure.update({} if ended else {path: self.facts[path] for path in each if path in self.facts})
            return ended
        for _ in range(2):
            size = len(self.log)
            self.fork([({}, turn), ({}, lambda: False)])
            if len(self.log) == size:
                break
        self.facts = both(self.facts, sure)
        self.loops.pop()

    # ---------------------------------------------------------------- telling the checks

    def where(self) -> tuple:
        """The line to point at: the innermost one in the game's own code, not in the core."""
        own = next((frame for frame in reversed(self.frames) if frame[0].owner == "game"), self.frames[-1])
        return own[0], own[1]

    def tell(self, what: str, *about) -> None:
        if self.story:
            getattr(self.story, what)(self, *about)

    def offer(self, kind, value: Value | None) -> None:
        """Remembers what a player can set off. The checks run each one with values the player made up."""
        parts = value.parts or {} if value else {}
        if kind == "requests":
            for name, one in parts.items():
                run = (one.parts or {}).get("run")
                self.vague = self.vague or not isinstance(name, str)
                if run and run.funcs and isinstance(name, str):
                    self.offers.setdefault((kind, name), (kind, name, run, one.parts))
        elif kind == "products":
            for name, one in parts.items():
                if one.funcs and isinstance(name, str):
                    self.offers.setdefault((kind, name), (kind, name, one, {}))
        elif kind in ("remote", "event", "prompt", "receipt") and value and value.funcs:
            if kind == "receipt" or self.frames[-1][0].owner != "core":
                self.offers.setdefault((kind, id(value.funcs[0].node)), (kind, value.path, value, {}))

    # ---------------------------------------------------------------- where it all starts

    def module(self, file: File) -> Value:
        """What require() gives for this file."""
        if file.path not in self.modules:
            self.modules[file.path] = Value(path=file.home[-1], moving=True)  # until it is done: it may ask for itself
            main = Function(Node("func", 1, name="", params=[], body=file.tree.body), None, file)
            saved = self.facts, self.frames, self.loops, self.story, self.deep, self.steps
            self.facts, self.frames, self.loops, self.story, self.deep, self.steps = {}, [], [], self.watch, 0, 0
            try:
                values, rest = self.enter(main, [])
                value = values[0] if values else rest
                self.modules[file.path] = value.but(path=file.home[-1]) if value.parts is not None else value
            finally:
                self.facts, self.frames, self.loops, self.story, self.deep, self.steps = saved
        return self.modules[file.path]

    def everything(self, files: list, watch=None) -> None:
        """Runs every file, then every function nobody called yet, to find what a player can set off."""
        self.watch = watch
        for file in files:
            self.quietly(lambda file=file: self.module(file), file, 1)
        while True:
            waiting = [func for key, func in self.made.items() if key not in self.ran]
            if not waiting:
                return
            for func in waiting:
                self.ran.add(id(func.node))
                given = self.handed(func)
                self.story = watch
                self.quietly(lambda func=func, given=given: self.enter(func, given, Value(moving=True)), func.file,
                             func.node.line, deep=6)
                self.story = None

    def handed(self, func: Function) -> list:
        """What a function gets that Roblox calls. When a pass was "bought", it may also be a free trial."""
        given = [Value(path=name, moving=True) for name in func.node.params if name != "..."]
        event = self.offers.get(("prompt", id(func.node)), ("", ""))[1]
        if event == "PromptGamePassPurchaseFinished" and len(given) > 2:
            given[2] = given[2].but(yes={"": frozenset({PASS})})
        return given

    def quietly(self, work, file: File, line: int, deep: int = 0) -> bool:
        """From the beginning. False when there was too much to follow. `deep` is how many calls in we begin."""
        self.facts, self.exits, self.leaves, self.frames, self.loops, self.log = {}, [], [], [], [], []
        self.start = self.inner = (0, 0)
        self.steps, self.deep, self.dead = 0, deep, False
        try:
            work()
            return True
        except (TooLong, RecursionError):
            self.undo((0, 0))
            self.lost[file, line] = True
            return False
