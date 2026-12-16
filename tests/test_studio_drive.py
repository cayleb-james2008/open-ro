"""studio_drive: commands become frames, in order, and quit ends the session."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import studio_drive  # noqa: E402


def test_each_command_writes_its_frame_and_quit_stops(tmp_path, capsys):
    place = tmp_path / "game.rbxlx"
    place.write_text("<roblox/>")
    out = tmp_path / "s"
    out.mkdir()
    (out / "cmd").write_text("shop 0.1 0.9\nsettle wait 1\nquit\nnever 0.5 0.5\n")

    assert studio_drive.drive(place, out, idle=5, dry_run=True) == 0

    assert (out / "shot_shop.png").is_file() and (out / "shot_settle.png").is_file()
    assert not (out / "shot_never.png").exists()
    assert "did shop 0.1 0.9" in capsys.readouterr().out

def test_live_branch_starts_with_desktop_view(tmp_path, monkeypatch):
    p = studio_drive.panel
    def start(place, persona, out, **kw):
        (out / "frames").mkdir()
        (out / "frames/step_000.png").write_bytes(b"frame")
        (out / "cmd").write_text("quit\n")
    called = []
    monkeypatch.setattr(p.studio, "cmd_start", start)
    monkeypatch.setattr(p, "start_play", lambda place, out, phone: called.append(phone))
    monkeypatch.setattr(p, "close_studio", lambda out: None)
    studio_drive.drive(tmp_path / "p.rbxlx", tmp_path)
    assert called == [False]


def test_a_bad_line_is_reported_and_the_session_goes_on(tmp_path, capsys):
    place = tmp_path / "game.rbxlx"
    place.write_text("<roblox/>")
    out = tmp_path / "s"
    out.mkdir()
    (out / "cmd").write_text("buy 0.5\n\nx wait soon\ny wait\nz a b\n../up 0.5 0.5\nshop 0.1 0.9\nquit\n")

    assert studio_drive.drive(place, out, idle=5, dry_run=True) == 0

    assert (out / "shot_shop.png").is_file()
    printed = capsys.readouterr().out
    assert printed.count("bad line") == 5 and "buy 0.5" in printed


def test_phone_flag_starts_a_phone_view(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(studio_drive, "drive", lambda place, out, **kw: seen.append(kw) or 0)
    monkeypatch.setattr(sys, "argv", ["studio_drive.py", "p.rbxlx", str(tmp_path), "--phone"])
    assert studio_drive.main() == 0 and seen == [{"phone": True}]


def test_live_phone_session_uses_the_phone_view(tmp_path, monkeypatch):
    p = studio_drive.panel
    def start(place, persona, out, **kw):
        (out / "frames").mkdir()
        (out / "frames/step_000.png").write_bytes(b"frame")
        (out / "cmd").write_text("quit\n")
    called = []
    monkeypatch.setattr(p.studio, "cmd_start", start)
    monkeypatch.setattr(p, "start_play", lambda place, out, phone: called.append(phone))
    monkeypatch.setattr(p, "close_studio", lambda out: None)
    studio_drive.drive(tmp_path / "p.rbxlx", tmp_path, phone=True)
    assert called == [True]
