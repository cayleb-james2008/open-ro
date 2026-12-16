#!/usr/bin/env python3
"""Synthesize the game's original sounds with ffmpeg and level them for upload.

Rerunning changes the files, so refresh sha256 and bytes in assets.lock.json afterwards.
"""

import re
import subprocess
import sys
import tempfile
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "assets" / "audio"


def tones(notes, length):
    """Soft decaying sine notes, one after another."""
    parts = [
        f"between(t,{i * length},{(i + 1) * length})*sin(2*PI*{hz}*t)*exp(-7*(t-{i * length}))"
        for i, hz in enumerate(notes)
    ]
    return f"aevalsrc='0.4*({'+'.join(parts)})':d={len(notes) * length}:s=44100"


SOUNDS = {
    "pick": (tones([660, 990], 0.25), -14),
    "sell": (tones([784, 988, 1175], 0.2), -14),
    "buy": (tones([523, 659, 784, 1047], 0.15), -14),
    "weather_rain_loop": ("anoisesrc=d=8:c=pink:r=44100:seed=7,highpass=f=500,lowpass=f=5000", -24),
}


def run(args):
    done = subprocess.run(["ffmpeg", "-nostdin", "-y", "-hide_banner", *args], capture_output=True, text=True)
    if done.returncode:
        sys.exit(done.stderr[-800:])
    return done.stderr


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as scratch:
        for name, (source, target) in SOUNDS.items():
            raw = str(Path(scratch) / f"{name}.wav")
            run(["-f", "lavfi", "-i", source, "-ac", "2", raw])
            loudness = float(re.findall(r"I:\s*(-?[\d.]+) LUFS", run(["-i", raw, "-af", "ebur128", "-f", "null", "-"]))[-1])
            run(["-i", raw, "-af", f"volume={target - loudness:.2f}dB", "-c:a", "libvorbis", "-q:a", "4", str(OUT / f"{name}.ogg")])
            print(f"wrote {name}.ogg")


if __name__ == "__main__":
    main()
