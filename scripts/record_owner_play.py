#!/usr/bin/env python3
"""Record the owner playing a reference game, only while the game window is on screen.

Used by playbook/workflows/34-live-play-reference-scout.md. Start it after the owner
says they are in the game; it records the Sober window region with only Sober's sound,
pauses whenever that window's workspace is not visible, cuts a new segment if the
window moves or resizes, and stops after --minutes of recorded play, when the window
closes, or on SIGINT/SIGTERM.
"""
import argparse, json, shutil, signal, subprocess, sys, time
from pathlib import Path

POLL_S = 0.4
GONE_LIMIT_S = 45.0


def hypr(what):
    out = subprocess.run(["hyprctl", what, "-j"], capture_output=True, text=True, timeout=5)
    return json.loads(out.stdout or "[]")


def window_state(cls):
    """Return (region, visible) for the first mapped window of class cls, else None."""
    wins = [w for w in hypr("clients") if w.get("class") == cls and w.get("mapped")]
    if not wins:
        return None
    win = wins[0]
    mons = hypr("monitors")
    shown = {m["activeWorkspace"]["id"] for m in mons}
    shown |= {m["specialWorkspace"]["id"] for m in mons if m.get("specialWorkspace", {}).get("id")}
    visible = win["workspace"]["id"] in shown and not win.get("hidden")
    (x, y), (w, h) = win["at"], win["size"]
    return (f"{w - w % 2}x{h - h % 2}+{x}+{y}", visible)


class Segment:
    def __init__(self, path, region, app, fps):
        cmd = ["gpu-screen-recorder", "-w", "region", "-region", region, "-f", str(fps),
               "-a", f"app:{app}", "-q", "very_high", "-cursor", "yes", "-o", str(path)]
        self.path, self.region, self.paused, self.seconds = path, region, False, 0.0
        self.log = open(path.with_suffix(".log"), "w")
        self.proc = subprocess.Popen(cmd, stdout=self.log, stderr=self.log)

    def set_paused(self, paused):
        if paused != self.paused and self.proc.poll() is None:
            self.proc.send_signal(signal.SIGUSR2)
            self.paused = paused

    def stop(self):
        if self.proc.poll() is None:
            self.proc.send_signal(signal.SIGINT)
            try:
                self.proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.log.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True, help="directory for the segments and manifest")
    ap.add_argument("--window-class", default="org.vinegarhq.Sober")
    ap.add_argument("--app-audio", default="Sober")
    ap.add_argument("--minutes", type=float, default=10.0)
    ap.add_argument("--fps", type=int, default=60)
    args = ap.parse_args()
    for tool in ("gpu-screen-recorder", "hyprctl"):
        if not shutil.which(tool):
            sys.exit(f"missing {tool}")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    stopping = []
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stopping.append(True))

    segments, current, total, gone_since = [], None, 0.0, None
    last = time.monotonic()
    print("waiting for the game window", flush=True)
    while not stopping and total < args.minutes * 60:
        now = time.monotonic()
        if current and not current.paused and current.proc.poll() is None:
            current.seconds += now - last
            total += now - last
        last = now
        state = window_state(args.window_class)
        if state is None:
            if current:
                current.set_paused(True)
                gone_since = gone_since or now
                if now - gone_since > GONE_LIMIT_S:
                    break
        else:
            gone_since = None
            region, visible = state
            if current and (current.region != region or current.proc.poll() is not None):
                if visible:
                    current.stop()
                    current = None
                else:
                    current.set_paused(True)
            if visible and current is None:
                current = Segment(out / f"play-{len(segments):02d}.mp4", region, args.app_audio, args.fps)
                segments.append(current)
                print(f"recording {current.path.name} {region}", flush=True)
            elif current:
                current.set_paused(not visible)
        time.sleep(POLL_S)

    if current:
        current.stop()
    manifest = [{"file": s.path.name, "region": s.region, "seconds": round(s.seconds, 1),
                 "bytes": s.path.stat().st_size if s.path.exists() else 0} for s in segments]
    (out / "manifest.json").write_text(json.dumps({"total_seconds": round(total, 1), "segments": manifest}, indent=1))
    print(f"done: {total:.0f}s in {len(segments)} segment(s) -> {out}", flush=True)
    return 0 if any(m["bytes"] > 0 for m in manifest) else 1


if __name__ == "__main__":
    sys.exit(main())
