"""player_panel: model swap, drop-off, stuck detection and one dry session end to end."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import player_panel as pp  # noqa: E402

PERSONA = Path(__file__).parents[1] / "playbook" / "personas" / "07-casual-mobile.md"


def test_extract_json_ignores_banner_and_prose():
    out = '\x1b[0m\n> player · m\nSure: {"action": {"wait": 1}, "see": "a {brace}"} done'
    assert pp.extract_json(out)["action"] == {"wait": 1}
    assert pp.extract_json("no json here") is None


def test_probe_swaps_a_model_that_cannot_see():
    def fake(model, image, prompt):
        if model == "blind":
            return {"gems": 1, "button_x": 0.1, "button_y": 0.1}
        return {"gems": pp.PROBE_NUMBER, "button_x": pp.PROBE_BUTTON[0], "button_y": pp.PROBE_BUTTON[1]}

    assert pp.pick_model(["blind", "sighted"], ask=fake) == ("sighted", ["blind"])


def test_unsafe_actions_are_dropped():
    assert pp.clean_action({"tap": "f8"}, phone=False) == {"wait": 2.0}
    assert pp.clean_action({"tap": "f5"}, phone=False) == {"wait": 2.0}
    assert pp.clean_action({"move": "w", "sec": 99}, phone=False) == {"move": "w", "sec": 4.0}
    assert pp.clean_action({"click": [0.5, 2]}, phone=True) == {"click": [0.5, 1.0]}


def test_session_leaves_when_patience_runs_out(tmp_path):
    place = tmp_path / "game.rbxlx"
    place.write_text("<roblox/>")

    def bored(model, image, prompt):
        return {"see": "nothing", "action": {"wait": 1}, "reward": False}

    r = pp.play_session(place, PERSONA, tmp_path / "s", "m", goal="tap", max_turns=40, ask=bored, dry_run=True)
    patience = pp.load_persona(PERSONA)["patience"]
    assert r["outcome"] == "left" and r["turns"] == patience
    assert r["first_reward_turn"] is None
    assert json.loads((tmp_path / "s" / "result.json").read_text())["outcome"] == "left"


def test_the_screen_settles_before_the_player_sees_it(tmp_path, monkeypatch):
    """A frame taken as the button is released is the old screen: players then report dead buttons."""
    place = tmp_path / "game.rbxlx"
    place.write_text("<roblox/>")
    sent = []
    act = pp.studio.cmd_act
    monkeypatch.setattr(pp.studio, "cmd_act", lambda out, **kw: sent.append(kw) or act(out, **kw))
    replies = iter([{"action": {"click": [0.5, 0.5]}}, {"action": {"wait": 3}}])
    pp.play_session(place, PERSONA, tmp_path / "s", "m", goal="tap", max_turns=2,
                    ask=lambda *_: next(replies), dry_run=True)
    assert sent[0]["click"] == [0.5, 0.5] and sent[0]["wait"] >= 1.5
    assert sent[1]["wait"] == 3, "a player's own wait is kept"


def studio_window(chrome=(184, 228), size=(1028, 618), stuck=False):
    """A stand-in Studio window that opened phone-sized, with what Studio draws around the game view."""
    window = list(size)

    def measure():
        return [1, 174, 1 + window[0] - chrome[0] + pp.BORDER, 174 + window[1] - chrome[1] + pp.BORDER]

    def grow(dw, dh):
        if not stuck:
            window[0] += dw
            window[1] += dh

    return measure, grow


@pytest.mark.parametrize("phone", [False, True])
def test_each_player_gets_the_view_of_their_own_device(phone):
    view = pp.VIEWS[phone]
    other = pp.VIEWS[not phone]
    measure, grow = studio_window(size=(other[0] + 184, other[1] + 228))  # left by the other kind of job
    box = pp.fit_view(measure, grow, view)
    assert (box[2] - box[0] - pp.BORDER, box[3] - box[1] - pp.BORDER) == view


def test_a_size_that_does_not_take_fails_loudly(monkeypatch):
    monkeypatch.setattr(pp.time, "sleep", lambda s: None)
    with pytest.raises(RuntimeError, match="would not take a 1920x1080 game view .saw 844x390"):
        pp.fit_view(*studio_window(stuck=True), pp.VIEWS[False])
    with pytest.raises(RuntimeError, match="no game view"):
        pp.fit_view(lambda: [0, 0, 3200, 1900], lambda *_: None, pp.VIEWS[False])


@pytest.mark.parametrize("phone", [False, True])
def test_play_starts_with_studio_sized_for_the_player(tmp_path, monkeypatch, phone):
    (tmp_path / "frames").mkdir()
    (tmp_path / "session.json").write_text(json.dumps({"started_ts": 100, "display": ":99"}))
    did = []
    view = pp.VIEWS[phone]
    states = iter([False, True, True])  # Play has not started, then Edit is reached, then Play runs
    monkeypatch.setattr(pp, "wait_state", lambda *_: next(states))
    monkeypatch.setattr(pp.time, "sleep", lambda s: None)
    monkeypatch.setattr(pp.studio, "cmd_act", lambda out, **kw: did.append(kw.get("tap") or ("click", kw.get("click"))))
    monkeypatch.setattr(pp, "resize_studio", lambda display, *size, **kw: did.append(size))
    monkeypatch.setattr(pp.studio, "_capture_x11_frame", lambda display, png, box: Path(png).write_bytes(b""))
    monkeypatch.setattr(pp.studio, "_detect_viewport_box",
                        lambda png: [1, 174, 1 + view[0] + pp.BORDER, 174 + view[1] + pp.BORDER])
    pp.start_play(tmp_path / "game.rbxlx", tmp_path, phone)
    # A first-run pop-up or plugin widget can hold the keyboard: close it and focus the 3D view before F5.
    size = (view[0] + pp.CHROME[0], view[1] + pp.CHROME[1])
    assert did == [size, "escape", ("click", (0.5, 0.5)), "f5"], "sized, pop-ups closed, then Play"
    box = json.loads((tmp_path / "session.json").read_text())["viewport_box"]
    assert (box[2] - box[0], box[3] - box[1]) == view


def test_a_screen_too_small_is_refused_and_left_running(tmp_path, monkeypatch):
    (tmp_path / "run").mkdir()
    (tmp_path / "run" / "xvfb.pid").write_text("1\n")  # an earlier try's
    monkeypatch.setattr(pp.studio, "_xvfb_running", lambda display: True)
    monkeypatch.setattr(pp, "screen_size", lambda display: (1920, 1080))
    with pytest.raises(RuntimeError, match="too small for a 1920x1080"):
        pp.ensure_screen(tmp_path, pp.VIEWS[False])
    pp.ensure_screen(tmp_path, pp.VIEWS[True])
    assert not (tmp_path / "run" / "xvfb.pid").exists(), "a screen someone else started is never ours to stop"


def test_a_player_whose_screen_cannot_be_set_is_reported_as_not_played(tmp_path, monkeypatch):
    place = tmp_path / "game.rbxlx"
    place.write_text("<roblox/>")

    def no_screen(*_):
        raise RuntimeError("Studio would not take a 844x390 game view")

    monkeypatch.setattr(pp, "ensure_screen", no_screen)
    monkeypatch.setattr(pp.studio_seat, "vinegar_instances", lambda: [])  # no flatpak on CI
    monkeypatch.setattr(pp.studio, "cmd_start", lambda *a, **k: pytest.fail("Studio must not be launched"))
    with pytest.raises(RuntimeError):
        pp.play_session(place, PERSONA, tmp_path / "s", "m", goal="tap", max_turns=2)
    result = json.loads((tmp_path / "s" / "result.json").read_text())
    assert result["outcome"] == "broken" and "would not take" in result["why"]


def test_report_is_labelled_modeled_and_has_a_picture(tmp_path):
    place = tmp_path / "game.rbxlx"
    place.write_text("<roblox/>")

    def happy(model, image, prompt):
        if "DEBRIEF" in prompt:
            return {"would_return": True, "would_spend": "no", "why": "fun", "issues": [
                {"severity": "major", "text": "button hidden", "turn": 1}]}
        if "MERGE" in prompt:
            return {"fixes": [{"fix": "show the button", "why": "hidden", "players": ["07"]}]}
        return {"see": "hud", "action": {"click": [0.5, 0.5]}, "reward": True}

    d = tmp_path / "run" / "07-casual-mobile"
    pp.play_session(place, PERSONA, d, "m", goal="tap", max_turns=3, ask=happy, dry_run=True)
    pp.build_report(tmp_path / "run", "m", ask=happy)
    text = (tmp_path / "run" / "REPORT.md").read_text()
    assert "modeled" in text.lower() and "show the button" in text
    assert Image.open(tmp_path / "run" / "panel.png").width > 0


def test_closing_leaves_a_display_this_session_did_not_start(tmp_path, monkeypatch):
    (tmp_path / "run").mkdir()
    (tmp_path / "run" / "xfwm4.pid").write_text("2\n")
    (tmp_path / "session.json").write_text(json.dumps({"pids": {"xvfb": 1, "xfwm4": 2}, "vinegar_instance": "7"}))
    closed = []
    monkeypatch.setattr(pp.studio_seat, "close_studio", closed.append)
    monkeypatch.setattr(pp.studio_seat, "vinegar_instances", lambda: [])
    monkeypatch.setattr(pp.studio, "cmd_stop", lambda out: None)
    pp.close_studio(tmp_path)
    assert closed == [["7"]]
    assert json.loads((tmp_path / "session.json").read_text())["pids"] == {"xfwm4": 2}


def test_closing_leaves_a_window_he_opened_a_studio_in(tmp_path, monkeypatch):
    """Vinegar runs one copy, so his Studio starts inside the session's window: nothing of it is stopped."""
    (tmp_path / "session.json").write_text(json.dumps({"pids": {"vinegar_launcher": 5}, "vinegar_instance": "7"}))
    monkeypatch.setattr(pp.studio_seat, "vinegar_instances", lambda: [("7", [1])])
    monkeypatch.setattr(pp.studio_seat, "studios", lambda pid: [11, 12])
    monkeypatch.setattr(pp.studio_seat, "places", lambda pid: {b"/runs/place.rbxlx"} if pid != 12 else {b"/his.rbxlx"})
    monkeypatch.setattr(pp.studio_seat, "close_studio", lambda *_: pytest.fail("closed his Studio"))
    monkeypatch.setattr(pp.studio, "cmd_stop", lambda out: pytest.fail("cmd_stop closes windows and the screen"))
    pp.close_studio(tmp_path)


def test_a_start_that_fails_half_way_closes_its_window_before_the_screen(tmp_path, monkeypatch):
    place = tmp_path / "game.rbxlx"
    place.write_text("<roblox/>")
    windows, did = [("1", [])], []

    def half_way(*args, **kwargs):
        windows.append(("2", []))  # Vinegar is up; the session was never written
        raise RuntimeError("no screen capture")

    monkeypatch.delenv(pp.studio_seat.JOB_MARK, raising=False)
    monkeypatch.setattr(pp.studio_seat, "vinegar_instances", lambda: list(windows))
    monkeypatch.setattr(pp.studio_seat, "close_studio", lambda instances: did.append(instances))
    monkeypatch.setattr(pp, "ensure_screen", lambda *_: None)
    monkeypatch.setattr(pp, "stop_screen", lambda out: did.append("screen"))
    monkeypatch.setattr(pp.studio, "cmd_start", half_way)
    with pytest.raises(RuntimeError):
        pp.play_session(place, PERSONA, tmp_path / "s", "m", goal="tap", max_turns=2)
    assert did == [["2"], "screen"]


# --- false success and failure: the real CLI, with Studio, the screen and the model faked at the edge ---

REPO = Path(__file__).parents[1]

FAKE_SEAT = '''
import os, subprocess, sys
SIGNED_OUT = 76
JOB_MARK = "FAKE_JOB"
def vinegar_instances(): return []
def holds_another_studio(pids): return False
def close_studio(instances=None): pass
def opened_by_a_job(pids, mark): return False
if __name__ == "__main__":
    if os.environ.get("FAKE_LOGS"):
        with open(os.path.join(os.environ["FAKE_LOGS"], "seat.txt"), "a") as log:
            log.write(" ".join(sys.argv[1:sys.argv.index("--")]) + "\\n")
    sys.exit(subprocess.run(sys.argv[sys.argv.index("--") + 1:]).returncode)
'''

FAKE_STUDIO = '''
import json, os, sys, time
from pathlib import Path
from PIL import Image, ImageFont
ROBLOX_LOGS = Path(os.environ["FAKE_LOGS"])
DEFAULT_DISPLAY = ":fake"
_up = []
def _load_font(size, bold=False): return ImageFont.load_default()
def _xvfb_running(display): _up.append(1); return len(_up) > 1
def parse_persona_meta(path):
    head = path.read_text().split("---")[1]
    meta = dict((k.strip(), v.strip()) for k, v in (l.split(":", 1) for l in head.strip().splitlines() if ":" in l))
    return {"persona_id": path.stem, "title": path.stem, **meta}
def _load_session(out): return json.loads((out / "session.json").read_text())
def _save_session(out, session): (out / "session.json").write_text(json.dumps(session))
def _png(path): Image.new("RGB", (96, 54)).save(path)
def cmd_start(place, persona, out, dry_run=False):
    if persona.stem.startswith(os.environ.get("FAKE_DIE", "none")):
        os._exit(9)  # killed: no result, no traceback
    main = sys.modules["__main__"]
    main.resize_studio = lambda *a, **k: None
    main.time.sleep = lambda s: None
    phone = parse_persona_meta(persona).get("device") == "phone"
    main._fake_view = (844, 390) if phone else (1920, 1080)
    (out / "frames").mkdir(parents=True, exist_ok=True)
    (ROBLOX_LOGS / "1_99990101T000000Z_Studio_x_last.log").write_text(
        f"{place.parent.name}/{place.name}\\nSetting StudioGameStateType to StudioGameStateType_PlayClient\\n"
        + os.environ.get("FAKE_LOG_EXTRA", ""))
    _save_session(out, {"started_ts": time.time(), "display": ":fake", "n": 0})
def _capture_x11_frame(display, png, box): _png(png)
def _detect_viewport_box(png):
    w, h = sys.modules["__main__"]._fake_view
    return [1, 1, 1 + w + 3, 1 + h + 3]
def cmd_act(out, **kw):
    s = _load_session(out); s["n"] += 1; _save_session(out, s)
    frame = out / "frames" / f"step_{s['n']:03d}.png"
    _png(frame)
    return {"frame_path": str(frame)}
def cmd_stop(out, dry_run=False): pass
'''

FAKE_OPENCODE = '''#!/usr/bin/env python3
import json, os, sys
mode, prompt = os.environ.get("FAKE_MODE", "ok"), sys.argv[-1]
if mode == "model_error":
    print(json.dumps({"action": {"wait": 1}, "see": "error body"})); sys.exit(1)
if "GEMS" in prompt:
    r = {"gems": 4821, "button_x": 0.7875, "button_y": 0.8111}
elif "DEBRIEF" in prompt:
    r = {} if mode == "no_debrief" else {"would_return": True, "would_spend": "no", "why": "ok",
                                          "issues": [{"severity": "major", "text": "button hidden", "turn": 1}]}
elif "MERGE" in prompt:
    r = {} if mode == "no_merge" else {"fixes": [{"fix": "show the button", "why": "hidden", "players": ["07"]}]}
else:
    r = {} if mode == "empty" else {"see": "hud", "action": {"wait": 1}, "reward": True}
print(json.dumps(r))
'''


def cli(tmp_path, mode="ok", die="none", personas="01,07", turns="2", out="run", place=None, games="{}", extra=(),
        closed=False, log_extra=""):
    root = tmp_path / "root"
    if not root.exists():
        (root / "scripts").mkdir(parents=True)
        (root / "bin").mkdir()
        (tmp_path / "logs").mkdir()
        for name in ("player_panel.py", "factory.py", "factory_gates.py", "factory_metrics.py", "validate_pack.py"):
            if (REPO / "scripts" / name).is_file():
                shutil.copy(REPO / "scripts" / name, root / "scripts")
        shutil.copytree(REPO / "playbook" / "personas", root / "playbook" / "personas")
        (root / "playbook" / "games.json").write_text(games)
        (root / "playbook" / "factory.json").write_text('{"gates": []}')
        (root / "scripts" / "studio_seat.py").write_text(FAKE_SEAT)
        (root / "scripts" / "persona_playtest.py").write_text(FAKE_STUDIO)
        for name, text in (("opencode", FAKE_OPENCODE), ("Xvfb", "#!/bin/sh\nexit 0\n")):
            (root / "bin" / name).write_text(text)
            (root / "bin" / name).chmod(0o755)
        (tmp_path / "game.rbxlx").write_text("<roblox/>")
    env = {"PATH": f"{root / 'bin'}{os.pathsep}{os.environ['PATH']}", "HOME": str(tmp_path),
           "FAKE_LOGS": str(tmp_path / "logs"), "FAKE_MODE": mode, "FAKE_DIE": die, "FAKE_LOG_EXTRA": log_extra,
           "PYTHONPATH": os.pathsep.join(p for p in sys.path if p and str(REPO) not in p)}
    command = [sys.executable, str(root / "scripts" / "player_panel.py"), "run", "mygame",
               "--place", place or str(tmp_path / "game.rbxlx"), "--out", str(tmp_path / out),
               "--personas", personas, "--turns", turns, *extra]
    if closed:  # whoever was reading (`| tail`) is gone
        child = subprocess.Popen(command, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        child.stdout.close()
        child.stderr.close()
        done = subprocess.CompletedProcess(command, child.wait(60), "", "")
    else:
        done = subprocess.run(command, env=env, capture_output=True, text=True, timeout=60)
    receipt = tmp_path / out / "panel.json"
    return done, json.loads(receipt.read_text()) if receipt.is_file() else None


def test_cli_complete_run_writes_a_receipt(tmp_path):
    done, r = cli(tmp_path)
    assert done.returncode == 0, done.stderr
    assert r["complete"] is True and r["failures"] == []
    assert r["game"] == "mygame" and r["model"] == pp.MODELS[0]
    assert r["build_sha256"] == hashlib.sha256(b"<roblox/>").hexdigest()
    assert r["completed"] == r["requested"] and len(r["requested"]) == 2
    assert [f["fix"] for f in r["fixes"]] == ["show the button"]
    assert all((tmp_path / "run" / p).is_file() for p in r["outputs"].values())
    results = json.loads((tmp_path / "run" / "results.json").read_text())
    assert set(results) == {"fixes", "players"}


def test_cli_a_player_that_died_is_not_replaced_by_an_earlier_result(tmp_path):
    assert cli(tmp_path)[0].returncode == 0
    done, r = cli(tmp_path, die="07")
    assert done.returncode == 1, done.stdout + done.stderr
    assert r["complete"] is False and len(r["completed"]) == 1
    assert [f["persona"][:2] for f in r["failures"]] == ["07"]
    assert "Did not count" in (tmp_path / "run" / "REPORT.md").read_text()


def test_cli_nobody_playing_leaves_no_earlier_success_behind(tmp_path):
    assert cli(tmp_path)[0].returncode == 0
    done, r = cli(tmp_path, mode="empty")
    assert done.returncode != 0
    assert r["complete"] is False and r["completed"] == [] and r["fixes"] == []
    assert r["outputs"]["report"] is None and not (tmp_path / "run" / "REPORT.md").exists()


@pytest.mark.parametrize("mode,stage", [("no_debrief", "debrief"), ("no_merge", "merge")])
def test_cli_missing_feedback_is_a_technical_failure_not_a_clean_game(tmp_path, mode, stage):
    done, r = cli(tmp_path, mode=mode)
    assert done.returncode == 1, done.stdout + done.stderr
    assert r["complete"] is False and r["fixes"] == []
    assert {f["stage"] for f in r["failures"]} == {stage}
    text = (tmp_path / "run" / "REPORT.md").read_text()
    assert "Feedback missing" in text and "of 0. Would" not in text
    if mode == "no_debrief":
        assert "Would come back tomorrow: 0 of 0." in text, "an unanswered player is not a no"


def test_cli_a_model_call_that_errored_is_not_an_answer(tmp_path):
    done, r = cli(tmp_path, mode="model_error")
    assert done.returncode != 0 and r["complete"] is False and r["model"] is None
    assert r["failures"][0]["stage"] == "run"


def test_cli_a_refused_run_does_not_leave_the_last_receipt(tmp_path):
    assert cli(tmp_path)[0].returncode == 0
    done, r = cli(tmp_path, personas="99")
    assert done.returncode != 0 and (r is None or r["complete"] is False)


@pytest.mark.parametrize("replies,outcome,turns", [
    ([None, {"action": {"wait": 1}}, None, {"action": {"wait": 1}}], "stayed", 2),
    ([{"action": {"wait": 1}}, {"see": "x"}, {"action": {}}, None], "broken", 1),
])
def test_stayed_means_every_turn_was_really_played(tmp_path, replies, outcome, turns):
    place = tmp_path / "game.rbxlx"
    place.write_text("<roblox/>")
    feed = iter(replies)
    r = pp.play_session(place, PERSONA, tmp_path / "s", "m", goal="tap", max_turns=2,
                        ask=lambda *_: next(feed, None), dry_run=True)
    assert (r["outcome"], r["turns"]) == (outcome, turns)


def test_a_session_that_crashes_mid_play_is_recorded_as_broken(tmp_path):
    place = tmp_path / "game.rbxlx"
    place.write_text("<roblox/>")

    def boom(*_):
        raise OSError("model tool vanished")

    with pytest.raises(OSError):
        pp.play_session(place, PERSONA, tmp_path / "s", "m", goal="tap", max_turns=2, ask=boom, dry_run=True)
    result = json.loads((tmp_path / "s" / "result.json").read_text())
    assert result["outcome"] == "broken" and "vanished" in result["why"]


def test_default_players_cost_nothing():
    assert pp.MODELS[0] == "opencode-go/muse-ember-1.1-free"
    assert all(m.endswith("-free") for m in pp.MODELS)


def test_a_folder_with_no_receipt_never_becomes_complete(tmp_path):
    place = tmp_path / "game.rbxlx"
    place.write_text("<roblox/>")
    run = tmp_path / "run"
    ok = {"action": {"wait": 1}, "reward": True, "would_return": True, "issues": []}
    pp.play_session(place, PERSONA, run / "07-casual-mobile", "m", goal="tap", max_turns=1,
                    ask=lambda *_: ok, dry_run=True)
    for _ in range(2):
        pp.build_report(run, "m", ask=lambda *_: ok)
        assert json.loads((run / "panel.json").read_text())["complete"] is False


def test_unrelated_files_never_retired(tmp_path):
    folder = tmp_path / "run"
    (folder / "other").mkdir(parents=True)
    for name in ("REPORT.md", "other/result.json", "place.rbxlx"):
        (folder / name).write_text("keep")
    done, _ = cli(tmp_path, personas="99")
    assert done.returncode
    assert [(folder / f).read_text() for f in ("REPORT.md", "other/result.json", "place.rbxlx")] == ["keep"] * 3


def test_missing_exit_code_cannot_be_rebuilt_as_success(tmp_path):
    done, record = cli(tmp_path, personas="07")
    assert done.returncode == 0
    folder = tmp_path / "run"
    record["exit_codes"].clear()
    (folder / "panel.json").write_text(json.dumps(record))
    with pytest.raises(SystemExit):
        pp.build_report(folder, "mock", ask=lambda *_: {"would_return": True, "issues": []})
    assert not json.loads((folder / "panel.json").read_text())["complete"]

@pytest.mark.parametrize("model,weak", [("opencode-go/muse-ember-1.1-free", True), ("claude-agent/sonnet", False)])
def test_report_calls_dead_buttons_unconfirmed_when_the_player_model_taps_badly(tmp_path, model, weak):
    done, _ = cli(tmp_path, personas="07")
    assert done.returncode == 0, done.stderr
    folder = tmp_path / "run"
    result = folder / "07-casual-mobile" / "result.json"
    result.write_text(json.dumps({**json.loads(result.read_text()), "model": model}))
    prompts = []

    def ask(_model, image, prompt):
        prompts.append(prompt)
        if "DEBRIEF" in prompt:
            return {"would_return": True, "issues": [{"text": "button did nothing", "turn": 1}]}
        return {"fixes": [{"fix": "f", "why": "w", "players": ["07"]}]}

    pp.build_report(folder, "m", ask=ask)
    merge = next(p for p in prompts if p.startswith("MERGE"))
    assert ("missed taps" in merge) == weak
    assert ("unconfirmed" in (folder / "REPORT.md").read_text()) == weak


def test_report_leaves_a_folder_it_did_not_make_alone(tmp_path):
    folder = tmp_path / "notes"
    folder.mkdir()
    for name in ("REPORT.md", "results.json", "panel.png"):
        (folder / name).write_text("mine")
    with pytest.raises(SystemExit, match="nothing was changed"):
        pp.build_report(folder, "m", ask=lambda *_: None)
    assert sorted(p.name for p in folder.iterdir()) == ["REPORT.md", "panel.png", "results.json"]
    assert all((folder / n).read_text() == "mine" for n in ("REPORT.md", "results.json", "panel.png"))


def test_a_mistyped_rerun_does_not_lock_the_panel_folder(tmp_path):
    assert cli(tmp_path, personas="07")[0].returncode == 0
    done, _ = cli(tmp_path, personas="07", place="/nonexistent.rbxlx")
    assert done.returncode != 0
    done, r = cli(tmp_path, personas="07")
    assert done.returncode == 0, done.stderr
    assert r["complete"] and list((tmp_path / "run").glob("previous-*/REPORT.md"))


def test_each_fix_carries_its_severity(tmp_path):
    assert cli(tmp_path, personas="07")[0].returncode == 0

    def ask(_model, _image, prompt):
        if "DEBRIEF" in prompt:
            return {"would_return": True, "issues": [{"text": "x", "turn": 1}]}
        assert "severity" in prompt
        return {"fixes": [{"fix": "a", "severity": "polish"}, {"fix": "b", "severity": "urgent"}, {"fix": "c"}]}

    pp.build_report(tmp_path / "run", "m", ask=ask)
    receipt = json.loads((tmp_path / "run" / "panel.json").read_text())
    assert [f["severity"] for f in receipt["fixes"]] == ["polish", "major", "major"]

@pytest.mark.parametrize("games,flag", [('{"mygame": {"seat": 2}}', "--seat 2"), ("{}", None)])
def test_cli_players_use_the_account_the_game_is_on(tmp_path, games, flag):
    done, _ = cli(tmp_path, games=games)
    assert done.returncode == 0, done.stderr
    jobs = (tmp_path / "logs" / "seat.txt").read_text().splitlines()
    assert len(jobs) == 2 and all((flag in job) if flag else ("--seat" not in job) for job in jobs)


def jobs(tmp_path):
    """The players Studio was started for since the last call."""
    log = tmp_path / "logs" / "seat.txt"
    text = log.read_text() if log.is_file() else ""
    log.unlink(missing_ok=True)
    return len(text.splitlines())


def test_a_rerun_plays_only_the_players_still_missing(tmp_path):
    done, first = cli(tmp_path, die="07")
    assert done.returncode == 1 and jobs(tmp_path) == 2
    done, r = cli(tmp_path, mode="model_error")  # a rerun that never reaches Studio loses nothing
    assert done.returncode != 0 and jobs(tmp_path) == 0
    done, r = cli(tmp_path)
    assert done.returncode == 0, done.stdout + done.stderr
    assert jobs(tmp_path) == 1, "the finished player was played again"
    assert r["complete"] and len(r["completed"]) == 2 and r["run_id"] != first["run_id"]
    assert (tmp_path / "run" / r["requested"][0] / "frames" / "step_000.png").is_file()
    done, r = cli(tmp_path)  # a finished run asked for again is a fresh replay
    assert done.returncode == 0 and jobs(tmp_path) == 2


@pytest.mark.parametrize("change", ["build", "model", "turns"])
def test_a_rerun_never_reuses_a_result_that_no_longer_applies(tmp_path, change):
    assert cli(tmp_path, die="07")[0].returncode == 1 and jobs(tmp_path) == 2
    kwargs = {}
    if change == "build":
        (tmp_path / "game.rbxlx").write_text("<roblox><!-- new --></roblox>")
    elif change == "model":
        kwargs["extra"] = ("--models", "other/model")
    else:
        kwargs["turns"] = "3"
    done, r = cli(tmp_path, **kwargs)
    assert done.returncode == 0, done.stdout + done.stderr
    assert jobs(tmp_path) == 2 and r["complete"]


def test_a_closed_pipe_does_not_throw_away_the_run(tmp_path):
    done, r = cli(tmp_path, closed=True)
    assert done.returncode == 0
    assert r["complete"] and (tmp_path / "run" / "REPORT.md").is_file()
    log = (tmp_path / "run" / "panel.log").read_text()
    assert "players use" in log and "07-casual-mobile: done" in log and "REPORT.md" in log


def test_a_session_that_prints_survives_a_closed_pipe(tmp_path):
    """The players run as their own processes: they must not inherit the dead pipe."""
    assert cli(tmp_path)[0].returncode == 0
    fake = tmp_path / "root" / "scripts" / "studio_seat.py"
    fake.write_text(FAKE_SEAT.replace("    sys.exit(subprocess.run",
                                      "    print('seat job starting', flush=True)\n    sys.exit(subprocess.run"))
    done, r = cli(tmp_path, closed=True)
    assert done.returncode == 0 and r["complete"], r
    assert "seat job starting" in (tmp_path / "run" / "panel.log").read_text()


def built_game(tmp_path):
    """A game whose factory build record matches, then a commit newer than the built place."""
    import factory

    repo = tmp_path / "repo"
    (repo / "src").mkdir(parents=True)
    (repo / "src" / "a.luau").write_text("return 1")
    (repo / "build").mkdir()
    place = repo / "build" / "out.rbxlx"
    place.write_text("<roblox/>")
    os.utime(place, (1, 1))
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t"]
    for command in (["init", "-q"], ["add", "src"], ["commit", "-qm", "x"]):
        subprocess.run([*git, *command], check=True)
    entry = {"dir": str(repo), "out": "build/out.rbxlx"}
    record = tmp_path / "Work/scratch/factory/builds/mygame.json"
    record.parent.mkdir(parents=True)
    record.write_text(json.dumps({"game": "mygame", "sha256": hashlib.sha256(b"<roblox/>").hexdigest(),
                                  "source_sha256": factory.source_id(repo, entry, {"gates": []})}))
    return repo, git, place, json.dumps({"mygame": entry})


def test_the_factorys_current_build_is_not_too_old_after_a_docs_commit(tmp_path):
    repo, git, place, games = built_game(tmp_path)
    (repo / "README.md").write_text("docs")
    for command in (["add", "README.md"], ["commit", "-qm", "docs"]):
        subprocess.run([*git, *command], check=True)
    done, r = cli(tmp_path, personas="07", place=str(place), games=games)
    assert done.returncode == 0, done.stderr


def test_an_old_build_record_does_not_excuse_a_code_commit(tmp_path):
    repo, git, place, games = built_game(tmp_path)
    (repo / "src" / "a.luau").write_text("return 2")
    subprocess.run([*git, "commit", "-qam", "code"], check=True)
    done, r = cli(tmp_path, personas="07", place=str(place), games=games)
    assert done.returncode != 0 and "older than" in done.stderr


LOCAL_PROVIDERS = """{
  // a model server on this machine, and one that is not
  "provider": {"boxed-out": {"options": {"baseURL": "http://127.0.0.1:8080/v1", "apiKey": "not-printed"}},
               "faraway": {"options": {"baseURL": "https://example.com/v1"}},},
}
"""


@pytest.mark.parametrize("model,seat,refused", [("boxed-out/m", 2, True), ("lmstudio/m", 2, True),
                                                ("faraway/m", 2, False), ("boxed-out/m", 1, False)])
def test_seat_two_cannot_reach_a_model_on_this_machine(tmp_path, model, seat, refused):
    config = tmp_path / ".config" / "opencode"
    config.mkdir(parents=True)
    (config / "opencode.jsonc").write_text(LOCAL_PROVIDERS)
    done, r = cli(tmp_path, personas="07", games=json.dumps({"mygame": {"seat": seat}}), extra=("--models", model))
    assert "not-printed" not in done.stdout + done.stderr
    if refused:
        assert done.returncode != 0 and "seat 2 has no loopback" in done.stderr and model in done.stderr
        assert jobs(tmp_path) == 0
    else:
        assert done.returncode == 0, done.stderr


def test_a_rerun_after_missing_feedback_only_asks_again(tmp_path):
    assert cli(tmp_path, mode="no_debrief")[0].returncode == 1 and jobs(tmp_path) == 2
    done, r = cli(tmp_path)
    assert done.returncode == 0, done.stdout + done.stderr
    assert jobs(tmp_path) == 0 and r["complete"]


def studio_error(message, script, line):
    say = "2026-12-15T01:00:00Z,1,a,6,Info [FLog::CreatorOutput] Info: "
    return (f"2026-12-15T01:00:00Z,1,a,6,Error [FLog::CreatorError] Error: {message}\n{say}Stack Begin\n"
            f"{say}Script '{script}', Line {line}\n{say}Stack End\n")


def test_cli_a_game_script_error_cannot_look_clean(tmp_path):
    extra = (studio_error("attempt to index nil with 'coins'", "ServerScriptService.Main", 12)
             + studio_error("Unable to load plugin icon: rbxassetid://1", "user_Plugin.rbxm.Init", 1)
             + studio_error("oops", "AssistantCommand", 7)
             + "2026-12-15T01:00:00Z,1,a,6,Error [FLog::CreatorError] Error: ServerScriptService.Broken:5: Expected 'end'\n"
             + "2026-12-15T01:00:00Z,1,a,6,Error [FLog::CreatorError] Error: ServerScriptService.Shop Handler:7: Expected 'then'\n"
             + studio_error("You must publish this place to use MemoryStoreService.", "ReplicatedStorage.Events", 51))
    done, r = cli(tmp_path, log_extra=extra)
    assert done.returncode == 0, done.stderr
    report = (tmp_path / "run" / "REPORT.md").read_text()
    assert "## Errors from the game's scripts during play" in report
    assert "ServerScriptService.Main:12: attempt to index nil with 'coins'" in report
    assert "ServerScriptService.Broken:5: Expected 'end'" in report
    assert "ServerScriptService.Shop Handler:7: Expected 'then'" in report
    assert "plugin icon" not in report and "oops" not in report and "MemoryStore" not in report
    assert "attempt to index nil" in r["fixes"][0]["fix"] and r["fixes"][0]["severity"] == "major"
