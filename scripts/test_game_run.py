"""Real run of game_run.py on a throwaway git game; only Roblox's publish address is stood in."""

import fcntl
import hashlib
import http.server
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).with_name("game_run.py")


SHORT_WAIT = """
import runpy, sys
script = sys.argv.pop(1)
sys.path.insert(0, script.rsplit("/", 1)[0])
import studio_seat
real = studio_seat.held
studio_seat.held = lambda publish, wait, root: real(publish, wait=1, root=root)
sys.argv[0] = script
runpy.run_path(script, run_name="__main__")
"""


class Roblox(http.server.BaseHTTPRequestHandler):
    posts: list = []
    types: list = []
    reply = b'{"versionNumber": 7}'
    status = 200
    headers_out: dict = {}
    gets: list = []
    on_post = None  # called once the upload has arrived, before any reply

    def do_GET(self):
        Roblox.gets.append((self.path, self.headers.get("x-api-key")))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"versionNumber": 7}')

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        Roblox.posts.append((self.path, self.headers["x-api-key"], body))
        Roblox.types.append(self.headers["Content-Type"])
        if Roblox.on_post:
            Roblox.on_post()
        try:
            self.send_response(Roblox.status)
            for name, value in Roblox.headers_out.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(Roblox.reply)
        except OSError:  # the run was stopped while waiting
            pass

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
        Roblox.posts, Roblox.gets, Roblox.types = [], [], []
        Roblox.reply, Roblox.status, Roblox.headers_out, Roblox.on_post = b'{"versionNumber": 7}', 200, {}, None

    def log_rows(self):
        log = self.tmp / "game-runs.jsonl"
        return [json.loads(r) for r in log.read_text().splitlines()] if log.is_file() else []

    def head(self):
        return subprocess.run(["git", "-C", str(self.repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()

    def run_game(self, *args, key="secret-key", short_wait=False, home=None, wrapper=None, **game):
        cfg = {"dir": str(self.repo), "checks": ["grep -q ok src.luau"], "build": "cp src.luau build/out.rbxlx",
               "out": "build/out.rbxlx", "studio": ["true"], "universeId": 1, "placeId": 2, **game}
        (self.tmp / "games.json").write_text(json.dumps({"g": cfg}))
        keyfile = self.tmp / "key"
        if key:
            keyfile.write_text(key + "\n")
        env = dict(os.environ, GAME_RUN_GAMES=str(self.tmp / "games.json"), GAME_RUN_KEY=str(keyfile),
                   GAME_RUN_API=self.url, GAME_RUN_HOME=str(self.tmp), STUDIO_SEAT_BUSY="false")
        if home:  # let game_run find the key itself, as it does outside tests
            del env["GAME_RUN_KEY"]
            env["HOME"] = str(home)
        program = [sys.executable, str(SCRIPT)]
        if wrapper:
            program = [sys.executable, str(wrapper), str(SCRIPT)]
        if short_wait:  # the real script and seat; only the six-hour patience is cut to a second
            program = [sys.executable, "-c", SHORT_WAIT, str(SCRIPT)]
        self.child = subprocess.Popen([*program, "g", *args], env=env, stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE, text=True)
        out, err = self.child.communicate(timeout=60)
        return subprocess.CompletedProcess(self.child.args, self.child.returncode, out, err)

    def test_green_run_publishes_the_built_file(self):
        r = self.run_game("--publish")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(Roblox.posts, [("/universes/v1/1/places/2/versions?versionType=Published", "secret-key", b"ok\n")])
        self.assertEqual(json.loads((self.tmp / "game-runs.jsonl").read_text())["version"], 7)
        self.assertNotIn("secret-key", r.stdout + r.stderr)

    def test_publishing_uses_the_key_mapped_to_the_universe(self):
        config = self.tmp / "home/.config/openro-cloud"
        (config / "secrets").mkdir(parents=True)
        (config / "secrets/opencloud_api_key").write_text("default-key\n")
        (config / "secrets/second_key").write_text("universe-key\n")
        (config / "universes.json").write_text('{"1": "second_key"}')
        r = self.run_game("--publish", home=self.tmp / "home")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([post[1] for post in Roblox.posts], ["universe-key"])
        self.assertNotIn("universe-key", r.stdout + r.stderr)

    def test_a_broken_key_map_stops_cleanly(self):
        config = self.tmp / "home/.config/openro-cloud"
        config.mkdir(parents=True)
        (config / "universes.json").write_text("{not json")
        r = self.run_game("--publish", home=self.tmp / "home")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("STOPPED, nothing published", r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        self.assertEqual(Roblox.posts, [])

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

    def assert_unclear(self, r):
        """Sent, but nobody can say whether Roblox has it: logged as such, no success, no traceback."""
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("PUBLISHED", r.stdout)
        self.assertNotIn("Traceback", r.stderr)
        self.assertIn("No clear answer", r.stderr)
        self.assertEqual([row["version"] for row in self.log_rows()], [None])

    def test_success_names_the_exact_file_and_commit(self):
        digest = hashlib.sha256(b"ok\n").hexdigest()
        r = self.run_game("--publish")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(f"PUBLISHED g version 7 (commit {self.head()}, sha256 {digest})", r.stdout)
        self.assertEqual([(row["commit"], row["sha256"]) for row in self.log_rows()], [(self.head(), digest)])

    def test_a_local_build_names_its_file_and_says_when_work_is_unsaved(self):
        (self.repo / "src.luau").write_text("ok unsaved\n")
        r = self.run_game()
        digest = hashlib.sha256(b"ok unsaved\n").hexdigest()
        self.assertIn(f"commit {self.head()} plus uncommitted changes, sha256 {digest}", r.stdout)

    def test_reply_without_a_version_number_is_not_success(self):
        for reply in (b'{"versionNumber": null}', b"[]"):
            with self.subTest(reply=reply):
                (self.tmp / "game-runs.jsonl").unlink(missing_ok=True)
                Roblox.reply = reply
                self.assert_unclear(self.run_game("--publish"))

    def test_cut_off_reply_is_recorded(self):
        Roblox.headers_out, Roblox.reply = {"Content-Length": "500"}, b'{"vers'
        self.assert_unclear(self.run_game("--publish"))

    def test_server_error_is_reported_as_unclear(self):
        Roblox.status = 502
        self.assert_unclear(self.run_game("--publish"))

    def test_refusal_is_not_logged_and_never_echoes_the_key(self):
        Roblox.status, Roblox.reply = 403, b"bad key secret-key"
        r = self.run_game("--publish")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("nothing published", r.stderr)
        self.assertNotIn("secret-key", r.stdout + r.stderr)
        self.assertEqual(self.log_rows(), [])

    def test_redirect_is_not_followed_with_the_key(self):
        Roblox.status, Roblox.headers_out = 302, {"Location": "/elsewhere"}
        r = self.run_game("--publish")
        self.assertEqual(Roblox.gets, [])
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("PUBLISHED", r.stdout)

    def test_run_stopped_during_the_upload_is_recorded(self):
        for sig in (signal.SIGTERM, signal.SIGINT):
            with self.subTest(signal=sig.name):
                (self.tmp / "game-runs.jsonl").unlink(missing_ok=True)

                def stop():
                    os.kill(self.child.pid, sig)
                    time.sleep(1)

                Roblox.on_post = stop
                r = self.run_game("--publish")
                self.assertNotEqual(r.returncode, 0)
                self.assertEqual([row["version"] for row in self.log_rows()], [None])

    def test_unwritable_log_stops_before_anything_is_sent(self):
        (self.tmp / "game-runs.jsonl").touch(mode=0o400)
        r = self.run_game("--publish")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(Roblox.posts, [])

    def test_log_lost_after_the_upload_still_says_published(self):
        def break_log():
            (self.tmp / "game-runs.jsonl").unlink(missing_ok=True)
            (self.tmp / "game-runs.jsonl").mkdir()

        Roblox.on_post = break_log
        r = self.run_game("--publish")
        self.assertIn("PUBLISHED g version 7", r.stdout)
        self.assertIn("NOT LOGGED", r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        self.assertNotEqual(r.returncode, 0)

    def test_empty_build_is_not_published(self):
        self.assertNotEqual(self.run_game("--publish", build=": > build/out.rbxlx").returncode, 0)
        self.assertEqual(Roblox.posts, [])

    def test_busy_studio_seat_says_nothing_was_published(self):
        with open(self.tmp / "studio-seat.lock", "a") as seat:
            fcntl.flock(seat, fcntl.LOCK_EX)
            r = self.run_game("--publish", short_wait=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("nothing published", r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        self.assertEqual(Roblox.posts, [])

    def test_a_game_on_the_second_account_is_tested_there_without_waiting_for_the_first(self):
        seat = self.tmp / "seat.py"
        seat.write_text("import subprocess, sys\n"
                        "open(sys.argv[0] + '.log', 'a').write(' '.join(sys.argv[1:sys.argv.index('--')]) + '\\n')\n"
                        "sys.exit(subprocess.run(sys.argv[sys.argv.index('--') + 1:]).returncode)\n")
        with mock.patch.dict(os.environ, {"GAME_RUN_SEAT": str(seat)}), open(self.tmp / "studio-seat.lock", "a") as busy:
            fcntl.flock(busy, fcntl.LOCK_EX)  # seat 1 is taken; that must not matter
            r = self.run_game("--publish", short_wait=True, seat=2, studio=["mkdir -p build && echo played > build/played.txt"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        jobs = (self.tmp / "seat.py.log").read_text()
        self.assertIn("--seat 2", jobs)
        self.assertIn("--limit 7200", jobs)  # the seat ends a long job safely; game_run must not kill it first
        self.assertEqual((self.repo / "build/played.txt").read_text(), "played\n")
        self.assertEqual(len(Roblox.posts), 1)

    def test_studio_a_failed_capture_left_open_is_closed(self):
        wrapper = self.tmp / "wrapper.py"
        wrapper.write_text("import os, runpy, sys\n"
                           "script = sys.argv.pop(1)\n"
                           "sys.path.insert(0, script.rsplit('/', 1)[0])\n"
                           "import studio_seat\n"
                           "studio_seat.close_leftovers = lambda mark, any_place=False: open(os.environ['CLOSED'], 'a')"
                           ".write(f'{bool(mark)} {any_place}\\n')\n"
                           "sys.argv[0] = script\n"
                           "runpy.run_path(script, run_name='__main__')\n")
        closed = self.tmp / "closed.txt"
        with mock.patch.dict(os.environ, {"CLOSED": str(closed)}):
            r = self.run_game("--publish", studio=["false"], wrapper=wrapper)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(closed.read_text(), "True True\n")

    def test_binary_place_is_sent_as_binary(self):
        r = self.run_game("--publish", build="cp src.luau build/out.rbxl", out="build/out.rbxl")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(Roblox.types, ["application/octet-stream"])

    def test_a_damaged_log_line_stops_with_a_message(self):
        (self.tmp / "game-runs.jsonl").write_text('{"game":"g","ver')
        r = self.run_game("--publish")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("STOPPED, nothing published", r.stderr)
        self.assertIn("damaged", r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        self.assertEqual(Roblox.posts, [])

    def test_an_unknown_last_publish_has_to_be_reconciled_first(self):
        (self.tmp / "game-runs.jsonl").write_text(
            json.dumps({"game": "g", "version": None, "commit": self.head()}) + "\n")
        r = self.run_game("--publish")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("record-publish g --version", r.stderr)
        self.assertEqual(Roblox.posts, [])

    def test_a_closed_terminal_does_not_stop_the_release(self):
        (self.tmp / "games.json").write_text(json.dumps({"g": {
            "dir": str(self.repo), "checks": ["sleep 1; echo checked; echo warned >&2"],
            "build": "cp src.luau build/out.rbxlx", "out": "build/out.rbxlx", "studio": ["echo playing"],
            "universeId": 1, "placeId": 2}}))
        (self.tmp / "key").write_text("secret-key")
        env = dict(os.environ, GAME_RUN_GAMES=str(self.tmp / "games.json"), GAME_RUN_KEY=str(self.tmp / "key"),
                   GAME_RUN_API=self.url, GAME_RUN_HOME=str(self.tmp), STUDIO_SEAT_BUSY="false")
        child = subprocess.Popen([sys.executable, str(SCRIPT), "g", "--publish"], env=env,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        child.stdout.close()
        child.stderr.close()
        self.assertEqual(child.wait(60), 0)
        self.assertEqual(len(Roblox.posts), 1)
        log = (self.tmp / "game-run-g.log").read_text()
        for text in ("checked", "warned", "playing", "PUBLISHED g version 7"):
            self.assertIn(text, log)
        self.assertNotIn("secret-key", log)

    def test_missing_key_says_what_to_do(self):
        r = self.run_game("--publish", key="")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("publish key", r.stderr)


if __name__ == "__main__":
    unittest.main()
