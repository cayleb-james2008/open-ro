"""The few things only a person can do, as exact clicks in plain words. The text lives in clicks.json."""

from __future__ import annotations

import html
import re
from pathlib import Path

from . import store

FILE = Path(__file__).with_name("clicks.json")
MARKUP = re.compile(r"\[([^\]]+)\]\((https://[^)\s]+)\)|\*\*([^*]+)\*\*")


def all_steps() -> dict:
    return store.read_json(FILE, {})


def steps(name: str) -> dict:
    found = all_steps().get(name)
    if not found:
        raise store.Stop(f"There are no steps called {name}. Known: {', '.join(all_steps())}.")
    return found


def as_html(step: str) -> str:
    """Only **bold** and [links](https://...) are allowed; everything else is shown as plain text."""
    out, last = [], 0
    for hit in MARKUP.finditer(step):
        out.append(html.escape(step[last:hit.start()]))
        label, link, bold = hit.groups()
        out.append(f'<a href="{html.escape(link)}" target="_blank" rel="noreferrer">{html.escape(label)}</a>'
                   if link else f"<b>{html.escape(bold)}</b>")
        last = hit.end()
    return "".join(out) + html.escape(step[last:])


def as_text(step: str) -> str:
    return MARKUP.sub(lambda hit: f"{hit[1]}: {hit[2]}" if hit[2] else hit[3], step)


def show(name: str) -> str:
    found = steps(name)
    lines = [found["title"], found["why"], ""]
    lines += [f"  {number}. {as_text(step)}" for number, step in enumerate(found["do"], 1)]
    return "\n".join(lines)


def add_args(parser) -> None:
    parser.add_argument("name", nargs="?", help="which steps; leave out to list them")


def run(args) -> int:
    if not args.name:
        for name, found in all_steps().items():
            print(f"{name:<16} {found['title']}")
        return 0
    print("ONLY THE PERSON CAN DO THIS. Give them these steps in your own friendly words, one or two at a time:\n")
    print(show(args.name))
    return 0
