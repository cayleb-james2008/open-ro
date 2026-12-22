"""The door of the pretend Roblox: a real web server on this computer, and ways to make it go wrong.

`trouble(part, what, times=1, after=0)` makes the next requests that match go wrong:
  "lost"   it does what was asked, then the line goes dead before the answer
  "dead"   the line goes dead and nothing was done
  "moved"  a redirect to another address      "junk"  an answer nobody can read
  403, 500, ...  that error and nothing was done
"""

from __future__ import annotations

import datetime as dt
import http.server
import json
import re
import threading
from email.utils import format_datetime
from urllib.parse import parse_qs, urlsplit


class No(Exception):
    def __init__(self, status: int, body, headers: dict | None = None):
        super().__init__(status)
        self.status, self.body, self.headers = status, body, headers or {}


class Service:
    """A test looks at `asked` for every request that came in, and may set `hook` to be told about each one."""

    def __init__(self):
        self.asked, self.troubles, self.hook, self.number = [], [], None, 5000
        self.ahead, self.lock, self.start = dt.timedelta(), threading.RLock(), dt.datetime.now(dt.timezone.utc)

    def now(self) -> dt.datetime:
        """This clock stands still until a test moves it, so no test depends on how fast or exact a computer is."""
        return self.start + self.ahead

    def new_number(self) -> str:
        self.number += 1
        return str(self.number)

    def trouble(self, part: str, what, times: int = 1, after: int = 0) -> None:
        self.troubles += [[part, what, after if not turn else 0] for turn in range(times)]

    def label(self, one: dict) -> str:
        """What `trouble` and `sent` look at."""
        return f"{one['method']} {one['path']}"

    def sent(self, part: str) -> list[dict]:
        return [one for one in self.asked if re.search(part, self.label(one))]

    def answer(self, method: str, url: str, headers, raw: bytes):
        parts = urlsplit(url)
        one = {"method": method, "path": parts.path, "query": parse_qs(parts.query), "url": url, "raw": raw,
               "headers": {name.lower(): value for name, value in headers.items()}}
        if raw and "json" in (headers.get("Content-Type") or ""):
            one["body"] = json.loads(raw)
        with self.lock:
            self.asked.append(one)
            if self.hook:
                self.hook(one)
            what = None
            for row in self.troubles:
                if re.search(row[0], self.label(one)):
                    if row[2]:
                        row[2] -= 1
                    else:
                        what = row[1]
                        self.troubles.remove(row)
                    break
            if what == "dead":
                return None
            if what == "moved":
                return 302, {"Location": "/elsewhere"}, {}
            if isinstance(what, int):
                return what, {"retry-after": "2"} if what == 429 else {}, {"errors": [{"code": 0, "message": f"Error {what}"}]}
            try:
                status, body = self.work_out(one)
            except No as no:
                return no.status, no.headers, no.body
            return None if what == "lost" else (status, {}, "<html>oops" if what == "junk" else body)


class Door(http.server.BaseHTTPRequestHandler):
    disable_nagle_algorithm = True  # or every answer takes 40 milliseconds

    def log_message(self, *_):
        pass

    def date_time_string(self, timestamp=None):
        """Every answer says what time it is there, like the ones of the real service."""
        return format_datetime(self.server.world.now(), usegmt=True)

    def handle_any(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        reply = self.server.world.answer(self.command, self.path, self.headers, raw)
        self.close_connection = True
        if reply is None:
            return
        status, headers, body = reply
        data = body.encode() if isinstance(body, str) else json.dumps(body).encode()
        self.send_response(status)
        for name, value in {"Content-Type": "application/json", **headers, "Content-Length": str(len(data))}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    do_GET = do_POST = do_PATCH = do_PUT = do_DELETE = handle_any


def serve(world: Service):
    """(the running server, its address)"""
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Door)
    server.world = world
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}"
