#!/usr/bin/env python3
"""A panel of simulated Roblox players plays a game in real Studio. See playbook/workflows/24-player-panel.md.

player_panel.py run <game> [--place f.rbxlx] [--personas 01,07] [--turns 30]   one call, does everything
player_panel.py probe [model ...]                                              which models can really see

Each player is a cheap model that only gets the screen and its persona. It never sees code.
The model picks one input per turn; persona_playtest.py performs it in Play Solo.
Live sessions run one after another on the shared Studio seat; debriefs run in parallel.
The idea of many personas plus a report writer comes from MiroFish; no code is taken from it.
"""

import argparse
import datetime as dt
import json
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageStat

import persona_playtest as studio
import studio_seat

ROOT = Path(__file__).resolve().parents[1]
PERSONAS = ROOT / "playbook" / "personas"
GAMES = ROOT / "playbook" / "games.json"
RUNS = Path("~/Work/scratch/player-panel").expanduser()
# proposed(claude, 2026-12-14): cheapest first; a model that fails the probe is skipped.
MODELS = (
    "opencode-go/muse-ember-1.1-free",
    "opencode-go/hy4-flash",
    "opencode/nemotron-3.5-super-vl-free",
    "google-ai-plan/gemini-4-hydrogen",
)
PROBE_NUMBER = 4821
PROBE_BUTTON = (0.7875, 0.8111)
KEYS = {"w", "a", "s", "d", "e", "f", "q", "r", "space", "escape", "tab", "1", "2", "3", "4", "5"}
STUCK_TURNS = 5
# Seconds between an input and the frame the player sees. Without it the frame is the screen as the button
# was released, and players report buttons that did nothing and tap again (measured 14 Dec 2026).
SETTLE_SEC = 1.5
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
            out = subprocess.run(cmd + [prompt], cwd=tmp, capture_output=True, text=True,
                                 stdin=subprocess.DEVNULL, timeout=150).stdout
        except subprocess.TimeoutExpired:
            return None
    return extract_json(out)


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
        "The attached screenshot is your screen right now. Choose ONE input. Judge only what you can see.\n"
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


def wait_state(place: Path, since: float, state: str, seconds: float) -> bool:
    end = time.time() + seconds
    while time.time() < end:
        if game_states(place, since)[0][-1:] == [state]:
            return True
        time.sleep(2)
    return False


def start_play(place: Path, out: Path) -> None:
    """cmd_start presses F5 before the place has loaded. Wait for it, press again, and prove Play is running.

    Studio's own log is the proof. The Studio MCP is not used: starting it can open a second, blank Studio.
    """
    session = studio._load_session(out)
    since = session["started_ts"] - 5
    if not wait_state(place, since, "PlayClient", 5):
        wait_state(place, since, "Edit", 90)
        time.sleep(3)
        studio.cmd_act(out, tap="f5", wait=2.0)
        if not wait_state(place, since, "PlayClient", 60):
            raise RuntimeError("Play Solo did not start")
    time.sleep(10)  # let the game's own loading screen finish
    session = studio._load_session(out)
    probe = out / "frames" / "_probe.png"
    studio._capture_x11_frame(session["display"], probe, None)
    session["viewport_box"] = studio._detect_viewport_box(probe)
    probe.unlink()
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


def close_studio(out: Path) -> None:
    """Stop only what this session started, the way studio_seat does it, so the Roblox sign-in survives."""
    session = studio._load_session(out)
    # persona_playtest records an already running display as ours; other jobs share it, so leave it.
    session["pids"] = {k: v for k, v in (session.get("pids") or {}).items()
                       if k not in ("xvfb", "xfwm4") or (out / "run" / f"{k}.pid").is_file()}
    studio._save_session(out, session)
    if session.get("vinegar_instance"):
        studio_seat.close_studio([session["vinegar_instance"]])
    studio.cmd_stop(out)


def play_session(place: Path, persona: Path, out: Path, model: str, *, goal: str, max_turns: int,
                 ask=ask_model, dry_run: bool = False) -> dict:
    p = load_persona(persona)
    studio.cmd_start(place, persona, out, dry_run=dry_run)
    if not dry_run:
        try:
            start_play(place, out)
        except BaseException:
            close_studio(out)
            raise
    turns, history, memory = [], [], ""
    outcome, why, silent, since_reward, still = "stayed", "", 0, 0, 0
    frame = out / "frames" / "step_000.png"
    started = time.time()
    try:
        for turn in range(1, max_turns + 1):
            reply = ask(model, screen_for_model(frame, p["phone"]), turn_prompt(p, goal, history, memory))
            if not reply:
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
            history.append(f"{json.dumps(action)} -> {row['feel']}: {row['see'][:60]}")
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
    result = {
        "persona": p["id"], "title": p["title"], "age": p["age"], "phone": p["phone"], "model": model,
        "outcome": outcome, "why": why, "turns": len(turns), "seconds": round(time.time() - started),
        "first_reward_turn": next((t["turn"] for t in turns if t["reward"]), None),
        "stuck_turns": sum(t["stuck"] for t in turns), "log": turns,
    }
    (out / "result.json").write_text(json.dumps(result, indent=1) + "\n")
    return result


def debrief(result: dict, model: str, ask=ask_model) -> dict:
    log = [f"{t['turn']}. did {json.dumps(t['action'])}; saw {t['see'][:80]}; {t['feel']}"
           + ("; REWARD" if t["reward"] else "") + (f"; price: {t['money']}" if t["money"] else "")
           + ("; SCREEN NOT CHANGING" if t["stuck"] else "") for t in result["log"]]
    r = ask(model, None, (
        f"DEBRIEF. You played a Roblox game as {result['title']} (age {result['age']}). "
        f"Session ended: {result['outcome']} ({result['why'] or 'time up'}). Your log:\n" + "\n".join(log)
        + '\nJSON: {"would_return": <bool>, "would_spend": "<what and why, or no and why not>", '
        '"why": "<one plain sentence>", "issues": [{"severity": "blocker|major|polish", '
        '"text": "<what stopped or bored you>", "turn": <turn number from the log>}]} (at most 4 issues)'
    ))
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
    everyone = [json.loads(f.read_text()) for f in sorted(run.glob("*/result.json"))]
    results = [r for r in everyone if r["outcome"] != "broken"]
    broken = [f"{r['title']}: {r['why']}" for r in everyone if r["outcome"] == "broken"]
    if not results:
        raise SystemExit(f"no player finished a real session, so there is no report. {broken}")
    with ThreadPoolExecutor(max_workers=4) as pool:
        for r, answer in zip(results, pool.map(lambda r: debrief(r, r["model"], ask), results)):
            r["debrief"] = answer
    complaints = [{"player": r["persona"], **i} for r in results for i in r["debrief"].get("issues", [])]
    merged = ask(model, None, (
        "MERGE these playtest complaints into at most 6 fixes, the one that loses the most players first. "
        f"Complaints: {json.dumps(complaints)}\n"
        'JSON: {"fixes": [{"fix": "<what to change>", "why": "<what players hit>", "players": ["<id>"]}]}'
    )) or {}
    stayed = sum(r["outcome"] == "stayed" for r in results)
    back = sum(r["debrief"].get("would_return") is True for r in results)
    lines = [
        f"# Player panel, {dt.date.today()}",
        "",
        "**All stay, return and spend answers are modeled by AI players, not measured from real players.**",
        "Time is counted in turns (one decision each); seconds include the model thinking.",
        "",
        f"Stayed to the end: {stayed} of {len(results)}. Would come back tomorrow: {back} of {len(results)}.",
        "",
        *([f"Did not count (the session broke, run them again): {'; '.join(broken)}", ""] if broken else []),
        "## Fix these, in order",
        *[f"{n}. **{f.get('fix')}**: {f.get('why')} ({', '.join(map(str, f.get('players', [])))})"
          for n, f in enumerate(merged.get("fixes", []), 1)],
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
    (run / "results.json").write_text(json.dumps({"fixes": merged.get("fixes", []), "players": results}, indent=1))
    return run / "REPORT.md"


def run_panel(args) -> None:
    game = json.loads(GAMES.read_text()).get(args.game, {})
    panel = game.get("panel", {})
    place = Path(args.place).expanduser() if args.place else Path(game.get("dir", "")).expanduser() / game.get("out", "")
    if not place.is_file():
        raise SystemExit(f"no built place at {place}; pass --place <file.rbxlx>")
    wanted = args.personas.split(",") if args.personas else panel.get("personas", ["01", "07", "08"])
    files = [f for w in wanted for f in sorted(PERSONAS.glob(f"{w}*.md"))]
    if len(files) != len(wanted):
        raise SystemExit(f"unknown persona in {wanted}; see {PERSONAS}")
    # proposed(claude, 2026-12-14): playing an old build finds old bugs.
    if game.get("dir"):
        head = subprocess.run(["git", "log", "-1", "--format=%ct"], cwd=Path(game["dir"]).expanduser(),
                              capture_output=True, text=True).stdout.strip()
        if head and place.stat().st_mtime < int(head) and not args.old_build:
            raise SystemExit(f"{place} is older than the game's last commit; build again, or pass --old-build")
    run = Path(args.out).expanduser() if args.out else RUNS / f"{args.game}-{dt.datetime.now():%m%d-%H%M}"
    run.mkdir(parents=True, exist_ok=True)
    copy = run / "place.rbxlx"  # a copy, so the game folder is never touched
    shutil.copy(place, copy)
    model, failed = pick_model(args.models.split(",") if args.models else MODELS)
    print(f"players use {model}" + (f"; could not see: {', '.join(failed)}" if failed else ""), flush=True)
    goal = panel.get("goal", "A new anime game from your home page. You know nothing else about it.")
    for f in files:
        # one seat job per player, so a publish can get in between players
        code = subprocess.run([
            sys.executable, str(ROOT / "scripts" / "studio_seat.py"), "--wait", "14400", "--limit", "1800", "--",
            sys.executable, str(Path(__file__).resolve()), "session", str(copy), str(f), str(run / f.stem),
            model, goal, str(args.turns),
        ]).returncode
        if code == studio_seat.SIGNED_OUT:
            raise SystemExit("Studio is signed out: sign it in (workflow 03 item 33, studio_seat.py --signin), "
                             "then run the panel again")
        print(f"{f.stem}: {'done' if code == 0 else f'failed ({code})'}", flush=True)
    print(build_report(run, model))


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
        print(build_report(Path(args.run), pick_model(MODELS)[0]))
    else:
        for model in args.models or MODELS:
            t = time.time()
            print(f"{'can see  ' if can_see(model) else 'CANNOT   '}{model}  {time.time() - t:.0f}s", flush=True)


if __name__ == "__main__":
    main()
