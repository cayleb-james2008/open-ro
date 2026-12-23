"""The line to the browser: a WebSocket on this computer, with nothing but Python's own parts."""

from __future__ import annotations

import base64
import json
import os
import socket
import struct
from urllib.parse import urlsplit

from .. import store


class Wire:
    def __init__(self, address: str, patience: float = 60):
        at = urlsplit(address)
        self.line = socket.create_connection((at.hostname, at.port), 10)
        self.line.settimeout(patience)
        self.rest, self.count = b"", 0
        key = base64.b64encode(os.urandom(16)).decode()
        self.line.sendall((f"GET {at.path} HTTP/1.1\r\nHost: {at.hostname}:{at.port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                           f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        while b"\r\n\r\n" not in self.rest:
            self.rest += self._more()
        head, self.rest = self.rest.split(b"\r\n\r\n", 1)
        if b" 101 " not in head.split(b"\r\n")[0]:
            raise store.Stop("The browser does not answer. Close the Open-Ro browser window and run this again.")

    def _more(self) -> bytes:
        data = self.line.recv(65536)
        if not data:
            raise store.Stop("The browser window was closed.")
        return data

    def _take(self, many: int) -> bytes:
        while len(self.rest) < many:
            self.rest += self._more()
        out, self.rest = self.rest[:many], self.rest[many:]
        return out

    def _send(self, kind: int, data: bytes) -> None:
        mask, long = os.urandom(4), len(data)
        size = bytes([128 | long]) if long < 126 else bytes([254]) + struct.pack(">H", long) if long < 65536 else bytes([255]) + struct.pack(">Q", long)
        self.line.sendall(bytes([128 | kind]) + size + mask + bytes(byte ^ mask[n % 4] for n, byte in enumerate(data)))

    def _read(self) -> str:
        whole = b""
        while True:
            first, second = self._take(2)
            long = second & 127
            if long > 125:
                long = struct.unpack(">H" if long == 126 else ">Q", self._take(2 if long == 126 else 8))[0]
            data, kind = self._take(long), first & 15
            if kind == 8:
                raise store.Stop("The browser window was closed.")
            if kind == 9:
                self._send(10, data)
            elif kind in (0, 1, 2):
                whole += data
                if first & 128:
                    return whole.decode("utf-8", "replace")

    def ask(self, method: str, **what) -> dict:
        """One question, one answer. What the page says in between is not needed."""
        self.count += 1
        self._send(1, json.dumps({"id": self.count, "method": method, "params": what}).encode())
        try:
            while True:
                said = json.loads(self._read())
                if said.get("id") == self.count:
                    break
        except socket.timeout:
            raise store.Stop("The browser took too long to answer. Look at its window, then run this again.") from None
        if "error" in said:
            raise store.Stop(f"The browser said no to {method}: {said['error'].get('message')}")
        return said.get("result") or {}

    def close(self) -> None:
        self.line.close()