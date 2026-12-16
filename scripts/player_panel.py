#!/usr/bin/env python3
"""A panel of simulated Roblox players plays a game in real Studio. See playbook/workflows/24-player-panel.md.

player_panel.py run <game> [--place f.rbxlx] [--personas 01,07] [--turns 30]   one call, does everything
player_panel.py probe [model ...]                                              which models can really see

Each player is a cheap model that only gets the screen and its persona. It never sees code.
The model picks one input per turn; persona_playtest.py performs it in Play Solo.
Live sessions run one after another on the shared Studio seat; debriefs run in parallel.
panel.json in the run folder is the receipt: "complete" only when every requested player really played and gave
feedback; "fixes" are game changes, "failures" are problems with the run itself. Exit code 1 when not complete.
Running an unfinished run again with the same --out plays only the players still missing. Output also goes to
panel.log in the run folder, so a closed terminal or pipe does not stop the run.
The idea of many personas plus a report writer comes from MiroFish; no code is taken from it.
"""

import argparse
import fcntl
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageStat

import persona_playtest as studio
import studio_seat

ROOT = Path(__file__).resolve().parents[1]
PERSONAS = ROOT / "playbook" / "personas"
GAMES = ROOT / "playbook" / "games.json"
RUNS = Path("~/Work/scratch/player-panel").expanduser()
# proposed(claude, 2026-12-14): a model that fails the probe is skipped.
# Free routes only: a paid model is used only when named with --models.
MODELS = (
    "opencode-go/muse-ember-1.1-free",
)
OUTPUTS = {"report": "REPORT.md", "results": "results.json", "sheet": "panel.png", "place": "place.rbxlx"}
PROBE_NUMBER = 4821
PROBE_BUTTON = (0.7875, 0.8111)
# Measured 15 Dec 2026 on a real 844x390 summon screen: muse tapped 6-14 px under a 38 px button (sonnet
# 0-1 px), so its "the button did nothing" reports are unconfirmed.
IMPRECISE_TAPS = ("muse-ember",)
KEYS = {"w", "a", "s", "d", "e", "f", "q", "r", "space", "escape", "tab", "1", "2", "3", "4", "5"}
STUCK_TURNS = 5
# Seconds between an input and the frame the player sees. Without it the frame is the screen as the button
# was released, and players report buttons that did nothing and tap again (measured 14 Dec 2026).
SETTLE_SEC = 1.5
# The game view a player is given, by "is on a phone". Studio opens at whatever size the last job left it (a
# phone capture leaves 844x390), and clicks then land below the buttons (seen 14 Dec 2026).
VIEWS = {False: (1920, 1080), True: (844, 390)}
CHROME = (184, 248)  # Studio around the view with its side panels docked: the first guess, then corrected
BORDER = 3  # the play-mode outline the view is found by is this much larger than the view
SCREEN = (3200, 1900)  # holds a desktop view plus Studio; persona_playtest's own 1920x1080 screen cannot
DEFAULT_PATIENCE = 12
PLAYER_AGENT = {
    "$schema": "https://opencode.ai/config.json",
    "agent": {"player": {
        "mode": "primary",
        "description": "Looks at one screenshot and answers in JSON.",
        "prompt": "You answer with exactly one JSON object and nothing else. You have no tools.",
        "permission": {"*": "deny"},
    }},
}


def extract_json(text: str):
    text = re.sub(r"\x1b\[[0-9;]*m", "", text)
    decoder = json.JSONDecoder()
    for start in (m.start() for m in re.finditer(r"\{", text)):
        try:
            value, _ = decoder.raw_decode(text[start:])
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    return None


def ask_model(model: str, image: Path | None, prompt: str):
    """One stateless call through OpenCode from an empty folder, so no project context or tools leak in."""
    with tempfile.TemporaryDirectory(prefix="player-") as tmp:
        (Path(tmp) / "opencode.json").write_text(json.dumps(PLAYER_AGENT))
        cmd = ["opencode", "run", "--standalone", "--archived", "--agent", "player", "-m", model]
        if image:
            shutil.copy(image, Path(tmp) / "screen.png")
            cmd += ["-f", "screen.png"]
        try:
            done = subprocess.run(cmd + [prompt], cwd=tmp, capture_output=True, text=True,
                                  stdin=subprocess.DEVNULL, timeout=150)
        except subprocess.TimeoutExpired:
            return None
    return extract_json(done.stdout) if done.returncode == 0 else None  # an error body is not an answer


def probe_image(path: Path) -> Path:
    im = Image.new("RGB", (800, 450), (30, 36, 52))
    d = ImageDraw.Draw(im)
    d.rectangle((520, 330, 740, 400), fill=(40, 190, 90))
    d.text((565, 348), "SUMMON", font=studio._load_font(30), fill="white")
    d.rectangle((40, 40, 300, 100), fill=(70, 70, 90))
    d.text((60, 58), f"GEMS {PROBE_NUMBER}", font=studio._load_font(18), fill="white")
    im.save(path)
    return path


def can_see(model: str, ask=ask_model) -> bool:
    with tempfile.TemporaryDirectory() as tmp:
        r = ask(model, probe_image(Path(tmp) / "probe.png"),
                'Reply with ONLY one JSON object: {"gems": <number after GEMS>, '
                '"button_x": <centre of the green button, 0..1 of width>, "button_y": <0..1 of height>}')
    try:
        return (int(r["gems"]) == PROBE_NUMBER and abs(float(r["button_x"]) - PROBE_BUTTON[0]) < 0.08
                and abs(float(r["button_y"]) - PROBE_BUTTON[1]) < 0.08)
    except (TypeError, KeyError, ValueError):
        return False


def pick_model(pool, ask=ask_model):
    failed = []
    for model in pool:
        if can_see(model, ask):
            return model, failed
        failed.append(model)
    raise SystemExit(f"no model in the pool can read the probe screen: {failed}")


def loopback_models(models) -> list:
    """The models served by this machine, going by the baseURL of OpenCode's providers (nothing else is read).
    lmstudio and ollama are local without being listed. A provider set up any other way cannot be told apart."""
    local = {"lmstudio", "ollama"}
    folder = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "opencode"
    text_or = r'("(?:\\.|[^"\\])*")|'  # keep strings, so the // in a URL is not taken for a comment
    for name in ("config.json", "opencode.json", "opencode.jsonc"):
        try:
            text = (folder / name).read_text(encoding="utf-8")
            for pattern in (r"//[^\n]*|/\*.*?\*/", r",(?=\s*[}\]])"):
                text = re.sub(text_or + pattern, lambda m: m[1] or "", text, flags=re.S)
            for provider, settings in json.loads(text).get("provider", {}).items():
                url = str((settings.get("options") or {}).get("baseURL") or "")
                host = urllib.parse.urlparse(url).hostname or ""
                if host in ("localhost", "::1", "0.0.0.0") or host.startswith("127."):
                    local.add(provider)
                elif host:
                    local.discard(provider)
        except (OSError, ValueError, AttributeError):
            continue
    return [model for model in models if model.split("/")[0] in local]


def factory_built(key: str, game: dict, place: Path) -> bool:
    """The factory's build record names this very file, and the inputs are still the ones it was built from."""
    import factory

    record = factory.receipt(factory.HOME / "builds" / f"{key}.json")
    try:
        return (record.get("sha256") == sha256(place) and record.get("source_sha256")
                == factory.source_id(factory.game_dir(game), game, factory.load_manifest()))
    except (OSError, ValueError):
        return False


def earlier_result(run: Path, name: str, build: str, model: str, turns: int) -> Path | None:
    """This player's finished session in an unfinished earlier run of the same build, model and turn limit."""
    for folder in sorted(run.glob("previous-*"), reverse=True):  # newest first
        try:
            receipt = json.loads((folder / "panel.json").read_text())
            if receipt.get("complete") is True:
                return None  # a finished run asked for again is a fresh replay
            r = json.loads((folder / name / "result.json").read_text())
            # A receipt from before max_turns: a player who stayed played exactly the limit.
            limit = receipt.get("max_turns", r["turns"] if r["outcome"] == "stayed" else turns)
            if (r["build_sha256"] == build and r["model"] == model and r["run_id"] == receipt["run_id"]
                    and r["outcome"] in ("left", "stayed") and r["log"] and not r["dry_run"] and limit == turns):
                return folder / name
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    return None


def load_persona(path: Path) -> dict:
    meta = studio.parse_persona_meta(path)
    body = path.read_text(encoding="utf-8").split("\n---", 1)[-1]
    body = re.split(r"\n## (?:Blind Cold-Play Rules|Output Rubric)", body)[0]
    return {
        "id": meta["persona_id"],
        "title": meta["title"],
        "age": meta.get("age", "?"),
        "patience": int(meta.get("patience_turns") or DEFAULT_PATIENCE),
        "phone": meta.get("device") == "phone",
        "text": body.strip()[:2600],
    }


def clean_action(action, phone: bool) -> dict:
    """Only ordinary player inputs get through: no Studio keys (F5/F8), no long holds."""
    action = action if isinstance(action, dict) else {}
    num = lambda v, lo, hi: max(lo, min(hi, float(v)))  # noqa: E731
    try:
        if action.get("click"):
            x, y = action["click"]
            return {"click": [num(x, 0, 1), num(y, 0, 1)]}
        if str(action.get("move", "")).lower() in {"w", "a", "s", "d"}:
            return {"move": action["move"].lower(), "sec": num(action.get("sec", 1), 0.2, 4)}
        if str(action.get("tap", "")).lower() == "e" and not phone:
            return {"hold_key": "e", "sec": 1.2}  # many Roblox prompts need E held, a quick tap does nothing
        if str(action.get("tap", "")).lower() in KEYS and not phone:
            return {"tap": action["tap"].lower()}
        if action.get("look_drag"):
            dx, dy = action["look_drag"]
            return {"look_drag": [int(num(dx, -600, 600)), int(num(dy, -300, 300))]}
        if action.get("jump"):
            return {"jump": True}
        if action.get("wait"):
            return {"wait": num(action["wait"], 0.5, 8)}
    except (TypeError, ValueError):
        pass
    return {"wait": 2.0}


def thumb(frame: Path) -> Image.Image:
    with Image.open(frame) as im:
        return im.convert("L").resize((96, 54))


def same_screen(a: Image.Image, b: Image.Image) -> bool:
    return ImageStat.Stat(ImageChops.difference(a, b)).mean[0] < 2.0


def screen_for_model(frame: Path, phone: bool) -> Path:
    """Shrink what the model sees; a phone player gets phone-sized pixels, so small text is hard to read."""
    out = frame.with_name("_screen.png")
    with Image.open(frame) as im:
        im = im.convert("RGB")
        im.thumbnail((844, 844) if phone else (1280, 1280))
        im.save(out)
    return out


def turn_prompt(p: dict, goal: str, history: list, memory: str) -> str:
    controls = ('{"click":[x,y]} (0..1 of the screen) | {"move":"w|a|s|d","sec":1.5} | {"jump":true} | '
                '{"look_drag":[dx,dy]} | {"wait":2}' + ("" if p["phone"] else ' | {"tap":"e"}'))
    return (
        f"You are playing a Roblox game as this player. Stay in character. Write every answer in English.\n{p['text']}\n\n"
        + ("You are on a phone: you only tap, walk and look. No keyboard shortcuts.\n" if p["phone"] else "")
        + f"What you were told before joining: {goal}\nYour own memory: {memory or 'nothing yet'}\n"
        f"Your last moves: {history[-6:] or 'none, you just joined'}\n\n"
        "The attached screenshot is your screen right now. Choose ONE input. Judge only what you can see. Aim at the center of the colored button, not its lower edge. If a tap misses, check the pointer against the target and adjust.\n"
        'JSON: {"see": "<what is on screen, short>", "feel": "<bored|confused|curious|excited|annoyed>", '
        f'"action": {controls}, '
        '"reward": <true only if something good just happened to you: new item, currency up, level, win>, '
        '"money": "<price or paywall you see now, else empty>", '
        '"memory": "<one line to remember>", "quit": <true if you would leave the game now>, '
        '"quit_why": "<reason or empty>"}'
    )


def game_states(place: Path, since: float) -> tuple[list[str], int]:
    """(the states our Studio's log went through, how many Studios opened since we started)."""
    # a log's name carries the time that Studio started, e.g. 0.750_20261214T184046Z_Studio_E77A6_last.log
    start = dt.datetime.fromtimestamp(since, dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    logs = [p for p in studio.ROBLOX_LOGS.glob("*_Studio_*last.log")
            if (m := re.search(r"\d{8}T\d{6}Z", p.name)) and m.group() >= start]
    ours = re.compile(re.escape(place.parent.name) + r"[\\/]+" + re.escape(place.name))
    states, fresh = [], 0
    for log in logs:
        text = log.read_text(errors="replace")
        fresh += 1
        if ours.search(text):
            states = re.findall(r"Setting StudioGameStateType to StudioGameStateType_(\w+)", text)
    return states, fresh


# Where a game's own scripts live in a running place; plugin and command-bar errors are not the game's.
GAME_ROOTS = ("ServerScriptService.", "ServerStorage.", "ReplicatedStorage.", "ReplicatedFirst.", "StarterPlayer.",
              "StarterGui.", "StarterPack.", "Workspace.", "Players.")
# A local unpublished build cannot reach these services; the published game can.
STUDIO_ONLY = re.compile(r"publish this (place|experience)|StudioAccessToApisNotAllowed|API access is not enabled")


def script_errors(place: Path, since: float) -> list:
    """Errors the game's scripts raised in our Studio since then, from Studio's own log, each once."""
    start = dt.datetime.fromtimestamp(since, dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    ours = re.compile(re.escape(place.parent.name) + r"[\\/]+" + re.escape(place.name))
    found = []
    for log in sorted(studio.ROBLOX_LOGS.glob("*_Studio_*last.log")):
        stamp = re.search(r"\d{8}T\d{6}Z", log.name)
        if not stamp or stamp.group() < start:
            continue
        text = log.read_text(errors="replace")
        if not ours.search(text):
            continue
        lines = text.splitlines()
        for n, row in enumerate(lines):
            if not (raised := re.search(r"\[FLog::CreatorError\] Error: (.+)", row)):
                continue
            frames = "\n".join(lines[n + 1:n + 8]).split("[FLog::CreatorError]")[0].split("Stack End")[0]
            # a script that does not compile has no stack, only its path in the message
            where = (re.search(r"Script '([^']+)', Line (\d+)", frames)
                     or re.match(r"([^:]+):(\d+): ", raised[1]))  # script names may hold spaces
            if where and where[1].startswith(GAME_ROOTS) and not STUDIO_ONLY.search(raised[1]):
                message = re.sub(r"^[^:]+:\d+: ", "", raised[1].strip())
                entry = f"{where[1]}:{where[2]}: {message}"[:240]
                if entry not in found:
                    found.append(entry)
    return found[:12]


def wait_state(place: Path, since: float, state: str, seconds: float) -> bool:
    end = time.time() + seconds
    while time.time() < end:
        if game_states(place, since)[0][-1:] == [state]:
            return True
        time.sleep(2)
    return False


def screen_size(display_num: str) -> tuple[int, int]:
    from Xlib import display

    d = display.Display(display_num)
    try:
        return d.screen().width_in_pixels, d.screen().height_in_pixels
    finally:
        d.close()


def ensure_screen(out: Path, view: tuple[int, int], display_num: str = studio.DEFAULT_DISPLAY) -> None:
    """A virtual screen big enough for this player's view. One started here is this session's to stop."""
    mine = out / "run" / "xvfb.pid"
    mine.parent.mkdir(parents=True, exist_ok=True)
    mine.unlink(missing_ok=True)
    if not studio._xvfb_running(display_num):
        proc = subprocess.Popen(["Xvfb", display_num, "-screen", "0", f"{SCREEN[0]}x{SCREEN[1]}x24", "-ac"],
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                start_new_session=True)
        mine.write_text(f"{proc.pid}\n")
        end = time.time() + 10
        while not studio._xvfb_running(display_num) and time.time() < end:
            time.sleep(0.1)
        return
    width, height = screen_size(display_num)
    if width < view[0] + CHROME[0] or height < view[1] + CHROME[1]:
        raise RuntimeError(f"the screen on {display_num} is {width}x{height}, too small for a {view[0]}x{view[1]} "
                           "game view; whoever started it has to stop it")


def stop_screen(out: Path) -> None:
    mine = out / "run" / "xvfb.pid"
    if mine.is_file():
        try:
            os.kill(int(mine.read_text()), signal.SIGTERM)
        except (OSError, ValueError):
            pass
        mine.unlink()


def resize_studio(display_num: str, width: int = 0, height: int = 0, *, by: tuple[int, int] | None = None) -> None:
    """Size our Studio window (or change it `by`). Through the window manager, or Wine does not lay it out."""
    from Xlib import X, display, protocol

    d = display.Display(display_num)
    try:
        window = studio._find_studio_window(d)
        if window is None:
            raise RuntimeError("there is no Studio window to size")
        if by:
            now = window.get_geometry()
            width, height = now.width + by[0], now.height + by[1]
        maximized = (d.intern_atom("_NET_WM_STATE_MAXIMIZED_VERT"), d.intern_atom("_NET_WM_STATE_MAXIMIZED_HORZ"))
        unmaximize = protocol.event.ClientMessage(window=window, client_type=d.intern_atom("_NET_WM_STATE"),
                                                  data=(32, [0, *maximized, 2, 0]))
        d.screen().root.send_event(unmaximize, event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)
        d.sync()
        time.sleep(0.5)
        window.configure(x=0, y=0, width=width, height=height)
        d.sync()
        time.sleep(2.0)
    finally:
        d.close()


def fit_view(measure, grow, view: tuple[int, int], tries: int = 6) -> list[int]:
    """Grow or shrink until the game view is `view`. Returns its box on screen; raises when it will not take."""
    seen = []
    for _ in range(tries):
        box = measure()
        if box[:2] == [0, 0]:  # the outline was not found
            seen.append("no game view")
            time.sleep(2)
            continue
        got = (box[2] - box[0] - BORDER, box[3] - box[1] - BORDER)
        if got == view:
            return box
        seen.append(f"{got[0]}x{got[1]}")
        grow(view[0] - got[0], view[1] - got[1])
    raise RuntimeError(f"Studio would not take a {view[0]}x{view[1]} game view (saw {', '.join(seen)})")


def start_play(place: Path, out: Path, phone: bool) -> None:
    """cmd_start presses F5 before the place has loaded. Wait for it, press again, and prove Play is running.

    Studio's own log is the proof. The Studio MCP is not used: starting it can open a second, blank Studio.
    """
    session = studio._load_session(out)
    since = session["started_ts"] - 5
    view = VIEWS[phone]
    guess = (view[0] + CHROME[0], view[1] + CHROME[1])
    if not wait_state(place, since, "PlayClient", 5):
        wait_state(place, since, "Edit", 90)
        time.sleep(3)
        resize_studio(session["display"], *guess)  # before Play, so the game starts at the player's size
        # A first-run pop-up ("Lighting Technology Migration") or a plugin widget can swallow F5 (seen 2026-12-15).
        studio.cmd_act(out, tap="escape", wait=0.5)
        studio.cmd_act(out, click=(0.5, 0.5), wait=0.5)
        studio.cmd_act(out, tap="f5", wait=2.0)
        if not wait_state(place, since, "PlayClient", 60):
            raise RuntimeError("Play Solo did not start")
    else:
        resize_studio(session["display"], *guess)
    time.sleep(10)  # let the game's own loading screen finish
    session = studio._load_session(out)
    probe = out / "frames" / "_probe.png"

    def measure():
        studio._capture_x11_frame(session["display"], probe, None)
        box = studio._detect_viewport_box(probe)
        probe.unlink()
        return box

    x, y, right, bottom = fit_view(measure, lambda dw, dh: resize_studio(session["display"], by=(dw, dh)), view)
    # Exclude Studio's blue outline from both the images and the normalized click coordinates.
    session["viewport_box"] = [x + 2, y + 2, right - 1, bottom - 1]
    session["step_count"] = 1
    studio._save_session(out, session)
    (out / "actions.jsonl").unlink(missing_ok=True)
    studio._capture_x11_frame(session["display"], out / "frames" / "step_000.png", session["viewport_box"])


def left_the_game(place: Path, out: Path) -> str:
    """Why this is no longer a fair session, or empty. A player only counts while the game is on screen."""
    states, studios = game_states(place, studio._load_session(out)["started_ts"] - 5)
    if studios > 1:
        return "another Studio opened on the screen during the run"
    return "" if states[-1:] == ["PlayClient"] else "Play stopped during the run"


def close_windows(instances: list[str]) -> bool:
    """Close these Studio windows the way studio_seat does. Vinegar runs one copy, so a window can also hold a
    Studio someone opened meanwhile: that one is left open. True when all of them were closed."""
    windows = dict(studio_seat.vinegar_instances())
    held = [i for i in instances if studio_seat.holds_another_studio(windows.get(i, []))]
    for instance in held:
        print(f"player_panel: leaving window {instance} open: it holds a Studio this session did not launch",
              file=sys.stderr, flush=True)
    if rest := [i for i in instances if i not in held]:  # close_studio([]) would stop every Studio
        studio_seat.close_studio(rest)
    return not held


def close_started(before: set[str]) -> bool:
    """For a start that failed before it recorded its window: close what appeared since `before`."""
    mark = os.environ.get(studio_seat.JOB_MARK)
    return close_windows([i for i, pids in studio_seat.vinegar_instances()
                          if i not in before and (not mark or studio_seat.opened_by_a_job(pids, mark))])


def close_studio(out: Path) -> None:
    """Stop only what this session started, the way studio_seat does it, so the Roblox sign-in survives."""
    session = studio._load_session(out)
    # persona_playtest records an already running display as ours; other jobs share it, so leave it.
    session["pids"] = {k: v for k, v in (session.get("pids") or {}).items()
                       if k not in ("xvfb", "xfwm4") or (out / "run" / f"{k}.pid").is_file()}
    studio._save_session(out, session)
    if session.get("vinegar_instance") and not close_windows([session["vinegar_instance"]]):
        return  # cmd_stop would close whatever Studio it finds and the screen under it
    studio.cmd_stop(out)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path: Path, data: dict) -> None:
    """Whole or not at all, so nothing reads half a file."""
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as tmp:
        tmp.write(json.dumps(data, indent=1) + "\n")
    Path(tmp.name).replace(path)


def retire(run: Path, *patterns: str) -> None:
    """Set an earlier run's outputs aside (not deleted), so they can never pass as this run's."""
    for f in [f for pattern in patterns for f in run.glob(pattern)]:
        f.replace(f.with_name(f"{f.name}.{time.time_ns()}.old"))


def play_session(place: Path, persona: Path, out: Path, model: str, *, goal: str, max_turns: int,
                 ask=ask_model, dry_run: bool = False) -> dict:
    p = load_persona(persona)
    build = sha256(place)
    turns = []

    def broken(error: BaseException) -> None:
        """Recorded, so the report says this player did not play and why."""
        out.mkdir(parents=True, exist_ok=True)
        write_json(out / "result.json", {
            "persona": p["id"], "title": p["title"], "phone": p["phone"], "model": model, "build_sha256": build,
            "outcome": "broken", "why": str(error)[:200] or type(error).__name__, "log": turns})

    (out / "result.json").unlink(missing_ok=True)  # an earlier try's
    if dry_run:
        studio.cmd_start(place, persona, out, dry_run=True)
    else:
        out.mkdir(parents=True, exist_ok=True)
        (out / "session.json").unlink(missing_ok=True)  # an earlier try's, never this one's to close
        before = {instance for instance, _ in studio_seat.vinegar_instances()}
        try:
            ensure_screen(out, VIEWS[p["phone"]])
            studio.cmd_start(place, persona, out)
            start_play(place, out, p["phone"])
        except BaseException as error:
            broken(error)
            if (out / "session.json").is_file():
                close_studio(out)  # which stops the screen too, unless a window has to stay on it
            elif close_started(before):  # Studio first: it saves its sign-in, and dies with its screen
                stop_screen(out)
            raise
    history, memory = [], ""
    outcome, why, silent, since_reward, still = "stayed", "", 0, 0, 0
    frame = out / "frames" / "step_000.png"
    started = time.time()
    try:
        try:
            while len(turns) < max_turns:
                turn = len(turns) + 1
                reply = ask(model, screen_for_model(frame, p["phone"]), turn_prompt(p, goal, history, memory))
                if not reply or not isinstance(reply.get("action"), dict) or not reply["action"]:  # not a turn: nothing was decided
                    silent += 1
                    if silent >= 3:
                        outcome, why = "broken", "the model stopped answering"
                        break
                    continue
                silent = 0
                action = clean_action(reply.get("action"), p["phone"])
                before = thumb(frame)
                frame = Path(studio.cmd_act(out, dry_run=dry_run, **{"wait": SETTLE_SEC, **action})["frame_path"])
                if not dry_run and (broke := left_the_game(place, out)):
                    outcome, why = "broken", broke
                    break
                unchanged = same_screen(before, thumb(frame))
                still = still + 1 if unchanged else 0
                reward = reply.get("reward") is True
                since_reward = 0 if reward else since_reward + 1
                memory = str(reply.get("memory") or memory)[:200]
                row = {"turn": turn, "see": str(reply.get("see", ""))[:160], "feel": str(reply.get("feel", ""))[:20],
                       "action": action, "reward": reward, "money": str(reply.get("money") or "")[:100],
                       "stuck": still >= STUCK_TURNS, "frame": str(frame.relative_to(out)),
                       "seconds": round(time.time() - started)}
                turns.append(row)
                history.append(f"{row['feel']}: {row['see'][:60]} then {json.dumps(action)}")
                if "save changes" in row["see"].lower():
                    outcome, why = "broken", "something else tried to close Studio during the run"
                    break
                if reply.get("quit") is True:
                    outcome, why = "left", str(reply.get("quit_why") or "quit")[:200]
                    break
                # proposed(claude, 2026-12-14): this player type leaves after `patience` turns with nothing good.
                if since_reward >= p["patience"]:
                    outcome, why = "left", f"nothing good for {p['patience']} turns"
                    break
        finally:
            studio.cmd_stop(out, dry_run=dry_run) if dry_run else close_studio(out)
    except BaseException as error:
        broken(error)
        raise
    if outcome == "stayed" and not turns:
        outcome, why = "broken", "no turn was played"
    result = {
        "persona": p["id"], "title": p["title"], "age": p["age"], "phone": p["phone"], "model": model,
        "outcome": outcome, "why": why, "turns": len(turns), "seconds": round(time.time() - started),
        "build_sha256": build, "dry_run": dry_run, "run_id": os.environ.get("OPENRO_PANEL_RUN"),
        "first_reward_turn": next((t["turn"] for t in turns if t["reward"]), None),
        "stuck_turns": sum(t["stuck"] for t in turns), "log": turns,
        "script_errors": script_errors(place, started - 120),
    }
    write_json(out / "result.json", result)
    return result


def valid_debrief(d) -> bool:
    return (isinstance(d, dict) and isinstance(d.get("would_return"), bool) and isinstance(d.get("issues"), list)
            and all(isinstance(i, dict) and str(i.get("text") or "").strip() for i in d["issues"]))


def valid_fixes(d) -> list:
    fixes = d.get("fixes") if isinstance(d, dict) else None
    return [{"fix": str(f["fix"]), "why": str(f.get("why") or ""),
             "severity": f.get("severity") if f.get("severity") in ("blocker", "major", "polish") else "major",
             "players": f["players"] if isinstance(f.get("players"), list) else []}
            for f in (fixes if isinstance(fixes, list) else []) if isinstance(f, dict) and str(f.get("fix") or "").strip()]


def answered(call, valid, tries: int = 2):
    """A free model sometimes drops an answer: ask again once, then give up. None means no usable answer."""
    for _ in range(tries):
        try:
            answer = call()
        except Exception as error:  # noqa: BLE001 - reported as missing feedback, never as a clean answer
            print(f"player_panel: model call failed: {error}", file=sys.stderr)
            continue
        if valid(answer):
            return answer
    return None


def debrief(result: dict, model: str, ask=ask_model) -> dict:
    log = [f"{t['turn']}. saw {t['see'][:80]}; did {json.dumps(t['action'])}; {t['feel']}"
           + ("; REWARD" if t["reward"] else "") + (f"; price: {t['money']}" if t["money"] else "")
           + ("; SCREEN NOT CHANGING" if t["stuck"] else "") for t in result["log"]]
    r = answered(lambda: ask(model, None, (
        f"DEBRIEF. Observations precede that turn’s input. Distinguish missed taps from broken controls. Never infer Robux from an unlabeled price. You played a Roblox game as {result['title']} (age {result['age']}). "
        f"Session ended: {result['outcome']} ({result['why'] or 'time up'}). Your log:\n" + "\n".join(log)
        + '\nJSON: {"would_return": <bool>, "would_spend": "<what and why, or no and why not>", '
        '"why": "<one plain sentence>", "issues": [{"severity": "blocker|major|polish", '
        '"text": "<what stopped or bored you>", "turn": <turn number from the log>}]} (at most 4 issues)'
    )), valid_debrief)
    return r or {"would_return": None, "would_spend": "unknown", "why": "no debrief", "issues": []}


def contact_sheet(run: Path, results: list) -> None:
    """One row per player: joined, the turns they complained about, and where they ended."""
    w, h, label = 384, 216, 34
    sheet = Image.new("RGB", (w * 4, (h + label) * len(results)), (18, 22, 30))
    d = ImageDraw.Draw(sheet)
    font = studio._load_font(16, bold=True)
    for row, r in enumerate(results):
        log = r["log"]
        turns = [i.get("turn") for i in r["debrief"].get("issues", [])]
        picks = [("joined", "frames/step_000.png")]
        picks += [(f"turn {t['turn']}: {t['feel']}", t["frame"]) for t in log if t["turn"] in turns][:2]
        if log:
            picks.append((f"end, turn {log[-1]['turn']}", log[-1]["frame"]))
        y = row * (h + label)
        for col, (caption, rel) in enumerate(picks[:4]):
            fp = run / r["persona"] / rel
            if fp.is_file():
                with Image.open(fp) as im:
                    sheet.paste(im.convert("RGB").resize((w, h)), (col * w, y + label))
            d.text((col * w + 8, y + 8), (f"{r['title']} | " if col == 0 else "") + caption, font=font, fill="white")
    sheet.save(run / "panel.png")


def build_report(run: Path, model: str, ask=ask_model) -> Path:
    """Write REPORT.md, results.json and panel.png for a run folder, and the panel.json receipt beside them."""
    receipt_file = run / "panel.json"
    old = json.loads(receipt_file.read_text()) if receipt_file.is_file() else {}
    # proposed(claude, 2026-12-15): never rewrite a folder no panel made.
    if not receipt_file.is_file() and (not any(run.glob("*/result.json"))
                                       or any((run / n).exists() for n in ("REPORT.md", "results.json", "panel.png"))):
        raise SystemExit(f"{run} is not a panel run folder; nothing was changed")
    requested = old.get("requested") or sorted(f.parent.name for f in run.glob("*/result.json"))
    build = old.get("build_sha256")
    failures, results, broken = [], [], []

    def failed(persona, stage, why):
        failures.append({"persona": persona, "stage": stage, "why": why})

    if build and (not old.get("run_id") or not old.get("requested") or len(set(requested)) != len(requested)):
        failed(None, "receipt", "missing run identity or incomplete player list")
    if not build:  # stays so on every later rebuild of a folder no run wrote a receipt for
        failed(None, "receipt", "no panel.json from a run, so who was asked to play is unknown")
    elif not (run / "place.rbxlx").is_file() or sha256(run / "place.rbxlx") != build:
        failed(None, "build", "place.rbxlx changed after the run started")
    names = {}
    for name in requested:
        if not isinstance(name, str) or not re.fullmatch(r"[\w-]+", name):
            failed(None, "receipt", "invalid persona name")
            continue
        try:
            r = json.loads((run / name / "result.json").read_text())
        except (OSError, ValueError):
            r = None
        code = old.get("exit_codes", {}).get(name)
        if not isinstance(r, dict):
            why = "no result from this run" + (f" (exit {code})" if code else "")
        elif build and r.get("build_sha256") != build:
            why = "its result is from a different build"
        elif r.get("outcome") == "broken":
            why = r.get("why") or "the session broke"
        elif build and (type(code) is not int or code != 0):
            why = f"its session exited with {code}" if code is not None else "no recorded session exit"
        elif build and (r.get("persona") != name or r.get("dry_run") or r.get("run_id") != old.get("run_id")):
            why = "wrong player, simulated input or stale session"
        elif r.get("outcome") not in ("left", "stayed") or not r.get("log"):
            why = "no turn was played"
        else:
            names[r["persona"]] = name
            results.append(r)
            continue
        title = r.get("title", name) if isinstance(r, dict) else name
        broken.append(f"{title}: {why}")
        failed(name, "session", why)

    receipt = {
        "schema": 1, "run_id": old.get("run_id"), "game": old.get("game"), "build_sha256": build, "complete": False, "requested": requested,
        "completed": [], "model": old.get("model"), "fixes": [], "failures": failures,
        "exit_codes": old.get("exit_codes", {}), "outputs": dict.fromkeys(OUTPUTS),
        **({"max_turns": old["max_turns"]} if "max_turns" in old else {}),
    }
    if not results:
        retire(run, "REPORT.md", "results.json", "panel.png")
        receipt["outputs"]["place"] = "place.rbxlx" if (run / "place.rbxlx").is_file() else None
        write_json(receipt_file, receipt)
        raise SystemExit(f"no player finished a real session, so there is no report. {broken}")
    with ThreadPoolExecutor(max_workers=4) as pool:
        for r, answer in zip(results, pool.map(lambda r: debrief(r, r["model"], ask), results)):
            r["debrief"] = answer
    silent = [r for r in results if not valid_debrief(r["debrief"])]
    for r in silent:
        failed(names[r["persona"]], "debrief", "no usable debrief")
    heard = [r for r in results if valid_debrief(r["debrief"])]
    receipt["completed"] = [names[r["persona"]] for r in heard]
    complaints = [{**i, "player": r["persona"]} for r in heard for i in r["debrief"]["issues"]]
    weak_aim = any(tag in str(r.get("model")) for r in results for tag in IMPRECISE_TAPS)
    fixes, unmerged = [], False
    if complaints:
        caution = ("This player model often misses small buttons: treat complaints that a button did nothing "
                   "as probably missed taps, list them last and call them unconfirmed. ") if weak_aim else ""
        fixes = valid_fixes(answered(lambda: ask(model, None, (
            "MERGE these playtest complaints into at most 6 fixes, the one that loses the most players first. "
            f"{caution}Complaints: {json.dumps(complaints)}\n"
            'JSON: {"fixes": [{"fix": "<what to change>", "why": "<what players hit>", "players": ["<id>"], '
            '"severity": "<blocker: cannot continue | major: would make them leave | polish>"}]}'
        )), valid_fixes))
        if not fixes:
            unmerged = True
            failed(None, "merge", "the complaints could not be merged into fixes")
    raised = list(dict.fromkeys(e for r in results for e in r.get("script_errors", [])))
    fixes = [{"fix": f"Fix the script error: {e}", "why": "raised by the game while players played", "severity": "major",
              "players": [r["persona"] for r in results if e in r.get("script_errors", [])]} for e in raised[:3]] + fixes
    missing = [f"no debrief from {r['title']}" for r in silent]
    missing += ["the complaints were not merged, so read them in results.json"] if unmerged else []
    stayed = sum(r["outcome"] == "stayed" for r in results)
    back = sum(r["debrief"].get("would_return") is True for r in heard)
    lines = [
        f"# Player panel, {dt.date.today()}",
        "",
        "**All stay, return and spend answers are modeled by AI players, not measured from real players.**",
        "Time is counted in turns (one decision each); seconds include the model thinking.",
        "",
        *(["This player model often misses small buttons, so reports of a button doing nothing are unconfirmed "
           "(for tap checks use --models claude-agent/sonnet).", ""] if weak_aim else []),
        f"Stayed to the end: {stayed} of {len(results)}. Would come back tomorrow: {back} of {len(heard)}.",
        "",
        *([f"Did not count (the session broke, run them again): {'; '.join(broken)}", ""] if broken else []),
        *([f"Feedback missing (run problem, not a game fix): {'; '.join(missing)}.", ""] if missing else []),
        *(["## Errors from the game's scripts during play", "", *[f"- {e}" for e in raised], ""] if raised else []),
        "## Fix these, in order",
        *[f"{n}. **{f['fix']}**: {f['why']} ({', '.join(map(str, f['players']))})" for n, f in enumerate(fixes, 1)],
        "",
        "## Each player",
        "| Player | Ended | First reward (turn) | Stuck turns | Back tomorrow | Spend | Model |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in results:
        cell = lambda v: str(v).replace("|", "/").replace("\n", " ")  # noqa: E731
        lines.append("| " + " | ".join(map(cell, [
            r["title"], f"{r['outcome']} at turn {r['turns']} {r['why']}", r["first_reward_turn"] or "never",
            r["stuck_turns"], r["debrief"].get("would_return"), r["debrief"].get("would_spend"), r["model"],
        ])) + " |")
    lines += ["", "![What each player saw](panel.png)", ""]
    contact_sheet(run, results)
    (run / "REPORT.md").write_text("\n".join(lines))
    (run / "results.json").write_text(json.dumps({"fixes": fixes, "players": results}, indent=1))
    receipt.update(complete=not failures and receipt["completed"] == requested, fixes=fixes,
                   outputs={k: v if (run / v).is_file() else None for k, v in OUTPUTS.items()})
    receipt["digests"] = {v: sha256(run / v) for v in OUTPUTS.values() if (run / v).is_file()}
    write_json(receipt_file, receipt)
    return run / "REPORT.md"


def run_panel(args) -> None:
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", args.game):
        raise SystemExit("invalid game slug")
    run = Path(args.out).expanduser() if args.out else RUNS / f"{args.game}-{dt.datetime.now():%Y%m%d-%H%M%S-%f}"
    # proposed(claude, 2026-12-15): never retire or overwrite files this panel did not write.
    run.parent.mkdir(parents=True, exist_ok=True)
    with (run.parent / f".{run.name}.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("this panel output folder is in use")
        if run.is_symlink() or run.exists() and not run.is_dir():
            raise SystemExit("choose a dedicated panel output directory")
        if run.exists() and any(not p.name.startswith("previous-") and p.name != "panel.log" for p in run.iterdir()):
            # Never glob and retire unrelated reports or a game's original place.
            try:
                prior = json.loads((run / "panel.json").read_text())
            except (OSError, ValueError):
                raise SystemExit("choose an empty folder or this game's previous panel folder")
            if (not isinstance(prior, dict) or prior.get("game") != args.game or prior.get("schema") != 1
                    or not isinstance(prior.get("requested"), list) or not prior["requested"]):
                raise SystemExit("not this game's previous panel folder")
            archive = run / f"previous-{time.time_ns()}"
            archive.mkdir()
            known = {p.stem for p in PERSONAS.glob("*.md")}
            for name in ["panel.json", *OUTPUTS.values(), *(n for n in prior["requested"] if n in known)]:
                path = run / name
                if path.exists() or path.is_symlink():
                    path.rename(archive / name)
        run_locked(args, run)


def run_locked(args, run):
    import factory

    game = json.loads(GAMES.read_text()).get(args.game, {})
    panel = game.get("panel", {})
    place = Path(args.place).expanduser() if args.place else Path(game.get("dir", "")).expanduser() / game.get("out", "")
    if not place.is_file():
        raise SystemExit(f"no built place at {place}; pass --place <file.rbxlx>")
    wanted = args.personas.split(",") if args.personas else panel.get("personas", ["01", "07", "08"])
    found = [sorted(PERSONAS.glob(f"{w}*.md")) if re.fullmatch(r"[\w-]+", w) else [] for w in wanted]
    if not wanted or any(len(f) != 1 for f in found):
        raise SystemExit(f"unknown persona in {wanted}; see {PERSONAS}")
    files = list(dict.fromkeys(f[0] for f in found))
    if args.turns < 1:
        raise SystemExit("--turns must be at least 1")
    # proposed(claude, 2026-12-14): playing an old build finds old bugs.
    if game.get("dir"):
        head = subprocess.run(["git", "log", "-1", "--format=%ct"], cwd=Path(game["dir"]).expanduser(),
                              capture_output=True, text=True).stdout.strip()
        if (head and place.stat().st_mtime < int(head) and not args.old_build
                and not factory_built(args.game, game, place)):
            raise SystemExit(f"{place} is older than the game's last commit; build again, or pass --old-build")
    models = args.models.split(",") if args.models else MODELS
    # proposed(claude, 2026-12-15): seat 2's box has no loopback, so such a model passes the probe, then fails.
    if game.get("seat") == 2 and (local := loopback_models(models)):
        raise SystemExit(f"{', '.join(local)}: this model runs on this machine and Studio seat 2 has no loopback "
                         "network, so its players could not reach it. Name another with --models.")
    run.mkdir(parents=True, exist_ok=True)
    if any((run / f.stem).exists() or (run / f.stem).is_symlink() for f in files):
        raise SystemExit("use a fresh panel folder; player folders must not already exist")
    copy = run / "place.rbxlx"  # a copy, so the game folder is never touched
    with place.open("rb") as source, copy.open("xb") as dest:
        shutil.copyfileobj(source, dest)
    receipt = {
        "schema": 1, "run_id": os.urandom(16).hex(), "game": args.game, "build_sha256": sha256(copy), "complete": False,
        "requested": [f.stem for f in files], "completed": [], "model": None, "fixes": [],
        "failures": [{"persona": None, "stage": "run", "why": "the run did not finish"}], "exit_codes": {},
        "outputs": {**dict.fromkeys(OUTPUTS), "place": copy.name}, "max_turns": args.turns,
    }
    write_json(run / "panel.json", receipt)
    factory.keep_output(run / "panel.log")

    def stop(why: str):
        receipt["failures"] = [{"persona": None, "stage": "run", "why": why}]
        write_json(run / "panel.json", receipt)
        raise SystemExit(why)

    try:
        model, failed = pick_model(models)
    except SystemExit as error:
        stop(str(error))
    receipt["model"] = model
    write_json(run / "panel.json", receipt)
    print(f"players use {model}" + (f"; could not see: {', '.join(failed)}" if failed else ""), flush=True)
    goal = panel.get("goal", "A new game from your home page. You know nothing else about it.")
    # Studio seat 2 is the second Roblox account; a game is played on the account it belongs to.
    seat = ["--seat", "2"] if game.get("seat") == 2 else []
    for f in files:
        if done := earlier_result(run, f.stem, receipt["build_sha256"], model, args.turns):
            done.rename(run / f.stem)
            result = json.loads((run / f.stem / "result.json").read_text())
            write_json(run / f.stem / "result.json", {**result, "run_id": receipt["run_id"]})
            receipt["exit_codes"][f.stem] = 0
            write_json(run / "panel.json", receipt)
            print(f"{f.stem}: already played this build with this model, result reused", flush=True)
            continue
        # one seat job per player, so a publish can get in between players
        code = factory.relay([
            sys.executable, str(ROOT / "scripts" / "studio_seat.py"), "--wait", "14400", "--limit", "1800", *seat, "--",
            sys.executable, str(Path(__file__).resolve()), "session", str(copy), str(f), str(run / f.stem),
            model, goal, str(args.turns),
        ], env={**os.environ, "OPENRO_PANEL_RUN": receipt["run_id"]})
        if code == studio_seat.SIGNED_OUT:
            stop("Studio is signed out: sign it in (workflow 03 item 33, studio_seat.py --signin), "
                 "then run the panel again")
        receipt["exit_codes"][f.stem] = code
        write_json(run / "panel.json", receipt)
        print(f"{f.stem}: {'done' if code == 0 else f'failed ({code})'}", flush=True)
    finish(run, model)


def finish(run: Path, model: str) -> None:
    print(build_report(run, model))
    receipt = json.loads((run / "panel.json").read_text())
    if not receipt["complete"]:
        print(f"player_panel: the run is NOT complete, see {run / 'panel.json'}", file=sys.stderr)
        sys.exit(1)


def main() -> None:
    if sys.argv[1:2] == ["session"]:
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))  # so a timeout still closes our Studio
        place, persona, out, model, goal, turns = sys.argv[2:8]
        r = play_session(Path(place), Path(persona), Path(out), model, goal=goal, max_turns=int(turns))
        print(f"{r['persona']}: {r['outcome']} after {r['turns']} turns {r['why']}")
        return
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run")
    run.add_argument("game")
    run.add_argument("--place")
    run.add_argument("--old-build", action="store_true", help="play a build older than the last commit on purpose")
    run.add_argument("--personas", help="comma list of persona numbers")
    run.add_argument("--turns", type=int, default=30)
    run.add_argument("--models", help="comma list, cheapest first")
    run.add_argument("--out")
    report = sub.add_parser("report", help="rebuild the report of a run folder")
    report.add_argument("run")
    probe = sub.add_parser("probe")
    probe.add_argument("models", nargs="*")
    args = ap.parse_args()
    if args.cmd == "run":
        run_panel(args)
    elif args.cmd == "report":
        finish(Path(args.run), pick_model(MODELS)[0])
    else:
        for model in args.models or MODELS:
            t = time.time()
            print(f"{'can see  ' if can_see(model) else 'CANNOT   '}{model}  {time.time() - t:.0f}s", flush=True)


if __name__ == "__main__":
    main()
