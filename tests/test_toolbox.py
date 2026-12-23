"""Fetching tools: only the right file is taken, and nothing in it can land outside its folder."""

import hashlib
import io
import os
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from openro import store, toolbox  # noqa: E402


def packed(files: dict) -> bytes:
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:bz2") as box:
        for name, (data, mode) in files.items():
            row = tarfile.TarInfo(name)
            row.size, row.mode = len(data), mode
            box.addfile(row, io.BytesIO(data))
        link = tarfile.TarInfo("voice/bin/link")
        link.type, link.linkname = tarfile.SYMTYPE, "/etc/passwd"
        box.addfile(link)
    return out.getvalue()


class Unpacking(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name) / "tools" / "voice-1"
        self.home.parent.mkdir()

    def test_only_the_named_files_and_only_inside_the_folder(self):
        toolbox.unpack(packed({
            "voice/bin/speak": (b"program", 0o755), "voice/lib/data.txt": (b"data", 0o644), "voice/docs/long.md": (b"no", 0o644),
            "voice/bin/../../../out.txt": (b"bad", 0o644), "voice/bin/x/../../../../out.txt": (b"bad", 0o644),
        }), ["bin/", "lib/"], self.home)
        there = sorted(p.relative_to(self.home).as_posix() for p in self.home.rglob("*") if not p.is_dir())
        self.assertEqual(there, ["bin/speak", "lib/data.txt"])
        self.assertEqual(sorted(p.name for p in self.home.parent.parent.rglob("*.txt")), ["data.txt"])
        if os.name != "nt":
            self.assertTrue(os.access(self.home / "bin/speak", os.X_OK))
            self.assertFalse(os.access(self.home / "lib/data.txt", os.X_OK))

    def test_a_new_version_leaves_nothing_of_the_old_one(self):
        toolbox.unpack(packed({"voice/bin/old": (b"1", 0o755)}), ["bin/"], self.home)
        toolbox.unpack(packed({"voice/bin/new": (b"2", 0o755)}), ["bin/"], self.home)
        self.assertEqual([p.name for p in (self.home / "bin").iterdir()], ["new"])


class Fetching(unittest.TestCase):
    def test_a_file_that_is_not_the_known_one_is_thrown_away(self):
        right = packed({"voice/bin/speak": (b"program", 0o755)})
        pin = {"voice": {"version": "1", "keep": ["bin/"], "program": "bin/speak", "files": {
            "any": {"url": "https://example.com/voice", "bytes": len(right), "sha256": hashlib.sha256(right).hexdigest()}}}}
        with tempfile.TemporaryDirectory() as temp, mock.patch.dict(os.environ, {"OPENRO_HOME": temp}), \
                mock.patch.object(toolbox, "pins", lambda: pin):
            with mock.patch.object(toolbox, "fetch", lambda *_: right[:-1] + b"x"), self.assertRaises(store.Stop):
                toolbox.install("voice")
            self.assertFalse((Path(temp) / "tools" / "voice-1").exists())
            with mock.patch.object(toolbox, "fetch", lambda *_: right):
                self.assertTrue(toolbox.install("voice").startswith(str(Path(temp) / "tools" / "voice-1")))

    def test_each_computer_gets_the_version_its_download_is(self):
        for name, pin in toolbox.pins().items():
            for kind, file in pin["files"].items():
                with self.subTest(name, kind=kind), mock.patch.object(toolbox, "machine", lambda: kind):
                    version = toolbox.version_of(pin)
                    self.assertEqual(version, file.get("version", pin["version"]))
                    if name in ("rojo", "lune", "stylua", "selene"):  # their addresses say which version they are
                        self.assertIn(f"/{version}/" if name == "selene" else f"/v{version}/", file["url"])


if __name__ == "__main__":
    unittest.main()
