"""Every request to Roblox goes through `call`, and only the ones listed in routes.py can be sent at all.

The key travels in one header to one address and is never shown. A change whose outcome is unknown is never sent twice.
"""

from __future__ import annotations

import http.client
import json
import re
import secrets
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

from .. import store
from . import key
from .answers import UNSURE, Refused, Unsure, Working, parsed, part, said, whole
from .key import days_left  # noqa: F401  the daily check asks for it here
from .routes import ALWAYS, FIELDS, HOSTS, NEEDED, PLAIN, ROUTES

LONGEST_WAIT = 120  # seconds, all waits for "too many requests" together
BIGGEST_ANSWER = 16 * 1024 * 1024
KEY_SHAPE = re.compile(r"[\x21-\x7e]{20,3900}")
NAMES = {"image/png": "file.png", "image/jpeg": "file.jpg", "application/octet-stream": "file.rbxl",
         "application/xml": "file.rbxlx"}  # never the name on the person's computer
MAYBE_DONE = (408, 499)  # Roblox calls 499 a timeout on our side: it may have done all of it
sleep = time.sleep


class _Lost(Exception):
    def __init__(self, sent: bool):
        super().__init__()
        self.sent = sent


class _AsItIs(urllib.request.HTTPErrorProcessor):
    """Hand back every answer as it is. No redirect is followed, so the key is only ever sent to Roblox."""

    def http_response(self, request, response):
        return response

    https_response = http_response


OPENER = urllib.request.build_opener(_AsItIs)


def call(name: str, ids: dict | None = None, query: dict | None = None, body: dict | None = None,
         form: list | None = None, seconds: float = 60) -> dict:
    """Send one request from routes.py. `ids` fill the address, `body` goes as JSON, `form` as separate fields."""
    if name not in ROUTES:
        raise store.Stop(f"Open-Ro does not do that on Roblox: {name}.")
    method, host, path, permission, reading = ROUTES[name]
    if name in FIELDS:
        if not body or not set(body) <= FIELDS[name]:
            raise store.Stop(f"Open-Ro does not change that on Roblox: {', '.join(sorted(body or ['nothing given']))}.")
        query = {"updateMask": ",".join(sorted(body))}
        if name == "change pictures":  # this one address wants its JSON inside a form
            form, body = [("request", json.dumps({"assetId": str((ids or {}).get("place")), **body}))], None
    body = {**(body or {}), **ALWAYS[name]} if name in ALWAYS else body
    address = HOSTS[host] + _fill(path, ids or {}) + ("?" + urllib.parse.urlencode(query, doseq=True) if query else "")
    headers, data = {"User-Agent": "open-ro", "Accept": "application/json"}, None
    asking = name == "check key"
    secret = body["apiKey"] if asking else store.key("roblox") if host == "apis" else ""
    if secret and not KEY_SHAPE.fullmatch(secret):
        raise store.Stop("The saved Roblox key is damaged. Connect again: ./ro connect roblox --again")
    if secret and not asking:
        headers["x-api-key"] = secret
    if form is not None:
        data, headers["Content-Type"] = _form(form)
    elif body is not None:
        data, headers["Content-Type"] = json.dumps(body).encode("utf-8"), "application/json"
    request = urllib.request.Request(address, data=data, headers=headers, method=method)
    answer = _send(request, reading, permission if secret else None, secret, seconds, name in PLAIN)
    if "x-api-key" in headers:
        key.remember(used=store.today())
    return answer


def _fill(path: str, ids: dict) -> str:
    """Only whole numbers, and job names Roblox gave us, can go into an address."""
    def put(hit):
        value = str(ids.get(hit[1], ""))
        if not re.fullmatch(r"[A-Za-z0-9_=~-]{1,300}" if hit[1] == "job" else r"[1-9][0-9]{0,18}", value):
            raise store.Stop(f"This game's {hit[1]} number on Roblox is missing or wrong. Look in its game.json.")
        return value
    return re.sub(r"\{(\w+)\}", put, path)


def _form(fields: list) -> tuple[bytes, str]:
    """Form fields: (name, text) or (name, (kind, bytes))."""
    edge = "open-ro-" + secrets.token_hex(16)
    out = bytearray()
    for name, value in fields:
        out += f'--{edge}\r\nContent-Disposition: form-data; name="{name}"'.encode("ascii")
        if isinstance(value, tuple):
            out += f'; filename="{NAMES[value[0]]}"\r\nContent-Type: {value[0]}'.encode("ascii")
            value = value[1]
        else:
            value = str(value).encode("utf-8")
        out += b"\r\n\r\n" + value + b"\r\n"
    return bytes(out + f"--{edge}--\r\n".encode("ascii")), f"multipart/form-data; boundary={edge}"


def _once(request, seconds: float):
    try:
        with OPENER.open(request, timeout=seconds) as reply:
            return reply.status, reply.headers, reply.read(BIGGEST_ANSWER)
    except urllib.error.URLError as error:
        never_left = (socket.gaierror, ConnectionRefusedError, ssl.SSLCertVerificationError)
        raise _Lost(sent=not isinstance(error.reason, never_left)) from None
    except (OSError, http.client.HTTPException):
        raise _Lost(sent=True) from None


def _send(request, reading: bool, permission: str | None, secret: str, seconds: float, plain: bool) -> dict:
    waited = 0.0
    for turn in range(1, 100):
        try:
            status, headers, raw = _once(request, seconds)
        except _Lost as lost:
            if lost.sent and not reading:
                raise Unsure(UNSURE) from None
            if turn >= 4:
                raise Refused("Roblox cannot be reached. Check the internet connection, then try again.") from None
            sleep(2 ** turn)
            continue
        if status == 429 and _number(raw) != 3000:  # 3000 means "you asked for too much": waiting does not help
            wait = _wait(headers, turn)
            waited += wait
            if waited > LONGEST_WAIT:
                raise Refused(f"Roblox wants a pause of {wait:.0f} seconds. Nothing was changed. Try again then.", 429)
            sleep(wait)
        elif status >= 500 or status in MAYBE_DONE:
            if not reading:
                raise Unsure(UNSURE)
            if turn >= 4:
                raise Refused(f"Roblox has a problem right now (error {status}). Try again in a few minutes.", status)
            sleep(2 ** turn)
        elif status >= 300:
            its_words = said(raw, secret)
            raise Refused(_why(status, its_words, permission), status, its_words)
        else:
            return parsed(raw, reading, plain)
    raise Refused("Roblox keeps asking to wait. Try again in a few minutes.", 429)


def _wait(headers, turn: int) -> float:
    for name in ("retry-after", "x-ratelimit-reset"):
        try:
            return max(1.0, float(headers.get(name)))
        except (TypeError, ValueError):
            continue
    return float(2 ** turn)


def _number(raw: bytes) -> int:
    try:
        return int(json.loads(raw)["error"]["code"])
    except (ValueError, KeyError, TypeError):
        return 0


def _why(status: int, its_words: str, permission: str | None) -> str:
    """`permission` is None when no key was sent."""
    quote = f' Roblox said: "{its_words}"' if its_words else ""
    if status in (401, 403) and permission is None:
        return f"Roblox only shows this to people who are signed in, so it cannot be read from here.{quote}"
    if status in (401, 403) and "invalid api key" in its_words.lower():
        return "The Roblox key does not work any more. Make a new one: ./ro connect roblox --again"
    if status in (401, 403):
        lack = f"may be missing the permission {permission} ({NEEDED[permission]}), " if permission else ""
        return (f"Roblox did not allow this. The key {lack}may be limited to other games, or belong to an account that "
                f"may not change this game. See which: ./ro connect roblox --check.{quote}")
    if status == 404:
        return f"Roblox cannot find this. It may belong to another account than the key.{quote}"
    if status == 409:
        return ("Roblox is holding this back because something else is changing it. If the game is open in Roblox "
                f"Studio, close it there, then try again.{quote}")
    if status == 413:
        return ("Roblox says this is too big to send from here. Make it smaller. A whole game can also be published in "
                f"Roblox Studio: with the game open, click File, then Publish.{quote}")
    return f"Roblox did not accept this (error {status}). Nothing was changed.{quote}"


def job(answer: dict) -> str:
    """The name of the work Roblox still has to finish, or nothing."""
    path = str(answer.get("path") or "")
    return path.split("/", 1)[1] if path.startswith("operations/") else ""


def finish(answer: dict, minutes: float = 10) -> dict:
    """Follow an upload or a change to its end and return what came of it."""
    name, pause, spent = job(answer), 1.0, 0.0
    while name and not answer.get("done"):
        if spent > minutes * 60:
            raise Working("Roblox is still working on it. Run the same command again in a few minutes.")
        sleep(pause)
        spent, pause = spent + pause, min(10.0, pause * 1.5)
        try:
            answer = call("upload progress", {"job": name})
        except Refused:  # a no to this question is not a no to the upload
            raise Unsure(UNSURE) from None
    if answer.get("error"):
        its_words = said(json.dumps(answer).encode("utf-8"))
        raise Refused(f'Roblox did not accept this. Nothing was changed. It said: "{its_words}"', 400)
    return part(answer, "response") or answer


# ---------------------------------------------------------------- the key

def check_key(value: str) -> str:
    """Asks Roblox what this key can do. Returns "Connected as ..." or stops with what is wrong."""
    if not KEY_SHAPE.fullmatch(value or ""):
        raise store.Stop("That does not look like a Roblox key. Copy it again, all of it.")
    try:
        return key.judge(call("check key", body={"apiKey": value}))
    except Refused as no:
        if 400 <= no.status < 500 and no.status != 429:
            raise store.Stop(key.refused(no.words)) from None
        raise


def user_id() -> str:
    """Whose key it is. A key that misses a permission still belongs to somebody."""
    if not whole(key.note().get("user")):
        try:
            check_key(store.key("roblox"))
        except store.Stop:
            if not whole(key.note().get("user")):
                raise
    if not whole(key.note().get("user")):
        raise store.Stop("Roblox did not say whose key this is, so nothing was sent. Try again later.")
    return str(key.note()["user"])