"""A voice that reads the words of a video. It is free, runs on this computer, and nothing is sent anywhere.

Kokoro is the voice and sherpa-onnx runs it, both Apache-2.0. Every line is kept in media/voice, so only new or changed
lines are read again.
"""

from __future__ import annotations

import array
import hashlib
import os
import re
import subprocess
import sys
import wave
from pathlib import Path

from .. import store, toolbox

VOICES = {  # the number of the voice in the file, and how it speaks
    "woman": (3, "us"), "man": (16, "us"), "young-man": (18, "us"), "british-woman": (21, "gb"), "british-man": (26, "gb"),
    "storyteller": (25, "gb"), "spanish": (28, "es"), "french": (30, "fr"), "italian": (35, "it"), "portuguese": (42, "pt-br"),
    "hindi": (31, "hi"),
}
LEXICON = {"us": "lexicon-us-en.txt", "gb": "lexicon-gb-en.txt"}
PLAIN = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": ",", "\u2014": ",", "\u2026": "...", "*": None})
PAIRED_TAG = re.compile(r"([!?])([^\s!?][^\s]*?)\1")
QUIET = 250  # of 32768; below this it is a pause


def strip_tags(said: str) -> str:
    """Remove emphasis markers (*word*, !WORD!, ?WORD?) while keeping normal sentence punctuation."""
    text = said.translate(PLAIN)
    text = PAIRED_TAG.sub(r"\2", text)
    return " ".join(text.split())


def read(said: str, name: str, speed: float, folder: Path) -> tuple[Path, float, float]:
    """The sound file, and where in it the voice begins and ends."""
    text = strip_tags(said).lstrip("-")
    out = folder / f"{hashlib.sha256(f'{name} {speed:g} {text}'.encode()).hexdigest()[:20]}.wav"
    if not out.is_file():
        speak(text, name, speed, out)
    begins, ends = heard(out)
    if ends - begins < 0.1:
        out.unlink()
        raise store.Stop(f"The voice said nothing for {said!r}. Write it the way it is spoken: words, no signs.")
    return out, begins, ends


def speak(text: str, name: str, speed: float, out: Path) -> None:
    if not toolbox.find("voices"):
        print("Fetching the voice. That happens only once, about 160 MB.", flush=True)
    program, home = toolbox.need("voice"), Path(toolbox.need("voices")).parent
    number, tongue = VOICES[name]
    out.parent.mkdir(parents=True, exist_ok=True)
    fresh = out.with_suffix(".new.wav")
    command = [program, f"--kokoro-model={home / 'model.int8.onnx'}", f"--kokoro-voices={home / 'voices.bin'}",
               f"--kokoro-tokens={home / 'tokens.txt'}", f"--kokoro-data-dir={home / 'espeak-ng-data'}",
               f"--kokoro-lexicon={home / LEXICON[tongue]}" if tongue in LEXICON else f"--kokoro-lang={tongue}",
               f"--sid={number}", f"--kokoro-length-scale={1 / speed:.3f}", f"--num-threads={min(4, os.cpu_count() or 1)}",
               f"--output-filename={fresh}", text]
    done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300, check=False)
    if done.returncode or not fresh.is_file():
        raise store.Stop(f"The voice could not read {text!r}:\n{(done.stderr or done.stdout)[-600:]}")
    os.replace(fresh, out)


def heard(file: Path) -> tuple[float, float]:
    """Without the quiet before the first and after the last word."""
    with wave.open(str(file)) as sound:
        rate, data = sound.getframerate(), array.array("h", sound.readframes(sound.getnframes()))
    if sys.byteorder == "big":
        data.byteswap()
    step = max(1, rate // 100)
    loud = [n for n in range(0, len(data), step) if max(map(abs, data[n:n + step]), default=0) > QUIET]
    return (max(0.0, loud[0] / rate - 0.02), min(len(data), loud[-1] + step) / rate + 0.04) if loud else (0.0, 0.0)
