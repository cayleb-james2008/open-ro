"""Real run of game_run.py on a throwaway git game; only Roblox's publish address is stood in."""

import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("game_run.py")


class Roblox(http.server.BaseHTTPRequestHandler):
    posts: list = []
    reply = b'{"versionNumber": 7}'

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        Roblox.posts.append((self.path, self.headers["x-api-key"], body))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(Roblox.reply)

    def log_message(self, *args):
        pass


class GameRun(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.repo = self.tmp / "game"
        self.repo.mkdir()
        (self.repo / "src.luau").write_text("ok\n")
        (self.repo / ".gitignore").write_text("build/\n")
        for cmd in (["init", "-q"], ["add", "."], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x"]):
            subprocess.run(["git", "-C", str(self.repo), *cmd], check=True)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Roblox)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}"
        Roblox.posts = []

    def run_game(self, *args, key="secret-key", **game):
        cfg = {"dir": str(self.repo), "checks": ["grep -q ok src.luau"], "build": "cp src.luau build/out.rbxlx",
               "out": "build/out.rbxlx", "studio": ["true"], "universeId": 1, "placeId": 2, **game}
        (self.tmp / "games.json").write_text(json.dumps({"g": cfg}))
        keyfile = self.tmp / "key"
        if key:
            keyfile.write_text(key + "\n")
        env = dict(os.environ, GAME_RUN_GAMES=str(self.tmp / "games.json"), GAME_RUN_KEY=str(keyfile),
                   GAME_RUN_API=self.url, GAME_RUN_HOME=str(self.tmp), STUDIO_SEAT_BUSY="false")
        return subprocess.run([sys.executable, str(SCRIPT), "g", *args], env=env, capture_output=True, text=True)

    def test_green_run_publishes_the_built_file(self):
        r = self.run_game("--publish")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(Roblox.posts, [("/universes/v1/1/places/2/versions?versionType=Published", "secret-key", b"ok\n")])
        self.assertEqual(json.loads((self.tmp / "game-runs.jsonl").read_text())["version"], 7)
        self.assertNotIn("secret-key", r.stdout + r.stderr)

    def test_a_release_records_what_the_factory_learned(self):
        state = self.tmp / "state.md"
        state.write_text("# g\n\n## Run log\n")
        r = self.run_game("--publish", "--used", "23, 03", "--learned", "rule 39", state=str(state))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertRegex(state.read_text(), r"- \d{4}-\d\d-\d\d version 7 \([0-9a-f]{7}\): used 23, 03; added to the playbook: rule 39\n")

    def test_a_release_with_nothing_learned_says_so(self):
        state = self.tmp / "state.md"
        state.write_text("# g\n")
        self.assertEqual(self.run_game("--publish", state=str(state)).returncode, 0)
        self.assertIn("## Run log\n", state.read_text())
        self.assertIn("used not recorded; added to the playbook: nothing", state.read_text())

    def test_without_publish_nothing_is_sent(self):
        self.assertEqual(self.run_game().returncode, 0)
        self.assertEqual(Roblox.posts, [])

    def test_planted_bug_stops_the_publish(self):
        (self.repo / "src.luau").write_text("bug\n")
        subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "bug"], check=True)
        self.assertNotEqual(self.run_game("--publish").returncode, 0)
        self.assertEqual(Roblox.posts, [])

    def test_failed_studio_playtest_stops_the_publish(self):
        self.assertNotEqual(self.run_game("--publish", studio=["false"]).returncode, 0)
        self.assertEqual(Roblox.posts, [])

    def test_no_studio_playtest_means_no_publish(self):
        self.assertNotEqual(self.run_game("--publish", studio=[]).returncode, 0)
        self.assertEqual(Roblox.posts, [])

    def test_unsaved_work_is_not_published(self):
        (self.repo / "src.luau").write_text("ok but half finished\n")
        r = self.run_game("--publish")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("uncommitted", r.stderr)
        self.assertEqual(Roblox.posts, [])

    def test_older_copy_is_not_published_over_live(self):
        git = ["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@t"]
        (self.repo / "src.luau").write_text("ok v2\n")
        subprocess.run([*git, "commit", "-qam", "v2"], check=True)
        self.assertEqual(self.run_game("--publish").returncode, 0)
        subprocess.run([*git, "reset", "-q", "--hard", "HEAD~1"], check=True)
        self.assertNotEqual(self.run_game("--publish").returncode, 0)
        self.assertEqual(len(Roblox.posts), 1)

    def test_notes_outside_the_game_sources_do_not_block(self):
        (self.repo / "notes").mkdir()
        (self.repo / "notes" / "draft.png").write_text("art in progress\n")
        r = self.run_game("--publish", sources=["src.luau"])
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_new_unsaved_file_is_not_published(self):
        (self.repo / "extra.luau").write_text("half finished\n")
        self.assertNotEqual(self.run_game("--publish").returncode, 0)
        self.assertEqual(Roblox.posts, [])

    def test_source_changed_during_the_run_is_not_published(self):
        self.assertNotEqual(self.run_game("--publish", checks=["echo sneaky >> src.luau"]).returncode, 0)
        self.assertEqual(Roblox.posts, [])

    def test_unclear_roblox_reply_still_protects_what_is_live(self):
        git = ["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@t"]
        (self.repo / "src.luau").write_text("ok v2\n")
        subprocess.run([*git, "commit", "-qam", "v2"], check=True)
        Roblox.reply = b"{}"
        self.addCleanup(setattr, Roblox, "reply", b'{"versionNumber": 7}')
        self.assertNotEqual(self.run_game("--publish").returncode, 0)
        subprocess.run([*git, "reset", "-q", "--hard", "HEAD~1"], check=True)
        self.assertNotEqual(self.run_game("--publish").returncode, 0)
        self.assertEqual(len(Roblox.posts), 1)

    def test_bad_key_file_never_prints_the_key(self):
        r = self.run_game("--publish", key="SECRET\nsecond")
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("SECRET", r.stdout + r.stderr)
        self.assertEqual(Roblox.posts, [])

    def test_stale_build_file_is_not_published(self):
        (self.repo / "build").mkdir(); (self.repo / "build/out.rbxlx").write_text("old\n")
        self.assertNotEqual(self.run_game("--publish", build="true").returncode, 0)
        self.assertEqual(Roblox.posts, [])

    def test_missing_key_says_what_to_do(self):
        r = self.run_game("--publish", key="")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("publish key", r.stderr)


if __name__ == "__main__":
    unittest.main()
