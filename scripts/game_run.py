#!/usr/bin/env python3
"""Check, build and playtest one game; with --publish, release it. See playbook/workflows/23-update-run.md.

game_run.py <game> [--publish]      games and their commands: playbook/games.json
"""

import argparse
import fcntl
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import studio_seat

GAMES = Path(os.environ.get("GAME_RUN_GAMES", Path(__file__).parents[1] / "playbook" / "games.json"))
KEY = Path(os.environ.get("GAME_RUN_KEY", "~/.config/openro-cloud/secrets/opencloud_api_key")).expanduser()
API = os.environ.get("GAME_RUN_API", "https://apis.roblox.com")
HOME = Path(os.environ.get("GAME_RUN_HOME", "~/Work/scratch")).expanduser()  # run log and Studio lock


def shell(command: str, repo: Path) -> None:
    print(f"== {command}", flush=True)
    if subprocess.run(command, shell=True, cwd=repo, timeout=3600).returncode:
        sys.exit(f"STOPPED, nothing published. Failed: {command}")


def git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True)


def require_saved(repo: Path, sources: list) -> None:
    # proposed(claude, 2026-12-14): only saved work goes live. "sources" is what the game's build reads.
    status = git(repo, "status", "--porcelain", "--", *sources)
    if status.returncode or status.stdout.strip():
        sys.exit(f"STOPPED, nothing published: uncommitted changes in the game folder.\n{status.stdout[:600]}")


def run(args: argparse.Namespace, game: dict) -> None:
    repo = Path(game["dir"]).expanduser()
    studio = game.get("studio", [])
    sources = game.get("sources", [".", ":!verify", ":!build"])
    log_file = HOME / "game-runs.jsonl"
    commit = git(repo, "rev-parse", "HEAD").stdout.strip()
    if args.publish:
        require_saved(repo, sources)
        if not studio:
            sys.exit("STOPPED, nothing published: this game has no Studio playtest command.")
        key = KEY.read_text().strip() if KEY.is_file() else ""
        if len(key.split()) != 1:
            sys.exit(f"STOPPED, nothing published: no Roblox publish key at {KEY} (the file holds only the key).")
        if not game.get("placeId"):
            sys.exit("STOPPED, nothing published: no Roblox place for this game yet.")
        rows = log_file.read_text().splitlines() if log_file.is_file() else []
        last = [r for r in map(json.loads, rows) if r["game"] == args.game]
        # proposed(claude, 2026-12-14): never put an older or side version over what is live.
        if last and git(repo, "merge-base", "--is-ancestor", last[-1]["commit"], "HEAD").returncode:
            sys.exit("STOPPED, nothing published: this copy is missing changes that are already live.")

    for command in game["checks"]:
        shell(command, repo)
    with studio_seat.held(args.publish, wait=6 * 3600, root=HOME):  # one headless Studio; a publish goes first
        for command in studio:
            shell(command, repo)
        place = repo / game["out"]
        place.parent.mkdir(parents=True, exist_ok=True)
        place.unlink(missing_ok=True)  # never publish a leftover build
        shell(game["build"], repo)  # after the playtest: captures rebuild with debug settings on
        if not place.is_file():
            sys.exit(f"STOPPED, nothing published: the build did not write {place}.")
        data = place.read_bytes()
    if not args.publish:
        print(f"PASS. Built {place}. Not published.")
        return
    require_saved(repo, sources)
    if git(repo, "rev-parse", "HEAD").stdout.strip() != commit:
        sys.exit("STOPPED, nothing published: the game changed during the run. Run it again.")

    def record(version: int | None) -> None:  # version None: Roblox may or may not have it
        with open(log_file, "a") as log:
            log.write(json.dumps({"at": time.strftime("%FT%T%z"), "game": args.game,
                                  "version": version, "commit": commit}) + "\n")

    url = f"{API}/universes/v1/{game['universeId']}/places/{game['placeId']}/versions?versionType=Published"
    request = urllib.request.Request(url, data=data, headers={"x-api-key": key, "Content-Type": "application/xml"})
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            version = json.load(response)["versionNumber"]
    except urllib.error.HTTPError as error:
        if error.code >= 500:
            record(None)
        sys.exit(f"Publish refused by Roblox: {error.code} {error.read()[:300]!r}")
    except (OSError, ValueError, KeyError) as error:
        record(None)
        sys.exit(f"No clear answer from Roblox ({type(error).__name__}). Check Creator Hub > Version History.")
    record(version)
    print(f"PUBLISHED {args.game} version {version}. Roll back in Creator Hub > Version History.")
    if game.get("state"):
        note_run(Path(__file__).parents[1] / game["state"], version, commit, args.used, args.learned)


def note_run(state: Path, version: int, commit: str, used: str, learned: str) -> None:
    """Every release says what the factory used and what it gained, so an empty gain is visible."""
    try:
        text = state.read_text() if state.is_file() else ""
        if "## Run log" not in text:
            text = text.rstrip("\n") + "\n\n## Run log\n"
        state.write_text(f"{text.rstrip(chr(10))}\n- {time.strftime('%F')} version {version} ({commit[:7]}): "
                         f"used {used}; added to the playbook: {learned}\n")
    except OSError as error:
        print(f"Published, but the run line was not saved: {error}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game")
    parser.add_argument("--publish", action="store_true")
    parser.add_argument("--used", default="not recorded", help="workflows and skills this run followed")
    parser.add_argument("--learned", default="nothing", help="what this run added to the playbook")
    args = parser.parse_args()
    games = json.loads(GAMES.read_text())
    if args.game not in games:
        sys.exit(f"Unknown game. Known: {', '.join(games)}")
    HOME.mkdir(parents=True, exist_ok=True)
    with open(HOME / f"game-run-{args.game}.lock", "w") as one:  # one run per game at a time
        fcntl.flock(one, fcntl.LOCK_EX)
        run(args, games[args.game])


if __name__ == "__main__":
    main()
