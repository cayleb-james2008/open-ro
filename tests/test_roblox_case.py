"""What every test of the Roblox part starts with: a person's folder, a saved key, a built game and the pretend Roblox.

After each test it looks for the key everywhere it must never be: in what was printed, in files and in requests.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import functools
import http.server
import io
import json
import os
import shlex
import struct
import sys
import tempfile
import threading
import unittest
import zlib
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from openro import build, cli, store  # noqa: E402
from openro.roblox import api, placefile  # noqa: E402
from test_roblox_standin import KEY, Door, Roblox  # noqa: E402
from test_roblox_standin_game import TEMPLATE  # noqa: E402

PLACE = b"<roblox!\x89\xff\r\n\x1a\n\x00\x00"
WHOLE = {"Workspace": {"count": 1, "first": "Workspace"}, "Part": {"count": 9, "first": "Workspace.Floor"}}
REAL_BUILD, REAL_KINDS = build.build, placefile.kinds  # they need Rojo and Lune, and have their own tests


@functools.lru_cache(maxsize=None)
def png(width: int, height: int, more: str = "") -> bytes:
    """A real picture in one color. `more` makes it another file than the one before."""
    def part(name: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
    rows = zlib.compress((b"\0" + b"\x30\x90\xf0" * width) * height, 1)
    return (b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + part(b"IDAT", rows) + part(b"tEXt", b"Comment\0" + more.encode()) + part(b"IEND", b""))


def built(slug: str) -> Path:
    """Stands in for Rojo: the same files always make the same game, whenever they were written."""
    files = sorted(path for path in (build.project(slug) / "src").rglob("*") if path.is_file())
    fresh = build.project(slug) / "build/new.rbxl"
    fresh.parent.mkdir(exist_ok=True)
    fresh.write_bytes(PLACE + b"".join(path.read_bytes() for path in files))
    return fresh


def ago(minutes: float) -> str:
    return (dt.datetime.now().astimezone() - dt.timedelta(minutes=minutes)).isoformat()


class Case(unittest.TestCase):
    ON_ROBLOX = True  # is the game there already when the test starts?

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp, self.printed, self.slept = Path(temp.name), "", []
        self.world = Roblox()
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Door)
        self.server.world = self.world
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        folders = {"OPENRO_GAMES": str(self.temp / "games"), "OPENRO_HOME": str(self.temp / "home")}
        for patch in (
                mock.patch.dict(os.environ, folders),
                mock.patch.dict(api.HOSTS, {"apis": self.base, "develop": self.base + "/develop-host",
                                            "games": self.base + "/games-host"}),
                mock.patch.object(api, "sleep", self.sleep),
                mock.patch.object(build, "build", built),
                mock.patch.object(placefile, "kinds", lambda path: WHOLE)):
            patch.start()
            self.addCleanup(patch.stop)
        store.save_key("roblox", KEY)
        self.add_game()

    def sleep(self, seconds: float) -> None:
        """Nobody really waits in a test, but for the pretend Roblox the time goes by."""
        self.slept.append(seconds)
        self.world.now += seconds

    def add_game(self):
        game = {"name": "Lemon Island", "slug": "lemon-island", "idea": "sell lemonade"}
        if self.ON_ROBLOX:
            self.number = self.world.add_game(name="Lemon Island")
            self.live = self.world.games[self.number]
            game.update(universeId=self.number, placeId=self.live["place"], madeHere=self.number)
        store.save_game("lemon-island", game)
        self.build("first")

    def build(self, content: str, slug: str = "lemon-island") -> bytes:
        """The agent changes the game's code and builds it."""
        folder = store.game_dir(slug) / "project"
        (folder / "src/shared").mkdir(parents=True, exist_ok=True)
        store.write_json(folder / "default.project.json", {"name": slug})
        (folder / "src/shared/Game.luau").write_text(content, encoding="utf-8")
        os.replace(built(slug), build.place_file(slug))
        return build.place_file(slug).read_bytes()

    @property
    def saved(self) -> dict:
        return store.games()["lemon-island"]

    def change(self, **facts) -> None:
        store.save_game("lemon-island", {**self.saved, **facts})

    def report(self, name: str) -> Path:
        return store.game_dir("lemon-island") / "reports" / name

    def earlier(self, note: str, minutes: float) -> None:
        """As if this unfinished change had been started, and its answer lost, that long ago."""
        path = self.report(f"unfinished/{note}.json")
        known = store.read_json(path)
        store.write_json(path, {**known, **{name: ago(minutes) for name in ("at", "lost") if name in known}})

    def file(self, name: str, data) -> str:
        path = self.temp / name
        path.write_bytes(data if isinstance(data, bytes) else data.encode())
        return shlex.quote(str(path))

    def do(self, line: str, code: int = 0) -> str:
        """Runs `./ro <line>` the way an agent does and returns everything it printed."""
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            got = cli.main(shlex.split(line))
        self.printed += said.getvalue()
        self.assertEqual(got, code, said.getvalue())
        return said.getvalue()

    def tearDown(self):
        self.assertFalse(self.world.crashes, "\n".join(self.world.crashes))
        self.assertNotIn(KEY, self.printed, "the key was printed")
        for path in self.temp.rglob("*"):
            if path.is_file() and path != self.temp / "home/keys/roblox":
                self.assertNotIn(KEY.encode(), path.read_bytes(), f"the key is in {path}")
        for one in self.world.asked:
            headers = {name: value for name, value in one["headers"].items() if name != "x-api-key"}
            self.assertNotIn(KEY, one["url"] + json.dumps(headers), "the key is in an address or another header")
            if not one["path"].endswith("/introspect"):
                self.assertNotIn(KEY.encode(), one["raw"], "the key is in a request body")
            if one["path"].startswith(("/develop-host", "/games-host", "/elsewhere")):
                self.assertNotIn(KEY, json.dumps(one["headers"]), "the key went to an address that does not need it")
        self.assertFalse(self.world.troubles, "a planned trouble never happened")


class Versions(Case):
    def log(self) -> list[dict]:
        return store.read_lines(self.report("versions.jsonl"))

    def there(self) -> list[bytes]:
        """Everything that was put on Roblox, oldest first."""
        return [row["data"] for game in self.world.games.values() for row in game["versions"] if row["data"] != TEMPLATE]

    def contents(self) -> list[str]:
        return [data[len(PLACE):].decode() for data in self.there() if data.startswith(PLACE)]