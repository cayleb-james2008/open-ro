"""One upright picture out of two or three wide ones.

Studio's window is wide and the video is upright. A strip cut out of the window would be small and blurry, so the camera looks up
and down from one spot instead, and its pictures are put together as if a single camera had taken them.
"""

from __future__ import annotations

from math import atan, cos, degrees, radians, sin, tan
from pathlib import Path

from . import ffmpeg
from .shots import COLORS, HIGH, WIDE

ACROSS = 38  # degrees from the left to the right of the video, about like a phone held at arm's length
SIDE = tan(radians(ACROSS / 2))
TOP = SIDE * HIGH / WIDE
BLEND = 56  # rows in which one picture turns into the next
SHARP = 880  # a picture this wide or wider is sharp enough on a phone


class Tiles:
    """How often the camera has to look for one frame, how far up or down each time, and how much it sees."""

    def __init__(self, count: int, window: tuple[float, float]):
        self.count, self.window = count, window
        turn = atan(TOP) / count
        self.ups = [atan(TOP) - turn * (2 * n + 1) for n in range(count)]
        self.seams = [2 * round(HIGH / 4 * (1 - tan(atan(TOP) - 2 * turn * n) / TOP)) for n in range(1, count)]
        edges = [0, *self.seams, HIGH]
        self.rows = [(max(0, edges[n] - BLEND // 2), min(HIGH, edges[n + 1] + BLEND // 2)) for n in range(count)]
        high = wide = 0.0
        for up, rows in zip(self.ups, self.rows):
            for row in (*rows, *([HIGH / 2] if rows[0] < HIGH / 2 < rows[1] else [])):
                x, y = self.seen(1, row, up)
                high, wide = max(high, abs(y)), max(wide, abs(x))
        self.high = max(high, wide * window[1] / window[0]) * 1.004
        self.angle = degrees(2 * atan(self.high))
        self.sharp = SIDE / self.high * window[1]  # how many pixels of the window are as wide as the video

    @staticmethod
    def seen(x: float, row: float, up: float) -> tuple[float, float]:
        """Where a place in the video (x from -1 to 1) is for a camera that looks up by that angle."""
        side, above = x * SIDE, (1 - 2 * row / HIGH) * TOP
        away = above * sin(up) + cos(up)
        return side / away, (above * cos(up) - sin(up)) / away

    def corners(self, n: int) -> str:
        """Where the four corners of a strip of the video are in the picture it is made from."""
        first, last = self.rows[n]
        half, out = self.high * self.window[0] / self.window[1], []
        for row in (first, last):
            for x in (-1, 1):
                across, above = self.seen(x, row, self.ups[n])
                out.append(f"{(0.5 + across / half / 2) * WIDE:.3f}:{(0.5 - above / self.high / 2) * (last - first):.3f}")
        return ":".join(out)


def best(window: tuple[float, float]) -> Tiles:
    """As few pictures as possible that are still sharp."""
    ways = [Tiles(count, window) for count in (1, 2, 3)]
    return next((way for way in ways if way.sharp >= SHARP), None) or next(way for way in ways if way.sharp >= 0.8 * max(w.sharp for w in ways))


def join(tiles: Tiles, folder: Path, frames: int, out: Path) -> None:
    """All frames of a shot (00000-0.jpg, 00000-1.jpg, ...) as one upright clip, or as a picture when there is one frame."""
    inputs, flow, last = [], [], "p0"
    kind = next(folder.glob("00000-0.*")).suffix
    for n, (first, end) in enumerate(tiles.rows):
        inputs += ["-framerate", "30", "-i", f"%05d-{n}{kind}"]
        flow.append(f"[{n}:v]scale={WIDE}:{end - first}:flags=lanczos,format=gbrp,perspective={tiles.corners(n)}:interpolation=cubic:"
                    f"sense=source,pad={WIDE}:{HIGH}:0:{first}[p{n}]")
    for n, seam in enumerate(tiles.seams, 1):
        fade = [min(255, max(0, round(255 * (row - seam + BLEND / 2) / BLEND))) for row in range(HIGH)]
        (folder / f"seam-{n}.pgm").write_bytes(f"P5 {WIDE} {HIGH} 255\n".encode() + b"".join(bytes([one]) * WIDE for one in fade))
        inputs += ["-loop", "1", "-framerate", "30", "-i", f"seam-{n}.pgm"]
        flow.append(f"[{tiles.count + n - 1}:v]format=gbrp[m{n}];[{last}][p{n}][m{n}]maskedmerge[j{n}]")
        last = f"j{n}"
    flow.append(f"[{last}]cas=0.4,{'format=rgb24' if frames == 1 else COLORS}[v]")
    good = [] if frames == 1 else ["-r", "30", "-c:v", "libx264", "-preset", "fast", "-crf", "12"]
    ffmpeg("-v", "error", "-y", *inputs, "-filter_complex", ";".join(flow), "-map", "[v]", "-frames:v", str(frames), *good, str(out), folder=folder)