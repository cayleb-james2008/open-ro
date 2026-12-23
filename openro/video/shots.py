"""The shots of a video. Each one is made by itself, all in the same way, so they can be joined without a second round."""

from __future__ import annotations

import shutil
from pathlib import Path

from . import ffmpeg, words

WIDE, HIGH = 1080, 1920
GROW = 0.035  # a still picture gets this much closer while it is shown, or it looks like a mistake
# Pictures and clips store colors in different ways. All become the one way that phones expect, or the video changes in the middle.
COLORS = "scale=out_range=tv:out_color_matrix=bt709,format=yuv420p,setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709:chroma_location=left"
FILL = "scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}:(iw-ow)*{focus:g}:(ih-oh)/2"
WHOLE = ("split[a][b];[a]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},boxblur=24:2,eq=brightness=-0.12[c];"
         "[b]scale={w}:{h}:force_original_aspect_ratio=decrease[d];[c][d]overlay=(W-w)/2:(H-h)/2")
STEREO = "aresample=48000,aformat=channel_layouts=stereo"
MARK = "made with ./ro video"  # in every finished video, so that one from somewhere else is never written over


def look(shot: dict) -> str:
    """The shot fills the upright screen. A picture is made twice as big first: small steps would make it tremble as it grows."""
    size = 2 if shot["still"] else 1
    fill = (WHOLE if shot.get("fit") == "whole" else FILL).format(w=WIDE * size, h=HIGH * size, focus=shot["focus"])
    if not shot["still"]:
        return f"fps=30,{COLORS},{fill}"
    return (f"{COLORS},{fill},zoompan=z='1+{GROW}*on/{shot['frames']}':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)/2':d={shot['frames']}:"
            f"s={WIDE}x{HIGH}:fps=30")


def one(shot: dict, n: int, plan: dict, folder: Path) -> str:
    long, talks, name = shot["frames"] / 30, bool(shot.get("voice")), f"shot-{n:03}.mov"
    inputs = [] if shot["still"] else ["-ss", f"{shot['at']:g}", "-t", f"{long + 0.2:.3f}"]
    inputs += ["-i", str(shot["file"])]
    if talks and not shot["lines"]:
        mode = words.story if plan.get("captions") == "story" else words.spoken
        said = mode(shot["said"], shot["to"] - shot["from"], folder, str(n))
    else:
        said = words.draw(shot["lines"], folder, str(n))
    flow = [f"[0:v]{look(shot)},setsar=1,{said},{COLORS}[v]"]
    if shot["sound"] and plan.get("game_sound", True):
        flow.append(f"[0:a]{STEREO},volume={0.3 if talks else 1},apad,atrim=0:{long:.4f}[game]")
    else:
        flow.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{long:.4f}[game]")
    heard = [(shot["voice"], shot["from"], 0, 1)] if talks else []
    heard += [(sound["file"], 0, sound["from"], sound["loud"]) for sound in shot.get("hear", [])]
    for count, (file, start, wait, loud) in enumerate(heard, 1):
        inputs += ["-ss", f"{start:.2f}", "-i", str(file)]
        flow.append(f"[{count}:a]{STEREO},volume={loud:g},adelay={round(wait * 1000)}:all=1,apad,atrim=0:{long:.4f}[s{count}]")
    names = "".join(f"[s{count}]" for count in range(1, len(heard) + 1))
    flow.append(f"[game]{names}amix=inputs={len(heard) + 1}:duration=first:normalize=0[a]")
    ffmpeg("-v", "error", "-y", *inputs, "-filter_complex", ";".join(flow), "-map", "[v]", "-map", "[a]",
           "-frames:v", str(shot["frames"]), "-r", "30", "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-maxrate", "12M", "-bufsize",
           "24M", "-video_track_timescale", "30000", "-c:a", "pcm_s16le", "-t", f"{long:.4f}", name, folder=folder)
    return name


def make(plan: dict, folder: Path) -> Path:
    # The letters and the font are read from the folder ffmpeg runs in: a Windows path would have to be escaped twice.
    shutil.copyfile(plan.get("font") or Path(__file__).with_name("captions.ttf"), folder / "font.ttf")
    names = [one(shot, n, plan, folder) for n, shot in enumerate(plan["shots"])]
    (folder / "shots.txt").write_text("".join(f"file '{name}'\n" for name in names), encoding="utf-8")
    inputs, flow, last = ["-f", "concat", "-i", "shots.txt"], [], "0:a"
    if plan.get("sound"):
        inputs += ["-stream_loop", "-1", "-t", f"{plan['long']:.3f}", "-i", str(plan["sound"])]
        flow.append(f"[1:a]{STEREO},volume={0.18 if plan.get('voice') else 0.6}[song];[0:a][song]amix=inputs=2:duration=first:normalize=0[mix]")
        last = "mix"
    lra = 5 if plan.get("captions") == "story" else 11
    flow.append(f"[{last}]loudnorm=I=-14:TP=-1.5:LRA={lra},aresample=48000[a]")
    ffmpeg("-v", "error", "-y", *inputs, "-filter_complex", ";".join(flow), "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac",
           "-b:a", "192k", "-movflags", "+faststart", "-metadata", f"comment={MARK}", "-t", f"{plan['long']:.3f}", "video.mp4", folder=folder)
    return folder / "video.mp4"
