"""A pretend Roblox for the tests. It answers the way Roblox's own pages say, refuses what they forbid, and remembers
every request.

`trouble(part of the address, what, after=0)` makes the next request that matches go wrong, or a later one:
  "lost"      it does what was asked, then the line goes dead before the answer
  "done 499"  it does what was asked, then answers with that error        "done"  ... then answers with nothing in it
  "dead"      the line goes dead and nothing was done
  "moved"     a redirect to another address          "junk"  an answer nobody can read
  403, 500, ...  that error, and nothing was done    "empty"  an answer with nothing in it
  "wait 7"    too many requests, come back in 7 seconds
"""

from __future__ import annotations

import http.server
import json
import re
import traceback
from email.parser import BytesParser
from urllib.parse import parse_qs, urlsplit

from test_roblox_standin_game import KEY, ME, No, Games  # noqa: F401  the tests take the first two from here
from test_roblox_standin_numbers import Numbers
from test_roblox_standin_shop import Shop
from test_roblox_standin_start import StartPage

SCOPES = {"universe": {"write", "publish"}, "universe.place": {"write"}, "universe.analytics": {"read"},
          "universe.thumbnail": {"read", "write"}, "asset": {"read", "write"}, "game-pass": {"read", "write"},
          "developer-product": {"read", "write"}}


class Roblox(Games, Shop, Numbers, StartPage):
    def __init__(self):
        self.scopes = {name: set(can) for name, can in SCOPES.items()}
        self.key_state, self.key_refused, self.only = {"enabled": True, "expired": False}, None, []
        self.asked, self.troubles, self.jobs, self.number, self.never_ready = [], [], {}, 7000, False
        self.crashes = []  # a mistake in the pretend Roblox itself: the test fails, whatever else it says
        self.now = 0.0  # seconds since the test began, for work that takes a while
        self.open_games()
        self.open_shop()
        self.open_numbers()
        self.open_start()

    def trouble(self, part: str, what, after: int = 0) -> None:
        self.troubles.append([part, what, after])

    def new_number(self) -> int:
        self.number += 1
        return self.number

    def writes(self, part: str = "") -> list[dict]:
        """Requests that could have changed something, in order."""
        quiet = ("introspect", "/metrics", "/benchmarks")
        return [one for one in self.asked if one["method"] != "GET" and part in one["path"]
                and not any(word in one["path"] for word in quiet)]

    # ------------------------------------------------------------ one request

    def answer(self, method: str, url: str, headers, raw: bytes):
        parts = urlsplit(url)
        one = {"method": method, "path": parts.path, "query": parse_qs(parts.query), "raw": raw, "url": url,
               "headers": {name.lower(): value for name, value in headers.items()}}
        self.asked.append(one)
        kind = headers.get("Content-Type") or ""
        if kind.startswith("multipart/form-data"):
            message = BytesParser().parsebytes(b"Content-Type: " + kind.encode() + b"\r\n\r\n" + raw)
            named = {part.get_param("name", header="content-disposition"): part for part in message.get_payload()}
            one["form"] = {name: part.get_payload(decode=True) for name, part in named.items()}
            one["kinds"] = {name: part.get_content_type() for name, part in named.items()}
            one["names"] = {name: part.get_filename() for name, part in named.items()}
        elif raw:
            one["body"] = json.loads(raw)
        return self.with_trouble(one, self.next_trouble(f"{method} {parts.path}"))

    def next_trouble(self, line: str):
        row = next((row for row in self.troubles if row[0] in line), None)
        if row and row[2]:
            row[2] -= 1
            return None
        if row:
            self.troubles.remove(row)
        return row and row[1]

    def with_trouble(self, one: dict, what):
        if what == "dead":
            return None
        if what in ("moved", "empty"):
            return (302, {"Location": "/elsewhere"}, {}) if what == "moved" else (200, {}, {})
        if isinstance(what, str) and what.startswith("wait"):
            return 429, {"retry-after": what[5:]}, {"code": "RESOURCE_EXHAUSTED", "message": "Too many requests."}
        error = {"errors": [{"code": 0, "message": f"Error for {one['headers'].get('x-api-key')}"}]}
        if isinstance(what, int):
            return what, {}, error
        try:
            status, body = self.work_out(one)
        except No as no:
            return no.status, {}, no.body
        if what == "lost":
            return None
        if isinstance(what, str) and what.startswith("done"):
            return (int(what[5:]), {}, error) if what[5:] else (200, {}, {})
        return status, {}, "<html>oops" if what == "junk" else body

    def work_out(self, one: dict):
        for method, pattern, scope, run in ROUTES:
            hit = re.fullmatch(pattern, one["path"])
            if method == one["method"] and hit:
                found = [int(part) if part.isdigit() else part for part in hit.groups()]
                if scope is not None:
                    self.allowed(one, scope, found[0] if found else None)
                return run(self, one, *found)
        raise No(404, {"errors": [{"code": 0, "message": "NotFound"}]})

    # ------------------------------------------------------------ the key

    def allowed(self, one: dict, scope: str, number=None) -> None:
        if one["headers"].get("x-api-key") != KEY or not self.key_state["enabled"] or self.key_state["expired"]:
            raise No(401, {"errors": [{"code": 0, "message": "Invalid API Key"}]})
        name, _, can = scope.partition(":")
        if scope and can not in self.scopes.get(name, ()):
            raise No(403, {"code": "PERMISSION_DENIED", "message": "The key does not have the scope."})
        game = next((n for n, game in self.games.items() if number in (n, game["place"])), None)
        if self.only and game and scope and str(game) not in self.only:
            raise No(403, {"code": "PERMISSION_DENIED", "message": "The key does not work for this universe."})

    def introspect(self, one):
        if self.key_refused:
            raise No(self.key_refused[0], {"code": "PERMISSION_DENIED", "message": self.key_refused[1]})
        if one["body"].get("apiKey") != KEY:
            raise No(400, {"code": "INVALID_ARGUMENT", "message": f"Bad key {one['body'].get('apiKey')}"})
        rights = [{"name": name, "operations": sorted(can),
                   **({"userIds": ["*"]} if name == "asset" else {"universeIds": self.only or ["*"]})}
                  for name, can in self.scopes.items()]
        return 200, {"name": "my key", "authorizedUserId": ME, "scopes": rights, **self.key_state}

    # ------------------------------------------------------------ work that takes a while

    def job(self, end: dict, then=None, waits: int = 2) -> dict:
        """Work Roblox does later. `then` is what changes when it is done."""
        name = f"job-{self.new_number()}"
        self.jobs[name] = [waits, end, then]
        return {"path": f"operations/{name}"}

    def progress(self, one, name):
        job = self.jobs.get(name)
        if not job:
            raise No(404, {"code": "NOT_FOUND", "message": "Operation not found."})
        job[0] -= 1
        if job[0] >= 0 or self.never_ready:
            return 200, {"path": f"operations/{name}", "done": False}
        if job[2]:
            job[2] = job[2]()
        return 200, {"path": f"operations/{name}", "done": True, **job[1]}


U, P = r"/cloud/v2/universes/(\d+)", r"/assets/v1/assets/(\d+)"
PASS, PRODUCT = r"/game-passes/v1/universes/(\d+)/game-passes", r"/developer-products/v2/universes/(\d+)/developer-products"
SEE, ASK = "universe.analytics:read", "/analytics-query-api/v1/universes/(\\d+)"
START = r"/thumbnail-personalization-api/v1/universes/(\d+)"
R = Roblox
ROUTES = [  # method, address, permission ("" = any working key, None = no key), what it does
    ("POST", "/api-keys/v1/introspect", None, R.introspect),
    ("GET", "/develop-host/v1/gametemplates", None, R.templates),
    ("GET", "/games-host/v1/games/votes", None, R.liked),
    ("POST", "/universes/v1/universes/create", "universe:write", R.create),
    ("GET", U, "", R.read_game), ("PATCH", U, "universe:write", R.change_game),
    ("POST", U + ":restartServers", "universe:write", R.restart_servers),
    ("GET", U + r"/places/(\d+)", "", R.read_place),
    ("PATCH", U + r"/places/(\d+)", "universe.place:write", R.change_place),
    ("GET", P, "asset:read", R.read_asset), ("PATCH", P, "", R.change_asset),
    ("GET", P + "/versions", "asset:read", R.list_versions), ("POST", "/assets/v1/assets", "asset:write", R.add_picture),
    ("GET", r"/assets/v1/operations/([\w-]+)", "", R.progress),
    ("GET", START + "/thumbnails", "universe.thumbnail:read", R.start_pictures),
    ("POST", START + "/thumbnails/uploads", "universe.thumbnail:write", R.upload_start),
    ("GET", START + "/thumbnails/uploads/status", "universe.thumbnail:read", R.start_progress),
    ("GET", START + "/personalization", "universe.thumbnail:read", R.start_sets),
    ("POST", START + "/personalization/create", "universe.thumbnail:write", R.choose_start),
    ("POST", START + "/personalization/update", "universe.thumbnail:write", R.change_start),
    ("GET", PASS + "/creator", "game-pass:read", R.passes[0]), ("POST", PASS, "game-pass:write", R.passes[1]),
    ("PATCH", PASS + r"/(\d+)", "game-pass:write", R.passes[2]),
    ("GET", PRODUCT + "/creator", "developer-product:read", R.products[0]),
    ("POST", PRODUCT, "developer-product:write", R.products[1]),
    ("PATCH", PRODUCT + r"/(\d+)", "developer-product:write", R.products[2]),
    ("POST", ASK + "/metrics", SEE, R.metric), ("GET", ASK + r"/operations/metrics/([\w-]+)", SEE, R.slow_metric),
    ("POST", r"/analytics-benchmark/v1/universes/(\d+)/benchmarks", SEE, R.benchmark),
    ("GET", r"/universe-performance-raqi/v1/events/logging/universe/(\d+)/log-details", SEE, R.details),
]


class Door(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def handle_any(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.close_connection = True
        try:
            reply = self.server.world.answer(self.command, self.path, self.headers, raw)
        except Exception:
            self.server.world.crashes.append(traceback.format_exc())
            return
        if reply is None:
            return
        status, headers, body = reply
        data = b"" if body is None else body.encode() if isinstance(body, str) else json.dumps(body).encode()
        self.send_response(status)
        for name, value in {**headers, "Content-Length": str(len(data))}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    do_GET = do_POST = do_PATCH = do_PUT = do_DELETE = handle_any