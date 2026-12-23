"""One daily round: whose turn it is, running the agent, stopping everything it started, and saying how it went.

What happened is kept in the private folder (daily.json), so `./ro today` and `./ro start` can tell when rounds fail.
"""

from __future__ import annotations

import datetime as dt
import os
import re
import shutil
import signal
import subprocess
import tempfile
import threading

from . import sandbox, store

AGENTS = sandbox.AGENTS
LONGEST = 2 * 60 * 60  # seconds a round may take
QUIET = 2.5  # days without a round before that is said

ASK = ("You look after this person's Roblox game. Read AGENTS.md in this folder, then run ./ro today and do everything "
       "it lists for you, most important first, inside the limits it shows. Nobody is there to answer you now, so never "
       "wait for a reply: the one thing you need from the person goes into the note. Finish with ./ro today --note.")
ALONE = (" In this round you can only change files in my-games. Do not try to set a limit, connect an account or change "
         "the daily round: that is for the person.")
CLOSED = " There is no internet and no connected account here: build and check, and leave the rest for the chat."

# What the agent's own words usually mean, in words for the person, with what to do about it.
REASONS = (
    (r"not logged in|/login|log ?in again|unauthori[sz]ed|authenticat|invalid api key|401",
     "the agent app is signed out. Open it once and sign in"),
    (r"usage limit|rate limit|quota|credit balance|out of credits|429",
     "the agent app's plan has no use left for now. It can work again when the limit starts over"),
    (r"network|connection|could not resolve|offline|getaddrinfo|ENOTFOUND", "there was no internet at that time"),
    (r"unknown (option|argument)|unexpected argument|unrecognized", "the agent app is too old. Update it"),
)


def state_file():
    return store.private_home() / "daily.json"


def state() -> dict:
    try:
        return store.read_facts(state_file())
    except (store.Stop, OSError):
        return {}


def running() -> bool:
    """Is a round working right now? Its own lock says so, which nothing inside the round can take away."""
    if os.environ.get("OPENRO_ROUND"):
        return True
    try:
        with store.only_one("daily", wait=0.2, needed=False):
            return False
    except store.Stop:
        return True


def running_inside() -> bool:
    """Is this command part of a round's own work, with nobody there?"""
    return bool(os.environ.get("OPENRO_ROUND"))


def refuse_in_round(what: str) -> None:
    if running():
        raise store.Stop(f"A daily round is working right now, and {what} is only done with the person there. Write what "
                         "you need in the note. If you are with the person now, try again when the round has ended.")


def turn(known: dict) -> str | None:
    """Every game that is online, and the one they worked on last, one after the other."""
    games = store.games()
    if not games:
        return None
    latest = store.in_order(games)[0]
    wanted = {slug for slug, game in games.items() if game.get("stage") == "live" or game.get("universeId")} | {latest}
    turns = known.get("turns") or {}
    return min(sorted(wanted), key=lambda slug: (turns.get(slug, 0), slug != latest))


def _family(top: int) -> list[int]:
    """Every program that was started from this one, however deep. Some leave the group they were started in."""
    try:
        said = subprocess.run(["ps", "-A", "-o", "pid=", "-o", "ppid="], capture_output=True, text=True, timeout=30,
                              check=False).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    below: dict[int, list[int]] = {}
    for row in said.split("\n"):
        if row.strip():
            child, parent = map(int, row.split())
            below.setdefault(parent, []).append(child)
    found = list(below.get(top, []))
    for one in found:
        found += below.get(one, [])
    return found


def _signal(send, target: int, number: int) -> None:
    try:
        send(target, number)
    except OSError:
        pass  # it has ended already


def stop_all(child: subprocess.Popen) -> None:
    """The agent and every helper it started."""
    if os.name == "nt":
        if child.poll() is None:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(child.pid)], capture_output=True, timeout=60, check=False)
        return
    family = _family(child.pid) if child.poll() is None else []
    _signal(os.killpg, child.pid, signal.SIGTERM)  # asked first, so it can end its own helpers
    for pid in family:
        _signal(os.kill, pid, signal.SIGTERM)
    try:
        child.wait(5)
    except subprocess.TimeoutExpired:
        pass
    _signal(os.killpg, child.pid, signal.SIGKILL)
    for pid in family:
        _signal(os.kill, pid, signal.SIGKILL)
    child.wait()


def _stopped(*_):
    raise KeyboardInterrupt


def start_agent(words: list[str], closed: bool) -> tuple[str, int]:
    """What it said and how it ended. It writes into a file: a helper that holds a pipe would keep us waiting."""
    env = {**os.environ, "OPENRO_ROUND": "closed" if closed else "1"}
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
    main = threading.current_thread() is threading.main_thread()
    before = signal.signal(signal.SIGTERM, _stopped) if main else None
    try:
        with tempfile.TemporaryFile() as out:
            child = subprocess.Popen(words, cwd=store.ROOT, env=env, stdin=subprocess.DEVNULL, stdout=out,
                                     stderr=subprocess.STDOUT, **flags)
            try:
                code, end = child.wait(LONGEST), ""
            except subprocess.TimeoutExpired:
                code, end = 1, "\nIt took longer than two hours and was stopped."
            except KeyboardInterrupt:
                code, end = 1, "\nThe round was stopped before it was done."
            finally:
                stop_all(child)
            out.seek(max(0, out.seek(0, os.SEEK_END) - 200_000))
            return out.read().decode("utf-8", "replace") + end, code
    finally:
        if main:
            signal.signal(signal.SIGTERM, before or signal.SIG_DFL)


def _log(text: str) -> None:
    log = store.games_home() / "daily.log"
    # The agent writes in that folder. A link put in the log's place must not make us copy what it points to.
    before = log.read_text(encoding="utf-8", errors="replace")[-200_000:] if log.is_file() and not log.is_symlink() else ""
    store.write_text(log, f"{before}\n== {store.now()} {text}\n")


def _why(said: str, code: int) -> str:
    if "was stopped" in said[-200:]:
        return "it did not finish and was stopped"
    for signs, words in REASONS:
        if code and re.search(signs, said[-3000:], re.IGNORECASE):
            return words
    return ("it started but did not finish its work" if not code else
            "the agent app ended with an error. What it said is at the end of my-games/daily.log")


def _notes(slug: str | None) -> bytes:
    path = store.game_dir(slug) / "notes.md" if slug else None
    return path.read_bytes() if path and path.is_file() and not path.is_symlink() else b""


def _round(name: str, known: dict) -> tuple[str, int, str]:
    program = shutil.which(name) if name in AGENTS else None
    if not program:
        why = (f"{name} is not on this computer any more" if name in AGENTS else
               f"{name} can no longer be started by the computer. Set it up again with ./ro schedule")
        _log(f"(exit 1)\n{why}")
        return why, 1, ""
    slug = turn(known)
    known["count"] = known.get("count", 0) + 1
    if slug:
        known["turns"] = {**(known.get("turns") or {}), slug: known["count"]}
        store.write_json(state_file(), known)
    closed = name in sandbox.WITHOUT_KEYS
    ask = ASK + ALONE + (CLOSED if closed else "")
    if slug:
        ask += f" Today's game is {slug}: use ./ro today {slug}"
    before = _notes(slug), store.games().get(slug, {}).get("touched")
    store.games_home().mkdir(parents=True, exist_ok=True)
    said, code = start_agent([program, *AGENTS[name](ask, store.private_home())], closed)
    _log(f"{slug or ''} (exit {code})\n{said}")
    if slug and before[1] and slug in store.games():
        # The round's own work must not change which game the person is asked about next.
        game = store.games()[slug]
        store.write_json(store.game_dir(slug) / "game.json", {**game, "touched": before[1]})
    worked = not code and (not slug or _notes(slug) != before[0])
    return ("" if worked else _why(said, code)), (0 if worked else code or 1), slug or ""


def one_round() -> int:
    """Started by the scheduler. Writes what the agent said to my-games/daily.log."""
    with store.only_one("daily", wait=1):
        known = state()
        if known.get("open"):
            known["fails"] = known.get("fails", 0) + 1
        known.update(tried=store.now(), open=True)
        store.write_json(state_file(), known)
        why, code = "Open-Ro could not run it. See my-games/daily.log", 1
        try:
            why, code, _ = _round((store.person().get("daily") or {}).get("with") or "", known)
        except store.Stop as problem:
            why = str(problem)
            raise
        finally:
            known.update(open=False, why=why, fails=known.get("fails", 0) + 1 if code else 0)
            store.write_json(state_file(), known)
    return code


def _days_since(moment: str) -> float:
    try:
        return (dt.datetime.now().timestamp() - store.stamp(moment)) / 86400
    except (TypeError, ValueError):
        return 0.0


def trouble() -> str | None:
    """One sentence for the person when the daily round is not doing its job."""
    daily = store.person().get("daily")
    if not isinstance(daily, dict):
        return None
    known, again = state(), "Set it up again with ./ro schedule, or turn it off with ./ro schedule --off."
    latest = max((str(known.get(key) or "") for key in ("since", "tried")), key=lambda one: -_days_since(one) if one else -1e9)
    if daily.get("with") == "app":
        noted = [f"{game['lastRound']}T23:59:00+00:00" for game in store.games().values() if game.get("lastRound")]
        if known.get("since") and all(_days_since(one) > QUIET for one in [known["since"], *noted]):
            return f"The daily round in your app has left no note for days. Check that the task is still there and on. {again}"
        return None
    if known.get("open") and not running():
        return "The last daily round was cut off before it was done. If it happens again, see my-games/daily.log."
    if known.get("fails") and not known.get("open"):
        times = "once" if known["fails"] == 1 else f"{known['fails']} times"
        return f"The daily round has failed {times} in a row: {known.get('why')}."
    if latest and _days_since(latest) > QUIET:
        return (f"The daily round has not run for {int(_days_since(latest))} days. The computer has to be on, with you signed "
                f"in, at {daily.get('at')}. {again}")
    return None


def began() -> None:
    """A new setup: earlier failures are over."""
    known = state()
    known.update(since=store.now(), fails=0, open=False)
    known.pop("tried", None)
    store.write_json(state_file(), known)
