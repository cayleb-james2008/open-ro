"""One announcement or answer, or one step to keep the chat clean. Never more than one at a time."""

from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

from .. import rounds, store
from . import api, ledger
from .cards import own_copy
from .ledger import ro
from .plan import plain
from .server import Server
from .words import decode, one_line

LINK = re.compile(r"https://(?:ptb\.|canary\.)?discord(?:app)?\.com/channels/(\d+)/(\d+)/(\d+)/?")
PICTURES = ((b"\x89PNG\r\n\x1a\n", "png"), (b"\xff\xd8\xff", "jpeg"), (b"GIF8", "gif"), (b"RIFF", "webp"))
BIGGEST = 10 * 1024 * 1024
KEPT = ("content", "attachments", "embeds", "components", "sticker_items", "poll")  # what somebody put in a message
NOT_YET = ("NOT DELETED YET: Discord does not show the bot what is in this message, so no copy can be kept. TELL THE "
           "PERSON: if this can matter later, for a report or for a parent, take a picture of it first. Then run the "
           "same command again with --no-copy")


def _read(path: str) -> bytes:
    file = Path(path).expanduser()
    if store.private_home().resolve() in file.resolve().parents:
        raise store.Stop("REFUSED: that folder holds the keys. Nothing from it is ever posted.")
    if rounds.running_inside() and store.games_home().resolve() not in file.resolve().parents:
        raise store.Stop("REFUSED: a daily round only posts files from the my-games folder. Put the words there.")
    try:
        return store.patiently(file.read_bytes)
    except OSError as problem:
        raise store.Stop(f"{path} could not be read ({type(problem).__name__}).") from None


def _text(path: str) -> str:
    try:
        text = decode(_read(path)).strip()
    except UnicodeDecodeError:
        raise store.Stop(f"{path} is not normal text. Save it as UTF-8, then try again.") from None
    if not text:
        raise store.Stop(f"{path} is empty, so there is nothing to post.")
    return text.replace("\r\n", "\n")


def _picture(path: str) -> tuple:
    data = _read(path)
    kind = next((name for start, name in PICTURES if data.startswith(start)), None)
    if not kind or kind == "webp" and data[8:12] != b"WEBP" or len(data) > BIGGEST:
        raise store.Stop(f"{path} has to be a PNG, JPEG, GIF or WebP picture of 10 MB at most.")
    return kind, data


def _find(server: Server, link: str, channel: str | None) -> tuple:
    """Where a message is. By its link (right-click it, Copy Message Link), or its number together with --channel."""
    number, found = link.strip(), LINK.fullmatch(link.strip())
    if found and found[1] != server.guild:
        raise store.Stop("That message is in another server. Open-Ro only looks after its own.")
    if found:
        spot, number = found[2], found[3]
    elif number.isdigit() and channel:
        row = _channel(server, channel, (0, 5, 15))
        spot = number if row["type"] == 15 else row["id"]  # in a forum every post is a channel with its own number
    else:
        raise store.Stop("Give the link of the message, or its number together with --channel NAME.")
    if spot not in server.channels:
        server.gate.get(f"channels/{spot}")  # a thread: ask Discord if it is ours
    return spot, number


def _channel(server: Server, name: str, kinds=(0, 5)) -> dict:
    """By its name. Two channels can have the same one, so its number works as well."""
    rows = [server.channels[name]] if name in server.channels else server.named(name, kinds)
    if len(rows) > 1:
        raise store.Stop(f"There are {len(rows)} channels called #{plain(name)}. Look which one is meant, then use its "
                         "number: " + ", ".join(f"{row['id']} (#{one_line(row['name'])})" for row in rows))
    if not rows or rows[0]["type"] not in kinds:
        names = sorted(one_line(row["name"]) for row in server.channels.values() if row["type"] in kinds)
        raise store.Stop(f"There is no channel #{plain(name)} to write in. There is: {', '.join(names)}.")
    return rows[0]


def post(args) -> int:
    slug, game = store.pick(args.game)
    text, picture = _text(args.text_file), _picture(args.image) if args.image else None
    with ledger.only_one(slug):
        server, body, role = Server(slug, game), {}, ""
        if args.reply:
            spot, number = _find(server, args.reply, args.channel)
            body = {"message_reference": {"message_id": number}} if spot != number else {}
        else:
            spot = _channel(server, args.channel)["id"]
        if args.ping:
            roles = {plain(name): role for name, role in server.state["roles"].items()}
            role = roles.get(plain(args.ping), "")
            if not role:
                raise store.Stop(f"There is no ping called {args.ping}. There is: {', '.join(server.state['roles'])}.")
            text += f"\n<@&{role}>"
        body["content"] = text
        there = own_copy(server, spot, body)
        if there:
            raise store.Stop(f"NOT POSTED: exactly this is already in #{plain(args.channel)}: "
                             f"{server.url(spot, there)}")
        message = server.gate.write("POST", f"channels/{spot}/messages", body, ("post", "ping") if role else ("post",),
                                    f"post in #{plain(args.channel)}", ping=role, image=picture)
    print(f"POSTED in #{plain(args.channel)}: {server.url(spot, message['id'])}")
    if role and role not in server.state["pings"].values():
        print("Nobody got the ping: members cannot pick it yet. What is missing for that: " + ro(slug, "start"))
    return 0


def moderate(args) -> int:
    slug, game = store.pick(args.game)
    with ledger.only_one(slug):
        server = Server(slug, game)
        return _delete(server, args) if args.action == "delete" else _timeout(server, args)


def _delete(server: Server, args) -> int:
    ledger.stop_if_paused(server.slug)
    spot, number = _find(server, args.message, args.channel)
    message, copy = server.gate.get(f"channels/{spot}/messages/{number}"), ledger.home(server.slug) / "removed.jsonl"
    author, words = message["author"], {part: message[part] for part in KEPT if message.get(part)}
    if not words and not args.no_copy:
        raise store.Stop(NOT_YET)
    api.refuse_keys(args.reason)
    store.append_line(copy, {"at": store.now(), "why": args.reason, "channel": spot, "message": number,
                             "author": author["id"], **api.hide_keys(words)})
    try:
        server.gate.write("DELETE", f"channels/{spot}/messages/{number}", None, ("delete",), "delete one message",
                          reason=args.reason)
    except store.Stop:
        store.append_line(copy, {"message": number, "result": "not removed, or not certain"})
        raise
    print("DELETED one message. That cannot be undone. " + (f"A copy is in {copy}" if words else "No copy was kept."))
    if spot == number:
        print("It started a post in a list of posts. Its title is still there, and only a person can delete the post.")
    if not author.get("bot"):
        print("Should this person be quiet for a while as well? "
              + ro(server.slug, f"moderate timeout --member {author['id']} --minutes 10 --reason \"WHY\""))
    return 0


def _timeout(server: Server, args) -> int:
    if not 0 <= args.minutes <= 7 * 24 * 60:
        raise store.Stop("A time-out is between 1 and 10080 minutes (a week). 0 ends one.")
    member = args.member
    if args.message:
        spot, number = _find(server, args.message, args.channel)
        author = server.gate.get(f"channels/{spot}/messages/{number}")["author"]
        if author.get("bot"):
            raise store.Stop("That was written by a bot. Only people can be timed out.")
        member = author["id"]
    if not member or not member.isdigit():
        raise store.Stop("Say who: --message with the link of what they wrote, or --member with their number.")
    end = (server.now + dt.timedelta(minutes=args.minutes)).isoformat(timespec="seconds") if args.minutes else None
    server.gate.write("PATCH", f"guilds/{server.guild}/members/{member}", {"communication_disabled_until": end},
                      ("timeout",), f"time-out of {args.minutes} minutes" if end else "end a time-out",
                      reason=args.reason)
    print(f"TIMED OUT for {args.minutes} minutes. End it sooner with --minutes 0." if end else "The time-out is over.")
    return 0
