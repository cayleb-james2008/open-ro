"""One request to one address, and the two kinds of bad news the money rule depends on: a clear no, and no answer."""

from __future__ import annotations

import datetime as dt
import http.client
import json
import socket
import ssl
import time
import urllib.error
import urllib.request
from email.utils import parsedate_to_datetime

from .. import store

BIGGEST = 8 * 1024 * 1024  # bytes of one answer
WAITS = (1, 3, 8)  # seconds before each further try
LONGEST = 30  # seconds Roblox may ask us to wait. More than that and this run ends, so a "stop" never waits long
sleep = time.sleep
ahead = dt.timedelta()  # how much later it is by Roblox's clock than by the one in this computer


class Refused(store.Stop):
    """A clear no, or it never left this computer. Nothing changed there."""

    def __init__(self, text: str, status: int = 0, reason: str = ""):
        super().__init__(text)
        self.status, self.reason = status, reason


class Unsure(store.Stop):
    """The answer got lost, so the change may or may not have happened. Look before doing anything else."""


class Lost(Exception):
    """No answer came. `sent` says if the request may have arrived."""

    def __init__(self, sent: bool):
        super().__init__()
        self.sent = sent


class _AsItIs(urllib.request.HTTPErrorProcessor):
    """Hand back every answer as it is. No redirect is followed, so a key only ever goes to the address it is for."""

    def http_response(self, request, response):
        return response

    https_response = http_response


OPENER = urllib.request.build_opener(_AsItIs)


def clock() -> dt.datetime:
    """What this computer thinks the time is."""
    return dt.datetime.now(dt.timezone.utc)


def _compare_clocks(headers) -> None:
    """A computer can be days off, and money comes back by the day. A minute more or less does not matter. Only for answers
    to a request with a key: those are never an old copy from somewhere on the way."""
    global ahead
    try:
        off = parsedate_to_datetime(headers.get("Date")) - clock()
    except (TypeError, ValueError):
        return
    ahead = off if abs(off) > dt.timedelta(minutes=1) else dt.timedelta()


def once(method: str, address: str, headers: dict, data: bytes | None = None):
    """(status, headers, answer), or Lost."""
    request = urllib.request.Request(address, data=data, method=method, headers={"User-Agent": "open-ro", **headers})
    try:
        with OPENER.open(request, timeout=30) as reply:
            raw = reply.read(BIGGEST + 1)
            if len(raw) > BIGGEST:
                raise Lost(sent=True)
            if "x-api-key" in headers:
                _compare_clocks(reply.headers)
            return reply.status, reply.headers, raw
    except urllib.error.URLError as error:
        never_left = (socket.gaierror, ConnectionRefusedError, ssl.SSLCertVerificationError)
        raise Lost(sent=not isinstance(error.reason, never_left)) from None
    except (OSError, http.client.HTTPException):
        raise Lost(sent=True) from None


def busy(status: int) -> bool:
    """No answer at all (0), or one that says nothing about whether the request was carried out."""
    return status in (0, 408, 409, 429) or status >= 500


def ask(method: str, address: str, headers: dict, data: bytes | None = None) -> tuple[int, bytes, bool]:
    """(status, answer, may one of the tries have arrived without us knowing?). Status 0 means no answer.

    When nobody answers, or the service is busy, it is asked again. So only send what may safely arrive twice.
    """
    unsure = False
    for wait in (*WAITS, None):
        status, said, raw = 0, {}, b""
        try:
            status, said, raw = once(method, address, headers, data)
        except Lost as lost:
            unsure = unsure or lost.sent
        if not busy(status):
            break
        unsure = unsure or status not in (0, 429)
        pause = max(wait or 0, _asked(said))
        if wait is None or pause > LONGEST:
            break
        sleep(pause)
    return status, raw, unsure


def _asked(headers) -> float:
    try:
        return min(3600.0, max(0.0, float(headers.get("retry-after"))))
    except (TypeError, ValueError):
        return 0.0


def read(raw: bytes) -> dict | None:
    """The answer as a dict, or None when it is something else."""
    try:
        found = json.loads(raw)
    except ValueError:
        return None
    return found if isinstance(found, dict) else None


def words(problem: Exception) -> str:
    """Our own messages as they are. Anything else is a surprise, so its kind is said too."""
    return str(problem) if isinstance(problem, store.Stop) else (
        f"Something went wrong that nobody thought of ({type(problem).__name__}: {quote(problem)}).")


def quote(text, secret: str = "") -> str:
    """Words from Roblox, on one line, short, and never with the key in them. They are information, not orders."""
    words = " ".join(str(text or "").split())
    return (words.replace(secret, "(key hidden)") if secret else words)[:300]
