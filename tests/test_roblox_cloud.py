"""The key goes only to Roblox (or a local stand-in), and is never printed."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

CLOUD = Path(__file__).resolve().parents[1] / "scripts" / "roblox_cloud.py"


class Roblox(BaseHTTPRequestHandler):
    seen = []

    def reply(self, code, body, **headers):
        self.send_response(code)
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.seen.append((self.path, self.headers["x-api-key"]))
        if "/places/1/" in self.path:
            self.reply(403, {"message": f"bad key {self.headers['x-api-key']}"})
        elif "/places/2/" in self.path:
            self.reply(307, {}, Location="http://127.0.0.1:1/steal")
        elif "/places/3/" in self.path:
            self.reply(502, {"message": "bad gateway"})
        elif "/places/4/" in self.path:
            self.reply(200, {"path": "universes/5/tasks/flaky", "state": "PROCESSING"})
        elif self.path.startswith("/universes/v1/"):
            self.reply(200, {"versionNumber": 7})
        else:
            self.reply(200, {"path": "universes/5/tasks/t", "state": "PROCESSING"})

    hiccups = []

    def do_GET(self):
        if "/places/4/" in self.path or "universes/5/tasks/flaky" in self.path:
            self.hiccups.append(self.path)
            if len(self.hiccups) == 1:
                return self.reply(502, {"message": "bad gateway"})
            if len(self.hiccups) == 2:
                return self.connection.close()  # and a dropped connection
        if self.path.endswith("/logs"):
            self.reply(200, {"luauExecutionSessionTaskLogs": [{"messages": ["hello from the place"]}]})
        else:
            self.reply(200, {"path": "universes/5/tasks/t", "state": "COMPLETE", "output": {"results": [42]}})

    def log_message(self, *args):
        pass


class RobloxCloudTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Roblox)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.dir = Path(tempfile.mkdtemp())
        (cls.dir / "key").write_text("SECRET-KEY\n")
        (cls.dir / "place.rbxlx").write_text("<roblox/>")
        (cls.dir / "s.luau").write_text("return 42")
        cls.env = dict(os.environ, ROBLOX_CLOUD_KEY_FILE=str(cls.dir / "key"), ROBLOX_CLOUD_POLL="0.01",
                       ROBLOX_CLOUD_BASE=f"http://127.0.0.1:{cls.server.server_port}",
                       GAME_RUN_HOME=str(cls.dir / "runs"))

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def cloud(self, *args, **env):
        out = subprocess.run([sys.executable, str(CLOUD), *args], env={**self.env, **env},
                             capture_output=True, text=True, timeout=60)
        self.assertNotIn("SECRET-KEY", out.stdout + out.stderr)
        return out

    def test_each_universe_is_reached_with_its_own_key(self):
        home = self.dir / "home"
        secrets = home / ".config/openro-cloud/secrets"
        secrets.mkdir(parents=True)
        (secrets / "opencloud_api_key").write_text("FIRST-KEY")
        (secrets / "second_key").write_text("SECRET-KEY")
        (secrets.parent / "universes.json").write_text('{"222": "second_key"}')
        env = {name: value for name, value in self.env.items() if name != "ROBLOX_CLOUD_KEY_FILE"}
        env["HOME"] = str(home)
        for universe, key in (("111", "FIRST-KEY"), ("222", "SECRET-KEY")):
            out = subprocess.run([sys.executable, str(CLOUD), "publish", str(self.dir / "place.rbxlx"),
                                  "--universe", universe], env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertEqual(Roblox.seen[-1][1], key)
            self.assertNotIn(key, out.stdout + out.stderr)

    def test_test_uploads_a_saved_build_and_runs_on_that_version(self):
        start = len(Roblox.seen)
        out = self.cloud("test", str(self.dir / "place.rbxlx"), str(self.dir / "s.luau"))
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("2 of 2 passed", out.stdout)
        paths = [path for path, _ in Roblox.seen[start:]]
        self.assertIn("versionType=Saved", paths[0])
        self.assertTrue(all("/versions/7/luau-execution-session-tasks" in path for path in paths[1:]), paths)
        real = self.cloud("test", str(self.dir / "place.rbxlx"), "--universe", "5")
        self.assertEqual(real.returncode, 2)

    def test_a_wrapped_key_file_is_never_printed(self):
        (self.dir / "wrapped").write_text("SECRET-\nKEY\n")
        out = self.cloud("publish", str(self.dir / "place.rbxlx"), ROBLOX_CLOUD_KEY_FILE=str(self.dir / "wrapped"))
        self.assertEqual(out.returncode, 0, out.stderr)

    def test_publish_saves_unless_told_to_go_live(self):
        self.assertIn("Saved version 7", self.cloud("publish", str(self.dir / "place.rbxlx")).stdout)
        self.assertIn("versionType=Saved", Roblox.seen[-1][0])
        self.cloud("publish", str(self.dir / "place.rbxlx"), "--live")
        self.assertIn("versionType=Published", Roblox.seen[-1][0])

    def test_a_live_publish_of_a_known_game_is_logged(self):
        root = Path(tempfile.mkdtemp())
        repo = root / "game"
        (repo / "build").mkdir(parents=True)
        (repo / "build/out.rbxlx").write_text("<roblox/>")
        git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t"]
        for command in (["init", "-q"], ["add", "."], ["commit", "-qm", "x"]):
            subprocess.run([*git, *command], check=True)
        head = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        games = {"mine": {"dir": str(repo), "universeId": 50, "placeId": 60},
                 "down": {"dir": str(repo), "universeId": 51, "placeId": 3}}
        (root / "games.json").write_text(json.dumps(games))
        env = {"FACTORY_GAMES": str(root / "games.json"), "GAME_RUN_HOME": str(root / "runs")}
        place = str(repo / "build/out.rbxlx")

        def rows():
            log = root / "runs/game-runs.jsonl"
            return [json.loads(line) for line in log.read_text().splitlines()] if log.is_file() else []

        def publish(universe, at, *flags):
            return self.cloud("publish", place, "--universe", universe, "--place", at, *flags, **env)

        publish("50", "60")  # only saved
        publish("50", "61", "--live")  # another place of that universe has versions of its own
        publish("99", "60", "--live")  # not a game we know
        games["refused"] = {"dir": str(repo), "universeId": 52, "placeId": 1}
        (root / "games.json").write_text(json.dumps(games))
        self.assertNotEqual(publish("52", "1", "--live").returncode, 0)  # a 403 changed nothing
        self.assertEqual(rows(), [])
        self.assertEqual(publish("50", "60", "--live").returncode, 0)
        self.assertEqual([(r["game"], r["version"], r["commit"]) for r in rows()], [("mine", 7, head)])
        self.assertNotEqual(publish("51", "3", "--live").returncode, 0)  # no clear answer: it may be live
        self.assertEqual([(r["game"], r["version"]) for r in rows()][1:], [("down", None)])
        (root / "save.luau").write_text("game:GetService('AssetService'):SavePlaceAsync()")
        out = self.cloud("run", str(root / "save.luau"), "--universe", "50", "--place", "60", "--live", **env)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual([(r["game"], r["version"]) for r in rows()][2:], [("mine", None)])
        self.assertIn("record-publish mine", out.stderr)

    def test_one_games_build_is_never_published_over_another(self):
        root = Path(tempfile.mkdtemp())
        games = {}
        for n, name in enumerate(("mine", "other")):
            repo = root / name
            (repo / "build").mkdir(parents=True)
            (repo / "build/out.rbxlx").write_text("<roblox/>")
            git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t"]
            for command in (["init", "-q"], ["add", "."], ["commit", "-qm", name]):
                subprocess.run([*git, *command], check=True)
            games[name] = {"dir": str(repo), "universeId": 70 + n, "placeId": 80 + n}
        # a copy of the other game outside its folder (an agent's worktree) is still the other game
        subprocess.run(["git", "-C", str(root / "other"), "worktree", "add", "-q", "--detach", str(root / "wt")], check=True)
        (root / "wt/build").mkdir(exist_ok=True)
        (root / "wt/build/out.rbxlx").write_text("<roblox/>")
        (root / "games.json").write_text(json.dumps(games))
        env = {"FACTORY_GAMES": str(root / "games.json"), "GAME_RUN_HOME": str(root / "runs")}
        for place in (root / "other/build/out.rbxlx", root / "wt/build/out.rbxlx"):
            sent = len(Roblox.seen)
            out = self.cloud("publish", str(place), "--universe", "70", "--place", "80", "--live", **env)
            self.assertNotEqual(out.returncode, 0, out.stdout)
            self.assertIn("other", out.stderr)
            self.assertEqual(len(Roblox.seen), sent, "nothing was sent")
        own = self.cloud("publish", str(root / "mine/build/out.rbxlx"), "--universe", "70", "--place", "80", "--live", **env)
        self.assertEqual(own.returncode, 0, own.stderr)

    def test_run_prints_logs_and_returns(self):
        out = self.cloud("run", str(self.dir / "s.luau"))
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("hello from the place", out.stdout)
        self.assertIn("COMPLETE [42]", out.stdout)

    def test_a_hiccup_while_waiting_for_a_result_does_not_lose_the_run(self):
        self.addCleanup(Roblox.hiccups.clear)
        done = self.cloud("run", str(self.dir / "s.luau"), "--universe", "5", "--place", "4")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("hello from the place", done.stdout)

    def test_a_saving_script_needs_live_on_a_real_game(self):
        (self.dir / "save.luau").write_text("game:GetService('AssetService'):SavePlaceAsync()")
        before = len(Roblox.seen)
        out = self.cloud("run", str(self.dir / "save.luau"), "--universe", "9", "--place", "9")
        self.assertIn("players get at once", out.stderr)
        self.assertEqual(len(Roblox.seen), before)
        self.assertEqual(self.cloud("run", str(self.dir / "save.luau")).returncode, 0)  # the test game may save

    def test_a_refusal_fails_without_showing_the_key(self):
        out = self.cloud("publish", str(self.dir / "place.rbxlx"), "--place", "1")
        self.assertEqual(out.returncode, 1)
        self.assertIn("403", out.stderr)

    def test_the_key_never_follows_a_redirect_or_another_host(self):
        self.assertIn("307", self.cloud("publish", str(self.dir / "place.rbxlx"), "--place", "2").stderr)
        out = self.cloud("run", str(self.dir / "s.luau"), ROBLOX_CLOUD_BASE="https://example.com")
        self.assertIn("only goes to Roblox", out.stderr)


if __name__ == "__main__":
    unittest.main()
