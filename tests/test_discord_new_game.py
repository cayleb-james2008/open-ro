"""One command prepares a new game's bot folder and opens its setup page; it never talks to Discord itself."""
import json
import os
import signal
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "scripts" / "discord_new_game.py"

FAKE_APP = """#!/usr/bin/env python3
import sys, http.server
port = int(sys.argv[sys.argv.index("--port") + 1])
import os
quiet = " ".join(n for n in ("OPENRO_NO_STUDIO", "OPENRO_NO_AUTO_PLUGIN") if os.environ.get(n) == "1")
open(sys.argv[sys.argv.index("--data-dir") + 1] + "/argv", "a").write(" ".join(sys.argv[1:]) + " " + quiet + "\\n")
class Ok(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers()
    def log_message(self, *a):
        pass
http.server.HTTPServer(("127.0.0.1", port), Ok).serve_forever()
"""


class DiscordNewGameTest(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        linked = self.home / "other/discord"
        linked.mkdir(parents=True)
        (linked / "hub_url").write_text("https://hub.example\n")
        self.games = self.home / "games.json"
        self.games.write_text(json.dumps({"old": {"discord": str(self.home / "other")},
                                          "forge": {"discord": "~/games/forge"}}))
        app = self.home / "openro-rs"
        app.write_text(FAKE_APP)
        app.chmod(0o755)
        self.env = dict(os.environ, HOME=str(self.home), OPENRO_BIN=str(app))
        self.env.pop("OPENRO_DISCORD_HUB", None)
        self.folder = self.home / "games/forge"

    def tearDown(self):
        record = self.folder / "discord/setup.json"
        if record.is_file():
            try:
                os.kill(json.loads(record.read_text())["pid"], signal.SIGKILL)
            except (ProcessLookupError, KeyError):
                pass

    def tool(self, *args, code=0):
        out = subprocess.run([sys.executable, str(TOOL), *args, "--games", str(self.games)], env=self.env,
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, code, out.stdout + out.stderr)
        return out.stdout

    def test_prepares_the_folder_opens_the_page_once_and_lists_the_human_steps(self):
        text = self.tool("forge", "--name", "Forge Sim")
        state = self.folder / "discord"
        self.assertTrue((state / "agent_reads_messages").is_file())
        self.assertEqual((state / "hub_url").read_text().strip(), "https://hub.example")
        flavor = json.loads((state / "game.json").read_text())
        self.assertIn("Forge Sim", flavor["about"])
        self.assertNotIn("card", json.dumps(flavor).lower().replace("card-pulls", ""))
        record = json.loads((state / "setup.json").read_text())
        self.assertIn(f"http://127.0.0.1:{record['port']}", text)
        self.assertIn("Add Discord automation", text)
        self.assertIn("Authorize", text)
        self.assertIn("never expire", text)
        again = self.tool("forge")
        self.assertIn(f"http://127.0.0.1:{record['port']}", again)
        started = (self.folder / "argv").read_text().splitlines()
        self.assertEqual(len(started), 1)
        self.assertIn("OPENRO_NO_STUDIO OPENRO_NO_AUTO_PLUGIN", started[0])  # never steals the live Studio

    def test_an_owner_written_flavor_and_an_unregistered_slug(self):
        (self.folder / "discord").mkdir(parents=True)
        (self.folder / "discord/game.json").write_text('{"about": "mine"}')
        self.tool("forge", "--no-launch")
        self.assertEqual((self.folder / "discord/game.json").read_text(), '{"about": "mine"}')
        self.tool("new-idea", "--no-launch")
        self.assertTrue((self.home / "Work/scratch/openro-games/new-idea/discord/agent_reads_messages").is_file())

    def test_a_linked_server_is_reported_not_reopened(self):
        (self.folder / "discord").mkdir(parents=True)
        (self.folder / "discord/state.json").write_text(json.dumps({"guild_id": "1", "managed": {"channel:rules": "2"}}))
        self.assertIn("already set up", self.tool("forge"))
        self.assertFalse((self.folder / "argv").exists())

    def test_bad_names_are_refused(self):
        self.tool("../etc", "--no-launch", code=1)


if __name__ == "__main__":
    unittest.main()
