"""Small questions about a piece of code: what is called here, what is around it, which name is it given to."""

from __future__ import annotations

import re

from .reader import Node


def link(tree: Node) -> list:
    """Everything in it, in reading order. Gives every piece an `up`: the piece it is in."""
    tree.up, out, waiting = None, [], [tree]
    while waiting:
        one = waiting.pop()
        out.append(one)
        inner, found = [part for name, part in vars(one).items() if name != "up"], []
        while inner:  # from the last to the first, so the first is on top
            part = inner.pop()
            if isinstance(part, Node):
                part.up = one
                found.append(part)
            elif isinstance(part, (list, tuple)):
                inner.extend(part)
        waiting.extend(found)
    return out


def called(node: Node) -> str:
    """The last name of what is called, or of a name: SetAsync, for store:SetAsync(key, value)."""
    to = node.to if node.kind == "call" else node
    if to.kind == "name":
        return to.name
    return to.key.value if to.kind == "index" and isinstance(getattr(to.key, "value", None), str) else ""


def dotted(node: Node) -> str:
    """The whole of it, when it is only names: game.Players.LocalPlayer."""
    if node.kind == "name":
        return node.name
    if node.kind == "index" and node.key.kind == "const":
        return f"{dotted(node.of)}.{node.key.value}"
    if node.kind == "call" and node.method and called(node) in ("GetService", "WaitForChild", "FindFirstChild"):
        name = node.args[0].value if node.args and node.args[0].kind == "const" else "?"
        return f"{dotted(node.to.of)}.{name}"
    return "?"


def around(node: Node, *kinds) -> Node | None:
    """The nearest piece of one of these kinds that it is in."""
    up = node.up
    while up is not None and up.kind not in kinds:
        up = up.up
    return up


def label(node: Node) -> str:
    """The name a value is given to: text, for { text = "Buy" } and for button.Text = "Buy"."""
    up = node.up
    while up is not None and up.kind in ("op", "pick", "only") and up.kind != "table":
        node, up = up, up.up
    if up is None:
        return ""
    if up.kind == "table":
        key = next((key for key, item in up.items if item is node), None)
        return str(key.value) if key is not None and key.kind == "const" else ""
    if up.kind == "assign":
        spot = next((number for number, one in enumerate(up.values) if one is node), None)
        return called(up.targets[spot]) if spot is not None and spot < len(up.targets) else ""
    if up.kind == "local":
        spot = next((number for number, one in enumerate(up.values) if one is node), None)
        return up.names[spot] if spot is not None and spot < len(up.names) else ""
    return ""


def constants(file) -> dict:
    """Names in this file that always stand for the same text or number."""
    out: dict = {}
    for node in file.nodes:
        if node.kind == "local":
            for name, value in zip(node.names, node.values):
                if value.kind == "const" and name not in file.changed:
                    out[name] = value.value
    return out


def entry(file, name: str) -> Node | None:
    """What a table in this file has under this name: the table in { passes = { "vip" } }."""
    for node in file.nodes:
        if node.kind == "table":
            for key, item in node.items:
                if key is not None and key.kind == "const" and key.value == name:
                    return item
        elif node.kind == "assign" and called(node.targets[0]) == name and node.values:
            return node.values[0]
    return None


def problem(file, line: int, rank: int, say: str, fix: str, must: bool = True) -> dict:
    """One line for the person. `rank` 0 costs players things right now, higher is less bad."""
    return {"file": getattr(file, "path", file), "line": line, "say": re.sub(r"\s+", " ", say), "fix": fix,
            "must": must, "rank": rank}
