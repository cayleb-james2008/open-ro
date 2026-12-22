"""What is known about the person's Roblox key: its name, its limits, how long it still works. Never the key itself."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from .. import store
from .answers import rows, words
from .routes import NEEDED

UNUSED_DAYS = 60  # Roblox switches off a key nobody used for this long
WHERE = "https://create.roblox.com/dashboard/credentials"


def _path() -> Path:
    return store.private_home() / "roblox-key.json"


def note() -> dict:
    try:
        found = store.read_json(_path(), {})
    except store.Stop:  # it only holds what Roblox said before, and Roblox can be asked again
        found = None
    return found if isinstance(found, dict) else {}


def remember(**facts) -> None:
    known = note()
    if any(known.get(name) != fact for name, fact in facts.items()):
        store.write_text(_path(), json.dumps({**known, **facts}), private=True)


def refused(its_words: str) -> str:
    """Roblox does not take this key at all. It can be a slip while copying, but not only that."""
    quote = f' It said: "{its_words}"' if its_words else ""
    return (f"Roblox did not accept this key.{quote}\nMost often a part is missing: copy it again, all of it, and "
            f"paste it once more. If that does not help, open the key at {WHERE}. It must not be limited to other IP "
            "addresses, and when Roblox blocked the key or the account, it says so there.")


def judge(found: dict) -> str:
    """Roblox's answer about a key: what to say when it is good. Stops with what is wrong when it is not."""
    if found.get("expired"):
        raise store.Stop(f"This key has stopped working: its end date passed, or nobody used it for {UNUSED_DAYS} "
                         f"days. Make a new one, or open it at {WHERE}, remove the end date, and switch Enable Key off "
                         "and on.")
    if not found.get("enabled"):
        raise store.Stop(f"This key is switched off. Open it at {WHERE} and switch on Enable Key, or make a new one.")
    scopes = rows(found, "scopes")
    name = " ".join(str(found.get("name") or "without a name").split())[:60]
    remember(name=name, user=found.get("authorizedUserId"), end=found.get("expirationTimeUtc"), used=store.today())
    held = {f"{one.get('name')}:{can}" for one in scopes for can in words(one, "operations")}
    missing = [f"{name} ({why})" for name, why in NEEDED.items() if name not in held]
    if missing:
        raise store.Stop(f"This key is missing {', '.join(missing)}. Open the key at {WHERE}, add what is missing "
                         "under Access Permissions, save it, and paste the key here again. Or make a new one with the "
                         "link in step 1, and look at the list under Access Permissions before you save: all of these "
                         "have to be in it.")
    lists = [words(one, "universeIds") for one in scopes]
    only = sorted({number for one in lists if "*" not in one for number in one})
    limit = (f" It only works for game {' and '.join(only)}. For any other game, also a new one, add that game to the "
             f"key at {WHERE}.") if only else ""
    return f"Connected as key {name}.{limit}"


def days_left() -> tuple[int, str] | None:
    """(days, why) until the key stops by itself; why is "unused" or "end date". None when that is not known."""
    known, today, ends = note(), dt.date.today(), []
    for name, why, extra in (("used", "unused", UNUSED_DAYS), ("end", "end date", 0)):
        try:
            ends.append(((dt.date.fromisoformat(str(known.get(name))[:10]) - today).days + extra, why))
        except ValueError:
            continue
    return min(ends) if ends and store.has_key("roblox") else None