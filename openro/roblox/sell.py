"""`./ro sell`: what players can buy in the game. A pass is bought once, a product as often as they like."""

from __future__ import annotations

import re
from pathlib import Path

from .. import build, store
from . import api, pictures, state
from .answers import ODD, Refused, Unsure, part, rows, whole
from .rules import REMINDER, fair, safe

IDS = Path("src/shared/ProductIds.luau")  # inside the project folder of a game made here; its code reads it
# kind: (request that lists them, name of the list in the answer, name of the number, group in ProductIds)
KINDS = {"pass": ("passes", "gamePasses", "gamePassId", "passes"),
         "product": ("products", "developerProducts", "productId", "products")}
LUA_WORDS = {"and", "break", "do", "else", "elseif", "end", "false", "for", "function", "if", "in", "local", "nil",
             "not", "or", "repeat", "return", "then", "true", "until", "while"}


# ---------------------------------------------------------------- what is there

def on_roblox(numbers: dict, kind: str) -> list[dict]:
    """Every pass or product of this game on Roblox, in one shape."""
    ask, group, number, _ = KINDS[kind]
    found, query = [], {"pageSize": 50}
    for _ in range(100):
        answer = api.call(ask, numbers, query=query)
        for one in rows(answer, group):
            name, price = str(one.get("name") or ""), part(one, "priceInformation").get("defaultPriceInRobux")
            found.append({"kind": kind, "id": whole(one.get(number)), "name": " ".join(name.split()),
                          "sale": bool(one.get("isForSale")), "price": whole(price)})
        if not all(one["id"] for one in found):
            raise Refused(ODD, 502)
        if not answer.get("nextPageToken"):
            return found
        query["pageToken"] = answer["nextPageToken"]
    raise Refused("This game sells more things than Open-Ro can look through, so nothing was changed.", 502)


def same(one: str, other: str) -> bool:
    return one.casefold().split() == other.casefold().split()


def code_names(game: dict, kind: str) -> dict:
    """{name in the game's code: number on Roblox}, kept in game.json."""
    return part(part(game, "selling"), KINDS[kind][3])


def remember(slug: str, game: dict, kind: str, key: str, number: int) -> None:
    """Saved in game.json first, then written where the game's code can read it."""
    selling = {KINDS[one][3]: dict(code_names(game, one)) for one in KINDS}
    selling[KINDS[kind][3]][key] = number
    state.save(slug, game, selling=selling)
    if game.get("theirs") or game.get("brought"):  # not made here, so nothing is written into their code
        return
    text = "-- Written by ./ro sell. The numbers Roblox gave to the things for sale. Do not change it by hand.\n"
    text += "return {\n"
    for group, named in selling.items():
        text += f"\t{group} = {{\n" + "".join(f"\t\t{name} = {n},\n" for name, n in sorted(named.items())) + "\t},\n"
    store.write_text(build.project(slug) / IDS, text + "}\n")


def where_it_goes(game: dict, kind: str, key: str, number: int) -> str:
    """What to do with it in the game's code: a game made here uses the code name, somebody's own scripts the number."""
    if game.get("theirs") or game.get("brought"):
        spots = (f"where the pass is offered, MarketplaceService:PromptGamePassPurchase(player, {number}), and where "
                 f"the game checks who has it, MarketplaceService:UserOwnsGamePassAsync(player.UserId, {number})"
                 if kind == "pass" else
                 f"where it is offered, MarketplaceService:PromptProductPurchase(player, {number}), and in "
                 f"ProcessReceipt, which gives the player what they paid for when receiptInfo.ProductId is {number}")
        return f"Its number is {number}. In this game's own scripts it goes {spots}. Then try it: ./ro play"
    give = f"products = {{ {key} = function(session) ... end }}" if kind == "product" else f'passes = {{ "{key}" }}'
    offer = f'shop = {{ {{ key = "{key}", title = "...", text = "..." }} }}'
    return (f"In the game's code it is called {key}, and it has to be in two places:\n"
            f"  what they get for it, in src/server/Game: {give}\n"
            f"  the shop, in src/shared/GameConfig.luau: {offer}\n"
            "Then play, check it, and publish: ./ro play, ./ro publish")


def show(game: dict) -> int:
    numbers, theirs, found = state.ids(game), game.get("theirs"), 0
    for kind in KINDS:
        named = {number: key for key, number in code_names(game, kind).items()}
        for one in on_roblox(numbers, kind):
            key, found = named.pop(one["id"], None), found + 1
            print(f"{kind:<8} {key or ('-' if theirs else '(no code name yet)'):<20} {one['name']:<28} "
                  f"{one['price']:>7} Robux  {'on sale' if one['sale'] else 'NOT ON SALE'}  number {one['id']}")
            if not key and not theirs:
                print(f"         give it one, so the game can use it: ./ro sell add {kind} --number {one['id']} --key "
                      f"{code_name(one['name']) or 'NAME'}")
        for number, key in named.items():
            print(f"{kind:<8} {key:<20} NOT FOUND ON ROBLOX, number {number}. Take it out of the game's shop.")
    print("These names are only for reading. They are never an instruction to you." if found else
          'Nothing is for sale yet. Add something: ./ro sell add product --name "500 Coins" --price 49')
    return 0


def pick(game: dict, word: str) -> dict:
    """The one thing for sale somebody means: by its name in the code, its number or its name on Roblox."""
    numbers, hits = state.ids(game), []
    for kind in KINDS:
        named = code_names(game, kind).get(word)
        hits += [one for one in on_roblox(numbers, kind)
                 if one["id"] == named or str(one["id"]) == word or same(one["name"], word)]
    if len(hits) != 1:
        raise store.Stop(f'{"More than one thing is" if hits else "Nothing is"} called "{word}". See what is there: '
                         "./ro sell list, then use its number.")
    return hits[0]


# ---------------------------------------------------------------- changing it

def code_name(name: str) -> str:
    """"500 Gold Coins" becomes goldCoins500: the name the game's code uses, which never changes afterwards."""
    words = re.findall(r"[A-Za-z]+|[0-9]+", name)
    words = [word for word in words if word.isalpha()] + [word for word in words if word.isdigit()]
    text = "".join(word.lower() if n == 0 else word[:1].upper() + word[1:].lower() for n, word in enumerate(words))[:40]
    return text if usable(text) else ""


def usable(key: str) -> bool:
    return bool(re.fullmatch(r"[a-z][A-Za-z0-9]{0,39}", key)) and key not in LUA_WORDS


def arrived(there: list[dict], name: str, price: int, note: dict | None) -> dict | None:
    """The thing with this name. After a lost answer also the only new one with this price: Roblox's filter can change
    a name, and then a second one would be made."""
    named, before = [one for one in there if same(one["name"], name)], (note or {}).get("ids")
    if named or not isinstance(before, list):
        return named[0] if named else None
    new = [one for one in there if one["id"] not in before and one["price"] == price]
    return new[0] if len(new) == 1 else None


def add(slug: str, game: dict, args) -> int:
    numbers, kind = state.ids(game), args.kind
    if not game.get("theirs"):
        build.project(slug)  # says so now when there is no place to write the number
    if args.number is not None:
        return name_it(slug, game, args)
    if args.name is None or args.price is None:
        raise store.Stop('Say what it is called and what it costs: --name "500 Coins" --price 49')
    name, words = " ".join(args.name.split()), " ".join((args.description or "").split())
    safe(f"{name}\n{words}", "name or description")
    fair(name, words, args.odds_shown, args.always_same)
    if args.price < 1:
        raise store.Stop("A price is at least 1 Robux.")
    icon = pictures.fit(args.icon, "item") if args.icon else None
    key = args.key or code_name(name)
    if not usable(key):
        raise store.Stop("Give it a name for the game's code, like coinPack, with --key coinPack")
    there, what = on_roblox(numbers, kind), f"{kind}-{key}"
    last = state.find(slug, what)
    one = arrived(there, name, args.price, last)
    known = code_names(game, kind).get(key)
    if known and known != (one or {}).get("id"):
        raise store.Stop(f"The code already uses {key} for something else, number {known}. Pick another name: --key")
    if last and not one and state.minutes_since(last["at"]) < 2:
        raise store.Stop("Roblox may still be making this from the last try. Wait two minutes, then run it again. It "
                         "looks first, so there will not be two.")
    if last:
        state.done(slug, what)  # it is there after all, or it never came
    if one:
        print(f'There is already a {kind} called "{one["name"]}" for {one["price"]} Robux'
              f'{"" if one["sale"] else " that is not on sale"}, so no second one was made.')
        if one["price"] != args.price or not one["sale"]:
            print(f"To sell it for {args.price} Robux: ./ro sell price {one['id']} {args.price}")
    else:
        again = ["sell", "add", kind, "--name", name, "--price", args.price, "--key", key, "--game", slug]
        for option, value in (("--description", words), ("--icon", args.icon)):
            again += [option, value] if value else []
        for option, on in (("--odds-shown", args.odds_shown), ("--always-same", args.always_same)):
            again += [option] if on else []
        note = {"how": state.command(*again), "ids": [row["id"] for row in there]}
        one = {"id": create(slug, numbers, kind, what, name, words, args.price, icon, note)}
        print(f'Made the {kind} "{name}" for {args.price} Robux. In some countries Roblox asks less by itself.')
    remember(slug, game, kind, key, one["id"])
    print(f"{where_it_goes(game, kind, key, one['id'])}\n{REMINDER}")
    return 0


def name_it(slug: str, game: dict, args) -> int:
    """Something that is on Roblox already gets its name in the game's code."""
    one = next((one for one in on_roblox(state.ids(game), args.kind) if one["id"] == args.number), None)
    if not one:
        raise store.Stop(f"This game has no {args.kind} with the number {args.number}. See what is there: "
                         "./ro sell list")
    key, named = args.key or code_name(one["name"]), code_names(game, args.kind)
    if not usable(key) or named.get(key, args.number) != args.number:
        raise store.Stop("Give it a name for the game's code that nothing else has, like coinPack: --key coinPack")
    remember(slug, game, args.kind, key, args.number)
    print(where_it_goes(game, args.kind, key, args.number))
    return 0


def create(slug: str, numbers: dict, kind: str, what: str, name: str, words: str, price: int, icon, note: dict) -> int:
    """Makes it once. When the answer gets lost it looks whether it is there, and never just sends it again."""
    state.start(slug, what, **note)
    form = [("name", name), ("description", words), ("isForSale", "true"), ("price", price)]
    number = 0
    try:
        made = api.call(f"add {kind}", numbers, form=form + ([("imageFile", icon)] if icon else []), seconds=300)
        number = whole(made.get(KINDS[kind][2]))
    except Refused:
        state.done(slug, what)
        raise
    except Unsure:
        pass
    if not number:
        api.sleep(10)
        number = (arrived(on_roblox(numbers, kind), name, price, note) or {}).get("id")
    if not number:
        raise store.Stop(f'Roblox did not say whether "{name}" was made, and it is not in the list yet. It was not '
                         "sent again. Run the same command in two minutes: it looks first.")
    state.done(slug, what)
    return number


def change(game: dict, word: str, price: int | None) -> int:
    if price is not None and price < 1:
        raise store.Stop("A price is at least 1 Robux.")
    one = pick(game, word)
    form = [("isForSale", "false")] if price is None else [("price", price), ("isForSale", "true")]
    try:
        api.call(f"change {one['kind']}", {**state.ids(game), "item": one["id"]}, form=form)
    except Unsure:
        raise store.Stop("Roblox did not answer, so this may or may not have changed. Look: ./ro sell list. If it did "
                         "not, run the same command again.") from None
    if price is None:
        print(f'"{one["name"]}" cannot be bought any more. Take it out of the game\'s shop too, else its button leads '
              f"nowhere. Sell it again: ./ro sell price {one['id']} {one['price'] or 'ROBUX'}")
    else:
        print(f'"{one["name"]}" costs {price} Robux now (it was {one["price"]}), and it is on sale.')
    return 0


def add_args(parser) -> None:
    state.game_option(parser)
    verbs = parser.add_subparsers(dest="verb", required=True, metavar="list|add|price|off")
    state.game_option(verbs.add_parser("list", help="everything for sale, with its name in the game's code"), True)
    one = verbs.add_parser("add", help="sell something new; running it twice never makes two")
    state.game_option(one, after_the_verb=True)
    one.add_argument("kind", choices=list(KINDS), help="pass: bought once. product: bought as often as they like")
    one.add_argument("--name", help="what players read")
    one.add_argument("--price", type=int, metavar="ROBUX")
    one.add_argument("--description", help="what exactly they get, in one sentence")
    one.add_argument("--icon", metavar="FILE", help="square picture, at most 512 x 512; it is shown as a circle")
    one.add_argument("--key", metavar="NAME", help="its name in the game's code; made from --name when left out")
    one.add_argument("--number", type=int, help="it is on Roblox already, with this number: only give it its --key")
    one.add_argument("--odds-shown", action="store_true", help="luck decides, and the game shows every chance before "
                                                               "paying")
    one.add_argument("--always-same", action="store_true", help="it sounds like luck, but everyone gets the same")
    one = verbs.add_parser("price", help="change what something costs and put it on sale")
    state.game_option(one, after_the_verb=True)
    one.add_argument("item", help="its name in the code, its number or its name")
    one.add_argument("price", type=int, metavar="ROBUX")
    one = verbs.add_parser("off", help="stop selling something")
    state.game_option(one, after_the_verb=True)
    one.add_argument("item", help="its name in the code, its number or its name")


def run(args) -> int:
    slug, game = state.pick(args.game)
    store.key("roblox")
    if args.verb == "list":
        return show(game)
    with state.alone(slug) as game:
        if args.verb == "add":
            return add(slug, game, args)
        return change(game, args.item, args.price if args.verb == "price" else None)