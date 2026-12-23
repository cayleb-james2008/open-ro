"""Pure-stdlib PNG generator for expressive 2D cartoon Roblox face textures."""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path

SIZE = 256


def _pack_png(w: int, h: int, buf: bytearray) -> bytes:
    raw = b"".join(b"\x00" + bytes(buf[y * w * 4:(y + 1) * w * 4]) for y in range(h))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw, 4))
        + chunk(b"IEND", b"")
    )


def _blend(buf: bytearray, w: int, h: int, x: int, y: int, r: int, g: int, b: int, a: float) -> None:
    if not (0 <= x < w and 0 <= y < h) or a <= 0:
        return
    i = (y * w + x) * 4
    oa = buf[i + 3] / 255.0
    na = a + oa * (1.0 - a)
    if na <= 0:
        return
    buf[i] = int((r * a + buf[i] * oa * (1.0 - a)) / na)
    buf[i + 1] = int((g * a + buf[i + 1] * oa * (1.0 - a)) / na)
    buf[i + 2] = int((b * a + buf[i + 2] * oa * (1.0 - a)) / na)
    buf[i + 3] = int(min(1.0, na) * 255)


def _ellipse(buf: bytearray, cx: float, cy: float, rx: float, ry: float, col: tuple[int, int, int, float]) -> None:
    r, g, b, a = col
    x0, x1 = max(0, int(cx - rx - 2)), min(SIZE - 1, int(cx + rx + 2))
    y0, y1 = max(0, int(cy - ry - 2)), min(SIZE - 1, int(cy + ry + 2))
    for y in range(y0, y1 + 1):
        dy = (y - cy) / max(ry, 0.5)
        for x in range(x0, x1 + 1):
            dx = (x - cx) / max(rx, 0.5)
            d = math.sqrt(dx * dx + dy * dy)
            if d < 1.0 + 0.08:
                cov = max(0.0, min(1.0, (1.04 - d) * 10.0))
                _blend(buf, SIZE, SIZE, x, y, r, g, b, a * cov)


def _line(buf: bytearray, x0: float, y0: float, x1: float, y1: float, thick: float, col: tuple[int, int, int, float]) -> None:
    steps = max(4, int(math.hypot(x1 - x0, y1 - y0) * 1.5))
    for s in range(steps + 1):
        t = s / steps
        _ellipse(buf, x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, thick, thick, col)


def _arc(buf: bytearray, cx: float, cy: float, rx: float, ry: float, a0: float, a1: float, thick: float,
         col: tuple[int, int, int, float]) -> None:
    steps = 36
    for s in range(steps + 1):
        ang = a0 + (a1 - a0) * (s / steps)
        _ellipse(buf, cx + math.cos(ang) * rx, cy + math.sin(ang) * ry, thick, thick, col)


def _fill_skin(buf: bytearray, skin: tuple[int, int, int]) -> None:
    r, g, b = skin
    for i in range(0, len(buf), 4):
        buf[i], buf[i + 1], buf[i + 2], buf[i + 3] = r, g, b, 255


def draw_face(out_path: Path, emotion: str, skin: tuple[int, int, int] = (242, 206, 178),
              blink: bool = False, blush: bool = True, freckles: bool = False, talks: float = 0.0) -> Path:
    """Draw a 256x256 stylized cartoon face texture matching the blocky-story look."""
    buf = bytearray(SIZE * SIZE * 4)
    _fill_skin(buf, skin)
    ink = (38, 28, 24, 1.0)
    white = (252, 250, 248, 1.0)
    mouth_in = (96, 42, 42, 1.0)
    cheek = (242, 138, 132, 0.42 if blush else 0.0)
    tear = (130, 210, 255, 0.9)

    if blush:
        _ellipse(buf, 54, 160, 24, 14, cheek)
        _ellipse(buf, 202, 160, 24, 14, cheek)
    if freckles:
        fcol = (145, 92, 68, 0.55)
        for fx, fy in ((50, 146), (62, 150), (56, 140), (196, 150), (206, 146), (200, 140)):
            _ellipse(buf, fx, fy, 2.5, 2.5, fcol)

    ex_l, ex_r, ey = 86, 170, 114
    if blink or emotion == "asleep":
        _arc(buf, ex_l, ey + 6, 16, 8, 0.15, math.pi - 0.15, 3.6, ink)
        _arc(buf, ex_r, ey + 6, 16, 8, 0.15, math.pi - 0.15, 3.6, ink)
    elif emotion == "happy":
        _arc(buf, ex_l, ey + 8, 16, 12, math.pi + 0.25, 2 * math.pi - 0.25, 4.0, ink)
        _arc(buf, ex_r, ey + 8, 16, 12, math.pi + 0.25, 2 * math.pi - 0.25, 4.0, ink)
    elif emotion in ("shock", "worried", "cry"):
        rad_y = 22 if emotion == "shock" else 18
        for ex in (ex_l, ex_r):
            _ellipse(buf, ex, ey, 18, rad_y, ink)
            _ellipse(buf, ex, ey, 14.5, rad_y - 3.5, white)
            _ellipse(buf, ex, ey + (2 if emotion == "cry" else 0), 7.5, 8.5, ink)
            _ellipse(buf, ex - 3.5, ey - 4.5, 3.2, 3.2, white)
    else:
        for ex in (ex_l, ex_r):
            _ellipse(buf, ex, ey, 15, 16, ink)
            _ellipse(buf, ex, ey, 12, 13, white)
            _ellipse(buf, ex, ey + 1, 7.5, 8.2, ink)
            _ellipse(buf, ex - 3, ey - 4, 3.0, 3.0, white)

    # Expressive eyebrows
    if emotion in ("worried", "sad", "cry"):
        _line(buf, 68, 86, 102, 74, 3.8, ink)
        _line(buf, 154, 74, 188, 86, 3.8, ink)
    elif emotion in ("determined", "angry"):
        _line(buf, 68, 76, 102, 88, 4.4, ink)
        _line(buf, 154, 88, 188, 76, 4.4, ink)
    elif emotion == "shock":
        _arc(buf, ex_l, 76, 18, 8, math.pi + 0.3, 2 * math.pi - 0.3, 3.6, ink)
        _arc(buf, ex_r, 76, 18, 8, math.pi + 0.3, 2 * math.pi - 0.3, 3.6, ink)
    elif emotion != "asleep":
        _line(buf, 70, 82, 100, 80, 3.6, ink)
        _line(buf, 156, 80, 186, 82, 3.6, ink)

    if emotion == "cry":
        _ellipse(buf, ex_l - 8, ey + 26, 5.5, 10.5, tear)
        _ellipse(buf, ex_r + 8, ey + 28, 5.5, 11.5, tear)

    # Mouth
    mx, my = 128, 180
    if emotion == "shock":
        _ellipse(buf, mx, my + 2, 17, 22, ink)
        _ellipse(buf, mx, my + 2, 12.5, 17.5, mouth_in)
    elif emotion == "cry":
        _ellipse(buf, mx, my + 6, 16, 13, ink)
        _ellipse(buf, mx, my + 6, 12, 9.5, mouth_in)
    elif emotion in ("sad", "worried"):
        _arc(buf, mx, my + 18, 22, 14, math.pi + 0.35, 2 * math.pi - 0.35, 4.0, ink)
    elif emotion == "happy":
        _ellipse(buf, mx, my - 2, 24, 18, ink)
        _ellipse(buf, mx, my - 2, 19, 13.5, mouth_in)
        _ellipse(buf, mx, my - 10, 18, 5, white)
    elif emotion in ("smile", "proud"):
        _arc(buf, mx, my - 8, 22, 14, 0.25, math.pi - 0.25, 4.0, ink)
    elif emotion == "determined":
        _line(buf, mx - 18, my + 2, mx + 18, my, 4.0, ink)
    elif emotion == "asleep":
        _arc(buf, mx, my, 12, 6, 0.2, math.pi - 0.2, 3.2, ink)
    elif talks > 0.2:
        _ellipse(buf, mx, my + 2, 13, 9 * (0.5 + 0.7 * talks), ink)
        _ellipse(buf, mx, my + 2, 9, 6 * (0.5 + 0.7 * talks), mouth_in)
    else:
        _line(buf, mx - 16, my + 2, mx + 16, my + 2, 3.6, ink)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(_pack_png(SIZE, SIZE, buf))
    return out_path
