#!/usr/bin/env python3
"""Run one Studio job on a shared seat: studio_seat.py [--seat 2] [--publish] [--wait SEC] -- command ...

Two things sign Studio out, and this file guards both (measured from Studio's logs, 14 Dec 2026):
stopping Studio within ~30 s of it renewing its sign-in loses the new token, and the next start is revoked;
signing the same account into a second Studio revokes the first. So never `flatpak kill` or `timeout` a
Studio: use --close and --limit. Exit 76 means Studio is signed out (playbook workflow 03 item 33; run the
sign-in job with --signin).

One Studio at a time: the job starts only when no other Studio is open (--reuse to use the open one). A publish jumps the line: while one is waiting, ordinary jobs hold back. Ordinary jobs run in the order they
asked, and every job's wait and hold time is added to studio-seat.log.

--seat 2 runs the same, unchanged command in a box of its own: its own Wine prefix and Roblox sign-in, X
displays, network (so its Studio MCP), flatpak instance list and /tmp. Nothing inside can see, drive, publish
or close seat 1's Studio, and nothing outside sees seat 2's. Seat 2 has to be signed into a different Roblox
account from seat 1 (the same account on both revokes one). The box starts with no X server, so the job starts
its own, and two jobs on the two seats must not build into the same checkout.
After a seat 1 job ends, Studio instances it opened on a place under ~/Work/scratch or /tmp are closed safely
(a --signin job: whatever it opened). "It opened" means the job's mark (STUDIO_SEAT_JOB in the environment) is
on a process in the window: a window the job did not start, such as one the owner opens meanwhile, is left
alone, and so are --reuse jobs. So is a job's window holding a Studio the job did not launch: Vinegar runs
one copy, so what the owner opens meanwhile starts inside that window. A bare --close from inside a job
follows the same two rules; from outside any job, or naming an instance, it stops what it says.
A job that starts its own `Xvfb` gets the same screen drawn by the graphics card (studio_screen/Xvfb), many times
faster for Studio; STUDIO_SEAT_GPU=0 keeps plain Xvfb.
Plain `flock ~/Work/scratch/studio-seat.lock` users still exclude these jobs, but only jobs run
through this file yield to a publish. Exit 75 means the seat never came free.

A busy seat is reported at once: holder PID, its command line, how long it has held the seat and the
job's queue position. Jobs no longer wait by default: a busy seat exits 75 immediately. Pass
--wait SEC (or STUDIO_SEAT_WAIT=SEC) only when this job should really queue that long.
"""
import argparse
import contextlib
import datetime
import fcntl
import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

import seat_resources

POLL_SEC = 0.5
VINEGAR_DATA = Path.home() / ".var/app/org.vinegarhq.Vinegar/data"
TOKEN_SAVE_SEC = 35  # Studio's refreshed sign-in reaches disk only when wineserver next saves (every 30s)
SIGNED_OUT = 76
SCREEN_SHIM = Path(__file__).resolve().parent / "studio_screen"  # its Xvfb draws a job's screen on the graphics card
JOB_MARK = "STUDIO_SEAT_JOB"  # in a job's environment, so a window it opened can be told from any other
EMPTY_SEC = 300  # how long a job's window may sit with no Studio in it before the next job closes it
FAST_STARVE_SEC = 900  # seconds an older normal ticket waits before a fresh fast ticket yields (env STUDIO_SEAT_STARVE_SEC)
_TICKET_RE = re.compile(r"^([01])-(\d+)-(\d+)$")


def try_lock(f, how):
    try:
        fcntl.flock(f, how | fcntl.LOCK_NB)
        return True
    except BlockingIOError:
        return False


def publish_waiting(first):
    if try_lock(first, fcntl.LOCK_EX):
        fcntl.flock(first, fcntl.LOCK_UN)
        return False
    return True


def holder_file(root, tag=""):
    return root / f"studio-seat{tag}.holder"


def _proc_cmdline(pid):
    try:
        parts = [p for p in Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0") if p]
        return " ".join(p.decode("utf-8", "replace") for p in parts)
    except OSError:
        return ""


def _proc_age(pid):
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
        fields = stat[stat.rfind(")") + 2:].split()
        ticks = int(fields[19]) / os.sysconf("SC_CLK_TCK")
        for line in Path("/proc/stat").read_text().splitlines():
            if line.startswith("btime "):
                return max(0.0, time.time() - (int(line.split()[1]) + ticks))
    except (OSError, ValueError, IndexError):
        pass
    return None


def _pid_alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def _pid_holds_lock(pid, lock_path):
    target = lock_path.resolve()
    try:
        entries = list(Path(f"/proc/{pid}/fd").iterdir())
    except OSError:
        return False
    for fd in entries:
        try:
            if Path(os.readlink(fd)).resolve() == target:
                return True
        except OSError:
            continue
    return False


def seat_holder(root, tag, lock_path):
    """Who holds studio-seat{tag}.lock: our holder file first, then /proc fd scanning for plain flock users."""
    path = holder_file(root, tag)
    try:
        data = json.loads(path.read_text())
        pid = data.get("pid")
        if isinstance(pid, int) and pid != os.getpid() and _pid_alive(pid) and _pid_holds_lock(pid, lock_path):
            started = data.get("started")
            held = max(0.0, time.time() - float(started)) if isinstance(started, (int, float)) else _proc_age(pid)
            return {"pid": pid, "cmdline": data.get("cmdline") or _proc_cmdline(pid), "held": held,
                    "publish": bool(data.get("publish"))}
        path.unlink(missing_ok=True)
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        pass
    target = lock_path.resolve()
    found = []
    try:
        procs = [p for p in Path("/proc").iterdir() if p.name.isdigit()]
    except OSError:
        procs = []
    for proc in procs:
        pid = int(proc.name)
        if pid == os.getpid():
            continue
        if _pid_holds_lock(pid, target):
            found.append(pid)
    if not found:
        return None
    # A child can inherit the lock fd; the oldest process is the job that actually took the seat.
    pid = max(found, key=lambda p: (_proc_age(p) or 0.0))
    age = _proc_age(pid)
    return {"pid": pid, "cmdline": _proc_cmdline(pid), "held": age, "publish": False}


def queue_position(place):
    if place is None:
        return None
    try:
        names = sorted(p.name for p in place.parent.iterdir() if _TICKET_RE.match(p.name))
    except OSError:
        return None
    if place.name not in names:
        return {"position": 1, "total": max(1, len(names) + 1)}
    return {"position": names.index(place.name) + 1, "total": len(names)}


def busy_report(root, tag, place, publish, seat_path, number):
    holder = seat_holder(root, tag, seat_path)
    parts = [f"studio_seat: seat {number} is busy"]
    if holder:
        age = f"{holder['held']:.0f}s" if holder.get("held") is not None else "unknown"
        what = "publish job" if holder.get("publish") else "job"
        parts.append(f"held by PID {holder['pid']} ({what}) for {age}: {holder.get('cmdline') or '<cmdline unavailable>'}")
    elif studio_open():
        parts.append("a Studio not started by a seat job is open on the seat")
    else:
        parts.append("holder not visible in /proc")
    if not publish:
        try:
            with open(root / f"studio-publish{tag}.lock", "a") as first:
                if publish_waiting(first):
                    parts.append("a publish is waiting for the seat")
        except OSError:
            pass
    if publish:
        parts.append("queue position: publish lane")
    else:
        q = queue_position(place)
        if q:
            parts.append(f"queue position {q['position']}/{q['total']}")
        elif place is None:
            parts.append("queue position: reuse job")
    return "; ".join(parts)


def studio_logs(seat=1):
    data = "vinegar" if seat == 1 else f"seat{seat}/vinegar"  # inside a boxed seat its data is at seat 1's path
    return Path(os.environ.get("STUDIO_SEAT_LOGS") or VINEGAR_DATA / data / "appdata/Roblox/logs")


# proposed(claude, 2026-12-14): the exit-76 check, so a signed-out Studio is not queued on job after job.
def signed_out(logs):
    """True when the last thing Studio's logs say about the sign-in is that it failed. No logs: unknown, so False."""
    for log in sorted(logs.glob("*_Studio_*.log"), key=lambda p: p.stat().st_mtime, reverse=True):
        last_ok = last_bad = ""
        for line in log.read_text(errors="ignore").splitlines():
            if "login [end][success]" in line:
                last_ok = max(last_ok, line.split(",", 1)[0])
            elif "Token has been revoked" in line or "login [end][failure]" in line:
                last_bad = max(last_bad, line.split(",", 1)[0])
        if last_ok or last_bad:
            return last_bad > last_ok
    return False


def close_studio(instances=()):
    """The only safe way to stop Studio: give a renewed sign-in time to reach disk, then end it."""
    time.sleep(token_save_wait(studio_logs()))
    if not instances:
        ps = subprocess.run(["flatpak", "ps", "--columns=instance,application"], capture_output=True, text=True)
        instances = [line.split()[0] for line in ps.stdout.splitlines() if "org.vinegarhq.Vinegar" in line]
    for instance in instances:
        subprocess.run(["flatpak", "kill", str(instance)], capture_output=True)


def vinegar_instances():
    """(instance, pids) of running Vinegar flatpaks. `flatpak ps` can go on listing a wrapper pid that has
    exited while its sandbox (child-pid) still runs Vinegar, so both are kept."""
    ps = subprocess.run(["flatpak", "ps", "--columns=instance,pid,child-pid,application"],
                        capture_output=True, text=True)
    found = []
    for line in ps.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[-1] == "org.vinegarhq.Vinegar":
            found.append((parts[0], [int(p) for p in parts[1:-1] if p.isdigit()]))
    return found


def automation_place(pid):
    """True when the process command line names a place (.rbxl/.rbxlx) under ~/Work/scratch or /tmp, or a build
    output (in a build/ folder): tools rebuild those, so nobody keeps work in them."""
    roots = [(Path.home() / "Work" / "scratch").resolve(), Path("/tmp").resolve()]
    try:
        args = [a for a in Path(f"/proc/{pid}/cmdline").read_bytes().decode("utf-8", "ignore").split("\0") if a]
    except OSError:
        return False
    try:
        cwd = Path(os.readlink(f"/proc/{pid}/cwd"))
    except OSError:
        cwd = None
    for arg in args:
        if arg.startswith("-") or Path(arg).suffix.lower() not in (".rbxl", ".rbxlx"):
            continue
        try:
            place = Path(arg).expanduser()
            if not place.is_absolute():
                if cwd is None:
                    continue
                place = cwd / place
            place = place.resolve()
        except (OSError, RuntimeError):
            continue
        if place.parent.name == "build" or any(place.is_relative_to(root) for root in roots):
            return True
    return False


def tree(pid):
    """pid and every process under it."""
    todo = [pid]
    while todo:
        p = todo.pop()
        yield p
        try:
            for task in Path(f"/proc/{p}/task").iterdir():
                todo += [int(c) for c in (task / "children").read_text().split()]
        except OSError:
            continue


def proc_list(pid, name):
    try:
        return Path(f"/proc/{pid}/{name}").read_bytes().split(b"\0")
    except OSError:
        return []


def studios(pid):
    """The Studio processes in the tree under pid."""
    return [p for p in tree(pid) if (proc_list(p, "cmdline") or [b""])[0].endswith(b"RobloxStudioBeta.exe")]


def has_studio(pid):
    return bool(studios(pid))


def places(pid):
    """The places on a process's command line."""
    return {arg.replace(b"\\", b"/") for arg in proc_list(pid, "cmdline")
            if arg.lower().endswith((b".rbxl", b".rbxlx"))}


def holds_another_studio(pids):
    """True when a window has a Studio it was not launched for. Vinegar runs one copy, so what the owner opens
    while a job's window is up starts inside that window (measured 14 Dec 2026), and closing it would close his."""
    running = {p for pid in pids for p in studios(pid)}
    launched = set().union(*map(places, pids))
    return len(running) > 1 or any(places(p) != launched for p in running)


def opened_by_a_job(pids, mark=None):
    """True when a process in the window carries a seat job's mark (with `mark`, that job's). flatpak hands the
    job's environment to what runs in the sandbox, not to its bwrap, so the whole tree is looked at."""
    want = f"{JOB_MARK}={mark or ''}".encode()
    return any(entry == want if mark else entry.startswith(want)
               for pid in pids for p in tree(pid) for entry in proc_list(p, "environ"))


def empty_leftovers():
    """Instances a seat job opened on an automation place that have no Studio left in them."""
    return [instance for instance, pids in vinegar_instances()
            if any(map(automation_place, pids)) and opened_by_a_job(pids) and not any(map(has_studio, pids))]


def close_leftovers(mark, any_place=False):
    """Safely close Studio instances this job opened (on an automation place, unless any_place) and left running."""
    leftovers = []
    for instance, pids in vinegar_instances():
        if not (opened_by_a_job(pids, mark) and (any_place or any(map(automation_place, pids)))):
            continue
        if holds_another_studio(pids):
            print(f"studio_seat: leaving window {instance} open: it holds a Studio this job did not launch",
                  file=sys.stderr, flush=True)
        else:
            leftovers.append(instance)
    if leftovers:
        close_studio(leftovers)


def give_up(*_):
    raise TimeoutError


def take_ticket(root, tag="", fast=False):
    """A place in line. Fast (<5 min) tickets sort ahead of normal ones; the lock lasts as long as the job does."""
    (root / f"studio-queue{tag}").mkdir(exist_ok=True)
    prefix = "0" if fast else "1"
    path = root / f"studio-queue{tag}" / f"{prefix}-{time.time_ns():020d}-{os.getpid()}"
    ticket = open(path, "a")
    fcntl.flock(ticket, fcntl.LOCK_EX)
    return path, ticket


def _ticket_info(path):
    m = _TICKET_RE.match(path.name)
    if not m:
        return None
    lane, ns_str, pid_str = m.groups()
    ns = int(ns_str)
    try:
        mtime = path.stat().st_mtime
    except FileNotFoundError:
        return "missing"
    return (lane == "0", ns, int(pid_str), min(ns / 1e9, mtime))


def _ticket_beats(other_path, mine_path, starve_sec, now):
    other = _ticket_info(other_path)
    if other == "missing":
        return False
    mine = _ticket_info(mine_path)
    if other is None or mine is None or mine == "missing":
        return other_path.name < mine_path.name
    o_fast, o_ns, o_pid, o_created = other
    m_fast, m_ns, m_pid, m_created = mine
    if o_fast == m_fast:
        return other_path.name < mine_path.name
    o_key = (o_created, o_ns, o_pid)
    m_key = (m_created, m_ns, m_pid)
    if not o_fast and m_fast:
        return o_key < m_key and (now - o_created) >= starve_sec
    return not (m_key < o_key and (now - m_created) >= starve_sec)


def my_turn(mine, starve_sec=None, now=None):
    if starve_sec is None:
        starve_sec = float(os.environ.get("STUDIO_SEAT_STARVE_SEC", FAST_STARVE_SEC))
    now = time.time() if now is None else now
    for other in sorted(mine.parent.iterdir()):
        if other.name == mine.name:
            continue
        if not _ticket_beats(other, mine, starve_sec, now):
            continue
        try:
            with open(other) as f:
                if not try_lock(f, fcntl.LOCK_EX):
                    return False
                other.unlink(missing_ok=True)
        except FileNotFoundError:
            pass
    return True


def studio_open():
    """A Studio that is running while nobody holds the seat was started around it."""
    check = os.environ.get("STUDIO_SEAT_BUSY", "flatpak ps --columns=application | grep -q org.vinegarhq.Vinegar")
    return subprocess.run(check, shell=True, capture_output=True).returncode == 0


def _is_boxed_env():
    val = os.environ.get("STUDIO_SEAT", "")
    return val.isdigit() and int(val) >= 2


def boxed(command, seat_num=2):
    """The command that runs `command` as isolated boxed seat N (>= 2)."""
    if seat_num < 2:
        sys.exit(f"studio_seat: boxed seat must be >= 2 (got {seat_num})")
    seat_dir = VINEGAR_DATA / f"seat{seat_num}" / "vinegar"
    if not seat_dir.is_dir():
        sys.exit(f"studio_seat: seat {seat_num} is not set up on this machine")
    runtime = Path.home() / "Work" / "scratch" / f"studio-seat{seat_num}-runtime"
    runtime.mkdir(mode=0o700, parents=True, exist_ok=True)
    mine = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    tmp = f"/tmp/claude-{os.getuid()}"  # agents' scratch folders stay shared, so job paths keep working
    return ["pasta", "--config-net", "-q",
            "-t", "none", "-u", "none", "-T", "none", "-U", "none", "--no-map-gw", "--",  # no loopback either way: MCP stays private
            "bwrap", "--unshare-user", "--uid", str(os.getuid()), "--gid", str(os.getgid()),
            "--unshare-pid", "--die-with-parent", "--dev-bind", "/", "/", "--proc", "/proc",
            "--perms", "1777", "--tmpfs", "/tmp", "--perms", "1777", "--dir", "/tmp/.X11-unix",
            "--bind-try", tmp, tmp,
            "--bind", str(seat_dir), str(VINEGAR_DATA / "vinegar"), "--bind", str(runtime), mine,
            "--setenv", "STUDIO_SEAT", str(seat_num), "--setenv", "DISPLAY", ":99", "--unsetenv", "WAYLAND_DISPLAY",
            "dbus-run-session", "--", sys.executable, str(Path(__file__).resolve()), "--inside", "--", *command]


def token_save_wait(logs, now=time.time):
    """Seconds to leave Studio running so a sign-in it has just refreshed is not lost with the box."""
    newest = 0.0
    for log in logs.glob("*_Studio_*.log"):
        try:
            if now() - log.stat().st_mtime > 600:
                continue
            for line in log.read_text(errors="ignore").splitlines():
                if "Retrieved new access token" in line:
                    stamp = line.split(",", 1)[0].replace("Z", "+00:00")
                    newest = max(newest, datetime.datetime.fromisoformat(stamp).timestamp())
        except (OSError, ValueError):
            continue
    return max(0.0, newest + TOKEN_SAVE_SEC - now())


@contextlib.contextmanager
def held(publish, wait=0, root=None, reuse=False, label=None, number=1, signin=False, fast=False):
    """Hold a Studio seat, with no other Studio open on it unless `reuse`. A publish goes first.

    A busy seat is described at once (holder PID, command line, how long held, queue position).
    wait=0 (the default) stops at once instead of queueing; pass wait > 0 to queue that long.
    Raises TimeoutError if the seat never comes free.
    """
    if _is_boxed_env():  # inside a boxed seat: the outer job holds it; never take seat 1's lock
        if publish:
            sys.exit("studio_seat: publish on seat 1")
        with open(os.devnull) as outer:
            yield outer
        return
    root = Path(root or os.environ.get("STUDIO_SEAT_DIR", Path.home() / "Work" / "scratch"))
    root.mkdir(parents=True, exist_ok=True)
    asked = time.monotonic()
    deadline = asked + max(0.0, wait)
    warned = False
    last_report = None
    empty_since = {}
    empty_sec = float(os.environ.get("STUDIO_SEAT_EMPTY_SEC", EMPTY_SEC))
    # A publish has its own lane, and a --reuse job drives the Studio the head of the line may be waiting out.
    tag = "" if number == 1 else str(number)
    place, ticket = (None, None) if publish or reuse else take_ticket(root, tag, fast=fast)
    holder = holder_file(root, tag)

    def timed_out():
        if ticket is not None:
            ticket.close()
        if place is not None:
            place.unlink(missing_ok=True)
        raise TimeoutError

    try:
        with open(root / f"studio-publish{tag}.lock", "a") as first, open(root / f"studio-seat{tag}.lock", "a") as seat:
            def report_busy():
                nonlocal last_report
                text = busy_report(root, tag, place, publish, root / f"studio-seat{tag}.lock", number)
                if text != last_report:
                    print(text, file=sys.stderr, flush=True)
                    last_report = text

            if publish:
                fcntl.flock(first, fcntl.LOCK_SH)  # held until this job ends; ordinary jobs see it and hold back
            holder_written = False
            try:
                while True:
                    saw_seat_busy = False
                    if publish:
                        # A publish competes even with plain flock waiters; try once, then wait only if asked.
                        got = try_lock(seat, fcntl.LOCK_EX)
                        if not got:
                            saw_seat_busy = True
                            report_busy()
                            if time.monotonic() >= deadline:
                                timed_out()
                            signal.signal(signal.SIGALRM, give_up)
                            signal.setitimer(signal.ITIMER_REAL, max(deadline - time.monotonic(), 0.1))
                            try:
                                fcntl.flock(seat, fcntl.LOCK_EX)
                                got = True
                            finally:
                                signal.setitimer(signal.ITIMER_REAL, 0)
                    else:
                        got = (place is None or my_turn(place)) and not publish_waiting(first) and try_lock(seat, fcntl.LOCK_EX)
                        if got and publish_waiting(first):
                            fcntl.flock(seat, fcntl.LOCK_UN)
                            got = False
                        if not got:
                            saw_seat_busy = True
                    if got:
                        if reuse or number != 1 or not studio_open():  # seat 2's box starts empty
                            break
                        # A job that was itself killed leaves its window behind with no one to close it.
                        now = time.monotonic()
                        empty_since = {i: empty_since.get(i, now) for i in empty_leftovers()}
                        stale = [i for i, since in empty_since.items() if now - since >= empty_sec]
                        if stale:
                            print(f"studio_seat: closing a job's leftover window with no Studio in it: {' '.join(stale)}",
                                  file=sys.stderr, flush=True)
                            close_studio(stale)
                            empty_since = {}  # should it still be listed, wait the five minutes again
                        fcntl.flock(seat, fcntl.LOCK_UN)  # never wait for a Studio while holding the seat
                        got = False
                        if not warned:
                            print("studio_seat: waiting, a Studio that did not take the seat is open",
                                  file=sys.stderr, flush=True)
                            warned = True
                    if not got:
                        if saw_seat_busy:
                            empty_since = {}  # another job had the seat, so the window was not seen empty all along
                        report_busy()
                    if time.monotonic() >= deadline:
                        if got:
                            fcntl.flock(seat, fcntl.LOCK_UN)
                        timed_out()
                    time.sleep(POLL_SEC)
                if place:
                    place.unlink(missing_ok=True)  # the seat is ours; the next in line can start watching it
                if not (reuse or signin) and signed_out(studio_logs(number)):
                    print(f"studio_seat: Studio on seat {number} is signed out. Sign it back in yourself (workflow 03 item 33) "
                          "in a `studio_seat.py --signin` job, then run this again.", file=sys.stderr)
                    sys.exit(SIGNED_OUT)
                started = time.monotonic()
                try:
                    holder.write_text(json.dumps({
                        "pid": os.getpid(), "started": time.time(), "publish": bool(publish),
                        "cmdline": " ".join(label or sys.argv),
                    }))
                    holder_written = True
                except OSError:
                    pass
                outer = {name: os.environ.get(name) for name in ("STUDIO_SEAT_HELD", JOB_MARK, "PATH")}
                os.environ["PATH"] = f"{SCREEN_SHIM}{os.pathsep}{os.environ.get('PATH', os.defpath)}"
                os.environ["STUDIO_SEAT_HELD"] = "1"  # so this job's own `--close` is not refused
                os.environ[JOB_MARK] = f"{os.getpid()}-{time.time_ns()}"  # windows this job opens carry it
                try:
                    yield seat
                finally:
                    for name, value in outer.items():
                        if value is None:
                            os.environ.pop(name, None)
                        else:
                            os.environ[name] = value
                    with open(root / "studio-seat.log", "a") as log:
                        log.write(f"{time.strftime('%F %T')} seat {number} waited {started - asked:.0f}s "
                                  f"held {time.monotonic() - started:.0f}s "
                                  f"{' '.join(label or sys.argv)[:200]}\n")
            finally:
                if holder_written:
                    try:
                        if json.loads(holder.read_text()).get("pid") == os.getpid():
                            holder.unlink(missing_ok=True)
                    except (OSError, json.JSONDecodeError):
                        holder.unlink(missing_ok=True)
    finally:
        if ticket is not None:
            ticket.close()
        if place is not None:
            place.unlink(missing_ok=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--publish", action="store_true", help="go ahead of captures, playtests and probes")
    ap.add_argument("--reuse", action="store_true", help="this job drives the Studio that is already open")
    ap.add_argument("--wait", type=float, default=None,
                    help="seconds to queue for a busy seat (default 0: report the holder and exit 75; env STUDIO_SEAT_WAIT)")
    ap.add_argument("--seat", type=int, default=1, help="2+ runs in a walled-off isolated Studio box")
    ap.add_argument("--init-seat", type=int, metavar="N", default=None,
                    help="clone seat 2 Vinegar prefix into seat N (>= 3) while seat 2 is idle")
    ap.add_argument("--signin", action="store_true", help="this job signs Studio back in")
    ap.add_argument("--limit", type=float, help="seconds the job may run; use instead of `timeout`")
    ap.add_argument("--fast", action="store_true", help="priority fast lane (auto-enabled when --limit <= 300)")
    ap.add_argument("--no-fast", action="store_true", help="stay in normal lane even when --limit <= 300")
    ap.add_argument("--close", nargs="*", metavar="INSTANCE", help="stop Studio safely (instead of flatpak kill)")
    ap.add_argument("--inside", action="store_true", help=argparse.SUPPRESS)  # already in seat 2's box
    ap.add_argument("command", nargs=argparse.REMAINDER)
    args = ap.parse_args()
    if args.init_seat is not None:
        root = Path(os.environ.get("STUDIO_SEAT_DIR", Path.home() / "Work" / "scratch"))
        try:
            dst = seat_resources.clone_seat_from_seat2(args.init_seat, VINEGAR_DATA, root)
        except (ValueError, FileNotFoundError, FileExistsError, RuntimeError, subprocess.CalledProcessError) as exc:
            sys.exit(f"studio_seat: --init-seat {args.init_seat} failed: {exc}")
        print(f"studio_seat: initialized seat {args.init_seat} at {dst}")
        print(f"studio_seat: WARNING — sign seat {args.init_seat} into a distinct Roblox account before launching "
              "(cloned OAuth2 refresh tokens revoke the shared token family).", file=sys.stderr)
        return 0
    if args.seat < 1:
        ap.error("--seat must be >= 1")
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if args.close is not None:
        if not args.close and os.environ.get(JOB_MARK):
            close_leftovers(os.environ[JOB_MARK], any_place=True)  # inside a job: only what that job opened
            return 0
        # With no instance named it stops every Studio, so not while another job holds the seat.
        if not args.close and not os.environ.get("STUDIO_SEAT_HELD"):
            root = Path(os.environ.get("STUDIO_SEAT_DIR", Path.home() / "Work" / "scratch"))
            with open(root / "studio-seat.lock", "a") as seat:
                if not try_lock(seat, fcntl.LOCK_EX):
                    ap.error("another job holds the seat: name your own instance, --close ID")
                close_studio()
            return 0
        close_studio(args.close)
        return 0
    if not command:
        ap.error("give a command after --")
    if args.inside:
        code = subprocess.run(command).returncode
        time.sleep(token_save_wait(studio_logs()))
        return code
    if args.publish and args.seat >= 2:
        # proposed(claude, 2026-12-14): releases stay on seat 1 until one has been proven from the box.
        ap.error(f"publish on seat 1: seat {args.seat} has not published anything yet")
    fast = not args.no_fast and (args.fast or (args.limit is not None and args.limit <= 300))
    wait = args.wait if args.wait is not None else float(os.environ.get("STUDIO_SEAT_WAIT", "0") or 0)
    root = Path(os.environ.get("STUDIO_SEAT_DIR", Path.home() / "Work" / "scratch"))
    deadline = time.monotonic() + max(0.0, wait)
    try:
        with held(args.publish, wait, root=root, reuse=args.reuse, label=command, number=args.seat,
                  signin=args.signin, fast=fast) as seat:
            cleanup = args.seat == 1 and not args.reuse
            mark = os.environ.get(JOB_MARK, "")
            need_box = args.seat >= 2 and not _is_boxed_env()
            if need_box:
                seat_resources.wait_for_resource_headroom(root, args.seat, deadline)
            run = boxed(command, args.seat) if need_box else command
            job = subprocess.Popen(run, pass_fds=(seat.fileno(),), env=dict(os.environ, STUDIO_SEAT_HELD="1"))
            try:
                code = job.wait(args.limit)
                if cleanup:
                    close_leftovers(mark, args.signin)  # a sign-in job opens no place
                if code and not args.signin and signed_out(studio_logs(args.seat)):
                    print("studio_seat: Studio signed out during this job (workflow 03 item 33)", file=sys.stderr)
                    return SIGNED_OUT
                return code
            except subprocess.TimeoutExpired:
                print("studio_seat: the job is over its limit, asking it to stop", file=sys.stderr)
                time.sleep(token_save_wait(studio_logs()))
                job.terminate()  # the job only, so its own teardown can still close Studio
                try:
                    job.wait(180)
                except subprocess.TimeoutExpired:
                    job.kill()
                if cleanup:
                    close_leftovers(mark, args.signin)
                return 124
    except TimeoutError:
        print("studio_seat: the seat never came free (busy; use --wait SEC or STUDIO_SEAT_WAIT=SEC to queue)",
              file=sys.stderr)
        return 75


if __name__ == "__main__":
    sys.exit(main())
