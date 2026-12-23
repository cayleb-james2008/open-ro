"""Things that let strangers into the game or give away a key: code from outside, addresses, keys.

Keys are looked for in the text and not only in the code, because a key in a comment is just as public.
"""

from __future__ import annotations

import re

from .reader import walk
from .trees import called, constants, dotted, problem

HIDDEN = {
    "loadstring": "loadstring runs a text as code. Whoever gets to change that text runs what they want in your game.",
    "getfenv": "getfenv reaches into other code behind its back. Hidden back doors work like that.",
    "setfenv": "setfenv changes other code behind its back. Hidden back doors work like that.",
}
CALLS_OUT = {"GetAsync", "PostAsync", "RequestAsync"}
OURS = re.compile(r"^https://([\w-]+\.)*(roblox|rbxcdn)\.com(/|$)", re.I)
DISCORD = re.compile(r"^https?://([\w-]+\.)*discord(app)?\.com(/|$)", re.I)
BINS = re.compile(r"webhook|requestbin|pipedream|ngrok|pastebin|hastebin|^http://|^https?://\d+\.\d+", re.I)
SITE = "the site it came from"
# What it looks like, what it is, what somebody can do with it, and where to make a new one. It is never shown.
KEYS = [(re.compile(found), *rest) for found, *rest in (
    (r"discord(?:app)?\.com/api/(?:v\d+/)?webhooks/\d+/[\w-]{20,}|webhooks/\d{15,}/[\w-]{40,}",
     "The address of a Discord webhook", "write in your Discord",
     "Discord: channel settings, Integrations, Webhooks"),
    (r"_\|WARNING:-DO-NOT-SHARE-THIS",
     "A Roblox login cookie", "take over the Roblox account", "Roblox: log out of all other sessions"),
    (r"\b[MNO][A-Za-z\d_-]{23,27}\.[\w-]{6}\.[\w-]{27,45}\b",
     "The key of a Discord bot", "run your Discord bot", "Discord: Developer Portal, Bot, Reset Token"),
    (r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_\w{30,})",
     "A GitHub key", "change your files on GitHub", "GitHub: Settings, Developer settings"),
    (r"\bsk-(?:ant-|proj-)?[\w-]{24,}|\bAIza[\w-]{35}\b",
     "The key of an AI service", "spend your money there", SITE),
    (r"\b[A-Za-z0-9+/]{44,}ZXlK[A-Za-z0-9+/=]{100,}",
     "A Roblox key", "change your games", "create.roblox.com, API keys"),
    (r"\bAKIA[0-9A-Z]{16}\b|\bsk_live_\w{20,}|\bxox[baprs]-[\w-]{20,}|\b\d{8,10}:AA[\w-]{32,}",
     "A secret key", "use the service it belongs to", SITE),
    (r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
     "A private key", "pretend to be you", "the program that made it"),
    (r"(?i)\b(?:x-)?api[-_ ]?key\b\W{1,6}[A-Za-z0-9+/=_-]{32,}",
     "A secret key", "use the service it belongs to", SITE),
)]


def keys(place) -> list:
    out = []
    for file in place.files:
        for found, what, can, where in KEYS:
            hit = found.search(file.code)
            if hit:
                out.append(problem(file, file.code.count("\n", 0, hit.start()) + 1, 0, f"{what} is written here. "
                                   f"Everybody who gets to see it can {can}.", "delete it here and make a new one, "
                                   f"because this one may be known. {where}."))
    return out


def outside(place) -> list:
    out: list = []
    for file in place.live:
        names = constants(file)
        steps = [node for node in file.nodes if node.kind == "local"]
        own = {name for node in steps for name in node.names}
        own |= {name for node in file.nodes if node.kind == "func" for name in (node.name, *node.params)}
        http = {name for node in steps for name, value in zip(node.names, node.values)
                if dotted(value).endswith("HttpService")}
        secret = {name for node in steps for name, value in zip(node.names, node.values)
                  if called(value) == "GetSecret"}
        for node in file.nodes:
            if node.kind == "name" and node.name in HIDDEN and node.name not in own and not reads(node):
                out.append(problem(file, node.line, 1, HIDDEN[node.name], "take it out and write the code itself "
                                   "here, or put it in a module and require that."))
            if node.kind != "call" or not node.args:
                continue
            first, value = node.args[0], None
            if first.kind in ("const", "name"):
                value = first.value if first.kind == "const" else names.get(first.name)
            if called(node) == "require" and node.to.kind == "name" and type(value) in (int, float):
                out.append(problem(file, node.line, 0, "This loads code from somebody else out of Roblox, by its "
                                   "number. They can change it at any time, and then it does what they want in your "
                                   "game.", "take it out. Write what you need here, or put a copy of the module in the "
                                   "game."))
            if node.method and called(node) in CALLS_OUT:
                through = dotted(node.to.of)
                if through in http or through.endswith("HttpService"):
                    out.append(address(file, node, value, names, secret))
    return list({(one["file"], one["line"], one["say"]): one for one in out if one}.values())


def reads(node) -> bool:
    """getfenv().task is the same as task, and `if getfenv then` does nothing. Tests like to do that."""
    up = node.up
    if up.kind == "if" or up.kind == "pick" and up.test is node or up.kind == "op" and (
            up.op in ("==", "~=") or up.op == "and" and up.left is node):
        return True
    name = getattr(up.up.key, "value", None) if up.kind == "call" and not up.args and up.up.kind == "index" else None
    return isinstance(name, str) and name not in ("require", *HIDDEN)


def address(file, node, value, names: dict, secret: set) -> dict | None:
    """Where a call to the outside goes. Roblox itself is fine."""
    first = node.args[0]
    if any(called(one) == "GetSecret" or one.kind == "name" and one.name in secret for one in walk(first)):
        return problem(file, node.line, 5, "This talks to an address that is kept as a secret at Roblox, so the code "
                       "does not show who gets what.", "keep it only if you put that secret there yourself.",
                       must=False)
    if first.kind == "table":  # RequestAsync({ Url = ... })
        url = next((item for key, item in first.items if key is not None and getattr(key, "value", "") == "Url"), None)
        value = None if url is None else url.value if url.kind == "const" else names.get(getattr(url, "name", ""))
        first = url or first
    if value is None:  # something like BASE .. "/players": the first part says where it goes
        part = first
        while part.kind == "op" and part.op == "..":
            part = part.left
        value = names.get(part.name) if part.kind == "name" else getattr(part, "value", getattr(part, "said", None))
    if isinstance(value, str) and OURS.match(value):
        return None
    if not isinstance(value, str) or not value.lower().startswith("http"):
        return problem(file, node.line, 1, "This talks to an address outside Roblox that cannot be read here, so "
                       "nobody can tell who gets what.", "take it out. If the game really needs it, write the whole "
                       "address here, starting with https://")
    site = re.sub(r"^https?://([^/:?]+).*", r"\1", value)
    if DISCORD.match(value):
        return problem(file, node.line, 2, "Discord blocks what Roblox games send, so do not count on this arriving. "
                       "In Studio it seems to work.", "take it out. ./ro stats shows how the game is doing.")
    if BINS.search(value):
        return problem(file, node.line, 0, f"This talks to {site}, where anybody can be reading.",
                       "take it out. ./ro stats shows how the game is doing.")
    return problem(file, node.line, 5, f"This talks to {site}, which is not Roblox.", "keep it only if you know this "
                   "site and asked for it. Never send a player's name or number there.", must=False)


def check(place) -> list:
    return keys(place) + outside(place)
