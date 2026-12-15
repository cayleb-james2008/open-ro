"""player_panel: model swap, drop-off, stuck detection and one dry session end to end."""

import json
import sys
from pathlib import Path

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
    monkeypatch.setattr(pp.studio, "cmd_stop", lambda out: None)
    pp.close_studio(tmp_path)
    assert closed == [["7"]]
    assert json.loads((tmp_path / "session.json").read_text())["pids"] == {"xfwm4": 2}
