"""Cuts Luau code into words. Spaces and comments are left out."""

from __future__ import annotations

import re

WORD = re.compile(r"""
 (?P<space>\s+|--\[(?P<c>=*)\[.*?\](?P=c)\]|--[^\n]*)
|(?P<long>\[(?P<s>=*)\[.*?\](?P=s)\])
|(?P<str>"(?:\\z\s*|\\.|[^"\\\n])*"|'(?:\\z\s*|\\.|[^'\\\n])*')
|(?P<num>0[xX][\da-fA-F_]+|0[bB][01_]+|(?:\d[\d_]*(?:\.[\d_]*)?|\.\d[\d_]*)(?:[eE][+-]?[\d_]+)?)
|(?P<name>[A-Za-z_]\w*)
|(?P<op>\.\.\.|\.\.=|//=|::|->|==|~=|<=|>=|\+=|-=|\*=|/=|%=|\^=|\.\.|//|[-+*/%^\#<>=(){}\[\];:,.?|&@`])
""", re.S | re.X)
OPEN = re.compile(r"--\[=*\[")
KEYWORDS = set("and break do else elseif end false for function if in local nil not or repeat return then true until "
               "while".split())


class Unreadable(Exception):
    """The code cannot be read from this line on."""

    def __init__(self, line: int, why: str):
        super().__init__(why)
        self.line = line


def words(code: str, at: int = 0, line: int = 1, inside: bool = False):
    """The words as (kind, value, line), and where it stopped. `inside` stops at the } that ends {value} in a `text`."""
    out, depth = [], 0
    while at < len(code):
        hit = WORD.match(code, at)
        if not hit:
            raise Unreadable(line, f"a stray {code[at]!r}")
        kind, value, at = hit.lastgroup, hit.group(), hit.end()
        if kind == "space" and hit["c"] is None and OPEN.match(value):
            raise Unreadable(line, "a comment that is never closed")
        if value == "`":
            begin = line
            text, at, line = _text(code, at, line)
            out.append(("text", text, begin))
            continue
        if inside and value in ("{", "}"):
            if value == "}" and not depth:
                return out, at, line
            depth += 1 if value == "{" else -1
        if kind != "space":
            out.append(("op" if value in KEYWORDS else kind, value, line))
        line += value.count("\n")
    if inside:
        raise Unreadable(line, "a ` that is never closed")
    return out, at, line


def _text(code: str, at: int, line: int):
    """What stands between two backticks: the plain letters, and the words of every {value} in it."""
    said, parts = "", []
    while at < len(code):
        if code[at] == "`":
            return (said, parts), at + 1, line
        if code[at] == "{":
            part, at, line = words(code, at + 1, line, inside=True)
            parts.append(part)
            said += "{}"
            continue
        step = 2 if code[at] == "\\" else 1
        said += code[at:at + step]
        line += code.count("\n", at, at + step)
        at += step
    raise Unreadable(line, "a ` that is never closed")


def constant(kind: str, value: str):
    if kind == "num":
        plain = value.replace("_", "")
        number = int(plain, 0) if plain[:2].lower() in ("0x", "0b") else float(plain)
        return int(number) if number == number // 1 and abs(number) < 1e300 else number
    if kind == "long":
        edge = value.index("[", 1) + 1
        return value[edge:-edge]
    return value[1:-1]
