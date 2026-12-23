"""The game code people get: the empty game passes its own tests, and a new game builds and passes the check."""

import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from openro import build, cli, toolbox  # noqa: E402


@unittest.skipUnless(toolbox.find("lune") and toolbox.find("rojo") or os.environ.get("CI"), "run ./ro start first")
class GameCode(unittest.TestCase):
    def test_the_empty_game(self):
        script = ROOT / "starter" / "tests" / "run.luau"
        done = subprocess.run([toolbox.need("lune"), "run", str(script)], cwd=script.parent, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=900, check=False)
        self.assertEqual(done.returncode, 0, (done.stdout + done.stderr)[-3000:])

    def test_a_new_game_builds_and_passes_the_check(self):
        tools = {name: toolbox.find(name) for name in toolbox.pins()}  # before the private folder is another one
        with tempfile.TemporaryDirectory() as home, \
                mock.patch.dict(os.environ, OPENRO_GAMES=f"{home}/games", OPENRO_HOME=f"{home}/private"), \
                mock.patch.object(toolbox, "find", tools.get):
            for words in (["new", "Lemon Island"], ["build"], ["check"]):
                said = io.StringIO()
                with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
                    code = cli.main(words)
                self.assertFalse(code, f"./ro {' '.join(words)}\n{said.getvalue()[-3000:]}")
            self.assertGreater(build.place_file("lemon-island").stat().st_size, 50_000)


if __name__ == "__main__":
    unittest.main()
