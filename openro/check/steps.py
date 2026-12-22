"""The steps of a program: local, if, loops, return. A part of Flow. True means nothing behind this step runs."""

from __future__ import annotations

from .calls import at, titled
from .luau import Node, walk
from .values import LOW, NONE, Scope, Value, both, positive, truth
from .working import Key, place

SMALL = 12  # a table with no more things than this is gone through thing by thing


class Steps:
    def block(self, steps: list, scope: Scope) -> bool:
        for node in steps:
            self.count(node)
            if getattr(self, "do_" + node.kind)(node, scope):
                return True
        return False

    def do_local(self, node: Node, scope: Scope) -> None:
        values, rest = self.values(node.values, scope)
        for number, name in enumerate(node.names):
            scope.vars[name] = titled(at(values, number, rest), name)

    def do_assign(self, node: Node, scope: Scope) -> None:
        values, rest = self.values(node.values, scope)
        for number, target in enumerate(node.targets):
            self.store(target, node.op, at(values, number, rest), scope)

    def do_call(self, node: Node, scope: Scope) -> bool:
        self.dead = False
        self.call(node, scope)
        dead, self.dead = self.dead, False
        return dead

    def do_do(self, node: Node, scope: Scope) -> bool:
        return self.block(node.body, Scope(scope, born=next(self.numbers)))

    def do_if(self, node: Node, scope: Scope) -> bool:
        return self.arms(node.arms, node.other, scope)

    def arms(self, arms: list, other: list | None, scope: Scope) -> bool:
        (test, body), *more = arms
        value = self.value(test, scope)
        yes, no = self.sides(value)
        known = truth(value)

        def then():
            return self.block(body, Scope(scope, born=next(self.numbers)))

        def otherwise():
            if more:
                return self.arms(more, other, scope)
            return self.block(other or [], Scope(scope, born=next(self.numbers)))
        if known is not None:
            self.facts = both(self.facts, yes if known else no)
            return then() if known else otherwise()
        return self.fork([(yes, then), (no, otherwise)])

    def do_while(self, node: Node, scope: Scope) -> None:
        def body():
            self.facts = both(self.facts, self.sides(self.value(node.test, scope))[0])
            return self.block(node.body, Scope(scope, born=next(self.numbers)))
        self.loop(body, self.value(node.test, scope).asked)
        if not any(step.kind == "break" for step in walk(node.body)):
            self.facts = both(self.facts, self.sides(self.value(node.test, scope))[1])

    def do_repeat(self, node: Node, scope: Scope) -> bool:
        inner = Scope(scope, born=next(self.numbers))
        ended = self.once(lambda: self.block(node.body, inner))
        if not ended:
            self.facts = both(self.facts, self.sides(self.value(node.test, inner))[0])
        return ended

    def do_count(self, node: Node, scope: Scope) -> None:
        values = [self.value(value, scope) for value in node.values]
        first, last = values[0], values[1]
        if last.asked:
            if not any(step.kind in ("break", "return") for step in walk(node.body)):
                self.tell("repeat", last)
            turn = self.cut(last, frozenset({LOW}) if positive(first) else NONE)
        else:
            turn = Value(moving=first.moving or last.moving, uses=first.uses | last.uses)

        def body():
            inner = Scope(scope, born=next(self.numbers))
            inner.vars[node.name] = turn
            return self.block(node.body, inner)
        self.loop(body, turn.asked)

    def do_for(self, node: Node, scope: Scope) -> bool:
        values, rest = self.values(node.values, scope)
        over = values[1] if len(values) > 1 and values[0].path == "next" else at(values, 0, rest)

        def body(key, item):
            inner = Scope(scope, born=next(self.numbers))
            for number, name in enumerate(node.names):
                inner.vars[name] = at([key, item], number, Value(moving=True))
            return self.block(node.body, inner)
        if over.parts and len(over.parts) <= SMALL and over.path.rpartition(".")[2] not in self.place.filled:
            for key, item in list(over.parts.items()):
                key = key.value if isinstance(key, Key) else Value(const=key)
                if self.once(lambda key=key, item=item: body(key, item)):
                    return True
            return False
        some = Value(path="?")
        key = Value(asked={place(over, some): 1}) if over.asked else Value(path=f"{over.path}[]", moving=over.moving)
        item = self.index(over, some)
        every = not any(step.kind == "break" for step in walk(node.body))
        self.loop(lambda: body(key, item), {path + ".#": 1 for path in over.asked},
                  (*key.asked, *item.asked) if every else ())
        return False

    def do_return(self, node: Node, scope: Scope) -> bool:
        values, rest = self.values(node.values, scope)
        self.exits.append((*self.way(self.start), values, rest))
        return True

    def do_break(self, node: Node, scope: Scope) -> bool:
        self.leaves.append(self.way(self.inner))
        return True

    do_continue = do_break
