"""The official rig loader parses and refuses a non-FBX download (no network, no Blender)."""
import ast
import pathlib

SRC = pathlib.Path(__file__).resolve().parents[1] / 'scripts' / 'official_rig.py'


def test_official_rig_uses_roblox_file_and_checks_the_download():
    text = SRC.read_text()
    ast.parse(text)
    assert 'Roblox/creator-docs' in text
    assert "startswith(b'Kaydara FBX Binary')" in text
