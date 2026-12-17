#!/usr/bin/env python3
"""Workflow 48 Studio-capture ad generator (parameterized by per-game ads.json).

Produces the three proven 9:16 vertical short-form ad formats plus the 16:9
silent Roblox Home gameplay preview from Studio captures and event logs:

  1. story    "In This Town" 9:16 narrative short (word-timed cuts + 1-word captions;
              MUST capture Roblox Studio R6 HumanoidDescription avatars + real textured
              card/item decals via scripts/story_stage/, never crude Blender cube rigs)
  2. luck     "Luck-Number" 9:16 short (1080x1240 band + blurred bg, phonk bed)
  3. ranking  "Ranking Wild Moments" 9:16 countdown (header + 4-row list + captions)
  4. preview  16:9 silent real-time gameplay preview for Roblox Home (09-gameplay-video.md)

Commands:
  python3 scripts/video_ad_studio.py init-config --game SLUG --title "Title" --out ads.json
  python3 scripts/video_ad_studio.py validate --config ads.json [--json]
  python3 scripts/video_ad_studio.py render --config ads.json [--only all|story|luck|ranking|preview] [--no-wide] [--json]
  python3 scripts/video_ad_studio.py qc VIDEO... [--json]
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from scipy.signal import butter, sosfilt

W, H = 1080, 1920
BAND_Y, BAND_H = 340, 1240
SR = 44100

DEFAULT_FONT_CANDIDATES = (
    "/usr/share/fonts/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
)
DEFAULT_EMOJI_CANDIDATES = (
    "/usr/share/fonts/noto/NotoColorEmoji.ttf",
    "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf",
)

WHITE = (255, 255, 255)
STORY_RED = (242, 105, 85)
STORY_YELLOW = (255, 169, 69)
RANK_RED = (238, 22, 22)
RANK_MINT = (0, 245, 160)
RANK_YELLOW = (255, 226, 0)
RANK_CYAN = (0, 213, 255)
RANK_ORANGE = (255, 128, 0)
RANK_GREEN = (70, 255, 90)

BANNED_AD_WORDS = re.compile(r"\b(?:kill|killed|killing|gore|blood|bloody|discord)\b", re.I)
BANNED_STORY_RIG_RE = re.compile(
    r"(?:blender[-_\s]*(?:cube|box|primitive)|(?:cube|box|primitive)[-_\s]*rig|^blender$)",
    re.I,
)


def _story_stage_problems(story_id: str, story_cfg: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    for key in ("stage_engine", "avatar_engine"):
        val = str(story_cfg.get(key) or "").strip()
        if val and BANNED_STORY_RIG_RE.search(val):
            problems.append(
                f"story {story_id} {key}={val!r} uses banned crude Blender cube/primitive rig; "
                "use 'roblox-studio-r6' (scripts/story_stage/) or 'town-story-engine' catalog rigs"
            )
    if story_cfg.get("textured_decals") is False:
        problems.append(
            f"story {story_id} disables textured_decals; cards and props must use real textured decals"
        )
    return problems

NOTE_INDEX = {n: i for i, n in enumerate(["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"])}
NOTE_INDEX.update({"Db": 1, "Eb": 3, "Gb": 6, "Ab": 8, "Bb": 10})
CAROL = [("Bb", 1.0), ("A", 0.5), ("Bb", 0.5), ("G", 1.0)]
JINGLE = [
    ("E", 1.0), ("E", 1.0), ("E", 2.0),
    ("E", 1.0), ("E", 1.0), ("E", 2.0),
    ("E", 1.0), ("G", 1.0), ("C", 1.5), ("D", 0.5), ("E", 4.0),
]


# ---------------------------------------------------------------------------
# Config & event log loading
# ---------------------------------------------------------------------------

def _resolve_path(base_dir: Path, raw: str | Path | None) -> Path | None:
    if not raw:
        return None
    p = Path(str(raw)).expanduser()
    return p if p.is_absolute() else (base_dir / p).resolve()


def _require_tool(name: str) -> str:
    exe = shutil.which(name)
    if not exe:
        raise RuntimeError(f"{name} is not installed on PATH")
    return exe


def load_ads_config(path: Path) -> dict[str, Any]:
    """Load and validate a per-game ads.json manifest."""
    cfg_path = Path(path).resolve()
    if not cfg_path.is_file():
        raise ValueError(f"ads config does not exist: {cfg_path}")
    try:
        raw = json.loads(cfg_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"malformed JSON in {cfg_path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise ValueError(f"ads config must be a JSON object: {cfg_path}")

    for req in ("game", "title"):
        if not str(raw.get(req, "")).strip():
            raise ValueError(f"ads config missing required field {req!r}")
    if BANNED_AD_WORDS.search(str(raw.get("title", ""))) or BANNED_AD_WORDS.search(str(raw.get("update_tag", ""))):
        raise ValueError("ads config title/update_tag contains moderation-banned word")

    cfg = dict(raw)
    cfg.setdefault("schema", 1)
    cfg.setdefault("update_tag", "Update")
    cfg.setdefault("update_emoji", "")
    cfg.setdefault("output_dir", "out")
    cfg.setdefault("work_dir", "build")
    cfg["_base_dir"] = str(cfg_path.parent)
    return cfg


def build_default_config(game: str, title: str, update_tag: str = "Update") -> dict[str, Any]:
    """Return a clean starter ads.json structure for any Open-Ro game."""
    slug = re.sub(r"[^a-z0-9_]+", "_", game.lower()).strip("_") or "game"
    words = title.upper().split()
    mid = max(1, len(words) // 2)
    head1 = " ".join(words[:mid])
    head2 = " ".join(words[mid:]) or words[0]
    return {
        "schema": 1,
        "game": game,
        "title": title,
        "update_tag": update_tag,
        "update_emoji": "",
        "output_dir": "out",
        "work_dir": "build",
        "fonts": {},
        "jobs": {
            "story": "capture/story",
            "luck": "capture/luck",
            "chase": "capture/chase",
            "village": "capture/village",
        },
        "stories": [
            {
                "id": "story_a",
                "stage_engine": "roblox-studio-r6",
                "textured_decals": True,
                "story_json": "build/story/story_a.json",
                "words_json": "build/audio/story_a.words.json",
                "voice_wav": "build/audio/story_a.wav",
                "out": f"out/{slug}_story_a_9x16.mp4",
                "crop": [0, 70, 1080, 1920],
                "dim_cues": ["shadow"],
                "target_lufs": -14.0,
                "fx_gain": 0.4,
                "bpm": 123.0,
            }
        ],
        "luck": {
            "out": f"out/{slug}_luck_9x16.mp4",
            "preview_out": f"out/{slug}_preview_16x9.mp4",
            "beats_out": "build/beats_luck.json",
            "preview_beats_out": "build/beats_preview.json",
            "pre_tag": update_tag,
            "target_lufs": -8.0,
            "bpm": 103.0,
            "secret_seconds": 4.0,
            "end_seconds": 1.9,
            "preview_end_seconds": 1.0,
            "clips": {
                "luck": {"rec": "luck", "events": "events_luck.txt"},
                "chase": {"rec": "chase_home", "events": "events_chase.txt"},
                "rip": {"job": "chase", "rec": "rip", "events": "events_chase.txt"},
                "village": {"rec": "village", "events": "events_village.txt"},
            },
        },
        "ranking": {
            "out": f"out/{slug}_ranking_9x16.mp4",
            "beats_out": "build/beats_rank.json",
            "words_json": "build/audio/ranking.words.json",
            "lines_json": "build/audio/ranking.lines.json",
            "voice_wav": "build/audio/ranking.wav",
            "header_lines": [
                [["RANKING", list(RANK_RED)], [f" {head1}", list(WHITE)]],
                [[head2, list(RANK_MINT)], [" WILD MOMENTS", list(WHITE)]],
            ],
            "subtitle": "[ Ending is the wildest ]",
            "labels": {
                "1": {"text": "Wildest Drop", "emoji": "", "color": list(RANK_YELLOW)},
                "2": {"text": "Impossible Luck", "emoji": "", "color": list(RANK_CYAN)},
                "3": {"text": "Titan Pull", "emoji": "", "color": list(RANK_ORANGE)},
                "4": {"text": "Golden Hit", "emoji": "", "color": list(WHITE)},
            },
            "order": [4, 3, 2, 1],
            "bpm": 129.0,
            "target_lufs": -12.0,
            "bed_lufs": -21.0,
            "fx_gain": 0.7,
        },
    }


def validate_ads_config(cfg: dict[str, Any], *, check_files: bool = False) -> list[str]:
    """Validate ads.json structure and Workflow 48 invariants; return problem list."""
    problems: list[str] = []
    base_dir = Path(cfg.get("_base_dir", "."))
    for field_name in ("game", "title"):
        if not str(cfg.get(field_name, "")).strip():
            problems.append(f"missing {field_name}")
    for text_field in ("title", "update_tag"):
        val = str(cfg.get(text_field, ""))
        if BANNED_AD_WORDS.search(val):
            problems.append(f"{text_field} contains moderation-banned term")

    stories = cfg.get("stories") or []
    if not isinstance(stories, list):
        problems.append("stories must be a list")
    else:
        for idx, st in enumerate(stories):
            if not isinstance(st, dict) or not st.get("id"):
                problems.append(f"stories[{idx}] missing id")
                continue
            problems.extend(_story_stage_problems(str(st["id"]), st))
            for key in ("story_json", "words_json", "voice_wav", "out"):
                if not st.get(key):
                    problems.append(f"story {st['id']} missing {key}")
                elif check_files and key != "out":
                    p = _resolve_path(base_dir, st[key])
                    if not p or not p.is_file():
                        problems.append(f"story {st['id']} missing file {st[key]}")

    ranking = cfg.get("ranking")
    if isinstance(ranking, dict):
        labels = ranking.get("labels") or {}
        order = ranking.get("order") or [4, 3, 2, 1]
        if order != sorted(order, reverse=True):
            problems.append("ranking.order must count down to 1 (ending is the wildest)")
        for rank in order:
            if str(rank) not in labels and rank not in labels:
                problems.append(f"ranking.labels missing rank {rank}")
        if check_files:
            for key in ("words_json", "lines_json", "voice_wav"):
                p = _resolve_path(base_dir, ranking.get(key))
                if not p or not p.is_file():
                    problems.append(f"ranking missing file {ranking.get(key)}")

    luck = cfg.get("luck")
    if isinstance(luck, dict) and not luck.get("out"):
        problems.append("luck config missing out")
    return problems


def rec_start(log_path: Path) -> float:
    """Parse ffmpeg recording wall-clock start timestamp from rec/<name>.log."""
    text = Path(log_path).read_text(encoding="utf-8", errors="replace")
    match = re.search(r"start:\s*(\d+(?:\.\d+)?)", text)
    if not match:
        raise ValueError(f"no start time in {log_path}")
    return float(match.group(1))


def read_marks(events_path: Path) -> list[tuple[float, str]]:
    """Read timestamped event marks written by Studio capture logger."""
    out: list[tuple[float, str]] = []
    for line in Path(events_path).read_text(encoding="utf-8", errors="replace").splitlines():
        parts = line.strip().split(" ", 1)
        if len(parts) == 2 and re.match(r"^\d+(?:\.\d+)?$", parts[0]):
            out.append((float(parts[0]), parts[1]))
    return out


def anchors(job_dir: Path, rec: str, events_file: str) -> dict[str, float]:
    """Return {event_key: seconds_from_video_start} for a captured recording."""
    job = Path(job_dir)
    t0 = rec_start(job / "rec" / f"{rec}.log")
    out: dict[str, float] = {}
    for ts, name in read_marks(job / events_file):
        out.setdefault(name.split()[0], ts - t0)
    return out


# ---------------------------------------------------------------------------
# Timeline data model & event-anchored cut builders
# ---------------------------------------------------------------------------

@dataclass
class Seg:
    src: str
    t0: float
    dur: float
    speed: float = 1.0
    crop: tuple[int, int, int, int] | None = None
    zoom: tuple[float, float] = (1.0, 1.0)
    focus: tuple[float, float] = (0.5, 0.5)
    shake: float = 0.0
    punch: float = 0.0
    fx: tuple[Any, ...] = ()
    hold: bool = False


class Plan:
    """Ordered list of named cuts with beat-table export."""

    def __init__(self) -> None:
        self.cuts: list[tuple[str, str, float, float, float, dict[str, Any]]] = []
        self.start: dict[str, float] = {}

    def add(self, name: str, src: str | Path, t0: float, dur: float, speed: float = 1.0, **kw: Any) -> None:
        self.start[name] = self.total
        self.cuts.append((name, str(src), float(t0), float(dur), float(speed), kw))

    @property
    def total(self) -> float:
        return sum(c[3] for c in self.cuts)

    def at(self, name: str, off: float = 0.0) -> float:
        return self.start[name] + off

    def until(self, t: float) -> float:
        gap = t - self.total
        if gap <= -0.05:
            raise ValueError(f"cuts run {-gap:.2f}s past target {t:.2f}s")
        return max(gap, 0.0)

    def dump(self, path: Path) -> list[dict[str, Any]]:
        rows = [
            {
                "cut": name,
                "at": round(self.start[name], 2),
                "dur": round(dur, 2),
                "src": f"{Path(src).parent.parent.name}/{Path(src).name}",
                "src_t0": round(t0, 2),
                "speed": speed,
            }
            for name, src, t0, dur, speed, _kw in self.cuts
        ]
        out_path = Path(path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8")
        return rows

    def segs(self, plain: bool = False) -> list[Seg]:
        return [
            Seg(src, t0, dur, speed=speed, **({} if plain else kw))
            for _name, src, t0, dur, speed, kw in self.cuts
        ]


def secret_at(video: Path) -> float:
    """Detect when the pull screen's top orange odds pill appears (cached next to clip)."""
    vid = Path(video)
    cache = vid.with_suffix(".secret")
    if cache.is_file():
        return float(cache.read_text(encoding="utf-8").strip())
    w, h, fps = 192, 108, 10
    ffmpeg = _require_tool("ffmpeg")
    raw = subprocess.run(
        [ffmpeg, "-v", "error", "-i", str(vid), "-vf", f"fps={fps},scale={w}:{h}",
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True, check=True, timeout=60,
    ).stdout
    frames = np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3).astype(int)
    band = frames[:, int(h * 0.10):int(h * 0.26), int(w * 0.28):int(w * 0.72)]
    r, g, b = band[..., 0], band[..., 1], band[..., 2]
    count = ((r > 225) & (g > 130) & (g < 205) & (b < 90)).reshape(len(frames), -1).sum(axis=1)
    hits = np.where(count > 60)[0]
    if not len(hits):
        raise ValueError(f"no pull screen found in {vid}")
    t = float(hits[0]) / fps
    cache.write_text(f"{t:.2f}", encoding="utf-8")
    return t


def add_luck_run(plan: Plan, src: Path, anc: dict[str, float], pack_dur: float = 3.10) -> None:
    p = anc["press_open"]
    f = anc["snipe_shot"]
    plan.add("toss", src, p + 0.555, 1.05, punch=0.05)
    plan.add("land", src, p + 1.665, 1.00, speed=0.95, shake=14.0)
    plan.add("strobe", src, p + 2.665, 0.40, fx=(("strobe", 0.3),))
    plan.add("scope1", src, p + 3.10, 1.20)
    plan.add("scope2", src, f - 1.244, 1.15)
    plan.add("fire", src, f - 0.044, 0.45, shake=22.0, fx=(("flash", (255, 255, 255), 0.12),))
    plan.add("tunnel", src, f + 0.406, 0.55)
    plan.add("cards", src, f + 0.956, 3.80)
    plan.add("lucky", src, f + 4.766, 0.85, speed=0.75, punch=0.08)
    plan.add("pack", src, f + 5.406, pack_dur)


def add_run_home(
    plan: Plan,
    src: Path,
    starts: tuple[float, ...] = (0.4, 4.2, 7.0, 11.6),
    dur: float = 1.0,
    speed: float = 1.6,
) -> None:
    for i, t0 in enumerate(starts):
        plan.add(f"run{i}", src, t0, dur, speed=speed)


def add_rip_reveal(
    plan: Plan,
    src: Path,
    secret_dur: float = 4.0,
    end_dur: float | None = None,
    reveal_time: float | None = None,
) -> None:
    t_secret = secret_at(src) if reveal_time is None else float(reveal_time)
    d = t_secret - 8.7
    plan.add("rip_idle", src, max(0.0, 0.6 + d), 1.2)
    plan.add("rip_slash", src, max(0.0, 1.8 + d), 1.7)
    plan.add("rip_burst", src, max(0.0, 3.5 + d), 1.5, shake=10.0)
    plan.add("rip_card", src, max(0.0, 5.0 + d), 3.4)
    plan.add("rip_secret", src, max(0.0, 8.45 + d), secret_dur, punch=0.04)
    if end_dur:
        plan.add("end", src, max(0.0, 8.45 + d + secret_dur), end_dur, fx=(("dim", 0.62),))


def add_village_run(
    plan: Plan,
    src: Path,
    anc: dict[str, float],
    draw: float = 1.8,
    scope: float = 2.75,
    fire: float = 1.9,
    tail: float = 0.0,
) -> None:
    hit = anc["snipe_gift"] - 0.45
    plan.add("v_draw", src, anc["v_open"] - 0.42, draw)
    plan.add("v_scope", src, anc["v_scope"] - 0.01, scope)
    plan.add("v_fire", src, hit, fire, shake=10.0)
    if tail:
        plan.add("v_tail", src, hit + fire, tail)


def build_plan_from_cuts(
    cuts_spec: list[dict[str, Any]],
    sources: dict[str, Path],
    anchors_by_clip: dict[str, dict[str, float]],
    starts_at: list[float] | None = None,
) -> Plan:
    """Build a Plan from declarative cut specs in ads.json."""
    plan = Plan()
    for item in cuts_spec:
        clip = item["clip"]
        src = sources[clip]
        anc = anchors_by_clip.get(clip, {})
        if "anchor" in item:
            t0 = anc[item["anchor"]] + float(item.get("offset", 0.0))
        else:
            t0 = float(item.get("t0", 0.0))
        if "until_line" in item and starts_at:
            dur = plan.until(starts_at[int(item["until_line"])])
        else:
            dur = float(item["dur"])
        kw: dict[str, Any] = {}
        for opt in ("shake", "punch", "hold"):
            if opt in item:
                kw[opt] = item[opt]
        if "fx" in item:
            kw["fx"] = tuple(tuple(tuple(x) if isinstance(x, list) else x for x in fx) for fx in item["fx"])
        plan.add(item["name"], src, t0, dur, speed=float(item.get("speed", 1.0)), **kw)
    return plan


# ---------------------------------------------------------------------------
# Fonts, text overlays, and frame compositor (Pillow + NumPy, no cv2 needed)
# ---------------------------------------------------------------------------

def _pick_font_path(configured: str | None, fallbacks: tuple[str, ...]) -> str | None:
    if configured and Path(configured).is_file():
        return configured
    for cand in fallbacks:
        if Path(cand).is_file():
            return cand
    return None


def load_font(path: str | None, size: int, weight: int | None = None) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    resolved = _pick_font_path(path, DEFAULT_FONT_CANDIDATES)
    if resolved is None:
        try:
            return ImageFont.load_default(size=size)
        except TypeError:  # pragma: no cover - Pillow < 10.1
            return ImageFont.load_default()
    fnt = ImageFont.truetype(resolved, size)
    if weight is not None:
        try:
            fnt.set_variation_by_axes([weight])
        except Exception:
            pass
    return fnt


def _font_metrics(fnt: ImageFont.FreeTypeFont | ImageFont.ImageFont) -> tuple[int, int]:
    if hasattr(fnt, "getmetrics"):
        return fnt.getmetrics()
    box = fnt.getbbox("Hg")
    return max(1, box[3] - box[1]), 4


def text_layer(
    parts: list[tuple[str, tuple[int, int, int]]],
    fnt: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    *,
    stroke: int = 7,
    stroke_fill: tuple[int, int, int] = (18, 16, 24),
    shadow: tuple[int, int, int, float] | None = (3, 7, 6, 0.55),
    emoji: str | None = None,
    emoji_size: int | None = None,
    emoji_font_path: str | None = None,
) -> tuple[Image.Image, int, int]:
    """Render one line of multi-color outlined text + optional shadow & emoji."""
    pad = stroke + 40
    probe = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    widths = [probe.textlength(t, font=fnt) for t, _ in parts]
    asc, desc = _font_metrics(fnt)
    extra = 0
    em_img = None
    emoji_path = _pick_font_path(emoji_font_path, DEFAULT_EMOJI_CANDIDATES)
    if emoji and emoji_path:
        try:
            e = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
            ImageDraw.Draw(e).text((10, 10), emoji, font=ImageFont.truetype(emoji_path, 109), embedded_color=True)
            box = e.getbbox()
            if box:
                e = e.crop(box)
                size = emoji_size or int(asc * 0.9)
                em_img = e.resize((max(1, int(e.width * size / max(1, e.height))), max(1, size)), Image.LANCZOS)
                extra = em_img.width + int(size * 0.25)
        except Exception:
            em_img = None
            extra = 0
    total = max(1, int(sum(widths)) + extra)
    img = Image.new("RGBA", (total + pad * 2, asc + desc + pad * 2), (0, 0, 0, 0))
    mask = Image.new("L", img.size, 0)
    d, m = ImageDraw.Draw(img), ImageDraw.Draw(mask)
    x = float(pad)
    for (text, color), w in zip(parts, widths):
        d.text((x, pad), text, font=fnt, fill=tuple(color) + (255,), stroke_width=stroke, stroke_fill=stroke_fill + (255,))
        m.text((x, pad), text, font=fnt, fill=255, stroke_width=stroke, stroke_fill=255)
        x += w
    if em_img is not None:
        img.alpha_composite(em_img, (int(x + em_img.height * 0.25), pad + asc - em_img.height + int(em_img.height * 0.08)))
        m.ellipse([x + em_img.height * 0.25, pad + asc - em_img.height, x + extra, pad + asc], fill=120)
    if shadow:
        dx, dy, blur, alpha = shadow
        sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
        solid = Image.new("RGBA", img.size, (0, 0, 0, int(255 * alpha)))
        shifted = Image.new("L", img.size, 0)
        shifted.paste(mask, (dx, dy))
        sh.paste(solid, (0, 0), shifted)
        sh = sh.filter(ImageFilter.GaussianBlur(blur))
        sh.alpha_composite(img)
        img = sh
    return img, pad + asc, total


@dataclass
class Overlay:
    t0: float
    t1: float
    img: Image.Image
    x: int
    y: int
    pop: float = 0.0
    fade: float = 0.0
    arr: np.ndarray | None = field(default=None, repr=False)

    def prep(self) -> None:
        self.arr = np.asarray(self.img.convert("RGBA"), dtype=np.float32)


def centered_overlay(
    parts: list[tuple[str, tuple[int, int, int]]],
    fnt: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    cx: int,
    baseline: int,
    t0: float,
    t1: float,
    *,
    squeeze_w: int | None = None,
    max_w: int = 1040,
    pop: float = 0.0,
    fade: float = 0.0,
    **kw: Any,
) -> Overlay:
    img, base, width = text_layer(parts, fnt, **kw)
    target = squeeze_w or min(width, max_w)
    if target != width and width > 0:
        sx = target / width
        img = img.resize((max(1, int(img.width * sx)), img.height), Image.LANCZOS)
    return Overlay(t0, t1, img, int(cx - img.width / 2), int(baseline - base), pop=pop, fade=fade)


def paste_overlay(canvas: np.ndarray, ov: Overlay, t: float, width: int = W, height: int = H) -> None:
    if ov.arr is None:
        ov.prep()
    arr = ov.arr
    assert arr is not None
    x, y = ov.x, ov.y
    alpha_scale = 1.0
    if ov.fade and t - ov.t0 < ov.fade:
        alpha_scale = max(0.0, (t - ov.t0) / ov.fade)
    if ov.pop and t - ov.t0 < ov.pop:
        k = (t - ov.t0) / ov.pop
        s = 1.35 - 0.35 * (1 - (1 - k) ** 3)
        h, w = arr.shape[:2]
        nw, nh = max(1, int(w * s)), max(1, int(h * s))
        pil = Image.fromarray(arr.astype(np.uint8), "RGBA").resize((nw, nh), Image.BILINEAR)
        arr = np.asarray(pil, dtype=np.float32)
        x = int(ov.x - (nw - w) / 2)
        y = int(ov.y - (nh - h) / 2)
    h, w = arr.shape[:2]
    x0, y0, x1, y1 = max(0, x), max(0, y), min(width, x + w), min(height, y + h)
    if x0 >= x1 or y0 >= y1:
        return
    src = arr[y0 - y:y1 - y, x0 - x:x1 - x]
    a = src[..., 3:4] * (alpha_scale / 255.0)
    dst = canvas[y0:y1, x0:x1]
    dst[...] = (src[..., :3] * a + dst * (1.0 - a)).astype(np.uint8)


def affine_frame(img: np.ndarray, scale: float, fx: float, fy: float, dx: float = 0.0, dy: float = 0.0) -> np.ndarray:
    """Scale and translate an RGB frame around focus (fx, fy) using Pillow AFFINE."""
    h, w = img.shape[:2]
    cx, cy = w * fx, h * fy
    inv = 1.0 / max(scale, 1e-4)
    a = inv
    b = 0.0
    c = cx - inv * (cx + dx)
    d = 0.0
    e = inv
    f = cy - inv * (cy + dy)
    pil = Image.fromarray(img, "RGB").transform((w, h), Image.Transform.AFFINE, (a, b, c, d, e, f), resample=Image.BILINEAR)
    return np.asarray(pil, dtype=np.uint8)


def band_background(band: np.ndarray, width: int = W, height: int = H) -> np.ndarray:
    """Build zoomed, blurred, darkened background matching the 9:16 band layout."""
    bh, bw = band.shape[:2]
    scale = height / max(1, bh)
    pil = Image.fromarray(band, "RGB").resize((max(width, int(bw * scale)), height), Image.BILINEAR)
    x = max(0, (pil.width - width) // 2)
    cropped = pil.crop((x, 0, x + width, height))
    small = cropped.resize((max(1, width // 8), max(1, height // 8)), Image.BILINEAR)
    blurred = small.filter(ImageFilter.GaussianBlur(3)).resize((width, height), Image.BILINEAR)
    return (np.asarray(blurred, dtype=np.float32) * 0.82).astype(np.uint8)


def apply_fx(frame: np.ndarray, fx: tuple[Any, ...], local_t: float, dur: float, rng: np.random.Generator) -> np.ndarray:
    for item in fx:
        kind = item[0]
        if kind == "flash" and local_t < item[2]:
            k = 1.0 - local_t / item[2]
            frame = (frame * (1.0 - k) + np.array(item[1], np.float32) * k).astype(np.uint8)
        elif kind == "flashout" and dur - local_t < item[2]:
            k = 1.0 - max(0.0, dur - local_t) / item[2]
            frame = (frame * (1.0 - k) + np.array(item[1], np.float32) * k).astype(np.uint8)
        elif kind == "strobe" and local_t < item[1]:
            if int(local_t * 30) % 3 == 0:
                frame = (frame * 0.15).astype(np.uint8)
        elif kind == "dim":
            frame = (frame * float(item[1])).astype(np.uint8)
        elif kind == "glitch" and local_t < item[1]:
            out = frame.copy()
            shift = int(30 * (1.0 - local_t / item[1])) + 4
            out[..., 0] = np.roll(frame[..., 0], shift, axis=1)
            out[..., 2] = np.roll(frame[..., 2], -shift, axis=1)
            for _ in range(8):
                y = int(rng.integers(0, max(1, frame.shape[0] - 40)))
                h_slice = int(rng.integers(8, 40))
                out[y:y + h_slice] = np.roll(out[y:y + h_slice], int(rng.integers(-90, 90)), axis=1)
            frame = out
        elif kind == "desat":
            gray = frame.mean(axis=2, keepdims=True)
            frame = (frame * (1.0 - float(item[1])) + gray * float(item[1])).astype(np.uint8)
    return frame


def probe_video_size(path: str | Path) -> tuple[int, int]:
    ffprobe = _require_tool("ffprobe")
    out = subprocess.run(
        [ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
         "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True, timeout=30,
    ).stdout
    w, h = out.strip().split(",")[:2]
    return int(w), int(h)


class _ClipReader:
    def __init__(self, seg: Seg, fps: int, tw: int, th: int) -> None:
        ffmpeg = _require_tool("ffmpeg")
        sw, sh = probe_video_size(seg.src)
        if seg.crop:
            x, y, cw, ch = seg.crop
        else:
            aspect = tw / th
            if sw / max(1, sh) > aspect:
                cw, ch = int(sh * aspect), sh
            else:
                cw, ch = sw, int(sw / aspect)
            x, y = int((sw - cw) * seg.focus[0]), int((sh - ch) * seg.focus[1])
        vf = f"crop={cw}:{ch}:{x}:{y},scale={tw}:{th}:flags=lanczos,fps={fps}"
        if seg.speed != 1.0:
            vf = f"setpts=PTS/{seg.speed}," + vf
        dur = seg.dur * seg.speed + 0.3
        self.tw, self.th, self.hold = tw, th, seg.hold
        self.proc = subprocess.Popen(
            [ffmpeg, "-v", "error", "-ss", f"{max(0.0, seg.t0):.3f}", "-t", f"{dur:.3f}", "-i", seg.src,
             "-vf", vf, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
            stdout=subprocess.PIPE,
        )
        self.last: np.ndarray | None = None

    def next(self) -> np.ndarray:
        if self.hold and self.last is not None:
            return self.last
        assert self.proc.stdout is not None
        n = self.tw * self.th * 3
        data = self.proc.stdout.read(n)
        if len(data) == n:
            self.last = np.frombuffer(data, np.uint8).reshape(self.th, self.tw, 3)
        elif self.last is None:
            self.last = np.zeros((self.th, self.tw, 3), np.uint8)
        return self.last

    def close(self) -> None:
        if self.proc.stdout is not None:
            self.proc.stdout.close()
        self.proc.kill()
        self.proc.wait()


def render_timeline(
    segs: list[Seg],
    overlays: list[Overlay],
    out: Path,
    *,
    fps: int = 60,
    layout: str = "full",
    audio: Path | None = None,
    band_y: int = BAND_Y,
    band_h: int = BAND_H,
    width: int = W,
    height: int = H,
) -> float:
    """Composite segments + overlays into a 9:16 H.264 mp4."""
    ffmpeg = _require_tool("ffmpeg")
    out_path = Path(out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    for ov in overlays:
        ov.prep()
    total = sum(s.dur for s in segs)
    enc = [ffmpeg, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{width}x{height}", "-r", str(fps), "-i", "-"]
    if audio:
        enc += ["-i", str(audio)]
    enc += ["-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
    if audio:
        enc += ["-c:a", "aac", "-b:a", "192k", "-shortest"]
    else:
        enc += ["-an"]
    enc += [str(out_path)]
    proc = subprocess.Popen(enc, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    rng = np.random.default_rng(7)
    frame_index = 0
    start = 0.0
    try:
        for seg in segs:
            tw, th = (width, height) if layout == "full" else (width, band_h)
            reader = _ClipReader(seg, fps, tw, th)
            end = start + seg.dur
            try:
                while frame_index / fps < end - 1e-6:
                    t = frame_index / fps
                    local = t - start
                    img = reader.next()
                    k = min(1.0, max(0.0, local / max(seg.dur, 1e-3)))
                    scale = seg.zoom[0] + (seg.zoom[1] - seg.zoom[0]) * k
                    if seg.punch and local < 0.18:
                        scale *= 1.0 + seg.punch * (1.0 - local / 0.18) ** 2
                    dx = dy = 0.0
                    if seg.shake:
                        amp = seg.shake * max(0.0, 1.0 - local / 0.6)
                        dx, dy = float(rng.uniform(-amp, amp)), float(rng.uniform(-amp, amp))
                    if scale != 1.0 or dx or dy:
                        img = affine_frame(img, max(scale, 1.0 + (abs(dx) + abs(dy)) / 500.0), seg.focus[0], seg.focus[1], dx, dy)
                    img = apply_fx(img, seg.fx, local, seg.dur, rng)
                    if layout == "band":
                        canvas = band_background(img, width, height)
                        canvas[band_y:band_y + band_h] = img
                    else:
                        canvas = img.copy()
                    for ov in overlays:
                        if ov.t0 <= t < ov.t1:
                            paste_overlay(canvas, ov, t, width, height)
                    proc.stdin.write(canvas.tobytes())
                    frame_index += 1
            finally:
                reader.close()
            start = end
    finally:
        proc.stdin.close()
        proc.wait()
    if proc.returncode:
        raise RuntimeError(f"ffmpeg encoder failed with exit {proc.returncode}")
    return total


def render_wide(plan: Plan, out: Path, *, fps: int = 60, maxrate: str = "5M", work_dir: Path | None = None) -> Path:
    """Render 16:9 silent real-time Roblox Home gameplay preview (no overlays, no audio)."""
    ffmpeg = _require_tool("ffmpeg")
    out_path = Path(out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    parent = Path(work_dir) if work_dir else out_path.parent
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=str(parent)) as tmp_str:
        tmp = Path(tmp_str)
        parts: list[Path] = []
        for i, (_name, src, t0, dur, _speed, _kw) in enumerate(plan.cuts):
            part = tmp / f"{i:02d}.mp4"
            # Real-time 1.0x gameplay only: no speed ramps, shakes, flashes or overlays in preview.
            vf = f"scale=1920:1080:flags=lanczos,fps={fps}"
            cmd = [
                ffmpeg, "-v", "error", "-y", "-ss", f"{max(0.0, t0):.3f}", "-t", f"{dur + 0.3:.3f}",
                "-i", src, "-vf", vf, "-t", f"{dur:.3f}", "-an",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", str(part),
            ]
            subprocess.run(cmd, check=True, timeout=180)
            parts.append(part)
        lst = tmp / "list.txt"
        lst.write_text("".join(f"file '{p}'\n" for p in parts), encoding="utf-8")
        cmd = [
            ffmpeg, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
            "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-maxrate", maxrate,
            "-bufsize", "10M", "-pix_fmt", "yuv420p", "-an", "-movflags", "+faststart", str(out_path),
        ]
        subprocess.run(cmd, check=True, timeout=180)
    return out_path


# ---------------------------------------------------------------------------
# Pure-NumPy/SciPy audio synthesis & mixing (stdlib wave, no mido/soundfile)
# ---------------------------------------------------------------------------

def note_midi(name: str) -> int:
    return NOTE_INDEX[name[:-1]] + 12 * (int(name[-1]) + 1)


def note_freq(name: str) -> float:
    return 440.0 * 2.0 ** ((note_midi(name) - 69) / 12.0)


def transpose_note(name: str, shift: int) -> str:
    m = note_midi(name) + shift
    names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
    return names[m % 12] + str(m // 12 - 1)


class AudioMix:
    """Stereo float32 mix buffer at 44.1 kHz."""

    def __init__(self, seconds: float) -> None:
        self.n = max(1, int(seconds * SR) + SR)
        self.a = np.zeros((self.n, 2), np.float32)

    def add(self, sound: np.ndarray, at: float, gain: float = 1.0, pan: float = 0.0) -> None:
        if sound.ndim == 1:
            sound = np.stack([sound, sound], axis=1)
        i = int(round(at * SR))
        if i < 0:
            sound, i = sound[-i:], 0
        j = min(self.n, i + len(sound))
        if j <= i:
            return
        left_g = gain * min(1.0, 1.0 - pan)
        right_g = gain * min(1.0, 1.0 + pan)
        self.a[i:j, 0] += sound[:j - i, 0] * left_g
        self.a[i:j, 1] += sound[:j - i, 1] * right_g


def _t_of(seconds: float) -> np.ndarray:
    return np.arange(max(1, int(seconds * SR)), dtype=np.float32) / SR


def _env(n: int, attack: float = 0.005, release: float = 0.05) -> np.ndarray:
    e = np.ones(n, np.float32)
    a, r = min(n, max(1, int(attack * SR))), min(n, max(1, int(release * SR)))
    e[:a] = np.linspace(0.0, 1.0, a, dtype=np.float32)
    e[-r:] *= np.linspace(1.0, 0.0, r, dtype=np.float32)
    return e


def _filt(x: np.ndarray, kind: str, cut: float | list[float], order: int = 2) -> np.ndarray:
    sos = butter(order, cut, btype=kind, fs=SR, output="sos")
    return sosfilt(sos, x).astype(np.float32)


def _synth_bell(note: str, length: float = 1.2, level: float = 0.7) -> np.ndarray:
    t = _t_of(length)
    f = note_freq(note)
    x = sum(a * np.sin(2.0 * np.pi * f * r * t) * np.exp(-t * d)
            for r, a, d in [(1.0, 1.0, 3.5), (2.01, 0.6, 4.5), (2.76, 0.4, 6.0), (5.4, 0.25, 9.0)])
    return (x / 2.25 * _env(len(t), 0.002, 0.1) * level).astype(np.float32)


def _synth_kick(length: float = 0.35, drive: float = 2.4) -> np.ndarray:
    t = _t_of(length)
    f = 45.0 + 110.0 * np.exp(-t * 28.0)
    x = np.sin(2.0 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 7.0)
    return (np.tanh(x * drive) * 0.85 * _env(len(x), 0.001, 0.03)).astype(np.float32)


def _synth_clap(rng: np.random.Generator) -> np.ndarray:
    t = _t_of(0.25)
    n = _filt(rng.uniform(-1.0, 1.0, len(t)).astype(np.float32), "bandpass", [900.0, 3200.0])
    return (n * np.exp(-t * 18.0) * 0.7).astype(np.float32)


def _synth_hat(rng: np.random.Generator, open_: bool = False) -> np.ndarray:
    d = 0.20 if open_ else 0.05
    t = _t_of(d)
    x = _filt(rng.uniform(-1.0, 1.0, len(t)).astype(np.float32), "highpass", 7500.0)
    return (x * np.exp(-t * (14.0 if open_ else 70.0)) * 0.45).astype(np.float32)


def _synth_sub808(note: str, length: float, drive: float = 3.0) -> np.ndarray:
    t = _t_of(length)
    f = note_freq(note)
    x = np.tanh(np.sin(2.0 * np.pi * f * t) * drive) * np.exp(-t * 1.8)
    return (x * _env(len(t), 0.004, 0.08) * 0.75).astype(np.float32)


def _synth_cowbell(note: str, length: float = 0.22) -> np.ndarray:
    t = _t_of(length)
    f = note_freq(note)
    x = np.sign(np.sin(2.0 * np.pi * f * t)) * 0.5 + np.sign(np.sin(2.0 * np.pi * f * 1.48 * t)) * 0.35
    x = _filt(x.astype(np.float32), "bandpass", [max(60.0, f * 0.8), min(SR / 2 - 100.0, f * 5.0)])
    return (np.tanh(x * np.exp(-t * 13.0) * 2.4) * 0.55 * _env(len(t), 0.001, 0.02)).astype(np.float32)


def _synth_sleigh(rng: np.random.Generator, length: float = 0.16) -> np.ndarray:
    t = _t_of(length)
    x = sum(np.sin(2.0 * np.pi * f * t) for f in (2350, 3150, 4200, 5300, 6700)) / 5.0
    x += _filt(rng.uniform(-1.0, 1.0, len(t)).astype(np.float32), "highpass", 6000.0) * 0.2
    return (x * (np.abs(np.sin(2.0 * np.pi * 31.0 * t)) ** 2) * np.exp(-t * 18.0)).astype(np.float32)


def synth_effect(kind: str, seed: int = 1225) -> np.ndarray:
    """Self-synthesized royalty-free SFX matching Workflow 48 beat tables."""
    rng = np.random.default_rng(seed)
    noise = lambda d: rng.uniform(-1.0, 1.0, max(1, int(d * SR))).astype(np.float32)
    if kind == "whoosh":
        t = _t_of(0.45)
        x = _filt(noise(0.45), "bandpass", [300.0, 3200.0])
        return (x * np.sin(np.pi * np.clip(t / 0.45, 0, 1)) ** 1.6 * 0.8).astype(np.float32)
    if kind == "clunk":
        t = _t_of(0.35)
        ring = sum(np.sin(2 * np.pi * f * t) * np.exp(-t * d) for f, d in ((380, 22), (1220, 28))) / 2
        thud = np.sin(2 * np.pi * 80.0 * t) * np.exp(-t * 16.0)
        return ((ring * 0.5 + thud * 0.8) * 0.6).astype(np.float32)
    if kind == "shot":
        t = _t_of(0.6)
        crack = _filt(noise(0.6), "highpass", 900.0) * np.exp(-t * 24.0)
        low = np.sin(2 * np.pi * np.cumsum(35.0 + 120.0 * np.exp(-t * 18.0)) / SR) * np.exp(-t * 6.0)
        return (np.tanh((crack + low) * 1.5) * 0.65).astype(np.float32)
    if kind == "tick":
        t = _t_of(0.09)
        return ((np.sin(2 * np.pi * 1100.0 * t) * np.exp(-t * 55.0)) * 0.5).astype(np.float32)
    if kind == "slam":
        t = _t_of(0.8)
        low = np.sin(2 * np.pi * np.cumsum(30.0 + 90.0 * np.exp(-t * 9.0)) / SR) * np.exp(-t * 3.5)
        return (np.tanh(low * 1.6) * 0.7).astype(np.float32)
    if kind == "boom":
        t = _t_of(1.5)
        low = np.sin(2 * np.pi * np.cumsum(28.0 + 60.0 * np.exp(-t * 4.0)) / SR) * np.exp(-t * 1.8)
        return (np.tanh(low * 1.4) * 0.65).astype(np.float32)
    if kind == "riser":
        t = _t_of(1.2)
        tone = np.sin(2 * np.pi * np.cumsum(220.0 * 2.0 ** (t / 1.2 * 2.0)) / SR)
        return (tone * (t / 1.2) ** 2 * 0.45).astype(np.float32)
    if kind == "magic":
        x = np.zeros(int(1.2 * SR), np.float32)
        for k, semi in enumerate((0, 4, 7, 12, 16)):
            t = _t_of(0.8)
            f = note_freq("G5") * 2.0 ** (semi / 12.0)
            s = np.sin(2 * np.pi * f * t) * np.exp(-t * 5.0)
            i = int(k * 0.05 * SR)
            x[i:i + len(s)] += s[:len(x) - i] * 0.35
        return x
    if kind == "coin":
        t = _t_of(0.32)
        a = np.sin(2 * np.pi * 988.0 * t) * np.exp(-t * 30.0) * (t < 0.07)
        b = np.sin(2 * np.pi * 1319.0 * t) * np.exp(-np.clip(t - 0.07, 0, None) * 9.0) * (t >= 0.07)
        return ((a + b) * 0.45).astype(np.float32)
    if kind == "door":
        t = _t_of(0.5)
        thump = np.sin(2 * np.pi * 65.0 * t) * np.exp(-t * 14.0)
        return (thump * 0.85).astype(np.float32)
    if kind == "tear":
        t = _t_of(0.3)
        return (_filt(noise(0.3), "bandpass", [1400.0, 6500.0]) * np.exp(-t * 6.0) * 0.6).astype(np.float32)
    if kind == "growl":
        t = _t_of(1.2)
        f = 58.0 + 12.0 * np.sin(2 * np.pi * 0.9 * t)
        saw = 2.0 * ((np.cumsum(f) / SR) % 1.0) - 1.0
        return (np.tanh(_filt(saw.astype(np.float32), "bandpass", [50.0, 650.0]) * 2.5) * _env(len(t), 0.15, 0.3) * 0.55).astype(np.float32)
    if kind == "steps":
        t = _t_of(0.9)
        return (_filt(noise(0.9), "bandpass", [1200.0, 5000.0]) * (np.sin(2 * np.pi * 4.0 * t) > 0.6) * 0.35).astype(np.float32)
    if kind in ("sweep", "glitch"):
        t = _t_of(0.4)
        return (np.sin(2 * np.pi * np.cumsum(1200.0 * np.exp(-t * 3.5) + 60.0) / SR) * np.exp(-t * 3.0) * 0.45).astype(np.float32)
    raise ValueError(f"unknown sound effect kind: {kind!r}")


def phonk_bed(seconds: float, bpm: float = 103.0, drop: float = 0.0, calm: tuple[float, float] | None = None) -> np.ndarray:
    rng = np.random.default_rng(1225)
    spb = 60.0 / bpm
    m = AudioMix(seconds)
    roots = ["G1", "G1", "Eb2", "D2"]
    kicks = [0.0, 1.5, 2.0, 3.25]
    tune = [(0.0, 1.0, "Bb"), (1.0, 0.5, "A"), (1.5, 0.5, "Bb"), (2.0, 1.0, "G"), (3.0, 0.5, "G"), (3.5, 0.5, "A")]
    bars = int(seconds / (4.0 * spb)) + 2
    for bar in range(bars):
        start = bar * 4.0 * spb
        root = roots[bar % 4]
        for i, k in enumerate(kicks):
            t = start + k * spb
            if t >= seconds:
                break
            if calm and calm[0] <= t < calm[1]:
                continue
            gap = ((kicks[i + 1] if i + 1 < len(kicks) else 4.0) - k) * spb
            if t >= drop:
                m.add(_synth_kick(0.32, 3.2), t, 1.0)
                note = transpose_note(root, 3) if i == 3 else root
                m.add(_synth_sub808(note, gap + 0.06, drive=4.5), t, 0.8)
            elif i in (0, 2):
                m.add(_synth_sub808(root, gap * 1.5, drive=2.0), t, 0.45)
        for off, beats, name in tune:
            t = start + off * spb
            if t >= seconds:
                break
            note = f"{name}5"
            if calm and calm[0] <= t < calm[1]:
                m.add(_synth_bell(note, 1.0, 0.5), t, 0.4)
            else:
                m.add(_synth_cowbell(note, max(0.16, beats * spb * 0.8)), t, 0.6 if t >= drop else 0.34)
        for beat in range(4):
            t = start + beat * spb
            if t >= seconds:
                break
            if calm and calm[0] <= t < calm[1]:
                m.add(_synth_sleigh(rng, 0.18), t, 0.3)
                continue
            if t >= drop:
                if beat in (1, 3):
                    m.add(_synth_clap(rng), t, 0.75)
                m.add(_synth_hat(rng, beat == 3), t + spb * 0.5, 0.3)
    return m.a


def town_bed(seconds: float, bpm: float = 123.0) -> np.ndarray:
    spb = 60.0 / bpm
    m = AudioMix(seconds)
    t = 0.0
    bar = 0
    while t < seconds:
        seq = [("Bb", 1.0), ("A", 0.5), ("Bb", 0.5), ("G", 1.0)] if bar % 8 < 6 else [("D", 1.0), ("C", 0.5), ("D", 0.5), ("Bb", 1.0)]
        off = 0.0
        for name, beats in seq:
            note = transpose_note(f"{name}5", -3)
            m.add(_synth_bell(note, beats * spb * 1.3, 0.55), t + off * spb, 0.65)
            off += beats
        if bar % 2 == 0:
            for pad_n in (["E3", "G3", "B3"] if (bar // 2) % 2 == 0 else ["C3", "E3", "G3"]):
                m.add(_synth_bell(pad_n, spb * 5.0, 0.25), t, 0.25)
        t += 3.0 * spb
        bar += 1
    return m.a


def rank_bed(seconds: float, bpm: float = 129.0) -> np.ndarray:
    rng = np.random.default_rng(1225)
    spb = 60.0 / bpm
    m = AudioMix(seconds)
    t = 0.0
    while t < seconds:
        for name, beats in JINGLE:
            if t >= seconds:
                break
            m.add(_synth_bell(f"{name}5", beats * spb * 0.9, 0.65), t, 0.6)
            t += beats * spb
    bt = 0.0
    beat = 0
    bass = ["C2", "C2", "C2", "C2", "F2", "F2", "C2", "G1"]
    while bt < seconds:
        m.add(_synth_kick(0.32, 2.0), bt, 0.55)
        if beat % 2:
            m.add(_synth_clap(rng), bt, 0.5)
        m.add(_synth_sleigh(rng, 0.14), bt + spb / 2, 0.5)
        m.add(_synth_sub808(bass[(beat // 2) % len(bass)], spb * 0.85, drive=2.0), bt, 0.45)
        bt += spb
        beat += 1
    return m.a


def load_wav_stereo(path: Path) -> np.ndarray:
    """Read any audio file into 44.1 kHz stereo float32 (via wave or ffmpeg)."""
    p = Path(path)
    if p.suffix.lower() == ".wav":
        with wave.open(str(p), "rb") as wf:
            sr = wf.getframerate()
            ch = wf.getnchannels()
            sw = wf.getsampwidth()
            raw = wf.readframes(wf.getnframes())
        if sr == SR and sw == 2:
            arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
            arr = arr.reshape(-1, ch)
            return np.repeat(arr, 2, axis=1) if ch == 1 else arr[:, :2]
    ffmpeg = _require_tool("ffmpeg")
    out = subprocess.run(
        [ffmpeg, "-v", "error", "-i", str(p), "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"],
        capture_output=True, check=True, timeout=60,
    ).stdout
    return np.frombuffer(out, np.float32).reshape(-1, 2).copy()


def write_wav_pcm16(path: Path, arr: np.ndarray, sr: int = SR) -> Path:
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    clipped = np.clip(arr, -1.0, 1.0)
    pcm = (clipped * 32767.0).astype(np.int16)
    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return out_path


def _pad_stereo(x: np.ndarray, n: int) -> np.ndarray:
    if x.ndim == 1:
        x = np.stack([x, x], axis=1)
    if len(x) >= n:
        return x[:n]
    return np.concatenate([x, np.zeros((n - len(x), 2), np.float32)], axis=0)


def _scale_lufs(x: np.ndarray, target_lufs: float, tmp_dir: Path | None = None) -> np.ndarray:
    """Measure integrated LUFS with ffmpeg ebur128 (or RMS fallback) and scale."""
    rms = float(np.sqrt(np.mean(np.square(x)) + 1e-12))
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg and rms > 1e-6:
        try:
            with tempfile.TemporaryDirectory(dir=str(tmp_dir) if tmp_dir else None) as d:
                tmp_wav = Path(d) / "probe.wav"
                write_wav_pcm16(tmp_wav, x)
                res = subprocess.run(
                    [ffmpeg, "-hide_banner", "-nostats", "-i", str(tmp_wav), "-af", "ebur128", "-f", "null", "-"],
                    capture_output=True, text=True, timeout=30,
                )
                lines = [ln for ln in (res.stderr or "").splitlines() if ln.strip().startswith("I:")]
                if lines:
                    cur = float(lines[-1].split()[1])
                    return (x * (10.0 ** ((target_lufs - cur) / 20.0))).astype(np.float32)
        except Exception:
            pass
    approx_db = 20.0 * math.log10(max(rms, 1e-6)) - 0.7
    return (x * (10.0 ** ((target_lufs - approx_db) / 20.0))).astype(np.float32)


def _soft_limit(x: np.ndarray, peak_db: float = -1.0) -> np.ndarray:
    ceil = 10.0 ** (peak_db / 20.0)
    return (np.tanh(x / ceil) * ceil).astype(np.float32)


def story_mix(
    voice_wav: Path,
    bed: np.ndarray,
    events: list[tuple[float, str]],
    total: float,
    out: Path,
    *,
    target: float = -14.0,
    bed_lufs: float = -27.0,
    fx_gain: float = 0.4,
) -> Path:
    n = max(1, int(total * SR))
    voice = _pad_stereo(_scale_lufs(load_wav_stereo(voice_wav), -15.5, out.parent), n)
    bed_st = _pad_stereo(_scale_lufs(_pad_stereo(bed, n), bed_lufs, out.parent), n)
    env = np.abs(voice).max(axis=1)
    win = max(1, int(0.12 * SR))
    env = np.convolve(env, np.ones(win, np.float32) / win, mode="same")
    duck = 1.0 - 0.4 * np.clip(env / (float(env.max()) * 0.25 + 1e-9), 0.0, 1.0)
    bed_st = bed_st * duck[:, None]
    fx = AudioMix(total)
    for at, kind in events:
        fx.add(synth_effect(kind), max(0.0, float(at)), 0.8)
    y = voice + bed_st + _pad_stereo(fx.a, n) * fx_gain
    return write_wav_pcm16(out, _soft_limit(_scale_lufs(y, target, out.parent)))


def bed_mix(
    bed: np.ndarray,
    events: list[tuple[Any, ...]],
    total: float,
    out: Path,
    *,
    target: float = -12.0,
    fx_gain: float = 0.75,
) -> Path:
    n = max(1, int(total * SR))
    y = _pad_stereo(_scale_lufs(_pad_stereo(bed, n), target - 1.0, out.parent), n)
    fx = AudioMix(total)
    for item in events:
        at, kind = float(item[0]), str(item[1])
        gain = float(item[2]) if len(item) > 2 else 1.0
        fx.add(synth_effect(kind), max(0.0, at), gain)
    y = y + _pad_stereo(fx.a, n) * fx_gain
    return write_wav_pcm16(out, _soft_limit(_scale_lufs(y, target, out.parent)))


# ---------------------------------------------------------------------------
# Format runners (driven completely by ads.json)
# ---------------------------------------------------------------------------

def _word_clean(word: str) -> str:
    return "".join(ch for ch in word.lower() if ch.isalnum() or ch == "'")


def build_story_overlays(
    words: list[dict[str, Any]],
    story_data: dict[str, Any],
    *,
    title: str,
    update_tag: str,
    update_emoji: str,
    fonts_cfg: dict[str, str],
) -> list[Overlay]:
    colors = [WHITE] * len(words)
    for key, col in (("red", STORY_RED), ("yellow", STORY_YELLOW)):
        for phrase in story_data.get(key, []):
            want = [_word_clean(w) for w in str(phrase).split()]
            if not want:
                continue
            for i in range(len(words) - len(want) + 1):
                if [_word_clean(words[i + k]["word"]) for k in range(len(want))] == want:
                    for k in range(len(want)):
                        colors[i + k] = col
    overlays: list[Overlay] = []
    cap_font = load_font(fonts_cfg.get("arial"), 102)
    for i, w in enumerate(words):
        txt = str(w["word"]).strip().rstrip(".,").replace('"', "")
        if txt.endswith("..."):
            txt = txt[:-3]
        start = 0.0 if i == 0 else float(w["start"])
        end = float(words[i + 1]["start"]) if i + 1 < len(words) else float(w["end"]) + 0.05
        overlays.append(centered_overlay([(txt, colors[i])], cap_font, 540, 1366, start, end))
    speech_end = float(words[-1]["end"]) if words else 0.0
    total = float(story_data.get("total", speech_end + 1.5))
    overlays.append(centered_overlay([(title, WHITE)], load_font(fonts_cfg.get("arial"), 104), 540, 1366, speech_end + 0.08, total + 1.0, pop=0.18))
    if update_tag:
        overlays.append(
            centered_overlay(
                [(update_tag, STORY_YELLOW)],
                load_font(fonts_cfg.get("arial"), 78),
                540,
                1478,
                speech_end + 0.22,
                total + 1.0,
                pop=0.18,
                emoji=update_emoji or None,
                emoji_font_path=fonts_cfg.get("emoji"),
            )
        )
    return overlays


def run_story(cfg: dict[str, Any], story_cfg: dict[str, Any], *, fps: int = 60) -> dict[str, Any]:
    base_dir = Path(cfg["_base_dir"])
    jobs = cfg.get("jobs", {})
    job_dir = _resolve_path(base_dir, story_cfg.get("job_dir") or jobs.get("story"))
    assert job_dir is not None
    sid = story_cfg["id"]
    stage_probs = _story_stage_problems(str(sid), story_cfg)
    if stage_probs:
        raise ValueError("; ".join(stage_probs))
    story_data = json.loads((_resolve_path(base_dir, story_cfg["story_json"])).read_text(encoding="utf-8"))
    words = json.loads((_resolve_path(base_dir, story_cfg["words_json"])).read_text(encoding="utf-8"))
    voice_wav = _resolve_path(base_dir, story_cfg["voice_wav"])
    out = _resolve_path(base_dir, story_cfg["out"])
    assert voice_wav is not None and out is not None

    start = rec_start(job_dir / "rec" / f"{sid}.log")
    marked = {name.split()[1]: t - start for t, name in read_marks(job_dir / f"events_{sid}.txt") if name.startswith("cue ")}
    src = job_dir / "rec" / f"{sid}.mp4"
    crop = tuple(story_cfg["crop"]) if story_cfg.get("crop") else None
    dim_cues = set(story_cfg.get("dim_cues") or [])
    segs: list[Seg] = []
    for shot in story_data["shots"]:
        cue = shot["cue"]
        if cue not in marked:
            raise ValueError(f"story {sid}: missing cue mark {cue!r} in {job_dir / f'events_{sid}.txt'}")
        fx = (("dim", 0.82),) if cue in dim_cues else ()
        segs.append(Seg(str(src), marked[cue] + 0.03, float(shot["dur"]), crop=crop, zoom=(1.0, 1.035), focus=(0.5, 0.45), fx=fx))

    fonts_cfg = cfg.get("fonts", {})
    overlays = build_story_overlays(
        words, story_data,
        title=cfg["title"], update_tag=cfg.get("update_tag", ""), update_emoji=cfg.get("update_emoji", ""),
        fonts_cfg=fonts_cfg,
    )
    by_cue = {s["cue"]: s for s in story_data["shots"]}
    events = []
    for cue, off, kind in story_data.get("sfx", []):
        s = by_cue[cue]
        events.append((float(s["at"]) + float(off) if off >= 0 else float(s["at"]) + float(s["dur"]) + float(off), str(kind)))
    total = sum(s.dur for s in segs)
    work_dir = _resolve_path(base_dir, cfg.get("work_dir", "build"))
    assert work_dir is not None
    mix_wav = work_dir / "audio" / f"{sid}_mix.wav"
    story_mix(
        voice_wav,
        town_bed(total + 1.0, float(story_cfg.get("bpm", 123.0))),
        events,
        total,
        mix_wav,
        target=float(story_cfg.get("target_lufs", -14.0)),
        fx_gain=float(story_cfg.get("fx_gain", 0.4)),
    )
    render_timeline(segs, overlays, out, fps=fps, layout="full", audio=mix_wav)
    return {"id": sid, "format": "story", "out": str(out), "seconds": round(total, 2)}


def _clip_sources_and_anchors(cfg: dict[str, Any], clips_cfg: dict[str, Any]) -> tuple[dict[str, Path], dict[str, dict[str, float]]]:
    base_dir = Path(cfg["_base_dir"])
    jobs = cfg.get("jobs", {})
    sources: dict[str, Path] = {}
    ancs: dict[str, dict[str, float]] = {}
    for key, spec in clips_cfg.items():
        job_key = spec.get("job") or ("chase" if key == "rip" and "rip" not in jobs else key)
        job_dir = _resolve_path(base_dir, spec.get("job_dir") or jobs.get(job_key))
        if not job_dir:
            raise ValueError(f"missing job directory for clip {key!r}")
        rec = spec["rec"]
        sources[key] = job_dir / "rec" / f"{rec}.mp4"
        if spec.get("events"):
            ev_path = job_dir / spec["events"]
            if ev_path.is_file():
                ancs[key] = anchors(job_dir, rec, spec["events"])
    return sources, ancs


def run_luck(cfg: dict[str, Any], *, include_wide: bool = True, fps: int = 60) -> dict[str, Any]:
    base_dir = Path(cfg["_base_dir"])
    lcfg = cfg["luck"]
    work_dir = _resolve_path(base_dir, cfg.get("work_dir", "build"))
    assert work_dir is not None
    sources, ancs = _clip_sources_and_anchors(cfg, lcfg["clips"])

    plan = Plan()
    if lcfg.get("cuts"):
        plan = build_plan_from_cuts(lcfg["cuts"], sources, ancs)
    else:
        add_luck_run(plan, sources["luck"], ancs["luck"], pack_dur=float(lcfg.get("pack_seconds", 3.10)))
        add_run_home(plan, sources["chase"])
        add_rip_reveal(
            plan,
            sources["rip"],
            secret_dur=float(lcfg.get("secret_seconds", 4.0)),
            end_dur=float(lcfg.get("end_seconds", 1.9)),
            reveal_time=lcfg.get("reveal_time"),
        )
    total = plan.total
    if lcfg.get("beats_out"):
        plan.dump(_resolve_path(base_dir, lcfg["beats_out"]))

    events: list[tuple[Any, ...]] = []
    if all(k in plan.start for k in ("toss", "land", "strobe", "scope1", "fire", "tunnel", "cards", "lucky", "pack")):
        at = plan.at
        events += [
            (at("toss"), "whoosh"), (at("land", 0.35), "clunk"), (at("strobe"), "tick", 0.8),
            (at("scope1"), "tick", 0.6), (at("fire"), "shot"), (at("fire", 0.05), "boom", 0.8),
            (at("tunnel"), "riser", 0.7), (at("lucky"), "slam"), (at("lucky", 0.05), "magic"),
            (at("pack"), "riser", 0.8), (at("pack", 1.5), "boom"), (at("pack", 2.2), "boom", 1.0),
        ]
        events += [(at("cards", 0.25 + 0.22 * i), "tick", 0.7) for i in range(6)]
        events += [(at("cards", 2.75 + 0.17 * i), "tick", 0.7 + 0.05 * i) for i in range(6)]
    events += [(plan.at(f"run{i}"), "whoosh", 0.7) for i in range(4) if f"run{i}" in plan.start]
    if "rip_idle" in plan.start:
        at = plan.at
        events += [
            (at("rip_idle"), "riser", 0.8), (at("rip_slash", 0.2), "tear"),
            (at("rip_slash", 0.7), "tear"), (at("rip_slash", 1.25), "slam", 0.9),
            (at("rip_burst"), "boom"), (at("rip_card"), "magic"), (at("rip_secret"), "slam"),
        ]
        events += [(at("rip_secret", off), "coin", 0.8) for off in (0.25, 0.6, 1.0, 1.5, 2.1)]
    if "end" in plan.start:
        events.append((plan.at("end"), "boom", 0.6))

    fonts_cfg = cfg.get("fonts", {})
    update_tag = cfg.get("update_tag", "")
    update_emoji = cfg.get("update_emoji", "") or None
    end_t = plan.at("end", 0.1) if "end" in plan.start else max(0.0, total - 1.8)
    overlays = [centered_overlay([(cfg["title"], WHITE)], load_font(fonts_cfg.get("arial"), 104), 540, 1740, end_t + 0.05, total + 1.0, pop=0.18)]
    if update_tag:
        overlays.insert(0, centered_overlay([(lcfg.get("pre_tag", update_tag), STORY_YELLOW)], load_font(fonts_cfg.get("arial"), 66), 540, 1790, 0.4, end_t, pop=0.2, emoji=update_emoji, emoji_font_path=fonts_cfg.get("emoji")))
        overlays.append(centered_overlay([(update_tag, STORY_YELLOW)], load_font(fonts_cfg.get("arial"), 78), 540, 1852, end_t + 0.25, total + 1.0, pop=0.18, emoji=update_emoji, emoji_font_path=fonts_cfg.get("emoji")))

    drop_t = plan.at("fire") if "fire" in plan.start else 0.0
    calm = (plan.at("rip_idle") - 0.1, plan.at("rip_slash", 0.1)) if "rip_idle" in plan.start and "rip_slash" in plan.start else None
    bed = phonk_bed(total + 1.0, float(lcfg.get("bpm", 103.0)), drop=drop_t, calm=calm)
    mix_wav = work_dir / "audio" / "luck_mix.wav"
    bed_mix(bed, events, total, mix_wav, target=float(lcfg.get("target_lufs", -8.0)))

    out = _resolve_path(base_dir, lcfg["out"])
    assert out is not None
    render_timeline(plan.segs(), overlays, out, fps=fps, layout="band", audio=mix_wav)
    result: dict[str, Any] = {"id": "luck", "format": "luck", "out": str(out), "seconds": round(total, 2)}

    if include_wide and lcfg.get("preview_out"):
        preview = run_preview(cfg, fps=fps)
        result["preview"] = preview
    return result


def run_preview(cfg: dict[str, Any], *, fps: int = 60) -> dict[str, Any]:
    """Render the silent 16:9 Roblox Home gameplay preview video."""
    base_dir = Path(cfg["_base_dir"])
    lcfg = cfg["luck"]
    work_dir = _resolve_path(base_dir, cfg.get("work_dir", "build"))
    sources, ancs = _clip_sources_and_anchors(cfg, lcfg["clips"])
    wp = Plan()
    if lcfg.get("preview_cuts"):
        wp = build_plan_from_cuts(lcfg["preview_cuts"], sources, ancs)
    else:
        if "village" in sources and "village" in ancs:
            add_village_run(wp, sources["village"], ancs["village"])
        add_luck_run(wp, sources["luck"], ancs["luck"], pack_dur=float(lcfg.get("pack_seconds", 3.10)))
        add_run_home(wp, sources["chase"])
        add_rip_reveal(
            wp,
            sources["rip"],
            secret_dur=float(lcfg.get("secret_seconds", 4.0)),
            end_dur=float(lcfg.get("preview_end_seconds", 1.0)),
            reveal_time=lcfg.get("reveal_time"),
        )
    if lcfg.get("preview_beats_out"):
        wp.dump(_resolve_path(base_dir, lcfg["preview_beats_out"]))
    wide_out = _resolve_path(base_dir, lcfg["preview_out"])
    assert wide_out is not None
    render_wide(wp, wide_out, fps=fps, work_dir=work_dir)
    return {"id": "preview", "format": "preview_16x9", "out": str(wide_out), "seconds": round(wp.total, 2)}


def run_ranking(cfg: dict[str, Any], *, fps: int = 60) -> dict[str, Any]:
    base_dir = Path(cfg["_base_dir"])
    rcfg = cfg["ranking"]
    work_dir = _resolve_path(base_dir, cfg.get("work_dir", "build"))
    assert work_dir is not None
    words = json.loads((_resolve_path(base_dir, rcfg["words_json"])).read_text(encoding="utf-8"))
    lines = json.loads((_resolve_path(base_dir, rcfg["lines_json"])).read_text(encoding="utf-8"))
    starts = [float(ln["start"]) for ln in lines]
    clips_cfg = rcfg.get("clips") or cfg["luck"]["clips"]
    sources, ancs = _clip_sources_and_anchors(cfg, clips_cfg)

    if rcfg.get("cuts"):
        plan = build_plan_from_cuts(rcfg["cuts"], sources, ancs, starts_at=starts)
    else:
        a = ancs["luck"]
        v = ancs["village"]
        f = a["snipe_shot"]
        plan = Plan()
        add_village_run(plan, sources["village"], v)
        plan.add("v_tail", sources["village"], v["snipe_gift"] - 0.45 + 1.9, plan.until(starts[1]))
        plan.add("t_scope", sources["luck"], f - 1.244, 1.15)
        plan.add("t_fire", sources["luck"], f - 0.044, 0.45, shake=22.0, fx=(("flash", (255, 255, 255), 0.12),))
        plan.add("t_tunnel", sources["luck"], f + 0.406, 0.55)
        plan.add("t_pack", sources["luck"], f + 5.406, 3.60)
        plan.add("t_run", sources["chase"], 0.4, plan.until(starts[2]))
        plan.add("l_cards", sources["luck"], f + 0.956, 3.80)
        plan.add("l_lucky", sources["luck"], f + 4.766, 0.9, speed=0.7, punch=0.06)
        plan.add("l_hold", sources["luck"], f + 5.386, plan.until(starts[3]), hold=True)
        add_rip_reveal(plan, sources["rip"], secret_dur=float(rcfg.get("secret_seconds", 4.95)), reveal_time=rcfg.get("reveal_time"))

    total = plan.total
    if rcfg.get("beats_out"):
        plan.dump(_resolve_path(base_dir, rcfg["beats_out"]))

    fonts_cfg = cfg.get("fonts", {})
    overlays: list[Overlay] = []
    anton = load_font(fonts_cfg.get("anton"), 96)
    head = Image.new("RGBA", (W, 339), (255, 255, 255, 255))
    header_lines = rcfg.get("header_lines") or [[["RANKING", list(RANK_RED)], [f" {cfg['title'].upper()}", list(WHITE)]]]
    baselines = [135, 282]
    for line_parts, baseline in zip(header_lines, baselines):
        parts = [(str(t), tuple(c)) for t, c in line_parts]
        img, base_y, width_px = text_layer(parts, anton, stroke=9, stroke_fill=(0, 0, 0), shadow=(4, 9, 6, 0.55))
        if width_px > 1000:
            img = img.resize((max(1, int(img.width * 1000 / width_px)), img.height), Image.LANCZOS)
        head.alpha_composite(img, (int(540 - img.width / 2), int(baseline - base_y)))
    overlays.append(Overlay(0.0, total + 1.0, head, 0, 0))
    overlays.append(
        centered_overlay(
            [(rcfg.get("subtitle", "[ Ending is the wildest ]"), WHITE)],
            load_font(fonts_cfg.get("montserrat"), 66, 800),
            540, 413, 0.0, total + 1.0, max_w=900, stroke=6,
        )
    )

    row_fnt = load_font(fonts_cfg.get("figtree"), 62, 650)
    rows_y = {1: 872, 2: 1043, 3: 1215, 4: 1383}
    labels = {int(k): v for k, v in rcfg["labels"].items()}
    order = [int(n) for n in rcfg.get("order", [4, 3, 2, 1])]
    for k, n in enumerate(order):
        t0 = starts[k] if k < len(starts) else 0.0
        t1 = starts[k + 1] if k + 1 < len(starts) else total + 1.0
        spec = labels[n]
        color = tuple(spec["color"])
        for label_txt, em_txt, dim, a0, a1, pop_v in (
            (None, None, 1.0, 0.0, t0, 0.0),
            (spec["text"], spec.get("emoji"), 1.0, t0, t1, 0.18),
            (spec["text"], spec.get("emoji"), 0.5, t1, total + 1.0, 0.0),
        ):
            parts = [(f"{n}.", color)] + ([(f"  {label_txt}", color)] if label_txt else [])
            img, base_y, _w = text_layer(parts, row_fnt, stroke=7, stroke_fill=(10, 10, 14), shadow=(2, 4, 4, 0.5), emoji=em_txt, emoji_font_path=fonts_cfg.get("emoji"))
            if dim < 1.0:
                img.putalpha(img.getchannel("A").point(lambda v: int(v * dim)))
            bbox = img.getbbox() or (0, 0, img.width, img.height)
            overlays.append(Overlay(a0, a1, img, 75 - bbox[0], rows_y[n] - base_y + int(62 * 0.36), pop=pop_v))

    cap_font = load_font(fonts_cfg.get("anton"), 118)
    palette = [RANK_CYAN, RANK_YELLOW, RANK_GREEN, WHITE]
    for i, w in enumerate(words):
        txt = str(w["word"]).strip().rstrip(".,").upper()
        t0 = float(w["start"])
        t1 = float(words[i + 1]["start"]) if i + 1 < len(words) and float(words[i + 1]["start"]) - float(w["end"]) < 0.5 else float(w["end"]) + 0.12
        overlays.append(centered_overlay([(txt, palette[i % 4])], cap_font, 540, 1538, max(0.0, t0 - 0.02), t1, pop=0.1, stroke=9))
    end_t = max(0.0, total - 1.7)
    overlays.append(centered_overlay([(cfg["title"], WHITE)], load_font(fonts_cfg.get("arial"), 96), 540, 1740, end_t, total + 1.0, pop=0.18))
    if cfg.get("update_tag"):
        overlays.append(centered_overlay([(cfg["update_tag"], RANK_YELLOW)], load_font(fonts_cfg.get("arial"), 72), 540, 1846, end_t + 0.2, total + 1.0, pop=0.18, emoji=cfg.get("update_emoji") or None, emoji_font_path=fonts_cfg.get("emoji")))

    events: list[tuple[float, str]] = []
    for t in starts:
        events += [(t, "slam"), (t + 0.02, "whoosh")]
    for cname, off, kind in (
        ("v_draw", 0.0, "whoosh"), ("v_scope", 0.0, "tick"), ("v_fire", 0.0, "shot"),
        ("t_scope", 0.0, "tick"), ("t_fire", 0.0, "shot"), ("t_tunnel", 0.0, "riser"),
        ("t_pack", 1.5, "boom"), ("t_run", 0.0, "whoosh"), ("l_lucky", 0.0, "slam"),
        ("rip_idle", 0.0, "riser"), ("rip_slash", 0.2, "tear"), ("rip_burst", 0.0, "boom"),
        ("rip_card", 0.0, "magic"), ("rip_secret", 0.0, "slam"),
    ):
        if cname in plan.start:
            events.append((plan.at(cname, off), kind))
    mix_wav = work_dir / "audio" / "ranking_mix.wav"
    voice_wav = _resolve_path(base_dir, rcfg["voice_wav"])
    assert voice_wav is not None
    story_mix(
        voice_wav,
        rank_bed(total + 1.0, float(rcfg.get("bpm", 129.0))),
        events,
        total,
        mix_wav,
        target=float(rcfg.get("target_lufs", -12.0)),
        bed_lufs=float(rcfg.get("bed_lufs", -21.0)),
        fx_gain=float(rcfg.get("fx_gain", 0.7)),
    )
    out = _resolve_path(base_dir, rcfg["out"])
    assert out is not None
    render_timeline(plan.segs(), overlays, out, fps=fps, layout="band", audio=mix_wav, band_y=339, band_h=1240)
    return {"id": "ranking", "format": "ranking", "out": str(out), "seconds": round(total, 2)}


# ---------------------------------------------------------------------------
# QC & CLI
# ---------------------------------------------------------------------------

def qc_videos(paths: list[Path]) -> list[dict[str, Any]]:
    """Probe resolution, fps, duration, LUFS loudness, peak dB, and size MB."""
    ffprobe = _require_tool("ffprobe")
    ffmpeg = _require_tool("ffmpeg")
    rows: list[dict[str, Any]] = []
    for path in paths:
        p = Path(path)
        probe = subprocess.run(
            [ffprobe, "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=width,height,r_frame_rate",
             "-show_entries", "format=duration,size", "-of", "json", str(p)],
            capture_output=True, text=True, check=True, timeout=30,
        )
        data = json.loads(probe.stdout or "{}")
        stream = (data.get("streams") or [{}])[0]
        fmt = data.get("format") or {}
        num, _, den = str(stream.get("r_frame_rate") or "0/1").partition("/")
        fps = round(float(num) / max(1.0, float(den or 1)), 2)
        eb = subprocess.run(
            [ffmpeg, "-hide_banner", "-nostats", "-i", str(p), "-af", "ebur128=peak=true", "-f", "null", "-"],
            capture_output=True, text=True, timeout=60,
        ).stderr
        lufs_lines = [ln for ln in eb.splitlines() if ln.strip().startswith("I:")]
        peak_lines = [ln for ln in eb.splitlines() if ln.strip().startswith("Peak:")]
        rows.append({
            "file": p.name,
            "path": str(p),
            "width": int(stream.get("width", 0)),
            "height": int(stream.get("height", 0)),
            "fps": fps,
            "duration_s": round(float(fmt.get("duration") or 0.0), 2),
            "lufs": float(lufs_lines[-1].split()[1]) if lufs_lines else None,
            "peak_dbfs": float(peak_lines[-1].split()[1]) if peak_lines else None,
            "size_mb": round(int(fmt.get("size") or 0) / 1e6, 2),
        })
    return rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init-config", help="write a starter ads.json config")
    p_init.add_argument("--game", required=True)
    p_init.add_argument("--title", required=True)
    p_init.add_argument("--update-tag", default="Update")
    p_init.add_argument("--out", type=Path, required=True)

    p_val = sub.add_parser("validate", help="validate an ads.json manifest")
    p_val.add_argument("--config", type=Path, required=True)
    p_val.add_argument("--check-files", action="store_true")
    p_val.add_argument("--json", action="store_true")

    p_ren = sub.add_parser("render", help="render ads driven by ads.json")
    p_ren.add_argument("--config", type=Path, required=True)
    p_ren.add_argument("--only", choices=("all", "story", "luck", "ranking", "preview"), default="all")
    p_ren.add_argument("--no-wide", action="store_true")
    p_ren.add_argument("--fps", type=int, default=60)
    p_ren.add_argument("--json", action="store_true")

    p_qc = sub.add_parser("qc", help="measure resolution, fps, duration, LUFS, and size")
    p_qc.add_argument("videos", nargs="+", type=Path)
    p_qc.add_argument("--json", action="store_true")

    args = ap.parse_args(argv)
    if args.cmd == "init-config":
        doc = build_default_config(args.game, args.title, update_tag=args.update_tag)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {args.out}")
        return 0

    if args.cmd == "validate":
        try:
            cfg = load_ads_config(args.config)
            problems = validate_ads_config(cfg, check_files=args.check_files)
        except ValueError as exc:
            problems = [str(exc)]
        payload = {"ok": not problems, "config": str(args.config), "problems": problems}
        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            print("PASS" if not problems else "FAIL: " + "; ".join(problems))
        return 0 if not problems else 1

    if args.cmd == "render":
        cfg = load_ads_config(args.config)
        problems = validate_ads_config(cfg, check_files=False)
        if problems:
            raise SystemExit("ads.json invalid: " + "; ".join(problems))
        results: list[dict[str, Any]] = []
        if args.only in ("all", "story"):
            for st in cfg.get("stories", []):
                results.append(run_story(cfg, st, fps=args.fps))
        if args.only in ("all", "luck") and cfg.get("luck"):
            results.append(run_luck(cfg, include_wide=not args.no_wide, fps=args.fps))
        elif args.only == "preview" and cfg.get("luck"):
            results.append(run_preview(cfg, fps=args.fps))
        if args.only in ("all", "ranking") and cfg.get("ranking"):
            results.append(run_ranking(cfg, fps=args.fps))
        payload = {"ok": True, "game": cfg["game"], "rendered": results}
        print(json.dumps(payload, indent=2) if args.json else f"rendered {len(results)} ad job(s)")
        return 0

    if args.cmd == "qc":
        rows = qc_videos(args.videos)
        if args.json:
            print(json.dumps({"ok": True, "videos": rows}, indent=2))
        else:
            print(f"{'file':28} {'res':>10} {'fps':>5} {'sec':>6} {'LUFS':>6} {'peak':>6} {'MB':>6}")
            for r in rows:
                lufs_s = f"{r['lufs']:.1f}" if r["lufs"] is not None else "silent"
                peak_s = f"{r['peak_dbfs']:.1f}" if r["peak_dbfs"] is not None else "-"
                print(f"{r['file']:28} {r['width']}x{r['height']:>5} {r['fps']:5.0f} {r['duration_s']:6.1f} {lufs_s:>6} {peak_s:>6} {r['size_mb']:6.1f}")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
