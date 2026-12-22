"""`./ro me`: what the person told you once, so nobody has to ask again. Kept in my-games/me.json."""

from __future__ import annotations

import re

from . import limits, store

AGES = {
    "under-13": "Roblox only. No Discord, no ads and no TikTok: those need an older account. Friends join by invitation.",
    "13-15": "Discord is fine in most countries (some want 16), but Roblox takes no Discord link from them. TikTok shows "
             "their videos to nobody new, so use YouTube Shorts. Anything with money needs a grown-up.",
    "16-17": "Discord and TikTok are fine. Anything with money needs a grown-up.",
    "18+": "Everything is open to them. Spending still needs their yes: ./ro allow",
}
CHARACTERS = {
    "own": "Make up your own characters and names. Nobody can take the game down for that.",
    "famous": "They want famous characters and know the owner of those can have the game removed. Say so once per game.",
}


def clock(time: str) -> str:
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", time):
        raise store.Stop("Write the time as HH:MM, for example 17:30.")
    return time


def add_args(parser) -> None:
    parser.add_argument("--call-me", metavar="NICKNAME", help="what to call them; never a full name")
    parser.add_argument("--age", choices=list(AGES), help="their age group; nothing more exact is ever needed")
    parser.add_argument("--characters", choices=list(CHARACTERS), help="made-up characters, or famous ones at their own risk")
    parser.add_argument("--note", help="something to remember about how they like things")
    parser.add_argument("--forget-note", type=int, metavar="NUMBER", help="remove one note")


def show() -> None:
    data = store.person()
    print(f"Call them: {data.get('callMe') or 'not asked yet'}")
    age, characters = data.get("age"), data.get("characters")
    print(f"Age group: {age or 'not asked yet'}" + (f". {AGES[age]}" if age in AGES else ""))
    print(f"Characters: {characters or 'not asked yet'}" + (f". {CHARACTERS[characters]}" if characters in CHARACTERS else ""))
    print(f"Money: {limits.summary()}")
    daily = data.get("daily")
    print("Daily round: " + (f"{daily['at']}, by {daily['with']}" if daily else "not set up. See ./ro schedule"))
    for number, note in enumerate(data.get("notes", []), 1):
        print(f"Note {number}: {note}")


def run(args) -> int:
    data = store.person()
    for field, value in {"callMe": args.call_me, "age": args.age, "characters": args.characters}.items():
        if value is not None:
            data[field] = value
    notes = data.setdefault("notes", [])
    if args.note and args.note not in notes:
        notes.append(args.note)
    if args.forget_note:
        if not 0 < args.forget_note <= len(notes):
            raise store.Stop(f"There is no note {args.forget_note}.")
        notes.pop(args.forget_note - 1)
    if data != store.person():
        store.save_person(data)
    show()
    return 0
