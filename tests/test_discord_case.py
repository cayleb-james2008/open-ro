"""What every test of the Discord part starts with: a person's folder, a saved key and the stand-in Discord.

After each test it looks everywhere for the key: in what was printed, in every file, in every request.
"""

from __future__ import annotations

import argparse
import contextlib
import copy
import email.utils
import http.server
import io
import json
import os
import re
import shlex
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qsl, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from openro import cli, clicks, discord, store  # noqa: E402
# The tests take from here what this file does not use itself.
from openro.discord import api, commands, daily, danger, guard, ledger, plan, scrub  # noqa: E402, F401
from test_discord_standin import AGENT, HELPER, KEY, MEMBERS, Discord  # noqa: E402, F401

# A command in a sentence: it ends where the sentence goes on.
COMMAND = re.compile(r"\./ro [^\n]*?(?=[.,:;]?(?:\s\(|\s?$|\.\s|,\s))", re.M)
FETCH = api.fetch
STEPS = {name: {"title": f"Steps for {name}", "why": "Because.", "do": ["Press **Go**."], "box": "Key"}
         for name in ("discord", "discord-server", "discord-add", "discord-community")}


class Door(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def answer(self):
        parts = urlsplit(self.path)
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        reply = self.server.world.answer(self.command, parts.path.lstrip("/"), dict(parse_qsl(parts.query)), raw,
                                         self.headers)
        if reply is None:
            return  # the line goes dead
        status, headers, payload = reply
        data = b"" if payload is None else json.dumps(payload).encode()
        self.send_response_only(status)
        clock = email.utils.format_datetime(self.server.world.now(), usegmt=True)
        for name, value in {"Date": clock, **headers, "Content-Length": str(len(data))}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = answer


class Case(unittest.TestCase):
    GAME = {"name": "Sky Hop", "slug": "sky-hop"}
    READY: dict = {}  # servers an earlier test has built

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.world, self.waits, self.printed = Discord(), [], ""
        door = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Door)
        door.world, door.daemon_threads = self.world, True
        threading.Thread(target=door.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(door.server_close)
        self.addCleanup(door.shutdown)
        self.address = f"http://127.0.0.1:{door.server_port}/"
        homes = {"OPENRO_GAMES": str(self.folder / "games"), "OPENRO_HOME": str(self.folder / "home"),
                 "no_proxy": "127.0.0.1"}
        store.write_json(self.folder / "clicks.json", STEPS)
        for change in (mock.patch.dict(os.environ, homes), mock.patch.object(api, "BASE", self.address),
                       mock.patch.object(api, "fetch", self.fetch),
                       mock.patch.object(daily, "ROBLOX", self.address + "roblox/"),
                       mock.patch.object(api, "sleep", self.waits.append),
                       mock.patch.object(ledger, "clock", self.world.now),
                       mock.patch.object(clicks, "FILE", self.folder / "clicks.json")):
            change.start()
            self.addCleanup(change.stop)
        store.save_key("discord", KEY)
        store.save_person({"age": "16-17"})
        store.save_game("sky-hop", dict(self.GAME))
        self.home = store.game_dir("sky-hop") / "discord"

    def fetch(self, *request):
        """A computer with thousands of open connections drops new ones, and that is no mistake of ours. So what the
        stand-in never saw is sent again. What it did see is not: that would hide a mistake."""
        for left in (2, 1, 0):
            seen = len(self.world.seen)
            try:
                return FETCH(*request)
            except OSError:
                if not left or len(self.world.seen) > seen:
                    raise

    def tearDown(self):
        self.assertNotIn(KEY, self.printed, "the key was printed")
        for command in set(COMMAND.findall(self.printed)):
            self.works(command)
        for path in self.folder.rglob("*"):
            if path.is_file() and path.parent.name != "keys":
                self.assertNotIn(KEY.encode(), path.read_bytes(), f"the key is in {path.name}")
        for row in self.world.seen:
            roblox = " roblox/" in row["route"]
            self.assertEqual(row["agent"] == AGENT, not roblox, row["route"])
            self.assertFalse(roblox and row["auth"], "the key was sent to Roblox")
        for message in (m for channel in self.world.messages.values() for m in channel):
            self.assertFalse(message.get("mention_everyone"), "everyone got a ping")

    def works(self, command: str) -> None:
        """An agent types what it reads. So every command in the output exists, and says which game is meant."""
        words = shlex.split(command)[1:]
        with contextlib.redirect_stderr(io.StringIO()) as wrong:
            try:
                cli.make_parser(words[0]).parse_args(words)
            except SystemExit:
                self.fail(f"{command}\n{wrong.getvalue()}")
        if words[0] in ("discord", "page"):
            self.assertIn("--game", words, command)

    # ------------------------------------------------ helpers
    def edit(self, change, slug="sky-hop") -> None:
        """What an agent does with the list of a server."""
        path = store.game_dir(slug) / "discord" / "server.json"
        wanted = store.read_json(path)
        change(wanted)
        store.write_json(path, wanted)

    def state(self) -> dict:
        return store.read_json(self.home / "state.json")

    def do(self, line: str | list, code: int | None = 0) -> str:
        """Run one command the way the agent does. Returns what it printed. A list is for a path as it is: in a line,
        the backslashes of Windows would be eaten."""
        parser = argparse.ArgumentParser(prog="discord")
        discord.add_args(parser)
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                result = discord.run(parser.parse_args(line if isinstance(line, list) else shlex.split(line)))
            except store.Stop as stop:
                print(stop)
                result = 1
        self.printed += out.getvalue()
        if code is not None:
            self.assertEqual(result, code, out.getvalue())
        return out.getvalue()

    def writes(self) -> list:
        """Every change that reached Discord."""
        return [row for row in self.world.seen if not row["route"].startswith("GET ")]

    def link(self, **server) -> str:
        """A server that is linked to the game, without building it."""
        g = self.world.add_server(**server)
        store.save_game("sky-hop", {**self.GAME, "discord": {"guild": g}})
        return g

    def ready(self, line: str) -> str:
        """A Community server that this command has built. Built once, then every test gets a copy of its own: that
        saves thousands of connections, and a busy computer drops some of those."""
        if line not in self.READY:
            g = self.link(community=True)
            self.do(line)
            files = {path.relative_to(self.folder): path.read_bytes() for path in self.folder.rglob("*")
                     if path.is_file()}
            self.READY[line] = g, copy.deepcopy(self.world.things()), files
        g, things, files = self.READY[line]
        vars(self.world).update(copy.deepcopy(things))
        for name, data in files.items():
            (self.folder / name).parent.mkdir(parents=True, exist_ok=True)
            (self.folder / name).write_bytes(data)
        self.world.seen.clear()
        return g

    def note(self) -> dict:
        """What the game remembers about its server."""
        return store.read_json(store.game_dir("sky-hop") / "game.json")["discord"]

    def file(self, name: str, text) -> str:
        path = self.folder / name
        path.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
        return shlex.quote(str(path))


class AtTheGate(Case):
    """A linked server and an open gate to it, for the tests of the safety rules."""

    def setUp(self):
        super().setUp()
        self.g = self.link()
        self.gate = api.Gate("sky-hop", self.g)
        for path in ("users/@me", f"guilds/{self.g}", f"guilds/{self.g}/channels"):
            self.gate.get(path)
        self.c = self.world.named(self.g, "general")["id"]
        self.world.seen.clear()

    def post(self, text="Hello everyone here", kinds=("post",), **more):
        return self.gate.write("POST", f"channels/{self.c}/messages", {"content": text}, kinds, "a test post", **more)

    def refuse(self, call, *words) -> str:
        with self.assertRaises(store.Stop) as got:
            call()
        for word in words:
            self.assertIn(word, str(got.exception))
        return str(got.exception)

    def opt_in(self, name="Updates", permissions="0") -> str:
        """A role people pick for pings, known to the game."""
        role = self.world.new_id()
        self.world.guilds[self.g]["roles"].append(
            {"id": role, "name": name, "permissions": permissions, "managed": False})
        state = store.read_json(self.home / "state.json", {"roles": {}})
        state["roles"][name] = role
        store.write_json(self.home / "state.json", state)
        self.gate.get(f"guilds/{self.g}")
        self.world.seen.clear()
        return role


class StandIn(Case):
    """The stand-in has to be as strict as the real one, or every other test means nothing."""

    def test_new_servers_let_everyone_ping_everyone(self):
        g = self.world.add_server()
        self.assertTrue(self.world.can(self.world.named(g, "general"), "MENTION_EVERYONE"))

    def test_it_agrees_with_the_link_about_rights(self):
        self.assertEqual(guard.NEEDED, HELPER)
        self.assertFalse(HELPER & (1 << 3 | 1 << 1 | 1 << 2), "never administrator, kick or ban")

    def test_a_hidden_channel_is_left_out(self):
        g = self.world.add_server()
        self.world.add_channel(g, "secret", settings=[{"id": g, "type": 0, "allow": "0", "deny": str(1 << 10)}])
        names = [c["name"] for c in self.world.channel_list("GET", {}, g)]
        self.assertNotIn("secret", names)
        self.assertIn("general", names)


if __name__ == "__main__":
    unittest.main()
