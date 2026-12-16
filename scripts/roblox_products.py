#!/usr/bin/env python3
"""A game's passes and developer products as one file, compared with Roblox and applied to it.

    roblox_products.py plan  products.json                 what would change; reads only
    roblox_products.py apply products.json --yes [--luau src/shared/ProductIds.luau]
    roblox_products.py scopes products.json [--key-file F] whether a key may do this

products.json:
    {"universeId": 123,
     "passes":   [{"key": "vip", "name": "VIP", "price": 199, "description": "...", "image": "art/vip.png"}],
     "products": [{"key": "coins", "name": "100 Coins", "price": 49}]}
`key` is the name the game's code uses. Optional per item: "forSale" (default true), "image" (sent when the
item is made, or again with --images), "regionalPricing".

--via browser (default) uses the owner's signed-in browser. --via key uses the universe's Open Cloud key, which
needs game-pass and developer-product read and write. Ids are kept in products.ids.json beside the file, so an
item is made once and may be renamed. Nothing is ever deleted: items only on Roblox are listed and left alone.
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

import roblox_cloud
import roblox_web

KINDS = {
    "passes": {"one": "pass", "scope": "game-pass", "path": "/game-passes/v1/universes/{universe}/game-passes",
               "list": "gamePasses", "id": "gamePassId", "update_image": "file"},
    "products": {"one": "product", "scope": "developer-product",
                 "path": "/developer-products/v2/universes/{universe}/developer-products",
                 "list": "developerProducts", "id": "productId", "update_image": "imageFile"},
}


def load(file: Path) -> dict:
    """The file's items, checked before anything is asked of Roblox."""
    data = json.loads(file.read_text())
    if not isinstance(data.get("universeId"), int) or data["universeId"] <= 0:
        raise SystemExit(f"roblox_products: {file} needs a universeId")
    problems = []
    for kind, spec in KINDS.items():
        keys, names = set(), set()
        for item in data.setdefault(kind, []):
            key, name = str(item.get("key") or ""), str(item.get("name") or "").strip()
            label = f"{spec['one']} {key or name or '?'}"
            if not key or not name:
                problems.append(f"{label}: needs key and name")
                continue
            if key in keys:
                problems.append(f"{label}: the key is used twice")
            if name.casefold() in names:
                problems.append(f"{label}: the name is used twice")
            keys.add(key)
            names.add(name.casefold())
            price = item.get("price")
            if price is not None and (type(price) is not int or price < 1):
                problems.append(f"{label}: price must be a whole number of Robux, 1 or more")
            if item.get("forSale", True) and price is None:
                problems.append(f"{label}: for sale with no price")
            if item.get("image") and not (file.parent / item["image"]).is_file():
                problems.append(f"{label}: no image at {item['image']}")
    if problems:
        raise SystemExit("roblox_products: " + "; ".join(problems))
    return data


def ids_file(file: Path) -> Path:
    return file.with_name(file.stem + ".ids.json")


def load_ids(file: Path, universe: int) -> dict:
    path = ids_file(file)
    ids = json.loads(path.read_text()) if path.is_file() else {}
    if ids and ids.get("universeId") != universe:
        raise SystemExit(f"roblox_products: {path.name} is for universe {ids.get('universeId')}, not {universe}")
    return {"universeId": universe, "passes": ids.get("passes", {}), "products": ids.get("products", {})}


def save(path: Path, text: str) -> None:
    partial = path.with_name(path.name + ".partial")
    partial.write_text(text)
    partial.replace(path)


def existing(client, universe: int, kind: str) -> dict:
    """{id: item} as Roblox has them now."""
    spec, found, token = KINDS[kind], {}, ""
    for _ in range(100):
        query = "?pageSize=50" + (f"&pageToken={token}" if token else "")
        page = client.request("GET", "apis", spec["path"].format(universe=universe) + "/creator" + query)
        for row in page.get(spec["list"]) or []:
            found[row[spec["id"]]] = {"name": row.get("name") or "", "description": row.get("description") or "",
                                      "forSale": bool(row.get("isForSale")),
                                      "price": (row.get("priceInformation") or {}).get("defaultPriceInRobux")}
        token = page.get("nextPageToken")
        if not token:
            return found
    raise SystemExit(f"roblox_products: Roblox kept returning pages of {kind}")


def plan(data: dict, ids: dict, live: dict) -> tuple[list, list]:
    """(changes, extras). A change is {kind, key, item, id or None, diff: {field: (old, new)}}."""
    changes, extras = [], []
    for kind, spec in KINDS.items():
        claimed = {ids[kind][i["key"]] for i in data[kind] if i["key"] in ids[kind]}
        for item in data[kind]:
            number = ids[kind].get(item["key"])
            if number is not None and number not in live[kind]:
                raise SystemExit(f"roblox_products: {spec['one']} {item['key']} is {number} in the ids file, "
                                 "but Roblox has no such item in this universe")
            if number is None:
                named = [n for n, row in live[kind].items()
                         if n not in claimed and row["name"].casefold() == item["name"].strip().casefold()]
                if len(named) > 1:
                    raise SystemExit(f"roblox_products: several {kind} on Roblox are called {item['name']!r}; "
                                     "put the right id in the ids file")
                number = named[0] if named else None
                if number is not None:
                    claimed.add(number)
            wanted = {"name": item["name"].strip(), "forSale": item.get("forSale", True)}
            if "description" in item:
                wanted["description"] = item["description"]
            if item.get("price") is not None:
                wanted["price"] = item["price"]
            old = live[kind].get(number, {})
            diff = {f: (old.get(f), v) for f, v in wanted.items() if number is None or old.get(f) != v}
            changes.append({"kind": kind, "key": item["key"], "item": item, "id": number, "diff": diff})
        extras += [(spec["one"], n, row["name"]) for n, row in live[kind].items() if n not in claimed]
    return changes, extras


def describe(change: dict) -> str:
    one, item = KINDS[change["kind"]]["one"], change["item"]
    if change["id"] is None:
        price = f"{item['price']} R$" if item.get("forSale", True) else "not for sale"
        return f"create {one} {change['key']} '{item['name']}' {price}"
    if not change["diff"]:
        return f"same   {one} {change['key']} ({change['id']})"
    what = ", ".join(f"{f} {old} -> {new}" for f, (old, new) in change["diff"].items())
    return f"update {one} {change['key']} ({change['id']}): {what}"


def send(client, universe: int, change: dict, folder: Path, images: bool):
    """Make or change one item; returns its id."""
    spec, item = KINDS[change["kind"]], change["item"]
    new = change["id"] is None
    names = {"forSale": "isForSale"}
    fields = {names.get(f, f): value for f, (_, value) in change["diff"].items()}
    if "regionalPricing" in item and (new or fields):
        fields["isRegionalPricingEnabled"] = bool(item["regionalPricing"])
    files = {}
    if item.get("image") and (new or images):
        files["imageFile" if new else spec["update_image"]] = folder / item["image"]
    path = spec["path"].format(universe=universe)
    if new:
        return client.request("POST", "apis", path, fields=fields, files=files)[spec["id"]]
    client.request("PATCH", "apis", f"{path}/{change['id']}", fields=fields, files=files)
    return change["id"]


def luau(ids: dict) -> str:
    def table(entries: dict) -> str:
        return "".join(f"\t\t[{json.dumps(key)}] = {number},\n" for key, number in sorted(entries.items()))

    return ("-- Written by scripts/roblox_products.py. Do not edit.\nreturn {\n"
            f"\tpasses = {{\n{table(ids['passes'])}\t}},\n\tproducts = {{\n{table(ids['products'])}\t}},\n}}\n")


def work(client, args, data: dict) -> int:
    universe = data["universeId"]
    ids = load_ids(args.file, universe)
    try:
        live = {kind: existing(client, universe, kind) for kind in KINDS}
    except roblox_web.Refused as error:
        if error.status in (401, 403):
            raise SystemExit(f"{error}\nReading needs game-pass:read and developer-product:read on universe "
                             f"{universe}. Check the key with `scopes`, or use --via browser.") from None
        raise
    changes, extras = plan(data, ids, live)
    todo = [c for c in changes if c["id"] is None or c["diff"] or (args.images and c["item"].get("image"))]
    for change in changes:
        print(describe(change))
    for one, number, name in extras:
        print(f"on Roblox only: {one} {number} '{name}' (left alone)")
    if args.mode == "plan":
        print(f"{len(todo)} to change; nothing was written")
        return 0
    for change in changes:  # adopted items get their id on record even when nothing else changes
        if change["id"] is not None:
            ids[change["kind"]][change["key"]] = change["id"]

    def record():
        save(ids_file(args.file), json.dumps(ids, indent=2) + "\n")
        if args.luau:
            args.luau.parent.mkdir(parents=True, exist_ok=True)
            save(args.luau, luau(ids))

    record()
    for change in todo:
        number = send(client, universe, change, args.file.parent, args.images)
        ids[change["kind"]][change["key"]] = number
        record()
        print(f"{'created' if change['id'] is None else 'updated'} {KINDS[change['kind']]['one']} "
              f"{change['key']}: {number}", flush=True)
        time.sleep(float(os.environ.get("ROBLOX_PRODUCTS_PAUSE", "0.5")))
    print(f"ids in {ids_file(args.file)}" if todo else "nothing to change")
    return 0


def report_scopes(universe: int, key_path: Path) -> int:
    found = roblox_web.scopes(key_path)
    missing = 0
    for spec in KINDS.values():
        for operation in ("read", "write"):
            has = roblox_web.has_scope(found, spec["scope"], operation, universe)
            missing += not has
            print(f"{spec['scope'] + ':' + operation:<26}{'yes' if has else 'missing'}")
    print(f"key file {key_path.name}, universe {universe}" + (": use --via browser, or make a key with these"
                                                            if missing else ": ready for --via key"))
    return 1 if missing else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode", choices=["plan", "apply", "scopes"])
    parser.add_argument("file", type=Path)
    # The --yes is asked for by the launch brief and playbook/rules/standing-rules.md (owner 2026-12-09:
    # "request approval before other publishing, Discord posts, spending or price changes.").
    parser.add_argument("--yes", action="store_true", help="the owner has approved these names and prices")
    parser.add_argument("--via", choices=["browser", "key"], default="browser")
    parser.add_argument("--key-file", type=Path, help="Open Cloud key file (default: the universe's)")
    parser.add_argument("--images", action="store_true", help="send images again for items that already exist")
    parser.add_argument("--luau", type=Path, help="write the ids as a Luau module")
    parser.add_argument("--cdp-url", default="http://127.0.0.1:9222")
    args = parser.parse_args()
    data = load(args.file)
    universe = data["universeId"]
    if args.mode == "scopes":
        return report_scopes(universe, args.key_file or roblox_cloud.key_file(universe))
    if args.mode == "apply" and not args.yes:
        args.mode, refused = "plan", True
    else:
        refused = False
    if args.via == "key":
        code = work(roblox_web.Key(universe, args.key_file), args, data)
    else:
        code = roblox_web.in_session(args.cdp_url, lambda client: work(client, args, data))
    if refused:
        print("apply creates and reprices things for real: run it again with --yes", file=sys.stderr)
        return 2
    return code


if __name__ == "__main__":
    sys.exit(main())
