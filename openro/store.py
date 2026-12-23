"""Where a person's games, choices and keys live, and safe ways to read and write them.

Games:  <this folder>/my-games/   (or OPENRO_GAMES). Never uploaded, never touched by updates.
Keys:   ~/.openro/                (or OPENRO_HOME). Outside this folder, so sharing the folder never shares a key.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import os
import re
import sys
import unicodedata
from contextlib import contextmanager
from pathlib import Path

from .files import (Stop, append_line, decode, lock, patiently, raw_lines, read_facts, read_json, read_lines,  # noqa: F401
                    write_json, write_text)

ROOT = Path(__file__).resolve().parents[1]
KEY_NAMES = ("roblox", "roblox-ads", "discord")


def speak() -> None:
    """Emoji and accents must not crash a Windows terminal."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def trust() -> None:
    """Some Pythons on a Mac come without a list of trusted websites, and then every download fails. Use the system's."""
    import ssl
    known = ssl.get_default_verify_paths()
    if os.name == "posix" and not known.cafile and not os.environ.get("SSL_CERT_FILE"):
        for path in ("/etc/ssl/cert.pem", "/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt"):
            if os.path.isfile(path):
                os.environ["SSL_CERT_FILE"] = path
                return


def games_home() -> Path:
    return Path(os.environ.get("OPENRO_GAMES") or ROOT / "my-games").expanduser()


def private_home() -> Path:
    """Only this user may look inside. A program that may not write here can still read, so that is not its problem."""
    home = Path(os.environ.get("OPENRO_HOME") or "~/.openro").expanduser()
    try:
        home.mkdir(parents=True, exist_ok=True)
        if os.name == "posix" and home.stat().st_mode & 0o077:
            home.chmod(0o700)
    except OSError:
        pass  # whoever writes here next says so
    return home


def today() -> str:
    return dt.date.today().isoformat()


def now() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def stamp(moment: str) -> float:
    """The clock time of something written down with now()."""
    return dt.datetime.fromisoformat(moment).timestamp()


@contextmanager
def only_one(name: str, wait: float = 20, needed: bool = True):
    """One run at a time may be in here, also across programs: see files.lock."""
    with lock(private_home() / f"{name}.lock", wait, f"Another run is busy with {name}. Wait for it to finish, then try "
              "again.", needed):
        yield


# ---------------------------------------------------------------- keys

def _key_path(name: str) -> Path:
    if name not in KEY_NAMES:
        raise Stop(f"There is no key called {name}. Known: {', '.join(KEY_NAMES)}.")
    return private_home() / "keys" / name


def save_key(name: str, value: str) -> None:
    value = value.strip()
    if not value or any(ch.isspace() for ch in value):
        raise Stop("That does not look like a key: it is empty or has spaces in it.")
    write_text(_key_path(name), value, private=True)


def key(name: str) -> str:
    try:
        return _key_path(name).read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        raise Stop(f"{name.title()} is not connected yet. Run: ./ro connect {name}") from None


def has_key(name: str) -> bool:
    return _key_path(name).is_file()


def forget_key(name: str) -> bool:
    path = _key_path(name)
    found = path.is_file()
    path.unlink(missing_ok=True)
    return found


# ---------------------------------------------------------------- names

def _plain(name: str) -> tuple[str, bool]:
    """What plain small letters and numbers can say of a name, with dashes between the words, and if that is all of it."""
    bare = "".join(ch for ch in unicodedata.normalize("NFKD", name.casefold()) if not unicodedata.combining(ch))
    found = re.sub(r"[^a-z0-9]+", "-", bare).strip("-")
    if re.fullmatch(r"con|prn|aux|nul|com\d|lpt\d", found):  # Windows keeps these for itself
        found += "-game"
    return found, bool(found) and not any(ch.isalnum() and not ch.isascii() for ch in bare)


def slugify(name: str) -> str:
    """The same short name for the same words, every time: for folders, notes and comparing.

    A name with other letters, or a very long one, ends in six signs made from all of it. So two games with a Japanese
    name are never taken for the same one.
    """
    found, complete = _plain(name)
    if complete and len(found) <= 40:
        return found
    whole = unicodedata.normalize("NFKC", " ".join(name.split()).casefold())
    signs = hashlib.sha256(whole.encode("utf-8", "surrogatepass")).hexdigest()[:6]
    return f"{found[:33].strip('-') if re.search('[a-z]', found) else 'game'}-{signs}"


def new_slug(name: str) -> str:
    """A free folder for a new game: its name in plain letters, or game-1 when those cannot say it."""
    found, complete = _plain(name)
    stem = found[:36].strip("-") if complete else "game"
    slug, number = stem if complete else "game-1", 1
    while (games_home() / slug / "game.json").exists():
        number += 1
        slug = f"{stem}-{number}"
    return slug


# ---------------------------------------------------------------- the person and their games

def person() -> dict:
    return read_facts(games_home() / "me.json")


def save_person(data: dict) -> None:
    write_json(games_home() / "me.json", data)


_told: set[Path] = set()


def games() -> dict[str, dict]:
    """Every game by its folder. What cannot be used is left out and named once, so the others go on."""
    found, paths = {}, sorted(games_home().glob("*/game.json")) if games_home().is_dir() else []
    for path in paths:
        folder = path.parent.name
        try:
            data = read_facts(path)
            if folder != slugify(folder):
                old = slugify(str(data.get("slug") or folder))
                if any(old == other.parent.name for other in paths):
                    continue  # somebody made a copy of the folder to be safe
                raise Stop(f"a game's folder cannot have that name. Rename {path.parent} to {old}, then try again.")
            found[folder] = data
        except Stop as problem:
            if path not in _told:
                _told.add(path)
                print(f"LEFT OUT {folder}: {problem}", file=sys.stderr)
    return found


def game_dir(slug: str) -> Path:
    if slug != slugify(slug):
        raise Stop(f"{slug} is not a game folder name.")
    return games_home() / slug


def called(name: str, found: dict[str, dict]) -> str | None:
    """The folder of the game with this name. A folder with exactly this name comes first."""
    wanted = slugify(name)
    slug = wanted if wanted in found else next(
        (one for one, data in found.items() if slugify(str(data.get("name") or one)) == wanted), None)
    if not slug:
        read_facts(games_home() / wanted / "game.json")  # when that one was left out, this says why
    return slug


def given(name: str) -> str:
    """The text of a file the agent names. Never a key: what a command answers ends up in the chat."""
    path = Path(name).expanduser()
    if private_home().resolve() in path.resolve().parents:
        raise Stop("That file is private. It is never shown or handed on.")
    return decode(path.read_bytes())


def _used(game: dict) -> float:
    """When it was last worked on, as clock time: the same moment is written in many ways around the world."""
    try:
        return stamp(str(game.get("touched")))
    except ValueError:
        return 0.0


def in_order(found: dict[str, dict]) -> list[str]:
    """The game that was worked on last comes first."""
    return sorted(found, key=lambda slug: _used(found[slug]), reverse=True)


def pick(name: str | None) -> tuple[str, dict]:
    """The game meant by a name. With one game there is nothing to ask."""
    found = games()
    slug = called(name, found) if name else None
    if slug:
        return slug, found[slug]
    if not found:
        raise Stop("No game can be used before that is repaired." if any(games_home().glob("*/game.json")) else
                   "There is no game yet. Run: ./ro start. A new one: ./ro new \"Name\" "
                   "--idea \"their words\". They have one already: ./ro new --link LINK, or ./ro new --folder PATH")
    listed = ", ".join(one if slugify(str(data.get("name") or one)) == one else f"{one} ({data['name']})"
                       for one, data in found.items())
    if name:
        raise Stop(f"No game called {name}. There is: {listed}.")
    recent = in_order(found)[0]
    if len(found) == 1 or _used(found[recent]):
        return recent, found[recent]
    raise Stop(f"Say which game: {listed}.")


def save_game(slug: str, data: dict) -> None:
    data["touched"] = now()
    write_json(game_dir(slug) / "game.json", data)


def change_game(slug: str, /, **facts) -> dict:
    """Changes only these facts: something else may have been written there since the game was read."""
    with only_one(f"game-{slug}", needed=False):
        data = {**read_facts(game_dir(slug) / "game.json"), **facts}
        save_game(slug, data)
    return data