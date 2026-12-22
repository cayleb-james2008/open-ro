"""Works out what a piece of code is worth: sums, comparisons, tables, and looking something up.

Everything here is a part of Flow in flow.py, which keeps track of where we are.
"""

from __future__ import annotations

from .luau import Node
from .sums import Sums
from .values import (ENOUGH, GATE, KNOWN, LOW, LUCK, NO, NONE, NOTHING, SAVED, Function, Scope, Value, both, certain,
                     number, shared, shown, truth)

# These never change.
STILL = set("math string table task os utf8 bit32 buffer coroutine debug Enum Instance Vector3 Vector2 CFrame Color3 "
            "UDim2 UDim BrickColor NumberRange NumberSequence ColorSequence TweenInfo Random DateTime Rect Ray".split())
MANY = 12  # we look at no more things than this in one table


class Key:
    """The place in a table for a key we only know something about. The same name for it is the same place."""

    def __init__(self, value: Value):
        self.value = value
        self.name = next(iter(value.asked), "") or value.path or "?"

    def __eq__(self, other) -> bool:
        return isinstance(other, Key) and self.name == other.name

    def __hash__(self) -> int:
        return hash(self.name)


def spot(key: Value):
    return key.const if isinstance(key.const, (str, int, float)) else Key(key)


def place(of: Value, key: Value) -> str:
    start = next(iter(of.asked), "") or of.path or "?"
    if isinstance(key.const, str):
        return f"{start}.{key.const}"
    return f"{start}[{key.const if number(key) else shown(next(iter(key.asked), '')) or key.path or '?'}]"


class Working(Sums):
    def v_const(self, node: Node, scope: Scope) -> Value:
        node.worth = Value(const=node.value)  # it is always the same, so we make it once
        return node.worth

    def v_text(self, node: Node, scope: Scope) -> Value:
        parts = [self.value(part, scope) for part in node.parts]
        return self.mixed(parts) if parts else Value(const=node.said)

    def v_name(self, node: Node, scope: Scope) -> Value:
        at = scope.find(node.name)
        if at is None:
            return self.globals.get(node.name) or Value(path=node.name, moving=node.name not in STILL)
        value = at.vars[node.name]
        if at.home is not scope.home and node.name in self.frames[-1][0].changed:  # changed by another function
            here = frozenset({node.name})
            value = value.but(const=NOTHING, moving=True, path=value.path or node.name, base=value.base | here,
                              uses=value.uses | here)
        return value

    def v_index(self, node: Node, scope: Scope) -> Value:
        return self.index(self.value(node.of, scope), self.value(node.key, scope))

    def v_call(self, node: Node, scope: Scope) -> Value:
        values, rest = self.call(node, scope)
        return values[0] if values else rest

    def v_dots(self, node: Node, scope: Scope) -> Value:
        values, rest = self.extra(scope)
        return values[0] if values else rest

    def v_func(self, node: Node, scope: Scope) -> Value:
        func = Function(node, scope, self.frames[-1][0])
        self.made.setdefault(id(node), func)
        return Value(funcs=(func,))

    def v_table(self, node: Node, scope: Scope) -> Value:
        parts: dict = {}
        for number_, (key, item) in enumerate(node.items, 1):
            if key is None:
                values = self.values([item], scope)[0] if number_ == len(node.items) else [self.value(item, scope)]
                for value in values:
                    parts[len(parts) + 1] = value
            else:
                parts[spot(self.value(key, scope))] = self.value(item, scope)
        table = Value(parts=parts, moving=not parts)
        for word in ("requests", "products"):
            self.offer(word, parts.get(word))
        return table

    def v_only(self, node: Node, scope: Scope) -> Value:
        of = self.value(node.of, scope)
        if node.op == "not":
            yes, no = self.sides(of)
            known = truth(of)
            return Value(yes=no, no=yes, uses=of.uses, true=None if known is None else not known, luck=of.luck)
        if node.op == "-":
            if number(of):
                return Value(const=-of.const, minus=of.const > 0)
            turned = {path: -sign for path, sign in of.asked.items()}
            return of.but(asked=turned, minus=not of.minus, base=NONE, path="")
        long = of.but(asked={path + ".#": 1 for path in of.asked}, const=NOTHING, parts=None, oneof=(), base=NONE,
                      true=None)
        self.facts = both(self.facts, {path: frozenset({LOW}) for path in long.asked})
        return long

    def v_pick(self, node: Node, scope: Scope) -> Value:
        test = self.value(node.test, scope)
        yes, no = self.sides(test)
        ways, before, known = [], self.facts, truth(test)
        for facts, part, dead in ((yes, node.yes, known is False), (no, node.no, known is True)):
            if not dead:
                self.facts = both(before, facts)
                ways.append((self.facts, self.value(part, scope)))
        self.facts = shared([facts for facts, _ in ways])
        return self.either(ways)

    def v_op(self, node: Node, scope: Scope) -> Value:
        left = self.value(node.left, scope)
        if node.op not in ("and", "or"):
            return self.sum(node.op, left, self.value(node.right, scope))
        known, stop = truth(left), node.op == "or"
        if known is stop:
            return left
        yes, no = self.sides(left)
        before, dead = self.facts, self.dead
        self.facts, self.dead = both(before, no if stop else yes), False
        right = self.value(node.right, scope)
        gone, self.dead = self.dead, dead  # x or error("..."): only x goes on
        ways = [] if known is not None else [(both(before, yes if stop else no), left.but(true=True) if stop else NO)]
        if not gone or not ways:
            ways.append((self.facts, right))
        self.facts = shared([facts for facts, _ in ways])
        return self.either(ways) if len(ways) > 1 else ways[0][1]

    # ---------------------------------------------------------------- what follows from it

    def sides(self, value: Value):
        """What is certain when it is true, and when it is not."""
        yes, no = value.yes, value.no
        if value.moving or value.luck:
            gate = {"": frozenset([GATE] * value.moving + [LUCK] * value.luck)}
            yes, no = both(both(yes, gate), {value.path: frozenset({ENOUGH})} if value.path else {}), both(no, gate)
        if value.path.lower().endswith("saved"):
            yes = both(yes, {"": frozenset({SAVED})})
        return yes, no

    def sure(self, value: Value) -> None:
        """The code would have stopped with an error if this were nil, so the name it was found under is real."""
        known = {path: frozenset({KNOWN}) for path, marks in value.yes.items() if path and KNOWN in marks}
        self.facts = both(self.facts, known)

    def cut(self, value: Value, marks: frozenset) -> Value:
        """The same value after something made sure of it, as in math.clamp(count, 1, 99)."""
        asked = {}
        for path, sign in value.asked.items():
            fresh = f"{path}'{next(self.numbers)}"
            self.facts = {**self.facts, fresh: certain(self.facts, path) | marks}
            asked[fresh] = sign
        return value.but(asked=asked, const=NOTHING)

    def beyond(self, facts: dict) -> dict:
        """What is certain there and not here."""
        if facts is self.facts:
            return {}
        return {path: marks for path, marks in facts.items() if marks is not self.facts.get(path)}

    def either(self, ways: list, news: list | None = None) -> Value:
        """One value for several ways to get here. Each way is (what is certain on it, the value it has there)."""
        values = [value for _, value in ways]
        if all(value is values[0] for value in values):
            return values[0]
        news = news or [self.beyond(facts) for facts, _ in ways]
        asked: dict = {}
        for name in dict.fromkeys(shown(path) for value in values for path in value.asked):
            spots = [(path, sign, certain(facts, path)) for facts, value in ways for path, sign in value.asked.items()
                     if shown(path) == name]
            path, sign, marks = spots[0]
            for _, _, more in spots:
                marks = marks & more
            if any(other != path for other, _, _ in spots) or certain(self.facts, path) != marks:
                path = f"{name}'{next(self.numbers)}"
                self.facts = {**self.facts, path: marks}
            asked[path] = sign if all(other == sign for _, other, _ in spots) else 0
        full = [value for value in values if value.const is NOTHING] or values
        lead, tables = full[0], [value for value in values if value.parts is not None or value.oneof]
        same = all(value.parts is tables[0].parts for value in tables) if tables else True
        yes = [both(new, self.sides(value)[0]) for new, value in zip(news, values) if truth(value) is not False]
        no = [both(new, self.sides(value)[1]) for new, value in zip(news, values) if truth(value) is not True]
        first, steps = values[0].const, {value.step for value in values} - {0}
        cases = [] if any(value.const is NOTHING and not value.cases for value in values) else [
            case for new, value in zip(news, values) for case in
            ([(const, both(new, facts)) for const, facts in value.cases] or [(value.const, new)])]
        return Value(
            asked=asked, hidden=NONE.union(*(value.hidden for value in values)),
            path=lead.path if all(value.path == lead.path for value in full) else "",
            base=NONE.union(*(value.base for value in values)), step=steps.pop() if len(steps) == 1 else 0,
            uses=NONE.union(*(value.uses for value in values)),
            const=first if all(type(v.const) is type(first) and v.const == first for v in values) else NOTHING,
            cases=tuple(cases[:MANY]) if len(cases) <= MANY else (),
            parts=tables[0].parts if tables and same else None,
            oneof=() if same else tuple(one for value in tables for one in (value.oneof or (value,))),
            funcs=tuple(dict.fromkeys(func for value in values for func in value.funcs)),
            luck=any(value.luck for value in values) or any(LUCK in new.get("", NONE) for new in news),
            sort=next((value.sort for value in values if value.sort), ""), moving=any(value.moving for value in values),
            minus=all(value.minus for value in values), yes=shared(yes) if yes else {}, no=shared(no) if no else {},
            true=None if yes and no else bool(yes))

    def mixed(self, values: list) -> Value:
        """Something made from all of these, like a text or a position."""
        return Value(asked={path: 0 for value in values for path in value.asked},
                     hidden=NONE.union(*(value.hidden for value in values)),
                     uses=NONE.union(*(value.uses for value in values)),
                     moving=any(value.moving for value in values), luck=any(value.luck for value in values))

    # ---------------------------------------------------------------- looking something up

    def index(self, of: Value, key: Value) -> Value:
        value = self.found(of, key)
        return value.but(luck=True) if key.luck else value  # pets[random]

    def found(self, of: Value, key: Value) -> Value:
        self.sure(of)
        real = {path: frozenset({KNOWN}) for path in key.asked}
        path = place(of, key)
        if path.startswith("Enum."):
            return Value(path=path, const=path, sort="Enum")
        if of.asked:
            return Value(asked={place(Value(asked={one: 1}), key): 1 for one in of.asked}, yes=real)
        name = spot(key)
        tables = of.oneof or ((of,) if of.parts is not None else ())
        found = [table.parts[name] for table in tables if name in table.parts]
        if found:
            value = found[0] if len(found) == 1 else self.either([(self.facts, one) for one in found])
            if name in self.place.fields or of.path.rpartition(".")[2] in self.place.filled:  # different by now?
                value = value.but(const=NOTHING, moving=True)
            if value.parts is None and not value.funcs:
                return value.but(path=path, base=value.base | {path}, uses=value.uses | {path})
            return value if value.path else value.but(path=path)
        if isinstance(name, Key) and any(table.parts for table in tables):
            inside = [part for table in tables for part in table.parts.values()]
            asked = [part for part in inside if part.asked][:MANY]
            if asked:
                return self.either([(self.facts, part) for part in asked]).but(path=path, const=NOTHING, yes=real)
            return Value(path=path, base=frozenset({path}), uses=frozenset({path}), yes=real,
                         oneof=tuple(part for part in inside if part.parts is not None)[:MANY],
                         funcs=tuple(dict.fromkeys(func for part in inside for func in part.funcs))[:MANY],
                         moving=of.moving or of.path.rpartition(".")[2] in self.place.filled)
        here = frozenset({path})
        return Value(path=path, base=here, uses=here, moving=of.moving or bool(tables), yes=real)
