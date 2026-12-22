#!/usr/bin/env python3
"""Mouse and keyboard for a hidden wlroots desktop (sway): zwlr_virtual_pointer_v1 and zwp_virtual_keyboard_v1.

Plain Wayland protocol over the compositor's socket, no packages; only `xkbcli` is run, for the US layout, so a game
sees the key codes a real keyboard sends. Connect only to a hidden desktop's socket. Used by live_visit.py.
"""

from __future__ import annotations

import socket
import struct
import subprocess
import tempfile
import time
from contextlib import contextmanager

LEFT, SHIFT = 0x110, 42
# evdev key codes
KEYS = {
    **{c: 16 + i for i, c in enumerate("qwertyuiop")},
    **{c: 30 + i for i, c in enumerate("asdfghjkl")},
    **{c: 44 + i for i, c in enumerate("zxcvbnm")},
    **{c: 2 + i for i, c in enumerate("1234567890")},
    "esc": 1, "minus": 12, "equal": 13, "back": 14, "tab": 15, "enter": 28, "ctrl": 29, "semicolon": 39,
    "apostrophe": 40, "grave": 41, "shift": SHIFT, "backslash": 43, "comma": 51, "period": 52, "slash": 53, "alt": 56,
    "space": 57, "f9": 67, "up": 103, "left": 105, "right": 106, "down": 108,
}
PLAIN = {" ": "space", "-": "minus", "=": "equal", ";": "semicolon", "'": "apostrophe", "`": "grave", "\\": "backslash",
         ",": "comma", ".": "period", "/": "slash", "\n": "enter", "\t": "tab", "[": "[", "]": "]"}
SHIFTED = {"!": "1", "@": "2", "#": "3", "$": "4", "%": "5", "^": "6", "&": "7", "*": "8", "(": "9", ")": "0",
           "_": "minus", "+": "equal", ":": "semicolon", '"': "apostrophe", "|": "backslash", "<": "comma",
           ">": "period", "?": "slash", "~": "grave", "{": "[", "}": "]"}
BRACKETS = {"[": 26, "]": 27}


def keystroke(ch: str) -> tuple[int, bool]:
    """(key code, with shift) that types one character; ValueError for one the US layout cannot type."""
    shift = ch in SHIFTED
    name = SHIFTED.get(ch) or PLAIN.get(ch)
    if name is None and ch.isascii() and ch.isalnum():
        name, shift = ch.lower(), ch.isupper()
    if name is None:
        raise ValueError(f"cannot type {ch!r}")
    return BRACKETS.get(name) or KEYS[name], shift


class Hands:
    """A virtual mouse and keyboard on one connection. Places are 0..1 of the screen, moves are pixels."""

    def __init__(self, path) -> None:
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.connect(str(path))
        self.next, self.buf, self.globals = 2, b"", {}
        self.registry = self._new()
        self._send(1, 1, struct.pack("<I", self.registry))
        self._sync()
        seat = self._bind("wl_seat")
        pointers = self._bind("zwlr_virtual_pointer_manager_v1")
        self.pointer = self._new()
        self._send(pointers, 0, struct.pack("<II", seat, self.pointer))
        keyboards = self._bind("zwp_virtual_keyboard_manager_v1")
        self.keyboard = self._new()
        self._send(keyboards, 0, struct.pack("<II", seat, self.keyboard))
        self._send_keymap()

    # --- the wire ---
    def _new(self) -> int:
        self.next += 1
        return self.next - 1

    @staticmethod
    def _string(text: str) -> bytes:
        raw = text.encode() + b"\0"
        return struct.pack("<I", len(raw)) + raw + b"\0" * (-len(raw) % 4)

    def _send(self, obj: int, op: int, args: bytes = b"") -> None:
        self.sock.sendall(struct.pack("<II", obj, (8 + len(args)) << 16 | op) + args)

    def _bind(self, interface: str) -> int:
        if interface not in self.globals:
            raise OSError(f"the compositor does not offer {interface}")
        new = self._new()
        self._send(self.registry, 0, struct.pack("<I", self.globals[interface]) + self._string(interface)
                   + struct.pack("<II", 1, new))
        return new

    def _sync(self) -> None:
        """Wait until the compositor has handled everything sent; raise if it refused any of it."""
        done = self._new()
        self._send(1, 0, struct.pack("<I", done))
        while True:
            while len(self.buf) < 8 or len(self.buf) < struct.unpack_from("<I", self.buf, 4)[0] >> 16:
                more = self.sock.recv(65536)
                if not more:
                    raise OSError("the compositor closed the connection")
                self.buf += more
            obj, word = struct.unpack_from("<II", self.buf)
            size, op = word >> 16, word & 0xFFFF
            body, self.buf = self.buf[8:size], self.buf[size:]
            if obj == 1 and op == 0:
                raise OSError("wayland error: " + repr(body[12:]))
            if obj == self.registry and op == 0:
                name, length = struct.unpack_from("<II", body)
                self.globals[body[8:8 + length - 1].decode()] = name
            if obj == done:
                return

    def _send_keymap(self) -> None:
        text = subprocess.run(["xkbcli", "compile-keymap", "--layout", "us"], capture_output=True, text=True,
                              check=True).stdout.encode() + b"\0"
        with tempfile.TemporaryFile() as keymap:
            keymap.write(text)
            keymap.flush()
            message = struct.pack("<IIII", self.keyboard, (8 + 8) << 16 | 0, 1, len(text))  # format 1: xkb v1
            socket.send_fds(self.sock, [message], [keymap.fileno()])
            self._sync()

    @staticmethod
    def _now() -> int:
        return int(time.monotonic() * 1000) & 0xFFFFFFFF

    # --- mouse ---
    def _pointer(self, op: int, args: bytes) -> None:
        self._send(self.pointer, op, args)
        self._send(self.pointer, 4)  # frame
        self._sync()

    def to(self, x: float, y: float) -> None:
        self._pointer(1, struct.pack("<IIIII", self._now(), int(x * 10000), int(y * 10000), 10000, 10000))

    def move(self, dx: float, dy: float) -> None:
        self._pointer(0, struct.pack("<Iii", self._now(), int(dx * 256), int(dy * 256)))

    def button(self, down: bool, which: int = LEFT) -> None:
        self._pointer(2, struct.pack("<III", self._now(), which, 1 if down else 0))

    @contextmanager
    def holding_button(self):
        self.button(True)
        try:
            yield
        finally:
            self.button(False)

    def click(self, x: float, y: float, hold: float = 0.08) -> None:
        self.to(x, y)
        time.sleep(0.12)
        with self.holding_button():
            time.sleep(hold)

    def sweep(self, dx: float, dy: float, sec: float = 0.4) -> None:
        """A relative move spread over `sec`, the way a hand turns a locked camera."""
        steps = max(1, int(sec / 0.016))
        for _ in range(steps):
            self.move(dx / steps, dy / steps)
            time.sleep(0.016)

    # --- keyboard ---
    def key(self, code: int, down: bool) -> None:
        self._send(self.keyboard, 1, struct.pack("<III", self._now(), code, 1 if down else 0))
        self._sync()

    def mods(self, shift: bool) -> None:
        self._send(self.keyboard, 2, struct.pack("<IIII", 1 if shift else 0, 0, 0, 0))
        self._sync()

    @contextmanager
    def holding(self, *names: str):
        codes = [KEYS[name.lower()] for name in names]
        try:
            for code in codes:
                self.key(code, True)
            yield
        finally:
            for code in codes:
                self.key(code, False)

    def type(self, text: str, gap: float = 0.03) -> None:
        for code, shift in [keystroke(ch) for ch in text]:  # all of it must be typable before the first key
            if shift:
                self.key(SHIFT, True)
                self.mods(True)
            self.key(code, True)
            time.sleep(0.02)
            self.key(code, False)
            if shift:
                self.key(SHIFT, False)
                self.mods(False)
            time.sleep(gap)
