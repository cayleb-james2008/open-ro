"""What the tests of the shared parts have in common: a games folder and a private folder of their own, and the commands."""

import contextlib
import http.client
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from openro import cli  # noqa: E402

RIGHTS = os.name == "posix" and os.getuid() != 0  # only there can a test take the right to write away


class Case(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.patch(mock.patch.dict(os.environ, OPENRO_GAMES=str(self.home / "games"), OPENRO_HOME=str(self.home / "private")))

    def patch(self, one):
        made = one.start()
        self.addCleanup(one.stop)
        return made

    def ro(self, *words):
        """What a command says, everything together. Its exit code is in self.code."""
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            self.code = cli.main([str(word) for word in words])
        return said.getvalue()

    def other(self, code, **more):
        """Another program that uses the same files at the same time."""
        return subprocess.Popen([sys.executable, "-B", "-c", "from openro import limits, store\n" + code], cwd=ROOT, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **more)

    # ------------------------------------------------ a page the person has open
    def open(self, made):
        server, url = made
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.host, self.path = urlsplit(url).netloc, urlsplit(url).path
        return server

    def ask(self, method="GET", fields=None, path=None, **headers):
        line = http.client.HTTPConnection(self.host, timeout=5)
        body = None if fields is None else json.dumps(fields)
        line.request(method, path or self.path, body, {"Content-Type": "application/json", **headers})
        reply = line.getresponse()
        text = reply.read().decode()
        line.close()
        return reply, text

    def press(self, **fields):
        """A button on the page. The answer it gives, as {"ok": ..., "say": ...}."""
        return json.loads(self.ask("POST", fields)[1])
