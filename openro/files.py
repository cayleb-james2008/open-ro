"""Safe ways to read and write files: whole or not at all, whichever editor wrote them, one run at a time."""

from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

PATIENCE = 2  # seconds. On Windows an editor or a virus scanner can hold a file for a moment


class Stop(Exception):
    """A plain message for the agent. Shown as it is, never as a crash."""


def decode(data: bytes) -> str:
    """Text from any editor or terminal: UTF-8 with or without its mark, UTF-16, or else the old letters of Windows."""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = data.decode("utf-16", "replace")
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1252", "replace")
    return text.replace("\r\n", "\n")


def patiently(do):
    """Does it again for a moment when a file is held by another program."""
    end = time.monotonic() + PATIENCE
    while True:
        try:
            return do()
        except PermissionError:
            if time.monotonic() > end:
                raise
            time.sleep(0.05)


def write_text(path: Path, text: str, private: bool = False) -> None:
    """Whole file or nothing: a crash halfway never leaves a broken file behind."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as out:
            out.write(text)
        if os.name == "posix":
            os.chmod(temp, 0o600 if private else 0o644)
        patiently(lambda: os.replace(temp, path))
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise


def write_json(path: Path, data) -> None:
    write_text(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def read_json(path: Path, default=None):
    try:
        return json.loads(decode(patiently(path.read_bytes)))
    except FileNotFoundError:
        return default
    except ValueError as error:
        raise Stop(f"{path} is damaged ({error}). Repair what is written in it, then try again.") from None


def read_facts(path: Path) -> dict:
    """A file that holds one set of facts. {} when it is not there."""
    found = read_json(path, {})
    if not isinstance(found, dict):
        raise Stop(f"{path} is damaged (it has to be one set of facts, written as {{...}}). Repair it, then try again.")
    return found


def append_line(path: Path, row: dict) -> None:
    """The row is on the disk when this returns. A last row that a crash cut off is ended first, so it swallows nothing."""
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(row, ensure_ascii=False).encode("utf-8") + b"\n"
    with path.open("ab+") as out:
        if out.tell():
            out.seek(-1, os.SEEK_END)
            line = line if out.read(1) == b"\n" else b"\n" + line
        out.write(line)
        out.flush()
        os.fsync(out.fileno())


def raw_lines(path: Path) -> list[str]:
    """The lines of a log as they are. Only a line end parts them: a text inside may hold any other sign."""
    if not path.is_file():
        return []
    return [text for text in (decode(line).strip() for line in path.read_bytes().split(b"\n")) if text]


def read_lines(path: Path) -> list[dict]:
    """Every row of a .jsonl log. A row cut short by a crash is skipped, the rest still count."""
    found = []
    for text in raw_lines(path):
        try:
            row = json.loads(text)
        except ValueError:
            continue
        if isinstance(row, dict):
            found.append(row)
    return found


@contextmanager
def lock(path: Path, wait: float, busy: str, needed: bool = True):
    """One run at a time may be in here, also across programs. `busy` is said when another one stays in for longer.

    The computer itself holds this lock and lets go when a run ends or is cut off, so nothing that a crash leaves behind
    can block the next run or let two of them in.
    """
    line = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        line = sqlite3.connect(str(path), timeout=wait, isolation_level=None)
        line.execute("BEGIN EXCLUSIVE")
    except (OSError, sqlite3.Error) as problem:
        if line:
            line.close()
            line = None
        if "locked" in str(problem):
            raise Stop(busy) from None
        if needed:
            raise Stop(f"{path.parent} cannot be written to ({problem}). If your app keeps commands in a sandbox, run this "
                       "one outside of it. If it does not, the disk may be full or the folder protected.") from None
    try:
        yield
    finally:
        if line:
            line.close()