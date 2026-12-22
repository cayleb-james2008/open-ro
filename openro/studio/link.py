"""Talk to Roblox Studio through its own built-in agent server, with nothing to install or set up in the agent.

Studio ships a small program (StudioMCP) that speaks JSON lines over stdin and stdout. This starts it, asks one or
more things, and closes it again. Everything it can do is listed by `./ro studio tools`.
"""

from __future__ import annotations

import json
import queue
import subprocess
import tempfile
import threading
import time

from .. import store
from . import where

PROTOCOL = "2025-06-18"
LONGEST_LINE = 64 * 1024 * 1024  # a picture comes back as one line of a few megabytes
LOOK = 5  # seconds without an answer before looking whether Studio is still there


class Gone(store.Stop):
    """Studio closed or crashed while it was being used."""

    def __init__(self, more: str = ""):
        super().__init__("Roblox Studio stopped answering. It may have closed or crashed. Open the game again with "
                         "./ro studio open, then repeat the last command." + more)


class Link:
    """One conversation with Studio's agent server."""

    def __init__(self, command: list[str]):
        self.errors = tempfile.TemporaryFile()  # a file, so a chatty server can never block on a full pipe
        self.lines: queue.Queue = queue.Queue()
        self.next_id = 0
        try:
            self.child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.errors)
        except OSError as error:
            self.errors.close()
            raise store.Stop(f"Studio's agent helper would not start ({error}). Open Roblox Studio once, let it "
                             "update, then try again.") from None
        threading.Thread(target=self._read, daemon=True).start()
        try:
            self._ask("initialize", {"protocolVersion": PROTOCOL, "capabilities": {},
                                     "clientInfo": {"name": "open-ro", "version": "3"}}, 60)
            self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        except BaseException:
            self.close()
            raise

    def _read(self) -> None:
        try:
            for line in iter(lambda: self.child.stdout.readline(LONGEST_LINE), b""):
                self.lines.put(line)
        except (OSError, ValueError):
            pass
        self.lines.put(None)

    def _send(self, message: dict) -> None:
        try:
            self.child.stdin.write(json.dumps(message).encode("utf-8") + b"\n")
            self.child.stdin.flush()
        except (OSError, ValueError):
            raise self._gone() from None

    def _gone(self) -> Gone:
        self.errors.seek(0)
        said = self.errors.read().decode("utf-8", "replace").strip()[-300:]
        return Gone(f" It said: {said}" if said else "")

    def _ask(self, method: str, params: dict, seconds: float) -> dict:
        self.next_id += 1
        wanted = self.next_id
        self._send({"jsonrpc": "2.0", "id": wanted, "method": method, "params": params})
        end = time.monotonic() + seconds
        while True:
            try:
                line = self.lines.get(timeout=max(0.01, min(LOOK, end - time.monotonic())))
            except queue.Empty:
                if where.running() is False:
                    raise self._gone() from None
                if time.monotonic() < end:
                    continue
                raise store.Stop(f"Studio did not finish within {seconds:.0f} seconds. Look at the Studio window: a "
                                 "question may be waiting for an answer there.") from None
            if line is None:
                raise self._gone()
            try:
                message = json.loads(line)
            except ValueError:
                continue
            if isinstance(message, dict) and message.get("id") == wanted:
                if "error" in message:
                    raise store.Stop(f"Studio refused: {str(message['error'].get('message', message['error']))[:600]}")
                return message.get("result") or {}

    def tools(self) -> list[dict]:
        return self._ask("tools/list", {}, 60).get("tools", [])

    def call(self, tool: str, arguments: dict | None = None, seconds: float = 120) -> dict:
        """The raw answer: {"content": [...], "isError": bool}."""
        return self._ask("tools/call", {"name": tool, "arguments": arguments or {}}, seconds)

    def close(self) -> None:
        for stream in (self.child.stdin,):
            try:
                stream.close()  # it ends by itself when its input closes
            except OSError:
                pass
        try:
            self.child.wait(timeout=4)
        except subprocess.TimeoutExpired:
            self.child.kill()  # only the helper this started, never Studio
            self.child.wait(timeout=4)
        self.child.stdout.close()
        self.errors.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def text_of(answer: dict) -> str:
    return "\n".join(str(part.get("text", "")) for part in answer.get("content", []) if part.get("type") == "text")


def open_link() -> Link:
    return Link(where.helper_command())
