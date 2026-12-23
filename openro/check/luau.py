"""Reads Luau code into a tree, so the checks can follow what it does instead of guessing from its text.

Types are read past and thrown away. Every piece is a Node: `kind` says what it is, `line` where it starts.

  steps    local(names, values)  assign(targets, op, values)  if(arms, other)  while(test, body)  repeat(body, test)
           for(names, values, body)  count(name, values, body)  do(body)  return(values)  break  continue
           and a call on its own
  values   const(value)  text(said, parts)  name(name)  index(of, key)  call(to, args, method)  table(items)  dots
           func(name, params, body, last)  op(op, left, right)  only(op, of)  pick(test, yes, no)
"""

from __future__ import annotations

from .reader import Node, walk  # noqa: F401  (walk is used by everyone who reads the tree)
from .terms import Terms, give_name
from .words import Unreadable, words

CHANGES = ("=", "+=", "-=", "*=", "/=", "//=", "%=", "^=", "..=")


def read(code: str) -> Node:
    """The whole file as one block. Raises Unreadable."""
    if code.startswith("#!"):
        code = "--" + code
    found, _, last = words(code.lstrip("\ufeff"))
    reader = Reader(found, last)
    top = Node("do", 1, body=reader.block())
    if reader.words[reader.at][0] != "eof":
        reader.need("the end of the file")
    return top


class Reader(Terms):
    def block(self, *ends) -> list:
        out = []
        while not self.near(*ends) and self.words[self.at][0] != "eof":
            if not self.take(";"):
                one = self.step()
                if one:
                    out.append(one)
                if one and one.kind in ("return", "break", "continue"):  # nothing may come after these
                    self.take(";")
                    break
        return out

    def body(self) -> list:
        out = self.block("end")
        self.need("end")
        return out

    def step(self):
        kind, value, line = self.words[self.at]
        after = self.words[self.at + 1]
        if kind == "op" and hasattr(self, "step_" + value):
            self.at += 1
            return getattr(self, "step_" + value)(line)
        if self.attribute():
            return self.step()
        if kind == "name" and value in ("type", "export") and (after[0] == "name" or after[1] == "function"):
            return self.type_step()
        if kind == "name" and value == "const" and (after[0] == "name" or after[1] == "function"):
            self.at += 1
            return self.step_local(line)
        if value == "continue" and after[0] not in ("str", "long", "text") and after[1] not in (*CHANGES, *"(.[:,{"):
            self.at += 1
            return Node("continue", line)
        targets = [self.chain()]
        while self.take(","):
            targets.append(self.chain())
        op = self.take(*CHANGES)
        if op:
            return self.named(Node("assign", line, targets=targets, op=op, values=self.values()), targets)
        if len(targets) > 1 or targets[0].kind != "call":
            raise Unreadable(line, "a value that nothing is done with")
        return targets[0]

    @staticmethod
    def named(step: Node, targets: list) -> Node:
        for target, value in zip(targets, step.values):
            give_name(target, value)
        return step

    def type_step(self) -> None:
        if self.name() == "export":
            self.name()
        if self.take("function"):
            self.function(self.name(), self.line)
            return
        self.name()
        self.generics()
        self.need("=")
        self.type()

    def step_local(self, line: int) -> Node:
        if self.take("function"):
            name = self.name()
            return Node("local", line, names=[name], values=[self.function(name, line)])
        names = self.names()
        return self.named(Node("local", line, names=names, values=self.values() if self.take("=") else []), names)

    def names(self) -> list:
        out = []
        while True:
            out.append(self.name())
            self.generics()
            if self.take(":"):
                self.type()
            if not self.take(","):
                return out

    def step_function(self, line: int) -> Node:
        target, joint = Node("name", line, name=self.name()), ""
        while joint != ":" and self.near(".", ":"):
            joint = self.take(".", ":")
            target = Node("index", line, of=target, key=Node("const", line, value=self.name()))
        func = self.function("", line, method=joint == ":")
        give_name(target, func)
        return Node("assign", line, targets=[target], op="=", values=[func])

    def step_if(self, line: int) -> Node:
        arms, other = [], None
        while True:
            test = self.value()
            self.need("then")
            arms.append((test, self.block("elseif", "else", "end")))
            if not self.take("elseif"):
                break
        if self.take("else"):
            other = self.block("end")
        self.need("end")
        return Node("if", line, arms=arms, other=other)

    def step_for(self, line: int) -> Node:
        names = self.names()
        counting = len(names) == 1 and self.take("=")
        if not counting:
            self.need("in")
        values = self.values()
        if counting and not 2 <= len(values) <= 3:
            raise Unreadable(line, "`for` needs a first and a last number, like for i = 1, 10")
        self.need("do")
        if counting:
            return Node("count", line, name=names[0], values=values, body=self.body())
        return Node("for", line, names=names, values=values, body=self.body())

    def step_while(self, line: int) -> Node:
        test = self.value()
        self.need("do")
        return Node("while", line, test=test, body=self.body())

    def step_repeat(self, line: int) -> Node:
        body = self.block("until")
        self.need("until")
        return Node("repeat", line, body=body, test=self.value())

    def step_do(self, line: int) -> Node:
        return Node("do", line, body=self.body())

    def step_return(self, line: int) -> Node:
        done = self.near("end", "else", "elseif", "until", ";") or self.words[self.at][0] == "eof"
        return Node("return", line, values=[] if done else self.values())

    def step_break(self, line: int) -> Node:
        return Node("break", line)
