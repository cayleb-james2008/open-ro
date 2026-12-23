"""The commands. Each one lives in its own module with add_args(parser) and run(args)."""

from __future__ import annotations

import argparse
import errno
import importlib
import os
import subprocess
import sys
from pathlib import Path

from . import VERSION, store

COMMANDS = {
    # setting up
    "start": ("openro.start", "check this computer, fetch the free tools, and say what to do next"),
    "me": ("openro.me", "what the person told you: limits, how they like things"),
    "connect": ("openro.connect", "connect Roblox, Discord or an ads account without a key ever touching the chat"),
    "clicks": ("openro.clicks", "exact clicks for the few things only a person can do"),
    "update": ("openro.update", "fetch the newest Open-Ro; games are never touched"),
    "allow": ("openro.allow", "ask the person for a spending limit, on a page only they can answer"),
    # making
    "new": ("openro.new", "start a game"),
    "study": ("openro.study", "find the leading games of a type and save their pictures and facts to learn from"),
    "find": ("openro.find", "free sounds, music and models from Roblox's own store"),
    "check": ("openro.check", "find mistakes in the code before a player does"),
    "build": ("openro.build", "turn the files into a game file"),
    "play": ("openro.studio.play", "build it, press Play on a phone screen and a computer screen, bring back pictures and errors"),
    "studio": ("openro.studio", "walk, click, take pictures and run code inside Roblox Studio"),
    # putting it out there
    "publish": ("openro.roblox.publish", "put the game on Roblox"),
    "page": ("openro.roblox.page", "the game's name, description, icon and pictures"),
    "sell": ("openro.roblox.sell", "passes and products"),
    "video": ("openro.video", "make a story or a gameplay video, upright, with a voice and words on it"),
    "post": ("openro.post", "post a video to TikTok, YouTube and Instagram from the person's own browser"),
    "stats": ("openro.roblox.stats", "what players really did"),
    "discord": ("openro.discord", "set up and run the game's Discord server"),
    "ads": ("openro.ads", "Roblox ads, inside a limit the person set"),
    # every day
    "today": ("openro.today", "everything that needs doing now, most important first"),
    "schedule": ("openro.schedule", "come back every day without being asked"),
}


def make_parser(name: str | None) -> argparse.ArgumentParser:
    """Only the module that was asked for is loaded, so starting is quick and one part cannot break the others."""
    parser = argparse.ArgumentParser(prog="./ro", description="Tools for the AI agent. Start with: ./ro start")
    parser.add_argument("--version", action="version", version=f"Open-Ro {VERSION}")
    chosen = parser.add_subparsers(dest="command", required=True, metavar="command")
    for command, (module, about) in COMMANDS.items():
        one = chosen.add_parser(command, help=about, description=about[0].upper() + about[1:] + ".")
        if command == name:
            loaded = importlib.import_module(module)
            if hasattr(loaded, "add_args"):
                loaded.add_args(one)
            one.set_defaults(_do=loaded.run)  # with the line in front, so no option can ever have the same name
    return parser


def _refused(problem: OSError) -> str:
    """What the computer said no to, in words."""
    what = f": {problem.filename}" if problem.filename else ""
    if isinstance(problem, FileNotFoundError):
        return f"This is not there{what}. Look at how its name is written, then try again."
    if isinstance(problem, PermissionError):
        return (f"This may not be opened or changed{what}. Close other programs that use it and try again. If your app keeps "
                "commands in a sandbox, run this one outside of it.")
    if hasattr(problem, "reason") or isinstance(problem, (ConnectionError, TimeoutError)):  # an address can hold a key
        return f"The internet did not answer ({getattr(problem, 'reason', None) or problem}). Check it, then try again."
    if problem.errno == errno.ENOSPC:
        return "The disk is full. TELL THE PERSON: this computer has no room left. Make some room, then tell me to go on."
    return (f"The computer could not do that ({problem.strerror or problem}){what}. Try it once more. If that does not help, "
            "see playbook/help/stuck.md")


def _finish() -> None:
    try:
        sys.stdout.flush()
    except OSError as problem:  # whoever reads this has seen enough, as `head` does. Windows says "invalid" for that
        if not (isinstance(problem, BrokenPipeError) or problem.errno == errno.EINVAL):
            raise
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())


def main(argv: list[str] | None = None) -> int:
    """What can go wrong on any computer ends in one plain sentence. Only a mistake in Open-Ro itself shows its trace."""
    store.speak()
    store.trust()
    argv = sys.argv[1:] if argv is None else argv
    name = next((word for word in argv if not word.startswith("-")), None)
    try:
        args = make_parser(name).parse_args(argv)
        return int(args._do(args) or 0)
    except store.Stop as problem:
        said = str(problem)
    except KeyboardInterrupt:
        print("Broke off before it was done. Run it again.", file=sys.stderr)
        return 130
    except BrokenPipeError:
        return 1
    except OSError as problem:
        said = _refused(problem)
    except UnicodeError:  # it holds the whole text, and that may be private
        said = ("A file has letters in it that could not be read. Save the file you gave or changed last as UTF-8 text, then "
                "try again.")
    except subprocess.TimeoutExpired as problem:
        program = problem.cmd if isinstance(problem.cmd, str) else problem.cmd[0]
        said = (f"{Path(program).name} did not finish within {problem.timeout:.0f} seconds. The computer may be very busy: "
                "close what is not needed, then try again.")
    finally:
        _finish()
    print(said, file=sys.stderr)
    return 1
