"""The only way to Discord. Every request of every command goes through one `Gate`, which checks it before it is sent.

Shapes are from Discord's own docs (https://docs.discord.com/developers, read 22 December 2026).
"""

from __future__ import annotations

import contextlib
import datetime as dt
import email.utils
import hashlib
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
from . import guard, ledger, refusals
from .words import squeeze, texts

BASE = "https://discord.com/api/v10/"  # tests point this at their stand-in
AGENT = "DiscordBot (https://github.com/cayleb-james2008/open-ro, 3)"
TRIES, LONGEST_WAIT, BIGGEST_ANSWER = 4, 30, 8 * 1024 * 1024
NOT_CERTAIN = "so it is not certain if that went through. Run the same command again: it looks first, so nothing is " \
              "done twice."
KEY_SHAPE = re.compile(r"[\w-]{18,40}\.[\w-]{4,12}\.[\w-]{20,80}", re.ASCII)
BOT_PAGE = "https://discord.com/developers/applications/select/bot"
CONNECT_AGAIN = "Run: ./ro connect discord --again"
sleep = time.sleep


class Refused(store.Stop):
    """Discord said no to this one request. The rest of a run can go on."""

    def __init__(self, text: str, status: int, code: int):
        super().__init__(text)
        self.status, self.code = status, code


class Unsure(store.Stop):
    """The answer never came back: the change may or may not have happened. Every command looks before it changes."""


class _Stay(urllib.request.HTTPRedirectHandler):
    """No redirect is followed, so the key is only ever sent to Discord."""

    def redirect_request(self, *_):
        return None


OPENER = urllib.request.build_opener(_Stay)


def fetch(method: str, url: str, headers: dict, data: bytes | None = None):
    """One request. Returns (status, headers, body), or raises OSError when there was no answer."""
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        try:
            answer = OPENER.open(request, timeout=30)
        except urllib.error.HTTPError as problem:  # a "no" is an answer too
            answer = problem
        with answer:
            return answer.status, answer.headers, answer.read(BIGGEST_ANSWER)
    except http.client.HTTPException as problem:
        raise ConnectionError(type(problem).__name__) from None


# ---------------------------------------------------------------- a key Discord no longer takes

def _print_of(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


def _refused_file():
    return store.private_home() / "discord-refused"


def key_refused() -> bool:
    """Discord said no to the saved key, and it was not replaced since."""
    path = _refused_file()
    return store.has_key("discord") and path.is_file() \
        and path.read_text(encoding="utf-8", errors="replace").strip() == _print_of(store.key("discord"))


def _say_connect_again():
    raise store.Stop("The saved key no longer works: it was reset, the bot was deleted, or the file is damaged. "
                     f"Connect again with a new one. {CONNECT_AGAIN}")


def _saved_keys() -> dict:
    return {name: store.key(name) for name in store.KEY_NAMES if store.has_key(name)}


def refuse_keys(*parts) -> None:
    said = squeeze("".join(texts(parts)))
    if any(key and squeeze(key) in said for key in _saved_keys().values()):
        guard.refuse("there is a saved key in that text. A key must never leave this computer.")


def hide_keys(value):
    """For words from the chat that go into a file. A key in there is seen by others, so the person must hear it."""
    if isinstance(value, dict):
        return {name: hide_keys(part) for name, part in value.items()}
    if isinstance(value, list):
        return [hide_keys(part) for part in value]
    for name, key in _saved_keys().items() if isinstance(value, str) else ():
        if key and squeeze(key) in squeeze(value):
            value = value.replace(key, "[key]") if key in value else "[key]"
            print(f"TELL THE PERSON RIGHT AWAY: the {name} key was posted in the chat, so others can use it. Make a "
                  f"new one now, then the old one stops working: ./ro connect {name} --again")
    return value


def check_token(value: str) -> str:
    """For the connect page: tries a key and says who it belongs to."""
    value = value.strip()
    if re.fullmatch(r"\d{15,22}", value):
        raise store.Stop("That is the Application ID. Open the Bot page, press Reset Token, then Copy.")
    if re.fullmatch(r"[0-9a-f]{64}", value):
        raise store.Stop("That is the Public Key. Open the Bot page, press Reset Token, then Copy.")
    if not KEY_SHAPE.fullmatch(value):
        raise store.Stop("That does not look like the key of a bot. Open the Bot page, press Reset Token, then Copy, "
                         "and paste only that.")
    me = Gate("", key=value).get("users/@me")
    _refused_file().unlink(missing_ok=True)
    return f"Connected as {me['username']}."


def add_link(app: str, guild: str = "") -> str:
    """The link that adds the bot to a server, or gives it the rights it is missing."""
    fields = {"client_id": app, "scope": "bot", "permissions": guard.NEEDED}
    if guild:
        fields.update(guild_id=guild, disable_guild_select="true")
    return "https://discord.com/oauth2/authorize?" + urllib.parse.urlencode(fields)


# ---------------------------------------------------------------- the gate

class Gate:
    def __init__(self, slug: str, guild: str = "", key: str | None = None):
        self.slug, self.facts, self._trying = slug, guard.Facts(guild), key

    def get(self, path: str, **query):
        guard.route("GET", path, self.facts)
        answer = self._send("GET", path + ("?" + urllib.parse.urlencode(query) if query else ""))
        if re.fullmatch(r"channels/\d+", path) and answer.get("guild_id") != self.facts.guild:
            guard.refuse("that channel is in another server.")
        self.facts.learn(path, answer)
        return answer

    def write(self, method: str, path: str, body, kinds, what: str, ping: str = "", image=None, reason: str = ""):
        """One change. `kinds` are what the limits count, `what` is the plain line for the list of actions."""
        opt_in = set(ledger.state_of(self.slug)["roles"].values())
        guard.check(method, path, body, kinds, self.facts, ping, opt_in, reason)
        refuse_keys(body, what, reason)
        if path.endswith("/messages") or "/messages/" in path and body is not None:
            body = {**body, "allowed_mentions": {"parse": [], **({"roles": [ping]} if ping else {})}}
        ledger.stop_if_paused(self.slug)
        line = ledger.write_down(self.slug, kinds, what, f"{method} {path}")
        try:
            answer = self._send(method, path, body, image, reason)
        except store.Stop as problem:
            ledger.outcome(self.slug, line, "not sure" if isinstance(problem, Unsure) else "not done")
            raise
        ledger.outcome(self.slug, line, "done", answer.get("id", "") if isinstance(answer, dict) else "")
        self.facts.learn(path, answer, body)
        return answer

    def _send(self, method: str, path: str, body=None, image=None, reason: str = ""):
        if not self._trying and key_refused():
            _say_connect_again()
        key = self._trying or store.key("discord")
        if not KEY_SHAPE.fullmatch(key):
            _say_connect_again()
        headers = {"Authorization": f"Bot {key}", "User-Agent": AGENT, "Accept": "application/json"}
        data = None if body is None else json.dumps(body).encode("utf-8")
        if reason:
            headers["X-Audit-Log-Reason"] = urllib.parse.quote(reason)
        if image:
            data, headers["Content-Type"] = _form(data, *image)
        elif data is not None:
            headers["Content-Type"] = "application/json"
        for left in reversed(range(TRIES)):
            if method != "GET":
                ledger.stop_if_paused(self.slug)
            try:
                status, extra, raw = fetch(method, BASE + path, headers, data)
            except OSError as problem:
                raise _no_answer(problem, method) from None
            self.facts.now = _date(extra) or ledger.clock()
            if status != 429:
                break
            wait = _wait(extra, raw)
            if not left or wait is None or wait > LONGEST_WAIT:
                raise store.Stop("Discord asked for a break, so this was not done. Try again later"
                                 + (f", in {int(wait // 60) + 1} minutes." if wait else "."))
            sleep(wait)
        return self._read(status, raw, method, key)

    def _read(self, status: int, raw: bytes, method: str, key: str):
        if status == 401:
            if self._trying:
                raise store.Stop("Discord does not accept this key. Copy it again. If that does not help, press Reset "
                                 "Token on the Bot page and copy the new one.")
            with contextlib.suppress(OSError):  # where that cannot be written, the next run asks Discord once more
                store.write_text(_refused_file(), _print_of(key), private=True)
            _say_connect_again()
        if status >= 500 and method != "GET":
            raise Unsure(f"Discord had a problem ({status}), {NOT_CERTAIN}")
        answer = {} if status == 204 else _json(raw)
        if 200 <= status < 300:
            if answer is None:
                raise Unsure(f"Discord's answer could not be read, {NOT_CERTAIN}")
            return answer
        answer = _json(raw.replace(key.encode("utf-8"), b"[key]"))
        answer = answer if isinstance(answer, dict) else {}
        code = answer["code"] if isinstance(answer.get("code"), int) else 0
        raise Refused(refusals.plain(self.slug, status, code, answer), status, code)


def _json(raw: bytes):
    try:
        return json.loads(raw)
    except ValueError:
        return None


def _date(headers) -> dt.datetime | None:
    try:
        moment = email.utils.parsedate_to_datetime(headers.get("Date"))
        return moment if moment.tzinfo else None
    except (TypeError, ValueError):
        return None


def _wait(headers, raw: bytes) -> float | None:
    """Seconds to wait after "too many requests". None: Discord did not say."""
    answer = _json(raw)
    try:
        said = answer.get("retry_after") if isinstance(answer, dict) else None
        said = headers.get("Retry-After") if said is None else said
        return float(said) if 0 <= float(said) < 1e9 else None
    except (TypeError, ValueError):
        return None


def _no_answer(problem: OSError, method: str) -> store.Stop:
    reason = getattr(problem, "reason", problem)
    if isinstance(reason, ssl.SSLCertVerificationError):
        return store.Stop("This computer could not check that it really is Discord, so nothing was sent. Check that "
                          "its date and time are right, then try again.")
    if method == "GET" or isinstance(reason, (ConnectionRefusedError, socket.gaierror)):
        return store.Stop("Discord could not be reached. If your app keeps commands in a sandbox, run this one outside "
                          "of it. If it does not, check the internet connection, then try again.")
    return Unsure(f"The connection dropped while that was being sent, {NOT_CERTAIN}")


def _form(payload: bytes, kind: str, picture: bytes):
    """A post with one picture, the way Discord wants it."""
    edge = secrets.token_hex(16)
    line = f"--{edge}\r\nContent-Disposition: form-data; name="
    data = [f'{line}"payload_json"\r\nContent-Type: application/json\r\n\r\n'.encode(), payload,
            f'\r\n{line}"files[0]"; filename="picture.{kind}"\r\nContent-Type: image/{kind}\r\n\r\n'.encode(),
            picture, f"\r\n--{edge}--\r\n".encode()]
    return b"".join(data), f"multipart/form-data; boundary={edge}"
