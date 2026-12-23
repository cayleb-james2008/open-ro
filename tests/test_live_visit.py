"""scripts/live_visit.py, wayland_hands.py and the rig's native launch. No display, client or compositor is touched."""
import io
import json
import os
import signal
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import live_visit  # noqa: E402
import sober_launch  # noqa: E402
import sober_rig  # noqa: E402
import wayland_hands  # noqa: E402

DESKTOP = {"DISPLAY": ":0", "WAYLAND_DISPLAY": "wayland-1", "XAUTHORITY": "/x",
           "HYPRLAND_INSTANCE_SIGNATURE": "abc", "XDG_RUNTIME_DIR": "/run/user/1000"}


# --- key map ---
def test_letters_digits_shifted_characters_and_brackets():
    stroke = wayland_hands.keystroke
    assert stroke("a") == (30, False) and stroke("A") == (30, True) and stroke("1") == (2, False)
    assert stroke("!") == (2, True) and stroke("?") == (53, True) and stroke("/") == (53, False)
    assert stroke("[") == (26, False) and stroke("]") == (27, False)
    assert stroke("{") == (26, True) and stroke("}") == (27, True)
    assert stroke(" ") == (57, False) and stroke("\n") == (28, False)


def test_named_keys_cover_arrows_and_enter():
    assert [wayland_hands.KEYS[k] for k in ("up", "left", "right", "down", "enter")] == [103, 105, 106, 108, 28]


@pytest.mark.parametrize("ch", ["é", "€", "²", "\x00"])
def test_a_character_the_layout_cannot_type_is_refused(ch):
    with pytest.raises(ValueError):
        wayland_hands.keystroke(ch)


class Keyboard(wayland_hands.Hands):
    """The real typing and holding, recording what would go on the wire."""

    def __init__(self):
        self.sent = []

    def key(self, code, down):
        self.sent.append((code, down))

    def mods(self, shift):
        self.sent.append(("shift", shift))


def test_typing_holds_shift_only_around_shifted_characters():
    hand = Keyboard()
    hand.type("a{", gap=0)
    assert hand.sent == [(30, True), (30, False),
                         (42, True), ("shift", True), (26, True), (26, False), (42, False), ("shift", False)]


def test_held_keys_are_released_when_something_fails():
    hand = Keyboard()
    with pytest.raises(KeyboardInterrupt), hand.holding("w", "space"):
        raise KeyboardInterrupt
    assert hand.sent == [(17, True), (57, True), (17, False), (57, False)]


# --- command parser ---
@pytest.mark.parametrize("line, parsed", [
    ('{"shot": "first"}', ("shot", ("first",))),
    ('{"burst": ["b", 3, 0.5]}', ("burst", ("b", 3, 0.5))),
    ('{"film": ["entry", 6, 530, 190, 860, 700]}', ("film", ("entry", 6, 530, 190, 860, 700))),
    ('{"type": "[hi]"}', ("type", ("[hi]",))),
    ('{"key": "W", "sec": 2}', ("key", ("w", 2))),
    ('{"key": "enter"}', ("key", ("enter", 0.06))),
    ('{"keys": ["w", "space"]}', ("keys", (["w", "space"], 1))),
    ('{"to": [0, 1]}', ("to", (0, 1))),
    ('{"click": [0.5, 0.62]}', ("click", (0.5, 0.62))),
    ('{"fire": 1.5}', ("fire", (1.5,))),
    ('{"move": [120, -40], "sec": 0.2}', ("move", (120, -40, 0.2))),
    ('{"wait": 30}', ("wait", (30,))),
    ('{"stop": true}', ("stop", ())),
])
def test_good_command_lines(line, parsed):
    assert live_visit.parse(line) == parsed


@pytest.mark.parametrize("line", [
    "walk", "[1]", "{}", '{"jump": 1}', '{"wait": 1, "stop": true}', '{"wait": 1, "sec": 2}',
    '{"shot": "../out"}', '{"shot": ".hidden"}', '{"shot": 3}',
    '{"key": "hyper"}', '{"keys": []}', '{"keys": "w"}', '{"type": "é"}', '{"type": ""}',
    '{"to": [0.5]}', '{"click": [1.5, 0.5]}', '{"click": ["0.5", 0.5]}', '{"wait": -1}', '{"wait": NaN}',
    '{"fire": 9999}', '{"burst": ["b", 0, 1]}', '{"stop": false}',
    '{"film": ["a", 6, 0, 0, 860]}', '{"film": ["a", 31, 0, 0, 8, 8]}', '{"film": ["a", 6, 1900, 0, 100, 8]}',
])
def test_bad_command_lines_say_why(line):
    with pytest.raises(ValueError):
        live_visit.parse(line)


# --- film ---
def test_film_frames_are_named_by_index_and_milliseconds(tmp_path, monkeypatch):
    assert live_visit.frame_name("entry", 7, 205) == "entry_007_00205.jpg"
    ppm = io.BytesIO()
    Image.new("RGB", (8, 6), (200, 10, 10)).save(ppm, "PPM")
    clock = iter([0.0, 0.0, 0.0294, 0.0588, 0.0588])
    monkeypatch.setattr(live_visit.time, "monotonic", lambda: next(clock))
    grabbed = []
    monkeypatch.setattr(live_visit.subprocess, "run",
                        lambda cmd, **kw: grabbed.append(cmd) or subprocess.CompletedProcess(cmd, 0, ppm.getvalue(), b""))
    said = []
    live_visit.film({}, tmp_path, "entry", 0.05, (1, 2, 8, 6), lambda: False, lambda *a: said.append(a[0]))
    assert [p.name for p in sorted(tmp_path.iterdir())] == ["entry_000_00000.jpg", "entry_001_00029.jpg"]
    assert grabbed[0][1:3] == ["-g", "1,2 8x6"]
    assert "2 frames" in said[0] and "a second" in said[0]


# --- the rig and the tool, with every program a stand-in ---
@pytest.fixture
def desktop(monkeypatch, tmp_path):
    """The owner's desktop: nothing is really run; launches are recorded."""
    state = {"popen": [], "owner_client": False, "socket": True}

    class Proc:
        pid, stdin = 2_000_000_000, None

        def __init__(self, cmd, **kw):
            self.cmd, self.env = cmd, kw.get("env")
            state["popen"].append(self)

        def poll(self):
            return 0

    def run(cmd, **kw):
        if cmd[0] == "pgrep":
            return subprocess.CompletedProcess(cmd, 0, "4242\n", "") if state["owner_client"] else \
                subprocess.CompletedProcess(cmd, 1, "", "")
        return subprocess.CompletedProcess(cmd, 0, "[]" if cmd[0] == "hyprctl" else "", "")

    def discover(rig, seen):
        if state["socket"]:
            (rig.rt_dir / "wayland-1").touch()
            (rig.rt_dir / "wayland-1.lock").touch()
        return "sock", ":57"

    monkeypatch.setattr(sober_rig.subprocess, "run", run)
    monkeypatch.setattr(sober_rig.subprocess, "Popen", Proc)
    monkeypatch.setattr(sober_rig.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(sober_rig, "SCRATCH_ROOT", tmp_path / "scratch")
    monkeypatch.setattr(sober_rig.IsolatedSoberRig, "_discover_display", discover)
    monkeypatch.setattr(sober_rig.IsolatedSoberRig, "_grim_pump", lambda self: None)
    for name, value in DESKTOP.items():
        monkeypatch.setenv(name, value)
    return state


def client(state):
    return next(p for p in state["popen"] if "org.vinegarhq.Sober" in p.cmd)


def test_native_launch_carries_the_hidden_socket_and_nothing_of_the_desktop(desktop, tmp_path):
    rig = sober_rig.IsolatedSoberRig(place_id=7, slug="t", out_dir=tmp_path / "out", native=True)
    rig.start()
    launch = client(desktop)
    hidden = rig.rt_dir / "wayland-1"
    rig.stop()
    assert launch.env["WAYLAND_DISPLAY"] == str(hidden)
    assert not {"DISPLAY", "XAUTHORITY", "HYPRLAND_INSTANCE_SIGNATURE"} & set(launch.env)
    assert DESKTOP["WAYLAND_DISPLAY"] not in launch.env.values()
    assert not any(DESKTOP["DISPLAY"] in part or "wayland-1" in part for part in launch.cmd)
    assert launch.cmd == ["flatpak", "run", "--socket=wayland", "--nosocket=x11", "--nosocket=fallback-x11",
                          "--unset-env=DISPLAY", "--unset-env=HYPRLAND_INSTANCE_SIGNATURE",
                          "org.vinegarhq.Sober", "roblox://placeId=7"]


def test_launch_data_travels_in_the_link_and_cannot_change_the_rest_of_it(desktop, tmp_path, monkeypatch):
    rigs = []

    class Kept(sober_rig.IsolatedSoberRig):
        def start(self):
            rigs.append(self)
            super().start()
            raise RuntimeError("far enough")

    monkeypatch.setattr(live_visit.scout, "IsolatedSoberRig", Kept)
    with pytest.raises(RuntimeError, match="far enough"):
        live_visit.main(["7", str(tmp_path / "visit"), "--launch-data", "visit:lv9&placeId=8 x"])
    assert client(desktop).cmd[-1] == "roblox://placeId=7&launchData=visit%3Alv9%26placeId%3D8%20x"
    assert rigs[0].place_id == 7


def test_native_launch_keeps_a_separate_accounts_data_folder(tmp_path):
    cmd, env = sober_launch.sober_launch(7, rt_dir=tmp_path, xdisp=":57", wayland_sock=tmp_path / "wayland-1",
                                         isolated_data_dir=tmp_path / "data", environ=DESKTOP)
    assert f"--env=XDG_DATA_HOME={tmp_path / 'data'}" in cmd and "DISPLAY" not in env


def test_native_launch_refuses_any_socket_but_the_hidden_one(tmp_path):
    for sock in ("wayland-1", "/run/user/1000/wayland-1"):
        with pytest.raises(RuntimeError, match="refusing"):
            sober_launch.sober_launch(7, rt_dir=tmp_path, xdisp=":57", wayland_sock=sock, environ=DESKTOP)


def test_without_a_hidden_socket_no_client_is_opened(desktop, tmp_path):
    desktop["socket"] = False
    rig = sober_rig.IsolatedSoberRig(place_id=7, slug="t", out_dir=tmp_path / "out", native=True)
    with pytest.raises(RuntimeError, match="hidden desktop"):
        rig.start()
    rig.stop()
    assert not any("org.vinegarhq.Sober" in p.cmd for p in desktop["popen"])


def test_the_tool_refuses_while_the_owners_client_runs(desktop, tmp_path):
    desktop["owner_client"] = True
    with pytest.raises(RuntimeError, match="Personal Sober"):
        live_visit.main(["7", str(tmp_path / "visit")])
    assert not desktop["popen"]
    assert "stopped" in (tmp_path / "visit" / "driver.log").read_text()


def test_a_refused_start_leaves_a_running_visits_commands_alone(desktop, tmp_path):
    desktop["owner_client"] = True
    (tmp_path / "cmd.jsonl").write_text('{"wait": 1}\n')
    with pytest.raises(RuntimeError):
        live_visit.main(["7", str(tmp_path)])
    assert (tmp_path / "cmd.jsonl").read_text() == '{"wait": 1}\n'


@pytest.mark.parametrize("sig", [signal.SIGHUP, signal.SIGTERM])
def test_a_hangup_or_kill_still_stops_the_rig(tmp_path, monkeypatch, sig):
    stopped = []

    class Signalled(Rig):
        def __init__(self, **kw):
            pass

        def start(self):
            os.kill(os.getpid(), sig)  # this test process only; main() has its handler in place by now

        def stop(self):
            stopped.append(True)

    monkeypatch.setattr(live_visit.scout, "IsolatedSoberRig", Signalled)
    before = signal.getsignal(sig)
    with pytest.raises(KeyboardInterrupt):
        live_visit.main(["7", str(tmp_path)])
    assert stopped == [True] and signal.getsignal(sig) == before


# --- commands on a started rig ---
class Rig:
    escaped = None
    notes = ()

    def grab_png(self, dest):
        return dest


class Mouse:
    def __init__(self):
        self.done = []

    def click(self, x, y):
        self.done.append(("click", x, y))

    def type(self, text):
        self.done.append(("type", text))

    @contextmanager
    def holding(self, *names):
        self.done.append(names)
        yield

    @contextmanager
    def holding_button(self):
        self.done.append("down")
        yield
        self.done.append("up")


def visit(tmp_path, mouse, said, seconds=60):
    return live_visit.Visit(Rig(), mouse, tmp_path, lambda *a: said.append(a), live_visit.time.monotonic() + seconds)


@pytest.mark.parametrize("on_screen, expected", [
    (["Play"], [("click", 0.5, 0.6), "down", "up"]),
    (["Buy", "item"], []),
    (None, []),
])
def test_click_and_fire_stay_off_purchase_prompts(tmp_path, monkeypatch, on_screen, expected):
    words = None if on_screen is None else [(w, 0, 0, 1, 1) for w in on_screen]
    monkeypatch.setattr(live_visit.scout, "screen_words", lambda frame: words)
    mouse = Mouse()
    run = visit(tmp_path, mouse, [])
    outcomes = [run.run("click", (0.5, 0.6)), run.run("fire", (0.0,))]
    assert mouse.done == expected
    assert outcomes == ["did", "did"] if expected else outcomes == ["refused", "refused"]


def test_keys_that_can_press_a_button_stay_off_purchase_prompts(tmp_path, monkeypatch):
    monkeypatch.setattr(live_visit.scout, "screen_words", lambda frame: [("Buy", 0, 0, 1, 1), ("item", 2, 0, 1, 1)])
    mouse = Mouse()
    run = visit(tmp_path, mouse, [])
    for line in ('{"key": "enter"}', '{"key": "space"}', '{"keys": ["w", "space"]}', '{"type": "ok\\n"}',
                 '{"type": "a b"}'):
        assert run.run(*live_visit.parse(line)) == "refused", line
    assert not mouse.done
    assert run.run("key", ("w", 0)) == "did" and run.run("type", ("abc",)) == "did"


def test_a_badly_encoded_line_does_not_end_the_visit(tmp_path):
    cmds = tmp_path / "cmd.jsonl"
    cmds.write_bytes(b'{"type": "\xc3"}\n{"stop": true}\n')
    said = []
    visit(tmp_path, Mouse(), said).follow(cmds)
    assert [s[0] for s in said] == ["failed", "did"]


def test_one_bad_line_does_not_end_the_visit_and_an_unfinished_line_waits(tmp_path):
    cmds = tmp_path / "cmd.jsonl"
    cmds.write_text('nonsense\n{"wait": 0}\n\n{"stop": true}\n{"wait": 0')
    said = []
    visit(tmp_path, Mouse(), said).follow(cmds)
    assert [s[0] for s in said] == ["failed", "did", "did"]


def test_a_long_wait_ends_with_the_time_limit(tmp_path):
    cmds = tmp_path / "cmd.jsonl"
    cmds.write_text(json.dumps({"wait": 600}) + "\n")
    began = live_visit.time.monotonic()
    visit(tmp_path, Mouse(), [], seconds=0.2).follow(cmds)
    assert live_visit.time.monotonic() - began < 5
