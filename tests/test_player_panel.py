"""player_panel: model swap, drop-off, stuck detection and one dry session end to end."""

import json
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
    monkeypatch.setattr(pp.studio, "cmd_act", lambda out, **kw: did.append(kw["tap"]))
    monkeypatch.setattr(pp, "resize_studio", lambda display, *size, **kw: did.append(size))
    monkeypatch.setattr(pp.studio, "_capture_x11_frame", lambda display, png, box: Path(png).write_bytes(b""))
    monkeypatch.setattr(pp.studio, "_detect_viewport_box",
                        lambda png: [1, 174, 1 + view[0] + pp.BORDER, 174 + view[1] + pp.BORDER])
    pp.start_play(tmp_path / "game.rbxlx", tmp_path, phone)
    assert did == [(view[0] + pp.CHROME[0], view[1] + pp.CHROME[1]), "f5"], "sized before Play is started"
    box = json.loads((tmp_path / "session.json").read_text())["viewport_box"]
    assert box[2] - box[0] - pp.BORDER == view[0]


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
