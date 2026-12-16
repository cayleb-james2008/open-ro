"""r15_anim_forge.py's command line, run on a copy so a build can only ever write under tmp_path."""
import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).with_name("r15_anim_forge.py")


def test_help_never_builds(tmp_path):
    copied = tmp_path / "scripts" / SCRIPT.name
    copied.parent.mkdir()
    shutil.copy(SCRIPT, copied)
    for args in (["--help"], ["--no-such-flag"]):
        done = subprocess.run([sys.executable, str(copied), *args], env=dict(os.environ, HOME=str(tmp_path)),
                              capture_output=True, text=True, timeout=60)
        assert done.returncode == (0 if args == ["--help"] else 2), done.stderr
        assert not (tmp_path / "assets").exists()


def test_a_build_formats_its_output_when_stylua_is_there(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("r15_anim_forge_cli_test", SCRIPT)
    forge = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(forge)
    monkeypatch.setattr(forge, "ASSETS_OUT", str(tmp_path / "out"))
    monkeypatch.setattr(forge, "emit_luau", lambda json_dir: "return   1\n")
    stylua = tmp_path / "stylua"
    stylua.write_text("#!/bin/sh\necho 'return 1' > \"$1\"\n")
    stylua.chmod(0o755)
    monkeypatch.setattr(shutil, "which", lambda name: str(stylua) if name == "stylua" else None)
    forge.main([])
    assert (tmp_path / "out" / "R15AnimBank.luau").read_text() == "return 1\n"

    monkeypatch.setattr(shutil, "which", lambda name: None)
    forge.main([])
    assert (tmp_path / "out" / "R15AnimBank.luau").read_text() == "return   1\n"
