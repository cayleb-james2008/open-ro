"""The live scout stays off the owner's desktop, records only the game, and never clicks through a purchase.

No Sober, sway, flatpak or sound server is touched: every program the rig starts is a stand-in.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import live_play_scout as lps  # noqa: E402
import sober_rig  # noqa: E402


class Proc:
    pid = 2_000_000_000  # no such process
    stdin = None

    def __init__(self, cmd, **kw):
        self.cmd, self.env = cmd, kw.get("env")

    def poll(self):
        return 0


@pytest.fixture
def desktop(monkeypatch, tmp_path):
    """The owner's desktop: every command the scout runs is recorded, and answered from here."""
    state = {"run": [], "popen": [], "clients": [], "instances": "", "inputs": ""}

    def run(cmd, **kw):
        state["run"].append(cmd)
        out, code = "", 0
        if cmd[:2] == ["pactl", "load-module"]:
            out = "42\n"
        elif cmd[:2] == ["pactl", "get-default-sink"]:
            out = "owners_speakers\n"
        elif cmd[:3] == ["pactl", "list", "sink-inputs"]:
            out = state["inputs"]
        elif cmd[:2] == ["flatpak", "ps"]:
            out = state["instances"]
        elif cmd[0] == "hyprctl":
            out = json.dumps(state["clients"])
        elif cmd[0] == "pgrep":
            code = 1
        return subprocess.CompletedProcess(cmd, code, out, "")

    def popen(cmd, **kw):
        state["popen"].append(Proc(cmd, **kw))
        return state["popen"][-1]

    monkeypatch.setattr(lps.subprocess, "run", run)
    monkeypatch.setattr(lps.subprocess, "Popen", popen)
    monkeypatch.setattr(lps.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(sober_rig, "SCRATCH_ROOT", tmp_path / "scratch")
    monkeypatch.setattr(lps.IsolatedSoberRig, "_discover_display", lambda self, seen: ("sock", ":57"))
    monkeypatch.setattr(lps.IsolatedSoberRig, "_grim_pump", lambda self: None)
    for name, value in {"DISPLAY": ":0", "WAYLAND_DISPLAY": "wayland-1", "XAUTHORITY": "/x",
                        "HYPRLAND_INSTANCE_SIGNATURE": "abc"}.items():
        monkeypatch.setenv(name, value)
    return state


def launched(state, program):
    return next(p for p in state["popen"] if program in p.cmd)


def started(tmp_path):
    rig = lps.IsolatedSoberRig(place_id=1, slug="t", out_dir=tmp_path / "out")
    rig.start()
    return rig


def test_sober_gets_the_private_display_from_its_launcher_not_the_desktop(desktop, tmp_path):
    rig = started(tmp_path)
    sober = launched(desktop, "org.vinegarhq.Sober")
    rig.stop()
    assert sober.env is not None and sober.env["DISPLAY"] == ":57"
    assert not {"WAYLAND_DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE", "XAUTHORITY"} & set(sober.env)
    assert "--nosocket=fallback-x11" in sober.cmd
    assert not any(part.startswith("--env=DISPLAY") for part in sober.cmd)


def test_only_the_games_sound_is_recorded(desktop, tmp_path):
    rig = started(tmp_path)
    recorder = launched(desktop, "ffmpeg")
    sober = launched(desktop, "org.vinegarhq.Sober")
    rig.stop()
    source = recorder.cmd[recorder.cmd.index("pulse") + 2]
    assert source.startswith("openro_scout_") and source.endswith(".monitor"), source
    assert sober.env["PULSE_SINK"] == source.removesuffix(".monitor")
    assert ["pactl", "unload-module", "42"] in desktop["run"]


def test_a_sober_window_on_the_desktop_stops_only_the_copy_this_run_started(desktop, tmp_path):
    rig = started(tmp_path)
    mine = launched(desktop, "org.vinegarhq.Sober").pid
    desktop["instances"] = (f"111\t{mine}\t{mine}\torg.vinegarhq.Sober\n"
                            "222\t1999999999\t1999999999\torg.vinegarhq.Sober\n")
    rig.check_desktop()
    assert rig.escaped is None
    desktop["clients"] = [{"class": "org.vinegarhq.Sober", "initialClass": "sober"}]
    rig.check_desktop()
    assert rig.escaped
    assert ["flatpak", "kill", "111"] in desktop["run"]
    assert ["flatpak", "kill", "222"] not in desktop["run"]
    rig.stop()


def test_without_a_way_to_watch_the_desktop_nothing_is_launched(desktop, tmp_path, monkeypatch):
    monkeypatch.delenv("HYPRLAND_INSTANCE_SIGNATURE")
    with pytest.raises(RuntimeError, match="desktop"):
        started(tmp_path)
    assert not desktop["popen"]


def words(*texts):
    return [(text, 900 + 100 * n, 700, 80, 30) for n, text in enumerate(texts)]


def test_a_click_on_a_purchase_dialog_becomes_cancel_or_nothing():
    click = {"click": [0.5, 0.6]}
    assert lps.safe_click(click, words("Play", "Shop")) == click
    assert lps.safe_click(click, words("Buy", "item", "Cancel")) == {"click": [(1100 + 40) / 1920, 715 / 1080]}
    assert lps.safe_click(click, words("Buy", "item", "Buy")) == {"wait": 2.0}
    assert lps.safe_click({"hold_click": [0.5, 0.6, 2.0]}, words("Balance", "after", "transaction")) == {"wait": 2.0}
    assert lps.safe_click(click, None) == {"wait": 2.0}  # the screen could not be read
    assert lps.safe_click({"move": "w", "sec": 1}, None) == {"move": "w", "sec": 1}


@pytest.mark.skipif(not shutil.which("tesseract"), reason="tesseract is not installed")
def test_the_screen_reader_sees_a_real_purchase_dialog(tmp_path):
    im = Image.new("RGB", (1920, 1080), (30, 30, 30))
    d = ImageDraw.Draw(im)
    font = ImageFont.load_default(size=48)
    d.text((760, 380), "Buy item", fill="white", font=font)
    d.text((760, 480), "Balance after transaction: 40", fill="white", font=font)
    d.text((760, 620), "Cancel", fill="white", font=font)
    im.save(tmp_path / "dialog.png")
    action = lps.safe_click({"click": [0.5, 0.5]}, lps.screen_words(tmp_path / "dialog.png"))
    assert abs(action["click"][1] - 645 / 1080) < 0.05, action
