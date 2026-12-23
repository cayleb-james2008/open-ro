"""What people pay for has to arrive, once, and has to be allowed: receipts, products, passes and luck."""

from __future__ import annotations

import re

from .luau import walk
from .story import GIVES, kept, last, money
from .trees import called, entry, problem
from .values import ENOUGH, NONE, SAVED, TRUST, both

GRANTED = "PurchaseGranted"
ODDS = re.compile(r"\b(odds?|chances?|percent\w*|probabilit\w*)\b|\d ?%|\} ?%", re.I)
BOX = re.compile(r"pack|crate|egg|box|chest|case|capsule|spin|roll|wheel|ticket|gacha|loot", re.I)


def receipts(place, told: list) -> list:
    """Roblox never asks again after PurchaseGranted, so what they bought has to be saved by then."""
    out: list = []
    mine = [(story, func) for story, _, func in told if story.kind == "receipt"
            and not (place.has_core and func.file.owner == "game")]  # there it may not be at all, see saves.py
    for story, func in mine:
        answer = story.answer
        for const, facts in answer.cases or ((answer.const, {}),):
            sure = both(story.sure, facts)
            again = any("PurchaseId" in path and ENOUGH in marks for path, marks in sure.items())  # given before
            if not str(const).endswith(GRANTED) or again or sure.get("", NONE) & {SAVED, TRUST}:
                continue
            lines = [node.line for node in walk(func.node.body) if node.kind == "return" and any(
                called(one) == GRANTED or one.kind == "name" and one.name.isupper() for one in walk(node.values)
                if one.kind in ("name", "index"))]
            out.append(problem(func.file, max(lines, default=func.node.line), 0, "This tells Roblox that everything "
                               "went well before what they bought is saved. If the save fails, they paid and have "
                               "nothing, and Roblox never asks again.", "save first, inside pcall, and return "
                               "PurchaseGranted only when that worked. Otherwise return NotProcessedYet: Roblox tries "
                               "again later."))
            break
    files = [func.file.path for _, func in mine]
    if len(mine) > 1 and not place.has_core:
        out.append(problem(mine[-1][1].file, mine[-1][1].node.line, 0, "ProcessReceipt is set twice (also in "
                           f"{files[0]}). Roblox keeps only the last one, so some of what people buy never arrives.",
                           "keep one, and let it look up what each product gives."))
    return out


def windows(told: list) -> list:
    """The window where they buy tells the game that it closed. That is not a payment."""
    out = []
    for story, _, func in told:
        if story.name == "PromptProductPurchaseFinished" and "LocalPlayer" not in func.file.code:
            paid = (func.node.params + [""] * 3)[2]  # whether they bought it
            looks = any(node.kind == "name" and node.name == paid for node in walk(func.node.body))
            gift = next((one for one in story.events if (one.what in ("gain", "insert") or one.value.const is True)
                         and (kept(one.path) or money(one.path))
                         and (not looks or ENOUGH in one.facts.get(paid, NONE))), None)
            if gift:
                out.append(problem(gift.where[0], gift.where[1], 0, "This gives what they bought as soon as the "
                                   "window to buy closes. A cheater can fake that without paying.",
                                   "take it out and give it in products in src/server/Game, or in ProcessReceipt."))
    return out


def spent(story, bought: set) -> str:
    """What this takes away, of the things people can get with Robux."""
    return next((last(one.path) for one in story.events if last(one.path) in bought and (
        one.what in ("take", "remove") or one.what == "set" and one.value.const is None)), "")


def for_robux(told: list) -> set:
    """What people can get with Robux: the money itself, and the packs and eggs which that money buys."""
    money_ = {last(one.path) for story, _, _ in told if story.kind in ("products", "receipt")
              for one in story.events if one.what in ("gain", "set") and kept(one.path)}
    return money_ | {last(one.path) for story, _, _ in told if spent(story, money_)
                     for one in story.events if one.what in GIVES and kept(one.path) and BOX.search(last(one.path))}


def chances(place, flow, told: list) -> list:
    """Things for Robux that luck decides: the chances should be shown, and not everybody may buy them.

    A hint and no more. Roblox asks for it since 2019 and announced in May 2026 to act on it, but we found no game that
    was taken offline for it.
    """
    out: list = []
    own = [file for file in place.live if file.owner != "core"]
    asks_law = any(word in file.code for file in own if file.side != "client"
                   for word in ("noLuck", "ArePaidRandomItemsRestricted"))
    shows = any(ODDS.search(str(getattr(node, "value", getattr(node, "said", getattr(node, "name", ""))) or ""))
                for file in own if file.side in ("client", "shared") for node in file.nodes
                if node.kind in ("const", "text", "name"))
    hidden = {name for name, offer in offers(flow).items() if (offer.parts or {}).get("random")}
    bought = for_robux(told)
    for story, _, func in told:
        paid = spent(story, bought)
        if not paid and story.kind not in ("products", "receipt") or not any(
                one.luck and one.what in GIVES and kept(one.path) for one in story.events):
            continue
        price = f"{paid}, and people can buy {paid} with Robux" if paid else "Robux"
        name = f'"{story.name}"' if story.kind in ("requests", "products") else "This"
        lacks = []
        if not shows:
            lacks.append(("never says how big the chances are",
                          'show the chance of each thing before they pay, like "Common 70%, Rare 25%"'))
        if not asks_law and not (story.kind == "products" and story.name in hidden):
            lacks.append(("does not look whether they may buy that in their country",
                          f'write random = true next to key = "{story.name}" in GameConfig.shop, and the shop hides it '
                          "from who may not" if story.kind == "products" else
                          'start with: if session.noLuck ~= false then return false, "noLuck" end' if place.has_core
                          else "stop when PolicyService:GetPolicyInfoForPlayerAsync says ArePaidRandomItemsRestricted"))
        if lacks:
            out.append(problem(func.file, func.node.line, 7, f"{name} gives something decided by luck for {price}. The "
                               f"game {' and '.join(why for why, _ in lacks)}. Roblox asks for "
                               f"{'both' if len(lacks) > 1 else 'that'}.",
                               ". And ".join(fix for _, fix in lacks) + ".", must=False))
    return out


# ---------------------------------------------------------------- the names of what is for sale

def of_file(flow, ending: str):
    """What a file of the game gives to require()."""
    return next((value for path, value in flow.modules.items() if path.lower().endswith(ending.lower())), None)


def names(value, group: str) -> list:
    """The names in { products = { coinPack = ... } } or { passes = { "vip" } }."""
    part = ((value.parts or {}).get(group) if value else None)
    return [item.const if isinstance(key, int) else key for key, item in ((part.parts if part else None) or {}).items()
            if isinstance(item.const if isinstance(key, int) else key, str)]


def offers(flow) -> dict:
    shop = ((of_file(flow, "GameConfig.luau") or flow.nothing).parts or {}).get("shop")
    rows = (shop.parts or {}).values() if shop else ()
    return {row.parts["key"].const: row for row in rows
            if row.parts and isinstance(row.parts.get("key", flow.nothing).const, str)}


def for_sale(place, flow) -> list:
    """Compares what the game gives, what the shop offers and what Roblox has a number for."""
    rules, ids = of_file(flow, "server/Game/init.luau"), of_file(flow, "ProductIds.luau")
    main = next((file for file in place.live if file.path.endswith("server/Game/init.luau")), None)
    if not (place.has_core and rules and rules.parts and ids and main):
        return []
    out: list = []
    code = "\n".join(file.code for file in place.live
                     if file.owner != "core" and not file.path.endswith("ProductIds.luau"))
    config = next((file for file in place.live if file.path.endswith("GameConfig.luau")), main)
    given, passes = names(rules, "products"), names(rules, "passes")

    def line(group: str, name: str) -> int:
        table = entry(main, group)
        for key, item in table.items if table and table.kind == "table" else ():
            if name in (getattr(key, "value", None), getattr(item, "value", None)):
                return item.line
        return table.line if table else 1
    for name in names(ids, "products"):
        if name not in given:
            out.append(problem(main, line("products", name), 0, f'People can buy "{name}", but the game does not say '
                               'what they get for it. They pay and get nothing.', f"add it to products: {name} = "
                               "function(session) session.save.coins += 500 end"))
    for name in names(ids, "passes"):
        if name not in passes and not re.search(rf"\b{re.escape(name)}\b", code):
            out.append(problem(main, line("passes", name), 0, f'People can buy the pass "{name}", but nothing in the '
                               'game uses it. They pay and get nothing.', f'add "{name}" to passes, and check '
                               f'session.passes.{name} where it makes a difference.'))
    for name in offers(flow):
        if name not in given and name not in passes:
            spot = next((node.line for node in config.nodes if node.kind == "const" and node.value == name), 1)
            out.append(problem(config, spot, 1, f'The shop offers "{name}", but src/server/Game has no product or pass '
                               'with that name.', "use the same name in both, or take it out of the shop."))
    for group, kind, all_ in (("products", "product", given), ("passes", "pass", passes)):
        for name in all_:
            if name not in names(ids, group):
                out.append(problem(main, line(group, name), 9, f'"{name}" has no number at Roblox yet, so nobody can '
                                   'buy it and it stays hidden.', f'when the game is online: ./ro sell add {kind} '
                                   f'--key {name} --name "..." --price 99', must=False))
    return out


def check(place, flow, told: list) -> list:
    return receipts(place, told) + windows(told) + chances(place, flow, told) + for_sale(place, flow)
