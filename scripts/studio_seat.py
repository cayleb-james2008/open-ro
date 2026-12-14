#!/usr/bin/env python3
"""Run one Studio job on the shared seat: studio_seat.py [--publish] [--wait SEC] -- command ...

One Studio at a time. A publish jumps the line: while one is waiting, ordinary jobs hold back.
Plain `flock ~/Work/scratch/studio-seat.lock` users still exclude these jobs, but only jobs run
through this file yield to a publish. Exit 75 means the seat never came free.
"""
import argparse
import contextlib
import fcntl
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

POLL_SEC = 0.5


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


def give_up(*_):
    raise TimeoutError


@contextlib.contextmanager
def held(publish, wait=3600, root=None):
    """Hold the one Studio seat. A publish goes first. Raises TimeoutError if the seat never comes free."""
    root = Path(root or os.environ.get("STUDIO_SEAT_DIR", Path.home() / "Work" / "scratch"))
    root.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + wait
    with open(root / "studio-publish.lock", "a") as first, open(root / "studio-seat.lock", "a") as seat:
        if publish:
            # A publish blocks in the kernel queue, so it competes even with plain `flock` waiters.
            fcntl.flock(first, fcntl.LOCK_SH)  # held until this job ends; ordinary jobs see it and hold back
            signal.signal(signal.SIGALRM, give_up)
            signal.setitimer(signal.ITIMER_REAL, wait)
            try:
                fcntl.flock(seat, fcntl.LOCK_EX)
            finally:
                signal.setitimer(signal.ITIMER_REAL, 0)
        else:
            while True:
                if not publish_waiting(first) and try_lock(seat, fcntl.LOCK_EX):
                    if not publish_waiting(first):
                        break
                    fcntl.flock(seat, fcntl.LOCK_UN)
                if time.monotonic() > deadline:
                    raise TimeoutError
                time.sleep(POLL_SEC)
        yield seat


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--publish", action="store_true", help="go ahead of captures, playtests and probes")
    ap.add_argument("--wait", type=float, default=3600, help="seconds to wait for the seat")
    ap.add_argument("command", nargs=argparse.REMAINDER)
    args = ap.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        ap.error("give a command after --")

    try:
        with held(args.publish, args.wait) as seat:
            return subprocess.run(command, pass_fds=(seat.fileno(),)).returncode
    except TimeoutError:
        print("studio_seat: the seat never came free", file=sys.stderr)
        return 75


if __name__ == "__main__":
    sys.exit(main())
