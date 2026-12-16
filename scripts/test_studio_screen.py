"""The stand-in for Xvfb that puts a seat job's virtual screen on the graphics card."""
import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import studio_seat  # noqa: E402

SHIM = Path(__file__).resolve().parent / "studio_screen" / "Xvfb"
ARGS = [":57", "-screen", "0", "3200x1900x24", "-ac"]


def fake(folder: Path, name: str) -> None:
    """A program that records how it was started (and, for sway, the config it was given)."""
    tool = folder / name
    tool.write_text(
        f"#!{sys.executable}\n"
        "import json, os, sys\n"
        f"row = {{'name': {name!r}, 'argv': sys.argv[1:], 'display': os.environ.get('DISPLAY'),\n"
        "       'wayland': os.environ.get('WAYLAND_DISPLAY'), 'runtime': os.environ.get('XDG_RUNTIME_DIR')}\n"
        "if '-c' in sys.argv: row['config'] = open(sys.argv[sys.argv.index('-c') + 1]).read()\n"
        "print(json.dumps(row))\n")
    tool.chmod(0o755)


def start(tmp_path: Path, args=ARGS, tools=("sway", "Xwayland", "Xvfb"), **env) -> dict:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    for name in tools:
        fake(bin_dir, name)
    node = tmp_path / "renderD128"
    node.write_text("")
    done = subprocess.run(
        [sys.executable, str(SHIM), *args], capture_output=True, text=True, timeout=30,
        env={"PATH": f"{SHIM.parent}:{bin_dir}", "HOME": str(tmp_path), "DISPLAY": ":0",
             "WAYLAND_DISPLAY": "wayland-1", "XDG_RUNTIME_DIR": "/run/user/1", "TMPDIR": str(tmp_path), "STUDIO_SCREEN_RENDER": str(node), **env})
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_the_screen_is_drawn_by_the_graphics_card_at_the_size_asked_for(tmp_path):
    row = start(tmp_path)
    assert row["name"] == "sway"
    assert "resolution 3200x1900" in row["config"]
    assert "exec Xwayland :57 -geometry 3200x1900" in row["config"]
    assert row["wayland"] is None and row["display"] is None  # never a window on the desktop
    assert row["runtime"] != "/run/user/1"  # nor a compositor socket among the desktop's


def test_without_a_graphics_card_or_its_programs_it_is_plain_xvfb(tmp_path):
    for case, kwargs in (("off", {"STUDIO_SEAT_GPU": "0"}), ("no card", {"STUDIO_SCREEN_RENDER": "/nonexistent"}),
                         ("no sway", {"tools": ("Xwayland", "Xvfb")})):
        folder = tmp_path / case.replace(" ", "-")
        folder.mkdir()
        row = start(folder, **kwargs)
        assert (row["name"], row["argv"]) == ("Xvfb", ARGS), case


def test_a_call_it_does_not_understand_goes_to_plain_xvfb(tmp_path):
    for n, args in enumerate(([":57"], [":57", "-screen", "0", "big", "-ac"], ["-help"],
                              [":57", "-screen", "0", "800x600x24", "-nolisten", "tcp"])):
        folder = tmp_path / str(n)
        folder.mkdir()
        row = start(folder, args=args)
        assert (row["name"], row["argv"]) == ("Xvfb", args)


def test_a_seat_job_finds_the_stand_in_first_and_the_path_is_put_back(tmp_path):
    before = os.environ["PATH"]
    with patch.dict(os.environ, {"STUDIO_SEAT_BUSY": "false", "STUDIO_SEAT_LOGS": str(tmp_path)}):
        os.environ.pop("STUDIO_SEAT", None)
        with studio_seat.held(False, root=tmp_path):
            assert subprocess.run("command -v Xvfb", shell=True, capture_output=True,
                                  text=True).stdout.strip() == str(SHIM)
    assert os.environ["PATH"] == before
