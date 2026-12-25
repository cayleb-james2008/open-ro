"""Static checks for upcoming 2027 Roblox API deadlines so games do not break when Roblox enforces them.

Checks:
1. RejectCharacterDeletions (Jan 12, 2027): client calling :Destroy() on a player's Character or descendants.
2. GetProductInfoAsync (Jan 21, 2027): reading .ProductId from GetProductInfoAsync() return value (returns 0).
3. PlayerOwnsBundleAsync (Jan 15, 2027): client calling PlayerOwnsBundleAsync(otherPlayer, ...) for non-LocalPlayer.
"""

from __future__ import annotations

from .reader import walk
from .trees import called, dotted, problem


def _local_player_aliases(file) -> set[str]:
    aliases = {"LocalPlayer"}
    for _ in range(3):
        added = False
        for node in file.nodes:
            if node.kind == "local":
                for name, value in zip(node.names, node.values):
                    path = dotted(value)
                    if (path.endswith(".LocalPlayer") or path in aliases) and name not in aliases:
                        aliases.add(name)
                        added = True
        if not added:
            break
    return aliases


def _character_aliases(file) -> set[str]:
    aliases: set[str] = set()
    for _ in range(3):
        added = False
        for node in file.nodes:
            if node.kind == "local":
                for name, value in zip(node.names, node.values):
                    if name in aliases:
                        continue
                    if _is_character_expr(value, aliases):
                        aliases.add(name)
                        added = True
        if not added:
            break
    return aliases


def _is_character_expr(node, char_aliases: set[str]) -> bool:
    if node is None:
        return False
    if node.kind == "op" and node.op == "or":
        return _is_character_expr(node.left, char_aliases) or _is_character_expr(node.right, char_aliases)
    if node.kind == "call" and node.method and called(node) in ("FindFirstChild", "WaitForChild", "FindFirstChildOfClass", "FindFirstChildWhichIsA"):
        return _is_character_expr(node.to.of, char_aliases)
    if node.kind == "call" and node.method and called(node) == "Wait":
        return dotted(node.to.of).endswith(".CharacterAdded")
    path = dotted(node)
    if path == "?":
        return False
    parts = path.split(".")
    return "Character" in parts or parts[0] in char_aliases


def _is_product_info_call(node) -> bool:
    if node is None or node.kind != "call":
        return False
    return called(node) == "GetProductInfoAsync"


def _product_info_aliases(file) -> set[str]:
    aliases: set[str] = set()
    for node in file.nodes:
        if node.kind != "local":
            continue
        for index, (name, value) in enumerate(zip(node.names, node.values)):
            if _is_product_info_call(value):
                aliases.add(name)
            elif value.kind == "call" and called(value) == "pcall":
                # local ok, info = pcall(ms.GetProductInfoAsync, ms, id)
                if value.args and called(value.args[0]) == "GetProductInfoAsync":
                    if index == 1:
                        aliases.add(name)
                # local ok, info = pcall(function() return ms:GetProductInfoAsync(...) end)
                elif index == 1 and any(called(one) == "GetProductInfoAsync" for one in walk(value)):
                    aliases.add(name)
        # local ok, info = pcall(ms.GetProductInfoAsync, ms, id) where len(names) == 2 and len(values) == 1
        if len(node.names) == 2 and len(node.values) == 1:
            call = node.values[0]
            if call.kind == "call" and called(call) == "pcall":
                if any(called(one) == "GetProductInfoAsync" for one in walk(call)):
                    aliases.add(node.names[1])
    return aliases


def reject_character_deletions(place) -> list:
    out = []
    for file in place.on("client"):
        chars = _character_aliases(file)
        for node in file.nodes:
            if node.kind == "call" and node.method and called(node) == "Destroy":
                if _is_character_expr(node.to.of, chars):
                    out.append(problem(
                        file, node.line, 2,
                        "A client script calls :Destroy() on a player's Character or something inside it "
                        "(blocked by RejectCharacterDeletions starting Jan 12, 2027).",
                        "Reset or remove character parts on the server instead of calling :Destroy() on the client.",
                    ))
    return out


def product_info_id(place) -> list:
    out = []
    for file in place.live:
        infos = _product_info_aliases(file)
        for node in file.nodes:
            if node.kind == "index" and getattr(node.key, "kind", None) == "const" and node.key.value == "ProductId":
                if _is_product_info_call(node.of) or (node.of.kind == "name" and node.of.name in infos):
                    out.append(problem(
                        file, node.line, 2,
                        "Reading .ProductId from GetProductInfoAsync() returns 0 for assets and passes "
                        "starting Jan 21, 2027.",
                        "Keep the ID you passed into GetProductInfoAsync instead of reading .ProductId from the result.",
                    ))
    return out


def bundle_ownership_privacy(place) -> list:
    out = []
    for file in place.on("client"):
        local_players = _local_player_aliases(file)
        for node in file.nodes:
            if node.kind == "call" and node.method and called(node) == "PlayerOwnsBundleAsync" and node.args:
                first = node.args[0]
                path = dotted(first)
                is_local = (
                    (first.kind == "name" and first.name in local_players)
                    or path.endswith(".LocalPlayer")
                    or (path.split(".")[0] in local_players and len(path.split(".")) == 1)
                )
                if not is_local:
                    out.append(problem(
                        file, node.line, 2,
                        "A client script calls PlayerOwnsBundleAsync for a player other than LocalPlayer "
                        "(blocked by privacy enforcement starting Jan 15, 2027).",
                        "Check other players' bundle ownership on the server instead of on the client.",
                    ))
    return out


def check(place) -> list:
    return reject_character_deletions(place) + product_info_id(place) + bundle_ownership_privacy(place)
