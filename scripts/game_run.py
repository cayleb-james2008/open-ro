#!/usr/bin/env python3
"""Check, build and playtest one game; with --publish, release it. See playbook/workflows/23-update-run.md.

game_run.py <game> [--publish]      games and their commands: playbook/games.json
"""

import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import shlex
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import factory
import roblox_cloud
import studio_seat

GAMES = Path(os.environ.get("GAME_RUN_GAMES", Path(__file__).parents[1] / "playbook" / "games.json"))
API = os.environ.get("GAME_RUN_API", "https://apis.roblox.com")
HOME = Path(os.environ.get("GAME_RUN_HOME", "~/Work/scratch")).expanduser()  # run log and Studio lock
SEAT = Path(os.environ.get("GAME_RUN_SEAT", Path(__file__).with_name("studio_seat.py")))


# The seat waits up to 6 h and ends a job after 2 h; only a hung wrapper is cut here.
STUDIO_TIMEOUT = 9 * 3600


def shell(command: str, repo: Path, timeout: int = 3600, *, studio: bool = False) -> None:
    print(f"== {command}", flush=True)
    try:
        # A Studio job cut off here is left to studio_seat: killing Studio outright signs it out.
        code = factory.relay(command, timeout, whole=not studio, shell=True, cwd=repo)
    except subprocess.TimeoutExpired:
        sys.exit(f"STOPPED, nothing published. Timed out: {command}")
    if code:
        sys.exit(f"STOPPED, nothing published. Failed: {command}")


def git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True)


def require_saved(repo: Path, sources: list) -> None:
    # proposed(claude, 2026-12-14): only saved work goes live. "sources" is what the game's build reads.
    status = git(repo, "status", "--porcelain", "--", *sources)
    if status.returncode or status.stdout.strip():
        sys.exit(f"STOPPED, nothing published: uncommitted changes in the game folder.\n{status.stdout[:600]}")


def interrupted(*_) -> None:
    raise KeyboardInterrupt


# proposed(claude, 2026-12-15): every "STOPPED" below protects the live game from an unsaved, stale,
# half-built or unconfirmed release.
def run(args: argparse.Namespace, game: dict) -> None:
    repo = Path(game["dir"]).expanduser()
    studio = game.get("studio", [])
    sources = game.get("sources", [".", ":!verify", ":!build"])
    commit = git(repo, "rev-parse", "HEAD").stdout.strip()
    if args.publish:
        require_saved(repo, sources)
        if not studio:
            sys.exit("STOPPED, nothing published: this game has no Studio playtest command.")
        # The key roblox_cloud.py uses for this universe (universes.json), so both reach the same games.
        try:
            key_path = (Path(os.environ["GAME_RUN_KEY"]).expanduser() if "GAME_RUN_KEY" in os.environ
                        else roblox_cloud.key_file(game.get("universeId")))
        except (OSError, ValueError, AttributeError) as error:
            sys.exit(f"STOPPED, nothing published: {roblox_cloud.CONFIG / 'universes.json'} is unreadable ({error}).")
        key = key_path.read_text().strip() if key_path.is_file() else ""
        if len(key.split()) != 1:
            sys.exit(f"STOPPED, nothing published: no Roblox publish key at {key_path} (the file holds only the key).")
        if not game.get("placeId"):
            sys.exit("STOPPED, nothing published: no Roblox place for this game yet.")
        rows, damaged = factory.publish_rows(args.game)
        # proposed(claude, 2026-12-15): while nobody knows what is live, another upload could bury it.
        if damaged or rows and (type(rows[-1].get("version")) is not int or rows[-1]["version"] < 1):
            why = "a damaged line in the release log may hide a newer publish" if damaged else \
                "the outcome of the last publish is unknown"
            sys.exit(f"STOPPED, nothing published: {why} ({factory.publish_log()}). Check Creator Hub > Version "
                     f"History, then: python3 scripts/factory.py record-publish {args.game} --version N --commit SHA")
        live = next((str(row["commit"]) for row in reversed(rows) if row.get("commit")), None)
        # proposed(claude, 2026-12-14): never put an older or side version over what is live.
        if live and git(repo, "merge-base", "--is-ancestor", live, "HEAD").returncode:
            sys.exit("STOPPED, nothing published: this copy is missing changes that are already live.")

    for command in game["checks"]:
        shell(command, repo)
    # A game is tested on the Roblox account it belongs to. Seat 2 is the second one, walled off in its own box,
    # so it neither waits for nor blocks the first; the release itself goes through Open Cloud.
    second = game.get("seat") == 2
    if second:
        studio = [shlex.join([sys.executable, str(SEAT), "--seat", "2", "--wait", "21600", "--limit", "7200", "--", "sh", "-c", c])
                  for c in studio]
    try:
        with contextlib.nullcontext() if second else studio_seat.held(args.publish, wait=6 * 3600, root=HOME):
            try:
                for command in studio:
                    # A capture suite takes about 50 minutes; a seat-2 job may also queue for hours first.
                    shell(command, repo, STUDIO_TIMEOUT, studio=True)
            finally:
                # A capture that fails can leave its Studio open, which blocks the next job. Seat 2's box
                # closes with its job; on seat 1, close only the windows this job opened.
                if not second and (mark := os.environ.get(studio_seat.JOB_MARK)):  # no mark would match any job
                    studio_seat.close_leftovers(mark, any_place=True)
            place = repo / game["out"]
            place.parent.mkdir(parents=True, exist_ok=True)
            place.unlink(missing_ok=True)  # never publish a leftover build
            shell(game["build"], repo)  # after the playtest: captures rebuild with debug settings on
            if not place.is_file() or not place.stat().st_size:
                sys.exit(f"STOPPED, nothing published: the build did not write {place}.")
            data = place.read_bytes()
    except TimeoutError:
        sys.exit("STOPPED, nothing published: the Studio seat never came free.")
    digest = hashlib.sha256(data).hexdigest()
    if not args.publish:
        status = git(repo, "status", "--porcelain", "--", *sources)
        unsaved = status.returncode or status.stdout.strip() or git(repo, "rev-parse", "HEAD").stdout.strip() != commit
        print(f"PASS. Built {place} (commit {commit or 'unknown'}{' plus uncommitted changes' if unsaved else ''}, "
              f"sha256 {digest}). Not published.")
        return
    require_saved(repo, sources)
    if git(repo, "rev-parse", "HEAD").stdout.strip() != commit:
        sys.exit("STOPPED, nothing published: the game changed during the run. Run it again.")

    def record(version: int | None) -> bool:  # version None: Roblox may or may not have it
        return factory.append_publish(args.game, version, commit, digest)

    try:
        factory.open_publish_log().close()  # find out now, not after Roblox has the file
    except OSError as error:
        sys.exit(f"STOPPED, nothing published: the run log cannot be written ({error}).")
    url = f"{API}/universes/v1/{game['universeId']}/places/{game['placeId']}/versions?versionType=Published"
    kind = "application/octet-stream" if place.suffix == ".rbxl" else "application/xml"
    request = urllib.request.Request(url, data=data, headers={"x-api-key": key, "Content-Type": kind})
    opener = urllib.request.build_opener(roblox_cloud.NoRedirect)  # a redirect would carry the key elsewhere
    signal.signal(signal.SIGTERM, interrupted)  # a `timeout` or stop mid-upload must still be logged
    try:
        with opener.open(request, timeout=300) as response:
            version = json.load(response)["versionNumber"]
        if type(version) is not int or version < 1:
            raise ValueError("no version number")
    except urllib.error.HTTPError as error:
        if 400 <= error.code < 500:
            detail = error.read(300).decode(errors="replace").replace(key, "<key>")
            sys.exit(f"STOPPED, nothing published: Roblox refused it: {error.code} {detail}")
        record(None)
        sys.exit(f"No clear answer from Roblox ({error.code}). Check Creator Hub > Version History.")
    except BaseException as error:  # anything else after sending, Ctrl-C included: it may be live
        record(None)
        sys.exit(f"No clear answer from Roblox ({type(error).__name__}). Check Creator Hub > Version History.")
    logged = record(version)
    print(f"PUBLISHED {args.game} version {version} (commit {commit}, sha256 {digest}). "
          "Roll back in Creator Hub > Version History.", flush=True)
    if game.get("state"):
        note_run(Path(__file__).parents[1] / game["state"], version, commit, args.used, args.learned)
    if not logged:
        sys.exit(1)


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
    factory.keep_output(HOME / f"game-run-{args.game}.log")
    with open(HOME / f"game-run-{args.game}.lock", "w") as one:  # one run per game at a time
        fcntl.flock(one, fcntl.LOCK_EX)
        run(args, games[args.game])


if __name__ == "__main__":
    main()
