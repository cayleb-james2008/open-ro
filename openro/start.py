"""`./ro start`: the first command. Safe to run again at any time: it looks, repairs, and says what comes next."""

from __future__ import annotations

import platform
import sys

from . import rounds, store, toolbox

ACCOUNTS = {
    "roblox": "needed to put a game online",
    "discord": "needed for a Discord server",
    "roblox-ads": "only for Roblox ads",
}


def studio_state() -> tuple[str, str | None]:
    """In plain words, and which steps the person still has to do."""
    from .studio import link, session, where
    if "microsoft" in platform.release().lower():
        return "out of reach: this is the Linux part of Windows (WSL), and Studio is on the Windows side", "wsl"
    if not where.installed():
        return "not on this computer yet", "studio"
    try:
        with link.open_link() as connection:
            rows = session.windows(connection)
    except store.Stop:
        rows = []
    if rows:
        return "open, and it answers", None
    if store.person().get("studioLinked"):
        return "installed and linked, closed right now (I open it when it is needed)", None
    return "installed, but it has never answered: it is closed, or its switch for agents is off", "studio-link"


def add_args(parser) -> None:
    parser.add_argument("--no-tools", action="store_true", help="only look, download nothing")


def run(args) -> int:
    print(f"COMPUTER  {platform.system()} {platform.release()}, Python {sys.version.split()[0]}")
    if not args.no_tools and toolbox.run(args):
        return 1
    state, missing = studio_state()
    print(f"\nSTUDIO    {state}")
    for name, why in ACCOUNTS.items():
        print(f"ACCOUNT   {name:<11} {'connected' if store.has_key(name) else 'not connected, ' + why}")
    games = store.games()
    for slug, game in games.items():
        print(f"GAME      {slug:<20} {game.get('stage', '')}  {game.get('idea', '')[:80]}")

    failing = rounds.trouble()
    if failing:
        print(f"DAILY     {failing}")
    print("\nNEXT")
    steps = []
    if failing:
        steps.append(f"Tell the person first: {failing} Then help with it: ./ro schedule")
    if missing == "studio":
        steps.append("The person has to install Roblox Studio. Show them: ./ro clicks studio. Do not wait for it: plan "
                     "and write the game meanwhile.")
    if missing == "wsl":
        steps.append("From here you can build and check a game, but not play it. Tell the person to open your app in Windows "
                     "itself, or its desktop version, and to send the same message there.")
    elif missing:
        steps.append("Once Studio is open, one switch lets you work in it. Show them: ./ro clicks studio-link. "
                     "Then run ./ro start again.")
    if not games:
        steps.append("No game is here yet. An idea is enough, so start now without questions: ./ro new \"Name\" --idea "
                     "\"their own words\". They have a game on Roblox: ./ro new --link LINK. In a folder on this "
                     "computer: ./ro new --folder PATH (a copy; theirs stays as it is). Then follow START.md.")
    else:
        steps.append("Do what is due, most important first: ./ro today")
    for number, step in enumerate(steps, 1):
        print(f"{number}. {step}")
    return 0
