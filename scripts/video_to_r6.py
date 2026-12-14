#!/usr/bin/env python3
"""Turn a few seconds of video of a person into a Roblox animation (R6 or R15), with a film strip to check it.

    python3 scripts/video_to_r6.py <video file or link> --out DIR [--start 3.0] [--end 5.5] [--name Slash] [--rig r15 [--loop]]

Pose tracking is MediaPipe in a headless browser (it downloads Google's model on each run); the R6 maths
is RoAnime's for R6 (skills/openro-quality/video-to-r6/web/UPSTREAM.md) and retarget_r15.js for R15, which
writes a clip in the shape of assets/r15_anims/R15AnimBank.luau. A link is fetched with yt-dlp.
"""
import argparse
import base64
import functools
import http.server
import json
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "skills/openro-quality/video-to-r6/web"


def cut(source: str, start: float, end: float, work: Path) -> Path:
    if source.startswith(("http://", "https://")):
        subprocess.run(["yt-dlp", "--no-playlist", "--quiet", "--match-filter", "duration<=900",
                        "-f", "bv*[height<=1080]/b", "-o", str(work / "source.%(ext)s"), "--", source],
                       check=True, timeout=600)
        found = list(work.glob("source.*"))
        if not found:
            raise SystemExit("nothing was downloaded (longer than 15 minutes?)")
        source = str(found[0])
    clip = work / "clip.webm"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(start), "-i", str(Path(source).resolve()), "-t",
                    str(end - start), "-an", "-vf", "fps=30,scale=-2:720", "-c:v", "libvpx-vp9", "-b:v", "2M",
                    str(clip)], check=True, timeout=600)
    return clip


class Quiet(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript"}

    def log_message(self, *args):
        pass


def convert(work: Path, name: str, frames: int, rig: str, loop: bool) -> dict:
    from playwright.sync_api import sync_playwright

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(work)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as play:
            # the system browser if there is one: its own throwaway profile, never the one the owner has open
            browser = play.chromium.launch(executable_path=shutil.which("chromium"))
            page = browser.new_page()
            page.goto(f"http://127.0.0.1:{server.server_port}/run.html")
            page.wait_for_function("window.ready === true", timeout=60000)
            result = page.evaluate("([n, f, r, l]) => window.convert(n, f, r, l)", [name, frames, rig, loop])
            browser.close()
            return result
    finally:
        server.shutdown()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--start", type=float, default=0.0)
    parser.add_argument("--end", type=float, help="default: start + 4 seconds")
    parser.add_argument("--name", default="Motion")
    parser.add_argument("--frames", type=int, default=8)
    parser.add_argument("--rig", choices=["r6", "r15"], default="r6")
    parser.add_argument("--loop", action="store_true", help="R15: trim to a seamless cycle (walk, run, idle)")
    args = parser.parse_args()
    end = args.end if args.end is not None else args.start + 4
    if not 0.2 <= end - args.start <= 30:
        raise SystemExit("pick between 0.2 and 30 seconds")
    args.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for f in WEB.glob("*.js"):
            shutil.copy(f, work)
        shutil.copy(WEB / "run.html", work)
        cut(args.source, args.start, end, work)
        result = convert(work, args.name, args.frames, args.rig, args.loop)
    for kind, text in result["files"].items():
        (args.out / f"{args.name}.{kind}").write_text(text)
    (args.out / f"{args.name}.png").write_bytes(base64.b64decode(result["sheet"].split(",", 1)[1]))
    print(json.dumps({k: result[k] for k in ("found", "total", "seconds", "keys")}))


if __name__ == "__main__":
    main()
