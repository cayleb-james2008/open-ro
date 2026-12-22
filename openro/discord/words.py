"""Small helpers for text: what is really in it, and how to show it safely."""

from __future__ import annotations

import unicodedata

UNSEEN = ("Cf", "Cc", "Mn", "Me")  # characters that change nothing you can see


def texts(value) -> list:
    """Every piece of text inside lists within lists."""
    if isinstance(value, str):
        return [value]
    parts = value.values() if isinstance(value, dict) else value if isinstance(value, (list, tuple)) else ()
    return [text for part in parts for text in texts(part)]


def flat(text: str) -> str:
    """Small letters, look-alikes made normal and invisible characters gone, so a hidden @everyone still shows."""
    return "".join(ch for ch in unicodedata.normalize("NFKC", text).lower() if unicodedata.category(ch) not in UNSEEN)


def squeeze(text: str) -> str:
    """Without spaces, line ends and invisible characters. A key in pieces is still a key."""
    return "".join(ch for ch in text if not ch.isspace() and unicodedata.category(ch) not in UNSEEN)


def one_line(text, most: int = 200) -> str:
    """Words from other people on one line, without anything a terminal could act on."""
    line = " ".join("".join(ch if ch.isprintable() else " " for ch in str(text)).split())
    return line if len(line) <= most else line[:most - 3].rstrip() + "..."


def ago(time) -> str:
    hours = int(time.total_seconds() // 3600)
    return f"{hours // 24} days ago" if hours >= 48 else f"{hours} hours ago" if hours > 1 else "in the last 2 hours"


def decode(data: bytes) -> str:
    """The words in a file. Windows programs like to save as UTF-16 or put a mark in front. Anything else is an error:
    `store.decode` would make a guess, and these words are posted."""
    return data.decode("utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig")
