"""Reads the values in Luau code: sums, names, calls, tables and functions. luau.py reads the steps around them."""

from __future__ import annotations

from .reader import Node, Small
from .words import constant

BINDS = {"or": 1, "and": 2, "<": 3, ">": 3, "<=": 3, ">=": 3, "==": 3, "~=": 3, "..": 5, "+": 6, "-": 6, "*": 7, "/": 7,
         "//": 7, "%": 7, "^": 10}
CONSTANTS = {"nil": None, "true": True, "false": False}


def give_name(target, value: Node) -> None:
    """A function is known by the name it is first given."""
    if value.kind == "func" and not value.name:
        key = target.key if isinstance(target, Node) and target.kind == "index" else target
        name = key if isinstance(key, str) else getattr(key, "name", None) or getattr(key, "value", None)
        value.name = name if isinstance(name, str) else ""


class Terms(Small):
    def values(self) -> list:
        out = [self.value()]
        while self.take(","):
            out.append(self.value())
        return out

    def value(self, limit: int = 0) -> Node:
        line, sign = self.line, self.take("not", "-", "#")
        left = Node("only", line, op=sign, of=self.value(8)) if sign else self.simple()
        while self.near(*BINDS) and BINDS[self.words[self.at][1]] > limit:
            op = self.take(*BINDS)
            left = Node("op", line, op=op, left=left, right=self.value(9 if op == "^" else BINDS[op]))
        return left

    def simple(self) -> Node:
        kind, value, line = self.words[self.at]
        if kind in ("num", "str", "long"):
            self.at += 1
            one = Node("const", line, value=constant(kind, value))
        elif self.near(*CONSTANTS):
            one = Node("const", line, value=CONSTANTS[self.take(*CONSTANTS)])
        elif kind == "text":
            self.at += 1
            one = Node("text", line, said=value[0], parts=[type(self)(part, line).value() for part in value[1]])
        elif self.take("..."):
            one = Node("dots", line)
        elif self.near("{"):
            one = self.table()
        elif self.attribute():
            return self.simple()
        elif self.take("function"):
            one = self.function("", line)
        elif self.take("if"):
            return self.pick(line)
        else:
            one = self.chain()
        while self.take("::"):
            self.type()
        return one

    def pick(self, line: int) -> Node:
        test = self.value()
        self.need("then")
        yes, after = self.value(), self.line
        if self.take("elseif"):
            return Node("pick", line, test=test, yes=yes, no=self.pick(after))
        self.need("else")
        return Node("pick", line, test=test, yes=yes, no=self.value())

    def table(self) -> Node:
        line, items = self.line, []
        self.need("{")
        while not self.near("}"):
            key = None
            if self.take("["):
                key = self.value()
                self.need("]")
                self.need("=")
            elif self.words[self.at][0] == "name" and self.words[self.at + 1][:2] == ("op", "="):
                key = Node("const", self.line, value=self.name())
                self.need("=")
            value = self.value()
            give_name(key, value)
            items.append((key, value))
            if not self.take(",", ";"):
                break
        self.need("}")
        return Node("table", line, items=items)

    def function(self, name: str, line: int, method: bool = False) -> Node:
        self.generics()
        self.need("(")
        params = ["self"] if method else []
        while not self.near(")"):
            params.append(self.take("...") or self.name())
            if self.take(":"):
                self.type()
            if not self.take(","):
                break
        self.need(")")
        if self.take(":"):
            self.type()
        body = self.body()
        return Node("func", line, name=name, params=params, body=body, last=self.words[self.at - 1][2])

    def chain(self) -> Node:
        line = self.line
        if self.take("("):
            one = self.value()
            self.need(")")
        else:
            one = Node("name", line, name=self.name())
        while True:
            line = self.line
            if self.take("."):
                one = Node("index", line, of=one, key=Node("const", line, value=self.name()))
            elif self.take("["):
                one = Node("index", line, of=one, key=self.value())
                self.need("]")
            elif self.take(":"):
                to = Node("index", line, of=one, key=Node("const", line, value=self.name()))
                self.generics()
                one = Node("call", line, to=to, args=self.args(), method=True)
            elif self.near("(", "{") or self.words[self.at][0] in ("str", "long"):
                one = Node("call", line, to=one, args=self.args(), method=False)
            elif self.near("<") and self.words[self.at + 1][:2] == ("op", "<"):  # make<<number>>()
                self.generics()
            else:
                return one

    def args(self) -> list:
        kind, value, line = self.words[self.at]
        if kind in ("str", "long"):
            self.at += 1
            return [Node("const", line, value=constant(kind, value))]
        if self.near("{"):
            return [self.table()]
        self.need("(")
        out = [] if self.near(")") else self.values()
        self.need(")")
        return out
