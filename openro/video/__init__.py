"""`./ro video PLAN.json`: clips and pictures of the game become one upright video for TikTok, Shorts and Reels.

The plan is a small list of shots: which clip or picture, for how long, and the words. With a voice the words are read
aloud, and every shot is as long as its words: that is how a story is told. You get the video and one picture with a frame
of every second, so whoever made it can also look at it.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from .. import store, toolbox

SHEET = 60  # frames on the picture to look at


def ffmpeg(*args: str, folder: Path | None = None) -> str:
    """What ffmpeg says goes to stderr, also when all is well."""
    done = subprocess.run([toolbox.need("ffmpeg"), "-hide_banner", "-nostdin", *args], cwd=folder, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=900, check=False)
    if done.returncode and args[-1] != "-":  # asking about a file without making one always ends with an error
        raise store.Stop(f"The video could not be made:\n{done.stderr[-900:]}")
    return done.stderr


def about(clip: Path) -> dict:
    said = ffmpeg("-i", str(clip), "-")
    long = re.search(r"Duration: (\d+):(\d+):([\d.]+)", said)
    if not re.search(r"Stream .*Video:", said) or not (long or is_picture(clip)):
        raise store.Stop(f"{clip.name} is not a video or a picture.")
    return {"seconds": int(long[1]) * 3600 + int(long[2]) * 60 + float(long[3]) if long else 0.0,
            "sound": bool(re.search(r"Stream .*Audio:", said))}


def is_picture(file: Path) -> bool:
    return file.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")


from . import blender_stage, plan as plans, scenes, shots  # noqa: E402  (they use what is above)


def add_args(parser) -> None:
    parser.add_argument("plan", help="the plan, a .json file next to the clips and pictures; see playbook/4-launch/videos.md")
    parser.add_argument("--look", action="store_true", help="only a picture with three moments of every acted shot, before it is filmed")
    parser.add_argument("--style", choices=sorted(plans.STYLE), help="override the plan's visual style (studio, storybook-knit, vinyl-toy, comic-block)")
    parser.add_argument("--game", help="which game; leave out for the one you worked on last")


def faults(video: Path, plan: dict) -> list[str]:
    """What somebody would see at once, but an agent that never watched the video would not."""
    said = ffmpeg("-i", str(video), "-vf", "blackdetect=d=0.4:pix_th=0.08,freezedetect=n=-55dB:d=1.5", "-af", "volumedetect",
                  "-f", "null", "-")
    out, still_from = [], plan["long"] - (plan["shots"][-1]["seconds"] if plan["card"] else 0) - 0.5
    for start in re.findall(r"black_start:([\d.]+)", said):
        out.append(f"the picture is black at second {float(start):.0f}")
    for start in re.findall(r"freeze_start: ([\d.]+)", said):
        if float(start) < still_from:
            out.append(f"the picture stands still from second {float(start):.0f}")
    loud = re.search(r"mean_volume: (-?[\d.]+) dB", said)
    if not loud or float(loud[1]) < -60:
        out.append("there is no sound. Add \"voice\" or \"sound\", or pick a song in the app when you post it")
    if not plan["shots"][0]["said"]:
        out.append("the first shot has no words, and most people watch without sound")
    return out


def run(args) -> int:
    slug, _ = store.pick(args.game)
    path = Path(args.plan)
    if not path.is_file():
        path = store.game_dir(slug) / "media" / args.plan
    if not path.is_file():
        raise store.Stop(f"There is no plan {args.plan}. Save one next to the clips in {store.game_dir(slug) / 'media'}. "
                         f"It looks like this: {plans.EXAMPLE}")
    plan = plans.read(path, style_override=getattr(args, "style", None))
    video, sheet = path.with_suffix(".mp4"), path.with_name(f"{path.stem}-look.png")
    if any(shot.get("file") == video.resolve() for shot in plan["shots"]):
        raise store.Stop("The plan has the same name as one of its clips, so the clip would be lost. Rename the plan.")
    if video.is_file() and shots.MARK not in ffmpeg("-i", str(video), "-"):
        raise store.Stop(f"{video.name} is already there and was not made with ./ro video, so it would be lost. Rename the plan.")
    stage = blender_stage if plan["style"] != "studio" else scenes
    if args.look:
        before = path.with_name(f"{path.stem}-scenes.png")
        wrong = stage.look(slug, plan, path.parent / "scenes", before)
        print(f"picture: {before} (beginning, middle and end of every acted shot; open it)")
        for fault in wrong:
            print(f"look at: {fault}")
        print(f"The video would be {plan['long']:.0f} seconds. When every shot is good: ./ro video {args.plan}")
        return 0
    stage.film(slug, plan, path.parent / "scenes")
    with tempfile.TemporaryDirectory() as temp:
        shutil.move(str(shots.make(plan, Path(temp))), video)
    every = max(1, -(-int(plan["long"]) // SHEET))
    rows = -(-int(plan["long"] / every + 0.999) // 6)
    ffmpeg("-v", "error", "-y", "-i", str(video), "-vf", f"fps=1/{every},scale=216:384,tile=6x{rows}:padding=6", "-frames:v", "1", str(sheet))
    print(f"video:   {video} ({plan['long']:.0f} seconds, upright)\npicture: {sheet} (one frame every {'second' if every == 1 else f'{every} seconds'}; open it)")
    for fault in faults(video, plan):
        print(f"look at: {fault}")
    print("Can you read every word? Do you understand the first frame without knowing the game? If not, change the plan and "
          f"run this again. When it is good: ./ro post {video.name}")
    return 0
