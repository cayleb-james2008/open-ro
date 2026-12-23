"""The words on a video: how they break into lines, how big they are, where they stand, and when a spoken word shows."""

from __future__ import annotations

import re
import textwrap
from pathlib import Path

from .. import store

LETTERS, LINES = 16, 3  # more than this and nobody has read it before the next shot
ROOM, TOP, BIGGEST = 860, 300, 92  # pixels; clear of the buttons that TikTok, Shorts and Reels put on top
SPOKEN, LOW = 116, 1290  # a word that is being read: bigger, and lower down, under the faces
STORY_SIZE, STORY_POP, STORY_Y = 84, 104, 1320  # story mode: punchy 2-4 word beats with stacked emphasis
SHORT = 0.17  # seconds; a word that is gone sooner is shown together with the next one
WARM = "0xFFA945"
LIME = "0x52FF4A"
DANGER = "0xFF3B30"
GOLD = "0xFFD60A"
KNOWN = ((0x20, 0x24F), (0x400, 0x52F), (0x1E00, 0x1EFF), (0x2010, 0x2026), (0x20AC, 0x20AC), (0x2122, 0x2122))
PAIRED_TAG = re.compile(r"^([*!?])(.+?)\1([.,!?;:]*)$")


def known(said: str, where: str, own_font: bool) -> None:
    strange = [ch for ch in said if not any(low <= ord(ch) <= high for low, high in KNOWN)]
    if strange and not own_font:
        raise store.Stop(f"{where}: the letters for videos have no {strange[0]!r}. Leave out little pictures. For another "
                         "alphabet, add \"font\": the path of a font file on this computer that has these letters.")


def lines(said: str, where: str, own_font: bool) -> list[str]:
    said = " ".join(said.replace("*", "").split())
    known(said, where, own_font)
    out = textwrap.wrap(said, LETTERS)
    if len(out) > LINES or any(len(line) > LETTERS for line in out):
        raise store.Stop(f"{where}: too many words. At most {LINES} lines of {LETTERS} letters, five words are best: {said!r}")
    return out


def size(rows: list[str], biggest: int = BIGGEST) -> int:
    """Big letters are wider, so a line of capitals has to be smaller to stay on the screen."""
    widest = max(sum(0.82 if ch.isupper() or ch in "@%&mw" else 0.64 for ch in row) for row in rows)
    return min(biggest, int(ROOM / max(widest, 1)))


def text(row: str, folder: Path, name: str, big: int, high: int, more: str = "", color: str = "white", border: int = 9) -> str:
    """The text is read from a file, so nothing in it can change the command."""
    (folder / f"words-{name}.txt").write_text(row, encoding="utf-8")
    return (f"drawtext=fontfile=font.ttf:textfile=words-{name}.txt:expansion=none:fontsize={big}:fontcolor={color}:borderw={border}:"
            f"bordercolor=black:x=(w-text_w)/2:y={high}{more}")


def draw(rows: list[str], folder: Path, tag: str) -> str:
    """One drawtext per line."""
    if not rows:
        return "null"
    big = size(rows)
    return ",".join(text(row, folder, f"{tag}-{count}", big, TOP + round(count * big * 1.25)) for count, row in enumerate(rows))


def beats(said: str, long: float) -> list[tuple[str, float, float]]:
    """When each word is heard. Long words take longer, and a voice stops after a comma. Measured against real timings of 83 words this
    is 0.07 seconds off in the middle, so nobody needs a second program that listens."""
    all_words = said.split()
    weights = [len(re.sub(r"\W", "", word)) + 2 + (4 if word.rstrip("*!?")[-1:] in tuple(",;:") else 6 if word.rstrip("*!?")[-1:] in tuple(".!?") else 0)
               for word in all_words]
    weights[-1] = len(re.sub(r"\W", "", all_words[-1])) + 2  # after the last word nothing follows
    out, now = [], 0.0
    for word, weight in zip(all_words, weights):
        end = now + long * weight / sum(weights)
        if out and out[-1][2] - out[-1][1] < SHORT and out[-1][0].count(" ") < 2 and out[-1][0].rstrip("*!?")[-1:] not in tuple(",.!?;:"):
            out[-1] = (f"{out[-1][0]} {word}", out[-1][1], end)
        else:
            out.append((word, now, end))
        now = end
    return out


def spoken(said: str, long: float, folder: Path, tag: str) -> str:
    """One word after the other, each while it is heard. *Between stars* it is warm instead of white."""
    out, warm = [], False
    for count, (word, start, end) in enumerate(beats(said, long)):
        warm = warm or word.startswith("*")
        plain = word.replace("*", "")
        until = f"lt(t,{end:.3f})" if end < long - 0.001 else "1"
        out.append(text(plain, folder, f"{tag}-{count}", size([plain], SPOKEN), LOW, f":enable='gte(t,{start:.3f})*{until}'",
                        WARM if warm else "white"))
        warm = warm and not word.rstrip(",.!?;:").endswith("*")
    return ",".join(out)


def parse_token(raw: str) -> tuple[str, str]:
    """Return (display_text, kind) where kind is 'lime', 'danger', 'gold', or 'plain'."""
    hit = PAIRED_TAG.match(raw)
    if hit:
        marker, inner, trail = hit.groups()
        clean = inner.upper() + trail.rstrip("!?") if marker in ("!", "?") else inner.upper() + trail
        if marker == "*":
            return clean, "lime"
        return clean, "danger" if marker == "!" else "gold"
    return raw, "plain"


def story_beats(said: str, long: float) -> list[tuple[list[tuple[str, str]], float, float]]:
    """Group words into punchy 2-4 word beats with emphasis words popping cleanly."""
    all_words = said.split()
    if not all_words:
        return []
    weights = [len(re.sub(r"\W", "", w)) + 2 + (4 if w.rstrip("*!?")[-1:] in ",;:" else 6 if w.rstrip("*!?")[-1:] in ".!?" else 0)
               for w in all_words]
    weights[-1] = len(re.sub(r"\W", "", all_words[-1])) + 2
    total = sum(weights)
    timed, now = [], 0.0
    for w, wt in zip(all_words, weights):
        end = now + long * wt / total
        timed.append((w, now, end))
        now = end
    groups: list[tuple[list[tuple[str, str]], float, float]] = []
    cur: list[tuple[str, str]] = []
    start = 0.0
    for raw, w_start, w_end in timed:
        tok = parse_token(raw)
        if not cur:
            start = w_start
        cur.append(tok)
        plain_end = raw.rstrip("*!?")[-1:] in ",.!?;:"
        if tok[1] != "plain" or plain_end or len(cur) >= 3:
            groups.append((cur, start, w_end))
            cur = []
    if cur:
        if groups and len(cur) == 1 and len(groups[-1][0]) < 4 and cur[0][1] == "plain":
            groups[-1] = (groups[-1][0] + cur, groups[-1][1], timed[-1][2])
        else:
            groups.append((cur, start, timed[-1][2]))
    return groups


def story(said: str, long: float, folder: Path, tag: str) -> str:
    """Viral short-story captions: 2-4 word beats centered at Y~1320 with stacked color emphasis."""
    colors = {"lime": LIME, "danger": DANGER, "gold": GOLD, "plain": "white"}
    shadow = ":shadowcolor=black@0.55:shadowx=0:shadowy=5"
    out = []
    for idx, (tokens, start, end) in enumerate(story_beats(said, long)):
        until = f"lt(t,{end:.3f})" if end < long - 0.001 else "1"
        enable = f":enable='gte(t,{start:.3f})*{until}'{shadow}"
        lead = [t for t, kind in tokens if kind == "plain"]
        pops = [(t, kind) for t, kind in tokens if kind != "plain"]
        if lead:
            row = " ".join(lead)
            out.append(text(row, folder, f"{tag}-s{idx}a", size([row], STORY_SIZE), STORY_Y, enable, "white", border=10))
        if pops:
            pop_y = STORY_Y + (94 if lead else 0)
            for pidx, (pop_text, kind) in enumerate(pops):
                out.append(text(pop_text.rstrip(".,;:"), folder, f"{tag}-s{idx}b{pidx}", size([pop_text], STORY_POP),
                                pop_y + pidx * 108, enable, colors[kind], border=10))
    return ",".join(out) if out else "null"
