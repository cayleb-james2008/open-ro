"""Takes names, links, addresses and long numbers out of what people wrote, before it lands in a file or a list."""

from __future__ import annotations

import re

from .words import one_line

LONGEST = 1500  # letters that are looked at. At most 300 of them are shown
ENDINGS = "com|net|org|gg|io|xyz|co|tv|app|dev|link|site|online|shop|ru|info|ly|club|fun|live|pro|top|cc|click|gift|" \
          "me|zip|uk|de|eu|us|pw|tk|ml|ga|cf|icu|biz|mov|art|ai"
MARKS = ((re.compile(r"<@&?!?\d+>|<@\$\d+>"), "[someone]"), (re.compile(r"<a?(:\w+:)\d+>"), r"\1"),
         (re.compile(r"<(?:#|/[^:>]+:|id:|t:)[^>]*>"), "[link]"))
MAIL = re.compile(r"[^@]@[^@]+\.[a-z]{2,}", re.IGNORECASE)
LINK = re.compile(rf"://|\bwww\.|\.(?:{ENDINGS})\b|\.[^\W\d]\w*/", re.IGNORECASE)
PERSON, NUMBER = re.compile(r"@[\w.]{2,}"), re.compile(r"\+?\d[\d\s().-]{6,}\d")


def clean(text: str, names) -> str:
    """One line for a list. A name of one or two letters can be a normal word, so it stays."""
    if len(text) > LONGEST:
        words = text[:LONGEST].split()
        text = " ".join(words[:-1] or words)  # the last one may be cut in two
    for find, put in MARKS:
        text = find.sub(put, text)
    text = " ".join(_word(word) for word in text.split())
    text = NUMBER.sub("[number]", PERSON.sub("[someone]", text))
    known = "|".join(re.escape(name) for name in sorted(names, key=len, reverse=True) if len(name) > 2)
    text = re.sub(rf"(?<!\w)(?:{known})(?!\w)", "[someone]", text, flags=re.IGNORECASE) if known else text
    return one_line(text.replace('"', "'"), 300)


def _word(word: str) -> str:
    """Word by word, so a long row of dots cannot make this slow. The comma behind it stays."""
    kind = "[email]" if MAIL.search(word) else "[link]" if LINK.search(word) else ""
    return kind + word[len(word.rstrip(".,:;!?")):] if kind else word


def names_in(messages: list) -> set:
    """Everybody who wrote something, and everybody who was mentioned."""
    people = [user for row in messages for user in (row["author"], *(row.get("mentions") or []))]
    return {user.get(part) or "" for user in people if not user.get("bot") for part in ("username", "global_name")}
