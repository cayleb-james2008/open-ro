#!/usr/bin/env python3
"""Check, build and playtest one game; with --publish, release it. See playbook/workflows/23-update-run.md.

game_run.py <game> [--publish] [--lane auto|full|light]   games and their commands: playbook/games.json

A passing checks or Studio gate is recorded in ~/Work/scratch/gate-passes.jsonl, keyed by game,
commit and the hash of the game's source files. A later run on the same identity reuses it and
prints REUSED <gate>: passed <time> on <commit> (<hash>); first releases never reuse, a light-lane
pass never satisfies the full stack, and --lane full always runs every check again. A UI-only change
declared in the game's light config may take the light lane (its declared safety checks + touched
specs + one narrow Studio capture); anything else stays on the full stack.
"""

import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import re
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
HOME = Path(os.environ.get("GAME_RUN_HOME", "~/Work/scratch")).expanduser()  # run log, passes and Studio lock
SEAT = Path(os.environ.get("GAME_RUN_SEAT", Path(__file__).with_name("studio_seat.py")))
PASSES_NAME = "gate-passes.jsonl"
DEFAULT_SOURCES = [".", ":!verify", ":!build"]


# The seat waits only when asked (--seat-wait / GAME_RUN_SEAT_WAIT); a busy seat exits 75 by default.
# A Studio job that does not stop itself is ended after 2 h; only a hung wrapper is cut here.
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


def git_raw(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True)


def require_saved(repo: Path, sources: list) -> None:
    # proposed(claude, 2026-12-14): only saved work goes live. "sources" is what the game's build reads.
    status = git(repo, "status", "--porcelain", "--", *sources)
    if status.returncode or status.stdout.strip():
        sys.exit(f"STOPPED, nothing published: uncommitted changes in the game folder.\n{status.stdout[:600]}")


def path_matches(path: str, pattern: str) -> bool:
    """Glob with ** across folders, for the light lane's declared UI files."""
    regex = re.escape(pattern)
    regex = regex.replace(r"\*\*/", "(?:.*/)?")
    regex = regex.replace(r"\*\*", ".*")
    regex = regex.replace(r"\*", "[^/]*").replace(r"\?", "[^/]")
    return re.fullmatch(regex, path) is not None


def changed_paths(repo: Path, base: str, sources: list) -> list[str] | None:
    """Files under the game's sources that differ from the last published commit (working tree included)."""
    result = git_raw(repo, "diff", "--name-only", "-z", "--no-renames", base, "--", *sources)
    if result.returncode:
        return None
    paths = {p.decode("utf-8", "surrogateescape") for p in result.stdout.split(b"\0") if p}
    others = git_raw(repo, "ls-files", "--others", "--exclude-standard", "-z", "--", *sources)
    if others.returncode:
        return None
    paths.update(p.decode("utf-8", "surrogateescape") for p in others.stdout.split(b"\0") if p)
    return sorted(paths)


def _file_digest(path: Path) -> str:
    h = hashlib.sha256()
    try:
        if path.is_symlink():
            h.update(b"link:" + os.readlink(path).encode())
        else:
            with path.open("rb") as handle:
                for block in iter(lambda: handle.read(1 << 20), b""):
                    h.update(block)
    except OSError as error:
        return f"unreadable:{error.errno}"
    return "work:" + h.hexdigest()


def source_hash(repo: Path, sources: list) -> str | None:
    """Commit + hash of the actual source files the checks/build read (tracked blobs plus work edits)."""
    head = git(repo, "rev-parse", "HEAD").stdout.strip()
    if not head:
        return None
    listed = git_raw(repo, "ls-files", "-s", "-z", "--", *sources)
    if listed.returncode:
        return None
    entries: dict[str, str] = {}
    for chunk in listed.stdout.split(b"\0"):
        if not chunk:
            continue
        meta, path = chunk.split(b"\t", 1)
        mode, blob, _stage = meta.decode().split()
        entries[path.decode("utf-8", "surrogateescape")] = f"{mode}:{blob}"
    status = git_raw(repo, "status", "--porcelain", "-z", "--untracked-files=all", "--", *sources)
    if status.returncode:
        return None
    parts = status.stdout.split(b"\0")
    i = 0
    while i < len(parts):
        item = parts[i]
        i += 1
        if not item:
            continue
        xy = item[:2].decode("utf-8", "replace")
        path = item[3:].decode("utf-8", "surrogateescape")
        if "R" in xy or "C" in xy:
            i += 1  # the next NUL field is the old path
        work = repo / path
        entries[path] = _file_digest(work) if (work.is_file() or work.is_symlink()) else "absent"
    payload = json.dumps({"head": head, "files": sorted(entries.items())}, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def gate_key(step: str, commands: list, report: str | None, marker: str | None) -> str:
    payload = json.dumps({"step": step, "commands": commands, "report": report, "marker": marker},
                         sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def passes_path(home: Path | None = None) -> Path:
    return Path(home or HOME) / PASSES_NAME


def read_passes(home: Path | None = None) -> list[dict]:
    path = passes_path(home)
    if not path.is_file():
        return []
    rows = []
    for line in path.read_text(errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


def record_pass(record: dict, home: Path | None = None) -> None:
    path = passes_path(home)
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, separators=(",", ":"))
    try:
        with path.open("a+", encoding="utf-8") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            try:
                handle.seek(0, os.SEEK_END)
                if handle.tell():
                    handle.seek(handle.tell() - 1)
                    if handle.read(1) != "\n":
                        handle.write("\n")
                handle.write(line + "\n")
                handle.flush()
            finally:
                fcntl.flock(handle, fcntl.LOCK_UN)
    except OSError as error:
        print(f"gate pass not recorded ({error})", file=sys.stderr, flush=True)


def find_pass(records: list[dict], game: str, step: str, commit: str, src_hash: str, coverage: str,
              key: str, full_key: str) -> dict | None:
    """A real pass on the same game/commit/source hash. A light pass never satisfies the full gate."""
    for row in reversed(records):
        if not isinstance(row, dict):
            continue
        if (row.get("game"), row.get("step"), row.get("commit"), row.get("source_hash")) != (
                game, step, commit, src_hash):
            continue
        passed_coverage = row.get("coverage")
        if passed_coverage == "full" and row.get("gate_key") == full_key:
            if coverage in ("full", "light"):
                return row
        elif passed_coverage == "light" and coverage == "light" and row.get("gate_key") == key:
            return row
    return None


def build_light_plan(game: dict, changed: list[str], args: argparse.Namespace) -> tuple[dict | None, str]:
    """The light lane only for a non-empty diff entirely inside the game's declared UI files."""
    light = game.get("light")
    if not isinstance(light, dict):
        return None, "no light lane is declared for this game"
    if not changed:
        return None, "no saved source change to classify"
    ui = light.get("ui", [])
    if not isinstance(ui, list) or not ui or not all(isinstance(p, str) for p in ui):
        return None, "light.ui is missing"
    non_ui = [p for p in changed if not any(path_matches(p, pattern) for pattern in ui)]
    if non_ui:
        shown = ", ".join(non_ui[:5]) + (f" (+{len(non_ui) - 5} more)" if len(non_ui) > 5 else "")
        return None, f"touched non-UI source: {shown}"
    always = light.get("always", [])
    if not isinstance(always, list) or not all(isinstance(c, str) and c.strip() for c in always):
        return None, "light.always must be a list of commands"
    groups = light.get("specs", [])
    if not isinstance(groups, list) or not groups:
        return None, "light.specs is missing"
    specs: list[str] = []
    for entry in groups:
        if not isinstance(entry, dict):
            return None, "light.specs entries need match and run lists"
        matches, run = entry.get("match", []), entry.get("run", [])
        if not isinstance(matches, list) or not isinstance(run, list) or not all(
                isinstance(c, str) and c.strip() for c in run):
            return None, "light.specs entries need match and run lists"
        if any(path_matches(path, pattern) for path in changed for pattern in matches):
            specs.extend(run)
    if not specs:
        return None, "no touched spec suites are declared for the touched UI files"
    checks = list(dict.fromkeys([*always, *specs]))
    studio_template = light.get("studio")
    if not isinstance(studio_template, list) or not studio_template or not all(
            isinstance(c, str) and c.strip() for c in studio_template):
        return None, "light.studio must be a list of commands"
    shots = getattr(args, "light_shots", "") or light.get("shots", "")
    profiles = getattr(args, "light_profiles", "") or light.get("profiles", "")
    studio = []
    for command in studio_template:
        if "{shots}" in command and not shots:
            return None, "light lane needs an affected-screen shot (--light-shots or light.shots)"
        if "{profiles}" in command and not profiles:
            return None, "light lane needs a profile (--light-profiles or light.profiles)"
        studio.append(command.replace("{shots}", str(shots)).replace("{profiles}", str(profiles)))
    report = light.get("studio_report", game.get("studio_report"))
    marker = light.get("studio_marker", game.get("studio_marker"))
    return {"checks": checks, "studio": studio, "report": report, "marker": marker}, ""


def log_offset() -> int:
    log = getattr(sys.stdout, "log", None)
    try:
        return os.fstat(log.fileno()).st_size if log else 0
    except (OSError, AttributeError):
        return 0


def log_text_since(offset: int) -> str:
    log = getattr(sys.stdout, "log", None)
    if not log:
        return ""
    try:
        with open(log.name, "rb") as handle:
            handle.seek(offset)
            return handle.read().decode("utf-8", "replace")
    except OSError:
        return ""


def validate_studio(game: dict, lane: str, light: dict | None, repo: Path, started: float, offset: int) -> str | None:
    """Only a fresh report with no failures (or the configured pass marker) counts as a Studio pass."""
    if lane == "light" and light is not None:
        report = light.get("report", game.get("studio_report"))
        marker = light.get("marker", game.get("studio_marker"))
    else:
        report = game.get("studio_report")
        marker = game.get("studio_marker")
    if report:
        path = repo / report
        try:
            if not path.is_file():
                return f"Studio report {report} was not written"
            if path.stat().st_mtime + 1 < started:
                return f"Studio report {report} is stale (not written by this run)"
            data = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError) as error:
            return f"Studio report {report} is unreadable: {error}"
        failures = data.get("failures") if isinstance(data, dict) else None
        if not isinstance(failures, list) or failures:
            return f"Studio report {report} lists failures: {failures!r}"[:600]
    if marker and marker not in log_text_since(offset):
        return f"Studio output has no {marker!r} pass line"
    return None


def record_gate(step: str, lane: str, commands: list, report: str | None, marker: str | None,
                commit: str, src_hash: str | None, game_name: str, seconds: float) -> None:
    record_pass({
        "at": time.strftime("%FT%T%z"),
        "game": game_name,
        "step": step,
        "coverage": lane,
        "commit": commit,
        "source_hash": src_hash,
        "gate_key": gate_key(step, commands, report, marker),
        "commands": commands,
        "seconds": round(seconds, 1),
    })


def interrupted(*_) -> None:
    raise KeyboardInterrupt


# proposed(claude, 2026-12-15): every "STOPPED" below protects the live game from an unsaved, stale,
# half-built or unconfirmed release.
def run(args: argparse.Namespace, game: dict) -> None:
    repo = Path(game["dir"]).expanduser()
    # owner(2026-12-19): "Yes + Go ahead with all those weight cuts"
    all_profiles = bool(getattr(args, "all_profiles", False))
    studio_full = game.get("studio_all_profiles", game.get("studio", [])) if all_profiles else game.get("studio", [])
    sources = game.get("sources", DEFAULT_SOURCES)
    commit = git(repo, "rev-parse", "HEAD").stdout.strip()
    rows, damaged = factory.publish_rows(args.game)
    live = next((str(row["commit"]) for row in reversed(rows) if row.get("commit")), None)
    published = any(type(row.get("version")) is int for row in rows)
    if args.publish:
        require_saved(repo, sources)
        if not studio_full:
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
        # proposed(claude, 2026-12-15): while nobody knows what is live, another upload could bury it.
        if damaged or rows and (type(rows[-1].get("version")) is not int or rows[-1]["version"] < 1):
            why = "a damaged line in the release log may hide a newer publish" if damaged else \
                "the outcome of the last publish is unknown"
            sys.exit(f"STOPPED, nothing published: {why} ({factory.publish_log()}). Check Creator Hub > Version "
                     f"History, then: python3 scripts/factory.py record-publish {args.game} --version N --commit SHA")
        # proposed(claude, 2026-12-14): never put an older or side version over what is live.
        if live and git(repo, "merge-base", "--is-ancestor", live, "HEAD").returncode:
            sys.exit("STOPPED, nothing published: this copy is missing changes that are already live.")

    base_ok = bool(published and live and not damaged
                   and git(repo, "merge-base", "--is-ancestor", live, "HEAD").returncode == 0)
    changed = changed_paths(repo, live, sources) if base_ok else None
    if changed is None:
        base_ok = False
        changed = []
    first_release = not published or not live
    lane, light_plan = "full", None
    if args.lane == "full":
        print("== lane full: forced", flush=True)
    else:
        if not base_ok:
            reason = "first release (never reuses or takes the light lane)" if first_release else \
                "no known live commit to compare the change against"
            if args.lane == "light":
                sys.exit(f"STOPPED, nothing built: --lane light refused: {reason}.")
            print(f"== lane full: {reason}", flush=True)
        else:
            light_plan, reason = build_light_plan(game, changed, args)
            if light_plan:
                lane = "light"
                shown = ", ".join(changed[:5]) + (f" (+{len(changed) - 5} more)" if len(changed) > 5 else "")
                print(f"== lane light: UI-only change in {shown}", flush=True)
            else:
                if args.lane == "light":
                    sys.exit(f"STOPPED, nothing built: --lane light refused: {reason}.")
                print(f"== lane full: {reason}", flush=True)

    if lane == "light":
        check_cmds, studio_cmds = light_plan["checks"], light_plan["studio"]
        active_report, active_marker = light_plan["report"], light_plan["marker"]
    else:
        check_cmds, studio_cmds = list(game["checks"]), list(studio_full)
        active_report, active_marker = game.get("studio_report"), game.get("studio_marker")
    full_check_key = gate_key("checks", list(game["checks"]), None, None)
    full_studio_key = gate_key("studio", list(studio_full), game.get("studio_report"), game.get("studio_marker"))
    active_check_key = gate_key("checks", check_cmds, None, None)
    active_studio_key = gate_key("studio", studio_cmds, active_report, active_marker)

    src_hash = source_hash(repo, sources)
    # --lane full forces a fresh stack; first releases and damaged/unknown histories never reuse.
    can_reuse = base_ok and src_hash is not None and args.lane != "full"
    records = read_passes(HOME) if can_reuse else []

    reused_checks = False
    if can_reuse:
        found = find_pass(records, args.game, "checks", commit, src_hash, lane, active_check_key, full_check_key)
        if found:
            print(f"REUSED checks: passed {found.get('at')} on {commit} ({src_hash})", flush=True)
            if found.get("coverage") != lane:
                print(f"   (full-stack pass covers the {lane} lane)", flush=True)
            reused_checks = True
    if not reused_checks:
        started = time.monotonic()
        for command in check_cmds:
            shell(command, repo)
        after = source_hash(repo, sources)
        if after == src_hash:
            record_gate("checks", lane, check_cmds, None, None, commit, src_hash, args.game, time.monotonic() - started)
        else:
            print("checks passed but not recorded: the game's sources changed during the run",
                  file=sys.stderr, flush=True)

    # A game is tested on the Roblox account it belongs to. Seats >= 2 are walled off in isolated boxes,
    # so they neither wait for nor block seat 1; the release itself goes through Open Cloud.
    seat_num = int(game.get("seat") or 1)
    boxed_seat = seat_num >= 2
    wait_seat = getattr(args, "wait_seat", 0.0)
    wait_arg = ["--wait", str(wait_seat)] if wait_seat and wait_seat > 0 else []
    if boxed_seat:
        studio_wrapped = [shlex.join([sys.executable, str(SEAT), "--seat", str(seat_num), *wait_arg,
                                      "--limit", "7200", "--", "sh", "-c", c]) for c in studio_cmds]
    else:
        studio_wrapped = studio_cmds

    reused_studio = False
    if can_reuse:
        found = find_pass(records, args.game, "studio", commit, src_hash, lane, active_studio_key, full_studio_key)
        if found:
            print(f"REUSED studio: passed {found.get('at')} on {commit} ({src_hash})", flush=True)
            if found.get("coverage") != lane:
                print(f"   (full-stack pass covers the {lane} lane)", flush=True)
            reused_studio = True

    context = contextlib.nullcontext() if boxed_seat else studio_seat.held(args.publish, wait=wait_seat, root=HOME)
    try:
        with context:
            if not reused_studio:
                started_wall = time.time()
                log_start = log_offset()
                started = time.monotonic()
                try:
                    for command in studio_wrapped:
                        # A capture suite takes about 50 minutes; a seat-2 job may also queue when asked to.
                        shell(command, repo, STUDIO_TIMEOUT, studio=True)
                finally:
                    # A capture that fails can leave its Studio open, which blocks the next job. Seat 2's box
                    # closes with its job; on seat 1, close only the windows this job opened.
                    if not boxed_seat and (mark := os.environ.get(studio_seat.JOB_MARK)):  # no mark would match any job
                        studio_seat.close_leftovers(mark, any_place=True)
                problem = validate_studio(game, lane, light_plan, repo, started_wall, log_start)
                if problem:
                    sys.exit(f"STOPPED, nothing published: {problem}.")
                after = source_hash(repo, sources)
                if after == src_hash:
                    record_gate("studio", lane, studio_cmds, active_report, active_marker, commit, src_hash,
                                args.game, time.monotonic() - started)
                else:
                    print("Studio passed but not recorded: the game's sources changed during the run",
                          file=sys.stderr, flush=True)
            place = repo / game["out"]
            place.parent.mkdir(parents=True, exist_ok=True)
            place.unlink(missing_ok=True)  # never publish a leftover build
            shell(game["build"], repo)  # after the playtest: captures rebuild with debug settings on
            if not place.is_file() or not place.stat().st_size:
                sys.exit(f"STOPPED, nothing published: the build did not write {place}.")
            data = place.read_bytes()
    except TimeoutError:
        sys.exit("STOPPED, nothing published: the Studio seat never came free (busy; see holder above).")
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
    parser.add_argument("--lane", choices=("auto", "full", "light"), default="auto",
                        help="auto: light only for declared UI-only changes; full: force every check; light: refuse non-UI")
    parser.add_argument("--wait-seat", type=float,
                        default=float(os.environ.get("GAME_RUN_SEAT_WAIT", "0") or 0),
                        help="seconds to queue for a busy Studio seat (default 0: report the holder and stop)")
    parser.add_argument("--all-profiles", action="store_true",
                        help="run game['studio_all_profiles'] (e.g. all 4 viewports) instead of default studio command")
    parser.add_argument("--light-shots", default="", help="affected-screen shot(s) for the light-lane Studio capture")
    parser.add_argument("--light-profiles", default="", help="profile(s) for the light-lane Studio capture")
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