"""The fixed cards: welcome, rules, how to get help. New words in server.json change the card where it is."""

from __future__ import annotations

import hashlib
import json

from . import api, guard
from .ledger import ro
from .plan import fill, plain, text_of
from .words import texts

BLUE = 0x3B82F6


def look(b, card: dict) -> dict:
    """A card the way Discord wants it: one box with a title and text."""
    text = fill(text_of(card), b.ids, b.plan["play_link"], b.server.link.get("read_chat") is True)
    return {"flags": guard.CARD, "components": [
        {"type": 17, "accent_color": BLUE, "components": [{"type": 10, "content": f"## {card['title']}\n{text}"}]}]}


def place(b) -> None:
    for card in b.plan["cards"]:
        channel = b.ids.get(plain(card["channel"]))
        if not channel or card.get("needs_pings") and not b.state["pings"]:
            continue
        if b.server.channels[channel]["type"] == 15:
            b.notes.append(f"The card \"{card['title']}\" is not on the server: #{card['channel']} is a list of posts, "
                           "and a card cannot be in there. AGENT: give it another channel in server.json.")
            continue
        b.attempt(f"card {card['title']}", lambda card=card, channel=channel: _place(b, card, channel))


def _place(b, card: dict, channel: str) -> None:
    body, known = look(b, card), b.state["cards"].get(card["id"])
    words = f"card \"{card['title']}\" in #{card['channel']}"
    mark = hashlib.sha256(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()[:16]
    if b.preview and channel.startswith("preview-"):
        b.make(words, "POST", "", body)
        return
    if known and known["channel"] != channel:
        old_one(b, card["id"], known)
        known = None
    if known:
        there = f"channels/{channel}/messages/{known['message']}"
        try:
            if known["mark"] != mark:
                b.make(f"new words for {words}", "PATCH", there, body, ("card",))
            elif b.bring_back:
                b.gate.get(there)
        except api.Refused as no:
            if no.status != 404:
                raise
            if b.taken_away(f"The {words}", known):
                return
            known = None
    if not known:
        twin = own_copy(b.server, channel, body, 5)  # an earlier run may have posted it, and then been cut short
        message = twin or b.make(words, "POST", f"channels/{channel}/messages", body, ("card",))["id"]
        known = {"message": message}
    b.state["cards"][card["id"]] = {**known, "channel": channel, "mark": mark}
    b.save()


def old_one(b, name: str, known: dict) -> None:
    """A card this run puts somewhere else, or one of an earlier bot. Taking the old one away is a step of its own."""
    if known["channel"] in b.server.channels:
        take = ro(b.server.slug, f"moderate delete --message {b.server.url(known['channel'], known['message'])} "
                                 "--no-copy --reason \"This card was replaced\"")
        b.notes.append(f"The old card \"{name}\" is still there. AGENT: take it away with {take}")


def _said(message: dict) -> tuple:
    """The words, and which message they answer: the same short answer can be right for two questions."""
    return texts([message.get("content", ""), message.get("components", [])]), \
        (message.get("message_reference") or {}).get("message_id")


def own_copy(server, channel: str, body: dict, pages: int = 1) -> str | None:
    """The id of our own message with exactly these words, if it is among the newest (100 on a page)."""
    before: dict = {}
    for _ in range(pages):
        rows = server.gate.get(f"channels/{channel}/messages", limit=100, **before)
        for message in rows:
            if message["author"]["id"] == server.me["id"] and _said(message) == _said(body):
                return message["id"]
        if len(rows) < 100:
            break
        before = {"before": rows[-1]["id"]}
    return None
