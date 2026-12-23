"""`run`: the daily pass. Finish what is missing, sum up, keep the chat alive, cheer, and say what needs a person."""

from __future__ import annotations

import datetime as dt
import json

from .. import store
from . import api, danger, digest, due, ledger, plan
from .build import ONLY_THIS, Build, carry_out
from .cards import own_copy
from .plan import fill
from .server import Server, sent_at

ROBLOX = "https://games.roblox.com/v1/"  # public numbers, no key needed and none is sent
DAY = dt.timedelta(days=1)
WAITS = (1, 3, 7)  # in days: after a question nobody answered, the next one takes longer
MILESTONES = [start * 10 ** zeros for zeros in range(2, 10) for start in (1, 5)]


def run(args) -> int:
    slug, game = store.pick(args.game)
    if ledger.says_paused(slug):
        return 0
    with danger.first() as urgent, ledger.only_one(slug):
        words = plan.load(slug, game)
        server = Server(slug, game)
        server.urgent = urgent
        code = carry_out(Build(server, words))
        for name, step in (("Digest", digest.daily), ("Chat", starter), ("Roblox", cheer)):
            try:
                line = step(server, words, game)
            except ONLY_THIS as no:  # the other steps can still be done
                code, line = 1, f"NOT DONE. {no}"
            if line:
                print(f"{name}: {line}")
        server.state["ran"] = ledger.clock().isoformat(timespec="seconds")
        server.save()
    for need in due.todo(slug, store.pick(slug)[1]):
        if need["who"] == "person":
            print(f"FOR THE PERSON: {need['do']}. {need['why']} {need['how']}")
    return code


def starter(server: Server, words: dict, game: dict) -> str:
    """One question for the chat, only when it has been quiet for a day, and less often when nobody answers."""
    if server.alarm:
        return "I post nothing today, because of what is at the top."
    memory, channel = server.state["starters"], server.find(words["starters"]["channel"])
    if (server.info.get("approximate_member_count") or 0) <= 2:
        return "nobody is here yet but the owner and the bot. TELL THE PERSON: invite some friends with " \
               + (server.link.get("invite") or "an invite link")
    if not channel or channel["type"] not in (0, 5):
        return ""
    rows, now = server.gate.get(f"channels/{channel['id']}/messages", limit=100), server.now
    people = [row["id"] for row in rows if not row["author"].get("bot") and row["type"] in (0, 19)]
    last_word = people[0] if people else rows[-1]["id"] if len(rows) == 100 else None
    if last_word and now - sent_at(last_word) < DAY:
        return "people talked in the last day, so I kept quiet."
    waiting = 0 if people and int(people[0]) > int(memory.get("last", 0)) else memory.get("unanswered", 0)
    if waiting >= len(WAITS):
        return "the last 3 questions got no answer, so I stopped asking. TELL THE PERSON: the server needs more " \
               "people. Share the invite link, and say hello there yourself."
    # In whole days, because no run starts at the same minute as the one before. By the clock, a run that is a second
    # early would wait another day.
    if waiting and round((now - sent_at(memory["last"])) / DAY) < WAITS[waiting]:
        return "quiet, but my last question is still waiting for an answer."
    used, play = memory.setdefault("used", []), words["play_link"]
    pool = "questions" if play else "before_launch"
    fresh = [line for line in words["starters"][pool] if line not in used and fill(line, server.ids, play)]
    if not fresh:
        return "every question was asked once. AGENT: write ten new ones, under starters and " \
               f"{pool} in {plan.path(server.slug)}."
    text = fill(fresh[0], server.ids, play)
    message = own_copy(server, channel["id"], {"content": text}) or server.gate.write(
        "POST", f"channels/{channel['id']}/messages", {"content": text}, ("starter",), "a question for the chat")["id"]
    memory.update(last=message, unanswered=waiting + 1, used=used + [fresh[0]])
    server.save()
    since = "it was quiet for a day" if last_word else "nobody has written here yet"
    return f"{since}, so I asked: \"{text}\" {server.url(channel['id'], message)}"


def cheer(server: Server, words: dict, game: dict) -> str:
    """A thank-you when the game passes a round number. The first look only remembers where it stands."""
    if server.alarm or not game.get("universeId") or (game.get("page") or {}).get("public") is False:
        return ""  # somebody may be in danger, or nobody can play it yet so there is nothing to count
    now, memory, said = numbers(game["universeId"]), server.state["numbers"], []
    if not now:
        return "the game's public numbers could not be read. I will look again next time."
    channel = server.find(words["cheers"]["channel"])
    for what, count in now.items():
        passed, before = max((step for step in MILESTONES if step <= count), default=0), memory.get(what)
        if before is not None and passed > before:
            if not channel:
                said.append(f"{passed:,} {what} is worth a cheer, but there is no #{words['cheers']['channel']}")
                continue  # so it can still come when the channel is back
            text = fill(words["cheers"][what].replace("{count}", f"{passed:,}"), server.ids)
            if not own_copy(server, channel["id"], {"content": text}):
                server.gate.write("POST", f"channels/{channel['id']}/messages", {"content": text}, ("cheer",),
                                  f"cheer for {passed:,} {what}")
            said.append(f"cheered for {passed:,} {what} in #{channel['name']}")
        memory[what] = max(passed, before or 0)
        server.save()
    return ", ".join([f"{now['visits']:,} visits, {now['likes']:,} likes", *said]) + "."


def numbers(universe) -> dict:
    """What Roblox shows everyone about this game. Empty when it could not be read."""
    found = {}
    for what, path, field in (("visits", "games", "visits"), ("likes", "games/votes", "upVotes")):
        try:
            status, _, raw = api.fetch("GET", f"{ROBLOX}{path}?universeIds={int(universe)}", {"User-Agent": "open-ro"})
            found[what] = int(json.loads(raw)["data"][0][field]) if status == 200 else None
        except (OSError, ValueError, KeyError, IndexError, TypeError):
            found[what] = None
    return {} if None in found.values() else found
