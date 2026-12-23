"""The small steps of reading Luau: one word at a time, and past types, which these checks do not use."""

from __future__ import annotations

from .words import Unreadable

OPENING, CLOSING = ("(", "{", "["), (")", "}", "]")


class Node:
    """One piece of code. `kind` says what it is, `line` where it starts. luau.py lists the kinds and their parts."""

    worth = None  # what it is worth, once worked out, when that is always the same

    def __init__(self, kind: str, line: int, **parts):
        self.kind, self.line = kind, line
        self.__dict__.update(parts)


def walk(top):
    """The node and everything inside it, in reading order."""
    waiting = [top]
    while waiting:
        one = waiting.pop()
        if isinstance(one, Node):
            yield one
            waiting.extend(reversed([part for name, part in vars(one).items() if name != "up"]))
        elif isinstance(one, (list, tuple)):
            waiting.extend(reversed(one))


class Small:
    def __init__(self, found: list, last: int):
        self.words, self.at = [*found, ("eof", "", last), ("eof", "", last)], 0

    @property
    def line(self) -> int:
        return self.words[self.at][2]

    def near(self, *values) -> bool:
        kind, value, _ = self.words[self.at]
        return kind == "op" and value in values

    def take(self, *values) -> str:
        if not self.near(*values):
            return ""
        self.at += 1
        return self.words[self.at - 1][1]

    def need(self, value: str) -> None:
        if not self.take(value):
            kind, found, line = self.words[self.at]
            raise Unreadable(line, f"`{value}` is missing" + ("" if kind == "eof" else f" before `{str(found)[:40]}`"))

    def name(self) -> str:
        kind, value, line = self.words[self.at]
        if kind != "name":
            raise Unreadable(line, f"a name is missing before `{str(value)[:40]}`")
        self.at += 1
        return value

    def skip(self, opening: tuple = OPENING, closing: tuple = CLOSING) -> None:
        """Past everything up to the bracket that closes the one we are at."""
        depth, line = 0, self.line
        while True:
            if opening == ("<",) and self.near(*OPENING):
                self.skip()
                continue
            if opening == ("<",) and self.near(">="):  # local x: List<number>= {}
                self.words[self.at:self.at + 1] = [("op", ">", self.line), ("op", "=", self.line)]
            depth += 1 if self.near(*opening) else -1 if self.near(*closing) else 0
            if self.words[self.at][0] == "eof":
                raise Unreadable(line, "a bracket is never closed")
            self.at += 1
            if not depth:
                return

    def generics(self) -> None:
        if self.near("<"):
            self.skip(("<",), (">",))

    def attribute(self) -> bool:
        """@native, @[deprecated]"""
        if not self.take("@"):
            return False
        self.skip() if self.near("[") else self.name()
        return True

    def type(self) -> None:
        self.take("|", "&")
        while True:
            self.take("...")
            self.generics()
            if self.near("(", "{"):
                self.skip()
            else:
                word = self.words[self.at][1]
                self.at += 1
                while self.take("."):
                    self.name()
                self.generics()
                if word == "typeof" and self.near("("):
                    self.skip()
                self.take("...")
            while self.take("?"):
                pass
            if not self.take("->", "|", "&"):
                return
