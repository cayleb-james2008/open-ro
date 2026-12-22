"""Calling functions, and storing what comes back. A part of Flow."""

from __future__ import annotations

from . import known
from .luau import Node
from .roblox import SAVES
from .values import KNOWN, NIL, NONE, SAVED, SURE, TRUST, Function, Scope, Value, both, shown
from .working import place, spot

DEEP = 10  # calls inside calls
LONG, SHARE = 40000, 6000  # steps for one request, and for one call it makes


class TooLong(Exception):
    """There is more to follow than we want to wait for."""


def at(values: list, number: int, rest: Value) -> Value:
    return values[number] if number < len(values) else rest


def titled(value: Value, name: str) -> Value:
    """A table is known by the first name it gets."""
    return value.but(path=name) if value.parts is not None and not value.path else value


class Calls:
    until = LONG  # the step at which the call we are in has taken too long

    def count(self, node: Node) -> None:
        self.steps += 1
        if self.steps > self.until:
            raise TooLong
        self.frames[-1][1] = node.line

    def value(self, node: Node, scope: Scope) -> Value:
        return node.worth or getattr(self, "v_" + node.kind)(node, scope)

    def values(self, nodes: list, scope: Scope) -> tuple:
        """The values, and what comes after them: the last call in a list may give back several."""
        out, rest = [], NIL
        for number, node in enumerate(nodes, 1):
            if number == len(nodes) and node.kind in ("call", "dots"):
                more, rest = self.call(node, scope) if node.kind == "call" else self.extra(scope)
                out += more
            else:
                out.append(self.value(node, scope))
        return out, rest

    @staticmethod
    def extra(scope: Scope) -> tuple:
        found = scope.find("...")
        return found.vars["..."] if found else ([], Value(moving=True))

    def call(self, node: Node, scope: Scope) -> tuple:
        owner = self.value(node.to.of, scope) if node.method else None
        to = self.index(owner, Value(const=node.to.key.value)) if node.method else self.value(node.to, scope)
        name = node.to.key.value if node.method else to.path.rpartition(".")[2] or getattr(node.to, "name", "")
        args, rest = self.values(node.args, scope)
        self.count(node)
        if not to.funcs:
            work = known.METHODS.get(name) if node.method else known.CALLS.get(to.path) or known.OURS.get(name)
            if work:
                done = work(self, owner, args, rest)
                return ([done], NIL) if isinstance(done, Value) else done
        return self.run(to, name, owner, [owner, *args] if node.method else args, rest)

    def run(self, to: Value, name: str, owner: Value | None, args: list, rest: Value = NIL) -> tuple:
        values, more = self.follow(to, name, owner, args, rest)
        if SAVES.search(name):  # what it gives back says whether it was saved
            saved = {"": frozenset({SAVED})}
            values = [value.but(yes=both(value.yes, saved)) for value in values or [more]]
        return values, more

    def follow(self, to: Value, name: str, owner: Value | None, args: list, rest: Value) -> tuple:
        funcs = to.funcs or (self.story.named(name) if self.story and not to.path.startswith(known.ROBLOX) else ())
        if not funcs:
            return self.unknown(name, owner, args)
        if len(funcs) == 1:
            return self.enter(funcs[0], args, rest)
        ways: list = []

        def arm(func):
            values, more = self.enter(func, args, rest)
            ways.append((self.facts, values, more))
            return False
        self.fork([({}, lambda func=func: arm(func)) for func in funcs])
        return self.together(ways, [self.beyond(facts) for facts, _, _ in ways])

    def together(self, ways: list, news: list) -> tuple:
        """What a call gives back when it can end in several ways."""
        width = max(len(values) for _, values, _ in ways)
        out = [self.either([(facts, at(values, number, rest)) for facts, values, rest in ways], news)
               for number in range(width)]
        return out, self.either([(facts, rest) for facts, _, rest in ways], news)

    def enter(self, func: Function, args: list, rest: Value = NIL) -> tuple:
        node, depth = func.node, len(self.frames) + self.deep
        if depth > DEEP or any(frame[2] is node for frame in self.frames):
            return self.unknown(node.name, None, args)
        self.ran.add(id(node))
        saved, before, since = (self.exits, self.start, self.until), self.facts, self.mark()
        loops = self.leaves, self.inner, list(self.loops)
        if len(self.frames) < 3:
            self.until = min(self.until, self.steps + SHARE) if self.frames else LONG
        self.exits, self.start = [], since
        scope = Scope(func.scope, node, next(self.numbers))
        for number, name in enumerate(node.params):
            scope.vars[name] = (args[number:], rest) if name == "..." else at(args, number, rest)
        self.frames.append([func.file, node.line, node])
        height = len(self.frames)
        try:
            ways = [] if self.block(node.body, scope) else [(*self.way(since), [], NIL)]
            ways += self.exits
        except TooLong:
            if height == 1 or self.until == saved[2]:
                raise
            ways = None
        finally:
            del self.frames[height - 1:]
            self.exits, self.start, self.until = saved
        self.undo(since)
        if ways is None:  # too long: we go on as if we could not see it
            self.leaves, self.inner, self.loops[:] = loops
            self.facts = before
            return self.unknown(node.name, None, args)
        if not ways:  # it always ends in an error
            self.facts, self.dead = before, True
            return [], NIL
        news = self.settle([(facts, changed) for facts, changed, _, _ in ways])
        return self.together([(facts, values, more) for facts, _, values, more in ways], news)

    def unknown(self, name: str, owner: Value | None, args: list) -> tuple:
        """Code we cannot see. What it is given to call back is followed."""
        for func in [func for arg in args for func in arg.funcs]:
            given = [Value(path=param, moving=True) for param in func.node.params if param != "..."]
            self.fork([({}, lambda func=func, given=given: not self.enter(func, given)), ({}, lambda: False)])
        passed = args[1:] if owner is not None else args
        sure = {path: SURE for arg in passed for path in arg.asked}
        if name not in known.PLAIN:
            sure[""] = frozenset({TRUST})
        hidden = NONE.union(*(arg.hidden for arg in args), {shown(path) for arg in passed for path in arg.asked})
        if hidden and name not in known.PLAIN:
            self.tell("passed", hidden)
        if owner is not None and owner.asked:
            sure = {**sure, **{path: frozenset({KNOWN}) for path in owner.asked}}
            return [Value(asked={f"{path}.{name}()": 1 for path in owner.asked}, hidden=hidden, yes=sure, no=sure)], NIL
        path = f"{owner.path}.{name}()" if owner is not None and owner.path else f"{name}()"
        here = frozenset({path})
        some = Value(path=path, base=here, uses=here, hidden=hidden, moving=True, yes=sure, no=sure)
        return [some], some

    def times(self, value: Value) -> Value:
        """In a loop that runs as often as the player says, adding 5 is adding 5 times what they said."""
        more = {path: sign for loop in self.loops for path, sign in loop.items()}
        return value.but(asked={**more, **value.asked}) if more else value

    def store(self, target: Node, op: str, value: Value, scope: Scope) -> None:
        if target.kind == "name":
            found = scope.find(target.name)
            box, born, key = found.vars if found else self.globals, found.born if found else 0, target.name
            path, before, by = key, self.v_name(target, scope), None
            seen = found is None or found.home is not scope.home
        elif target.kind == "index":
            of, by = self.value(target.of, scope), self.value(target.key, scope)
            box, born, key, path = of.parts, 0, spot(by), place(of, by)
            before, seen = self.index(of, by), True
            if by.const in ("requests", "products"):
                self.offer(by.const, value)
            if by.const in ("OnServerInvoke", "ProcessReceipt"):
                self.offer("remote" if by.const == "OnServerInvoke" else "receipt", value.but(path=of.path))
            if of.path.rpartition(".")[2] in ("requests", "products") and isinstance(by.const, str):
                self.offer(of.path.rpartition(".")[2], Value(parts={by.const: value}))
        else:
            return
        fresh, early = titled(value, target.name if target.kind == "name" else path), self.facts
        if op != "=":
            value = self.times(value)
            fresh = self.sum(op[:-1], before, value)
        if seen:
            self.tell("change", path, by, op, value, early)
        if box is not None:
            self.put(box, key, fresh.but(base=frozenset({path}), step=0) if path in fresh.base else fresh, born)
