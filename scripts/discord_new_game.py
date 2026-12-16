#!/usr/bin/env python3
"""A new game's community server, as far as a program can take it: one command, then four clicks.

    discord_new_game.py GAME [--name "Game Name"] [--no-launch]

GAME is its key in playbook/games.json, or a slug for a game not registered yet. Prepares the bot's folder
(message reading on, the shared helper's address, game-neutral channel words), opens Open-Ro on that folder and
prints the page to open and the clicks only a person can make. After the person presses Authorize, Open-Ro
builds roles, channels, AutoMod and cards itself. This script sends nothing to Discord.
"""
import argparse
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def flavor(name: str) -> dict:
    """The server's words for a game that is not the card game (the app's built-in text is about cards)."""
    wins = "🏆・big-wins"
    return {
        "names": {"card-pulls": wins, "squads-and-strategy": "🧠・strategy"},
        "about": f"{name}: updates, codes and help.",
        "event": [f"{name} launch week", "Show your best moment in the game. For fun and bragging rights.",
                  f"#{wins} in this server"],
        "questions": ["What was your best moment so far?", "What should we add next?",
                      "Which part of the game is your favorite?", "What would you change first?",
                      "Show us your best find.", "Who do you play with?", "What time do you usually play?"],
        "polls": [["What should the next update focus on?", "New content", "New mode", "Quality of life"],
                  ["When do you play most?", "After school", "Evenings", "Weekends"]],
    }


def folder_for(games: dict, game: str) -> Path:
    listed = games.get(game, {}).get("discord")
    if listed:
        return Path(listed).expanduser()
    return Path.home() / "Work/scratch/openro-games" / game


def hub_address(games: dict, given: str | None) -> str | None:
    """The owner's shared helper: what was given, else what an already linked game uses."""
    if given or os.environ.get("OPENRO_DISCORD_HUB"):
        return given or os.environ["OPENRO_DISCORD_HUB"]
    for entry in games.values():
        if entry.get("discord"):
            saved = Path(entry["discord"]).expanduser() / "discord/hub_url"
            if saved.is_file():
                return saved.read_text().strip()
    return None


def prepare(folder: Path, name: str, hub: str | None) -> Path:
    state = folder / "discord"
    state.mkdir(parents=True, exist_ok=True)
    # owner(2026-12-16): "Yes, the research should also read the Discord. We set up the bot as soon as it's made."
    (state / "agent_reads_messages").touch()
    if hub and not (state / "hub_url").is_file():
        (state / "hub_url").write_text(hub + "\n")
    if not (state / "game.json").exists():
        (state / "game.json").write_text(json.dumps(flavor(name), ensure_ascii=False, indent=2) + "\n")
    return state


def linked(state: Path) -> int:
    """Channels the bot manages, 0 before the server is set up. Reads state.json only."""
    try:
        saved = json.loads((state / "state.json").read_text())
    except (OSError, ValueError):
        return 0
    if not saved.get("guild_id"):
        return 0
    return sum(1 for key in saved.get("managed") or {} if key.startswith("channel:"))


def answers(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2):
            return True
    except OSError:
        return False


def running(record: Path, folder: Path) -> dict | None:
    """The app this script already started on this folder, if it is still the same process."""
    try:
        saved = json.loads(record.read_text())
        command = Path(f"/proc/{saved['pid']}/cmdline").read_bytes()
    except (OSError, ValueError, KeyError):
        return None
    return saved if str(folder).encode() in command and answers(saved["port"]) else None


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def app() -> str:
    """The newest Open-Ro build here that knows OPENRO_NO_STUDIO; an older one takes over the live Studio
    (seen 16 Dec 2026 with the 5 Dec install)."""
    if os.environ.get("OPENRO_BIN"):
        return os.environ["OPENRO_BIN"]
    candidates = [ROOT / "target/release/openro-rs", Path.home() / "Work/scratch/openro-live/bin/openro-rs",
                  Path.home() / ".local/bin/openro-rs"]
    fit = [c for c in candidates if c.is_file() and b"OPENRO_NO_STUDIO" in c.read_bytes()]
    if not fit:
        raise SystemExit("discord_new_game: no current Open-Ro build; run cargo build --release or set OPENRO_BIN")
    return str(max(fit, key=lambda c: c.stat().st_mtime))


def launch(folder: Path, record: Path) -> dict:
    port = free_port()
    with (folder / "openro.log").open("a") as log:
        # A second copy next to the running app: it must not touch Studio or replace its Studio plugin.
        quiet = dict(os.environ, OPENRO_NO_STUDIO="1", OPENRO_NO_AUTO_PLUGIN="1", OPENRO_NO_LOCAL_PLACE="1")
        process = subprocess.Popen([app(), "--data-dir", str(folder), "--headless", "--port", str(port)], env=quiet,
                                   stdout=log, stderr=log, stdin=subprocess.DEVNULL, start_new_session=True)
    saved = {"pid": process.pid, "port": port}
    record.write_text(json.dumps(saved) + "\n")
    for _ in range(100):
        if answers(port):
            return saved
        if process.poll() is not None:
            break
        time.sleep(0.2)
    raise SystemExit(f"discord_new_game: Open-Ro did not start; see {folder / 'openro.log'}")


def steps(name: str, saved: dict | None) -> str:
    page = f"http://127.0.0.1:{saved['port']}" if saved else "Open-Ro on this folder (run again without --no-launch)"
    return (f"Only a person can do these:\n"
            f"  1. In Discord press + > Create My Own, and name the server \"{name}\".\n"
            f"  2. Open {page} and type: Add Discord automation\n"
            f"  3. Press \"Add to my Discord server\", pick that server, press Authorize (solve the check if asked).\n"
            f"     The roles, channels, AutoMod and cards then build themselves.\n"
            f"  4. Right-click the server > Invite People > Edit invite link > expire after: never expire, and\n"
            f"     paste that link into the listing's socialLink (the bot cannot make invites).")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("game")
    parser.add_argument("--name", help="the name players see (default: the slug in title case)")
    parser.add_argument("--hub", help="the shared helper's https address")
    parser.add_argument("--games", type=Path, default=ROOT / "playbook/games.json")
    parser.add_argument("--no-launch", action="store_true", help="prepare the folder only")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", args.game):
        print("discord_new_game: a game is lowercase letters, digits and dashes", file=sys.stderr)
        return 1
    games = json.loads(args.games.read_text())
    folder = folder_for(games, args.game)
    name = args.name or args.game.replace("-", " ").title()
    state = prepare(folder, name, hub_address(games, args.hub))
    print(f"bot folder ready: {folder}")
    if channels := linked(state):
        print(f"already set up: {channels} channels. Check what would change: "
              f"openro-rs discord preview {folder}")
        return 0
    if not (state / "hub_url").is_file():
        print("no shared helper address: the setup card will ask for your own bot's token instead")
    saved = None
    if not args.no_launch:
        record = state / "setup.json"
        saved = running(record, folder) or launch(folder, record)
        print(f"Open-Ro runs on this folder (process {saved['pid']}); its daily upkeep runs while it does")
    print(steps(name, saved))
    return 0


if __name__ == "__main__":
    sys.exit(main())
