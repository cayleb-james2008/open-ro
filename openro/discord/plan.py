"""The list of what a game's server should have: my-games/<game>/discord/server.json.

It starts as a copy of the server.json next to this file. The agent changes the words, the person never has to see it.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .. import store
from . import guard, ledger
from .words import decode, flat, texts

TEMPLATE = Path(__file__).with_name("server.json")
WHO = ("everyone", "read", "staff")
STOPS = {"words": 1, "spam": 3, "bad words": 4, "pings": 5}  # Discord's numbers for the kinds of filter
LISTS = {"swearing": 1, "sexual": 2, "slurs": 3}
DIGEST = ("ideas", "bugs", "help", "questions")
CHANNEL = re.compile(r"\{#([^}]+)\}")


def plain(name: str) -> str:
    """The name without pictures and lines around it, so an existing "Bugs" or a decorated one is found too."""
    name = str(name).strip().lstrip("#").lower()
    return re.sub(r"[^\w]+", "-", name).strip("-_") or name


def path(slug: str):
    return ledger.home(slug) / "server.json"


def load(slug: str, game: dict) -> dict:
    """The list, with the name the game has today."""
    here = path(slug)
    if not here.is_file():
        if ledger.state_of(slug)["cards"]:
            raise store.Stop(f"{here} is gone, but the server was built from it. Put it back. If that is not possible: "
                             f"copy {TEMPLATE} to that place, and put in the words that are on the server now. "
                             "Otherwise the words of the example would replace them.")
        store.write_text(here, TEMPLATE.read_text(encoding="utf-8"))
    name = json.dumps(game.get("name") or slug, ensure_ascii=False)[1:-1]
    try:
        plan = json.loads(decode(store.patiently(here.read_bytes)).replace("{game}", name))
        for channel in _channels(plan):
            channel["name"] = channel["name"].strip().lstrip("#").lower().replace(" ", "-")
        wrong = _wrong(plan)
    except (KeyError, TypeError, AttributeError) as problem:
        wrong = [f"a part is missing or has the wrong shape ({problem}). Compare it with {TEMPLATE}"]
    except ValueError as problem:
        wrong = [f"it cannot be read: {problem}"]
    if wrong:
        raise store.Stop(f"Fix {here} first:\n" + "\n".join(f"- {line}" for line in wrong))
    if not plan.get("ping_question"):
        plan["pings"] = []  # without the question nobody could pick them
    plan["play_link"] = _play_link(game)
    return plan


def _play_link(game: dict) -> str:
    """Only once the game is open to people. Before that the link would lead them nowhere."""
    is_open = (game.get("page") or {}).get("public") is True and str(game.get("placeId") or "").isdigit()
    return f"https://www.roblox.com/games/{game['placeId']}" if is_open else ""


def _channels(plan: dict) -> list:
    return [channel for group in plan["groups"] for channel in group["channels"]]


def who(group: dict, channel: dict) -> str:
    return channel.get("who") or group.get("who") or "everyone"


def text_of(card: dict) -> str:
    return card["text"] if isinstance(card["text"], str) else "\n".join(card["text"])


def _wrong(plan: dict) -> list:
    """Everything that is wrong with the list, so it can be fixed in one go."""
    names = [plain(channel["name"]) for channel in _channels(plan)]
    wrong = [f"there are two channels called {name}" for name in sorted(set(names)) if names.count(name) > 1]
    for group in plan["groups"]:
        if not 1 <= len(group["name"]) <= 100:
            wrong.append("every group needs a name of 100 letters at most")
        for channel in group["channels"]:
            if who(group, channel) not in WHO:
                wrong.append(f"#{channel['name']}: who has to be one of {', '.join(WHO)}")
            if channel.get("digest", "ideas") not in DIGEST:
                wrong.append(f"#{channel['name']}: digest has to be one of {', '.join(DIGEST)}")
            if not plain(channel["name"]) or len(channel["name"]) > 100 or len(channel.get("about", "")) > 1024:
                wrong.append(f"#{channel['name']}: the name or the text about it is too long or empty")
    for ping in plan["pings"]:
        if not 1 <= len(ping["name"]) <= 50 or len(ping.get("about", "")) > 100:
            wrong.append(f"ping {ping['name']}: 50 letters for the name, 100 for the text about it")
    for card in plan["cards"]:
        if plain(card["channel"]) not in names or len(text_of(card)) + len(card["title"]) > 3500:
            wrong.append(f"card {card['id']}: it needs a channel from this list and 3500 letters at most")
    starters, cheers = plan["starters"], plan["cheers"]
    for part in ("starters", "cheers"):
        if plain(plan[part]["channel"]) not in names:
            wrong.append(f"{part}: there is no channel #{plan[part]['channel']} in this list")
    if not isinstance(starters["before_launch"], list) or not isinstance(starters["questions"], list):
        wrong.append("starters: before_launch and questions are both a list of texts")
    for text in (*starters["before_launch"], *starters["questions"], cheers["visits"], cheers["likes"]):
        if not 1 <= len(text) <= 1900:
            wrong.append(f"a text under starters or cheers is empty or too long: {text[:40]}")
    for part, field in (("filters", "name"), ("cards", "id")):
        called = [row[field] for row in plan[part]]
        wrong += [f"two {part} have the same {field}: {one}" for one in sorted(set(called)) if called.count(one) > 1]
    for rule in plan["filters"]:
        wrong += [f"filter {rule['name']}: {line}" for line in _wrong_filter(rule)]
    if not all(isinstance(text, str) and len(text) > 2 for text in plan.get("danger") or []):
        wrong.append("danger: a list of words or short sentences, each with 3 letters or more")
    everything = texts({key: part for key, part in plan.items() if key != "read_me"})
    wrong += [f"there is no channel #{name} in this list, but a text links to it"
              for name in sorted({plain(hit) for text in everything for hit in CHANNEL.findall(text)} - set(names))]
    if any(guard.EVERYONE.search(flat(text)) for text in everything):
        wrong.append("@everyone and @here are never used. Take them out")
    return wrong


def _wrong_filter(rule: dict) -> list:
    kind, minutes = STOPS.get(rule["stops"]), rule.get("timeout_minutes", 0)
    words, patterns = rule.get("words", []) + rule.get("allow", []), rule.get("patterns", [])
    wrong = [f"\"{word}\" is longer than 60 letters" for word in words if len(word) > 60] \
        + [f"\"{one}\" is longer than 260 letters" for one in patterns if len(one) > 260]
    if not kind:
        wrong.append(f"stops has to be one of {', '.join(STOPS)}")
    if len(rule.get("say", "")) > 150 or len(patterns) > 10:
        wrong.append("say has 150 letters at most, and there are 10 patterns at most")
    if kind == STOPS["bad words"] and not set(rule["lists"]) <= set(LISTS):
        wrong.append(f"lists are {', '.join(LISTS)}")
    if rule.get("alert_only") and (kind != STOPS["words"] or minutes):
        wrong.append("alert_only is for words, and without a time-out")
    if minutes and (kind not in (1, 5) or not 0 < minutes <= 1440):
        wrong.append("only words and pings can time someone out, for 1440 minutes (a day) at most")
    return wrong


def fill(text: str, channels: dict, play: str = "", reads: bool = False) -> str:
    """Puts in the links. A line about something that is not there (yet) is left out, so nothing untrue is said."""
    lines = []
    for line in text.split("\n"):
        wanted = [plain(name) for name in CHANNEL.findall(line)]
        if "{play}" in line and not play or "{reads}" in line and not reads or not set(wanted) <= set(channels):
            continue
        line = CHANNEL.sub(lambda hit: f"<#{channels[plain(hit[1])]}>", line)
        lines.append(line.replace("{play}", play).replace("{reads}", ""))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
