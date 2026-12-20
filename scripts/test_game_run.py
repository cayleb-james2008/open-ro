"""Real run of game_run.py on a throwaway git game; only Roblox's publish address is stood in."""

import argparse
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

    def test_seat_2_queue_wait_is_opt_in_and_forwarded_with_the_limit(self):
        seat = self.tmp / "seat.py"
        log = self.tmp / "seat-args.log"
        seat.write_text("import subprocess, sys\n"
                        f"open({str(log)!r}, 'a').write(' '.join(sys.argv[1:sys.argv.index('--')]) + '\\n')\n"
                        "sys.exit(subprocess.run(sys.argv[sys.argv.index('--') + 1:]).returncode)\n")
        with mock.patch.dict(os.environ, {"GAME_RUN_SEAT": str(seat)}):
            r1 = self.run_game(seat=2, studio=["mkdir -p build && echo one > build/studio.txt"])
            self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
            r2 = self.run_game("--wait-seat", "30", seat=2, studio=["echo two >> build/studio.txt"])
            self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        first, second = log.read_text().splitlines()
        self.assertIn("--seat 2", first)
        self.assertIn("--limit 7200", first)
        self.assertNotIn("--wait", first)  # default: report the holder and exit 75, never queue
        self.assertIn("--wait 30", second)
        self.assertIn("--limit 7200", second)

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

    # --- gate pass reuse, light lane and Studio report validation ---

    def commit_all(self, message="change"):
        subprocess.run(["git", "-C", str(self.repo), "add", "-A"], check=True)
        subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@t",
                        "commit", "-qm", message], check=True)

    def seed_live(self, version=6, commit=None):
        row = {"at": "2026-12-18T00:00:00-0500", "game": "g", "version": version,
               "commit": commit or self.head(), "sha256": "0" * 64}
        (self.tmp / "game-runs.jsonl").write_text(json.dumps(row) + "\n")

    def pass_rows(self):
        path = self.tmp / "gate-passes.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.is_file() else []

    def marker(self, name):
        return f"sh -c 'echo x >> {self.tmp}/{name}'"

    def light_cfg(self, **overrides):
        light = {
            "ui": ["src/ui/**"],
            "always": [self.marker("always.log")],
            "specs": [{"match": ["src/ui/**"], "run": [self.marker("spec.log")]}],
            "studio": [f"sh -c 'echo narrow {{shots}} {{profiles}} >> {self.tmp}/narrow.log'"],
            "shots": "battle-motion",
            "profiles": "1920x1080",
        }
        light.update(overrides)
        return {"checks": [self.marker("full.log")],
                "studio": [self.marker("full_studio.log")],
                "light": light}

    def test_passing_gates_are_reused_on_the_same_commit_and_source_hash(self):
        self.seed_live()
        checks = f"sh -c 'echo c >> {self.tmp}/checks.log; grep -q ok src.luau'"
        studio = f"sh -c 'echo s >> {self.tmp}/studio.log'"
        r1 = self.run_game(checks=[checks], studio=[studio])
        self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
        self.assertEqual((self.tmp / "checks.log").read_text().count("\n"), 1)
        self.assertEqual((self.tmp / "studio.log").read_text().count("\n"), 1)
        rows = self.pass_rows()
        src = rows[0]["source_hash"]
        r2 = self.run_game(checks=[checks], studio=[studio])
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertIn(f"REUSED checks: passed ", r2.stdout)
        self.assertIn(f"on {self.head()} ({src})", r2.stdout)
        self.assertIn("REUSED studio: passed ", r2.stdout)
        self.assertEqual((self.tmp / "checks.log").read_text().count("\n"), 1)
        self.assertEqual((self.tmp / "studio.log").read_text().count("\n"), 1)
        # --lane full forces a fresh stack even though a pass exists.
        r3 = self.run_game("--lane", "full", checks=[checks], studio=[studio])
        self.assertEqual(r3.returncode, 0, r3.stdout + r3.stderr)
        self.assertNotIn("REUSED", r3.stdout)
        self.assertEqual((self.tmp / "checks.log").read_text().count("\n"), 2)
        self.assertEqual((self.tmp / "studio.log").read_text().count("\n"), 2)

    def test_changed_source_never_reuses_a_pass(self):
        self.seed_live()
        checks = f"sh -c 'echo c >> {self.tmp}/checks.log; grep -q ok src.luau'"
        studio = f"sh -c 'echo s >> {self.tmp}/studio.log'"
        self.assertEqual(self.run_game(checks=[checks], studio=[studio]).returncode, 0)
        (self.repo / "src.luau").write_text("ok v2\n")
        self.commit_all("source change")
        r2 = self.run_game(checks=[checks], studio=[studio])
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertNotIn("REUSED", r2.stdout)
        self.assertEqual((self.tmp / "checks.log").read_text().count("\n"), 2)
        self.assertEqual((self.tmp / "studio.log").read_text().count("\n"), 2)

    def test_failed_gate_is_never_recorded_or_reused(self):
        self.seed_live()
        fail = self.tmp / "fail"
        fail.write_text("x")
        checks = f"sh -c 'echo c >> {self.tmp}/checks.log; grep -q ok src.luau'"
        studio = f"sh -c 'echo s >> {self.tmp}/studio.log; test ! -e {fail}'"
        r1 = self.run_game(checks=[checks], studio=[studio])
        self.assertNotEqual(r1.returncode, 0)
        rows = self.pass_rows()
        self.assertEqual([(row["step"], row["coverage"]) for row in rows], [("checks", "full")])
        self.assertEqual((self.tmp / "studio.log").read_text().count("\n"), 1)
        fail.unlink()
        r2 = self.run_game(checks=[checks], studio=[studio])
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertIn("REUSED checks", r2.stdout)
        self.assertNotIn("REUSED studio", r2.stdout)
        self.assertEqual((self.tmp / "checks.log").read_text().count("\n"), 1)
        self.assertEqual((self.tmp / "studio.log").read_text().count("\n"), 2)
        self.assertIn(("studio", "full"), [(row["step"], row["coverage"]) for row in self.pass_rows()])

    def test_report_with_failures_is_not_a_studio_pass_even_on_exit_zero(self):
        self.seed_live()
        writer = self.tmp / "studio_report.py"
        writer.write_text("import json, pathlib, sys\n"
                          "p = pathlib.Path(sys.argv[1]); p.parent.mkdir(parents=True, exist_ok=True)\n"
                          "p.write_text(json.dumps({'failures': json.loads(sys.argv[2])}))\n")
        report = self.repo / "verify" / "report.json"
        bad = f"python3 {writer} {report} '[\"bad\"]'"
        ok = f"python3 {writer} {report} '[]'"
        r1 = self.run_game(checks=["true"], studio=[bad], studio_report="verify/report.json")
        self.assertNotEqual(r1.returncode, 0)
        self.assertIn("STOPPED", r1.stderr)
        self.assertNotIn("studio", [row["step"] for row in self.pass_rows()])
        r2 = self.run_game(checks=["true"], studio=[ok], studio_report="verify/report.json")
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertIn("studio", [row["step"] for row in self.pass_rows()])

    def test_ui_only_change_takes_the_light_lane_and_publishes(self):
        (self.repo / "src/ui").mkdir(parents=True)
        (self.repo / "src/ui/a.luau").write_text("v1\n")
        (self.repo / "src/core.luau").write_text("core\n")
        self.commit_all("base")
        self.seed_live()
        (self.repo / "src/ui/a.luau").write_text("v2\n")
        self.commit_all("ui fix")
        cfg = self.light_cfg()
        r = self.run_game("--publish", **cfg)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("== lane light: UI-only change in src/ui/a.luau", r.stdout)
        self.assertFalse((self.tmp / "full.log").exists())
        self.assertFalse((self.tmp / "full_studio.log").exists())
        self.assertEqual((self.tmp / "always.log").read_text().count("\n"), 1)
        self.assertEqual((self.tmp / "spec.log").read_text().count("\n"), 1)
        self.assertEqual((self.tmp / "narrow.log").read_text().strip(), "narrow battle-motion 1920x1080")
        self.assertEqual([(row["step"], row["coverage"]) for row in self.pass_rows()],
                         [("checks", "light"), ("studio", "light")])
        self.assertEqual(len(Roblox.posts), 1)
        # A follow-up UI commit with the explicit lane and an operator-chosen affected screen.
        (self.repo / "src/ui/a.luau").write_text("v3\n")
        self.commit_all("ui follow-up")
        r2 = self.run_game("--publish", "--lane", "light", "--light-shots", "cards", "--light-profiles", "844x390", **cfg)
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertIn("== lane light", r2.stdout)
        self.assertIn("narrow cards 844x390", (self.tmp / "narrow.log").read_text())
        self.assertFalse((self.tmp / "full.log").exists())

    def test_mixed_diff_takes_full_stack_and_explicit_light_refuses(self):
        (self.repo / "src/ui").mkdir(parents=True)
        (self.repo / "src/ui/a.luau").write_text("v1\n")
        (self.repo / "src/core.luau").write_text("core\n")
        self.commit_all("base")
        self.seed_live()
        (self.repo / "src/ui/a.luau").write_text("v2\n")
        (self.repo / "src/core.luau").write_text("core v2\n")
        self.commit_all("mixed")
        cfg = self.light_cfg()
        r = self.run_game(**cfg)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("== lane full: touched non-UI source: src/core.luau", r.stdout)
        self.assertEqual((self.tmp / "full.log").read_text().count("\n"), 1)
        self.assertEqual((self.tmp / "full_studio.log").read_text().count("\n"), 1)
        self.assertFalse((self.tmp / "narrow.log").exists())
        self.assertFalse((self.tmp / "always.log").exists())
        r2 = self.run_game("--lane", "light", **cfg)
        self.assertNotEqual(r2.returncode, 0)
        self.assertIn("--lane light refused", r2.stderr)
        self.assertIn("touched non-UI source: src/core.luau", r2.stderr)
        self.assertEqual((self.tmp / "full.log").read_text().count("\n"), 1)

    def test_first_release_never_uses_light_lane_or_reuses(self):
        (self.repo / "src/ui").mkdir(parents=True)
        (self.repo / "src/ui/a.luau").write_text("v1\n")
        self.commit_all("ui")
        cfg = self.light_cfg()
        r = self.run_game("--lane", "light", **cfg)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("first release", r.stderr)
        self.assertFalse((self.tmp / "full.log").exists())
        r2 = self.run_game(**cfg)
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertIn("== lane full: first release", r2.stdout)
        self.assertEqual((self.tmp / "full.log").read_text().count("\n"), 1)
        self.assertEqual((self.tmp / "full_studio.log").read_text().count("\n"), 1)
        self.assertFalse((self.tmp / "narrow.log").exists())
        r3 = self.run_game(**cfg)
        self.assertEqual(r3.returncode, 0, r3.stdout + r3.stderr)
        self.assertNotIn("REUSED", r3.stdout)
        self.assertEqual((self.tmp / "full.log").read_text().count("\n"), 2)
        self.assertEqual((self.tmp / "full_studio.log").read_text().count("\n"), 2)

    def test_light_pass_never_satisfies_the_full_stack_gate(self):
        (self.repo / "src/ui").mkdir(parents=True)
        (self.repo / "src/ui/a.luau").write_text("v1\n")
        self.commit_all("base")
        self.seed_live()
        (self.repo / "src/ui/a.luau").write_text("v2\n")
        self.commit_all("ui fix")
        cfg = self.light_cfg()
        r = self.run_game("--publish", **cfg)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("== lane light", r.stdout)
        self.assertFalse((self.tmp / "full.log").exists())
        # After the light publish, live is HEAD: same source identity, now with no UI-only diff left.
        r2 = self.run_game(**cfg)
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertIn("== lane full:", r2.stdout)
        self.assertNotIn("REUSED", r2.stdout)
        self.assertEqual((self.tmp / "full.log").read_text().count("\n"), 1)
        self.assertEqual((self.tmp / "full_studio.log").read_text().count("\n"), 1)
        coverage = [(row["step"], row["coverage"]) for row in self.pass_rows()]
        self.assertIn(("checks", "light"), coverage)
        self.assertIn(("checks", "full"), coverage)
        self.assertIn(("studio", "full"), coverage)

    def test_full_stack_pass_covers_the_light_lane_on_the_same_source_hash(self):
        (self.repo / "src/ui").mkdir(parents=True)
        (self.repo / "src/ui/a.luau").write_text("v1\n")
        self.commit_all("base")
        self.seed_live()
        (self.repo / "src/ui/a.luau").write_text("v2\n")
        self.commit_all("ui fix")
        cfg = self.light_cfg()
        r1 = self.run_game("--lane", "full", **cfg)
        self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
        self.assertNotIn("REUSED", r1.stdout)
        self.assertEqual((self.tmp / "full.log").read_text().count("\n"), 1)
        self.assertEqual((self.tmp / "full_studio.log").read_text().count("\n"), 1)
        r2 = self.run_game(**cfg)
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertIn("== lane light", r2.stdout)
        self.assertIn("REUSED checks", r2.stdout)
        self.assertIn("REUSED studio", r2.stdout)
        self.assertIn("full-stack pass covers the light lane", r2.stdout)
        self.assertEqual((self.tmp / "full.log").read_text().count("\n"), 1)
        self.assertEqual((self.tmp / "full_studio.log").read_text().count("\n"), 1)
        self.assertFalse((self.tmp / "narrow.log").exists())
        self.assertFalse((self.tmp / "always.log").exists())


class PlaybookLightLanes(unittest.TestCase):
    """The real games.json light allowlists stay UI-only and conservative."""

    def test_declared_ui_files_take_light_and_logic_is_refused(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import game_run  # same scripts directory as this test
        games = json.loads((Path(__file__).resolve().parents[1] / "playbook" / "games.json").read_text())
        args = argparse.Namespace(light_shots="", light_profiles="")
        uacg = games["untitled-anime-card-game"]
        for path in ("src/ui/screens/BattleArenaScreen.luau", "src/ui/components/BattleCard.luau",
                     "src/ui/fx/CinematicCutIn.luau"):
            plan, reason = game_run.build_light_plan(uacg, [path], args)
            self.assertTrue(plan, (path, reason))
        for path in ("src/ui/state/UiState.luau", "src/shared/sim/BattleLoop.luau",
                     "src/server/GameService.luau", "tools/studio_verify.py"):
            plan, reason = game_run.build_light_plan(uacg, [path], args)
            self.assertFalse(plan, (path, plan))
            self.assertIn("non-UI", reason)
        sfp = games["snipe-for-packs"]
        pure_ui = (
            "src/client/Hud.luau", "src/client/Ui.luau", "src/client/LoadingScreen.luau",
            "src/replicatedfirst/Loading.client.luau", "src/client/ShootButton.luau",
            "src/client/Panels.luau", "src/client/Evolve.luau", "src/client/Signs.luau",
            "src/client/HolidayUi.luau", "src/client/GoalsPanel.luau", "src/client/SettingsPanel.luau",
            "src/client/UiMotion.luau", "src/client/RelicInfo.luau", "src/client/RelicIcon.luau",
            "src/client/RelicToast.luau", "src/client/ZoneTitle.luau", "src/client/GunScope.luau",
        )
        for path in pure_ui:
            plan, reason = game_run.build_light_plan(sfp, [path], args)
            self.assertTrue(plan, (path, reason))
            self.assertEqual(len(plan["checks"]), len(set(plan["checks"])), path)
        for path in ("src/client/GalleryClient.luau", "src/client/SettingsClient.luau",
                     "src/client/Verbs/snipe.luau", "src/client/GunView.luau", "src/client/Main.client.luau",
                     "src/server/Core.luau", "src/shared/Economy.luau", "tools/build_safe.py"):
            plan, reason = game_run.build_light_plan(sfp, [path], args)
            self.assertFalse(plan, (path, plan))
            self.assertIn("non-UI", reason)
        for game in (uacg, sfp):
            plan, reason = game_run.build_light_plan(game, [pure_ui[0] if game is sfp else "src/ui/screens/RollStage.luau",
                                                             "src/server/Core.luau"], args)
            self.assertFalse(plan)
            self.assertIn("non-UI", reason)


class MultiSeatAndAllProfiles(GameRun):
    def test_all_profiles_flag_runs_studio_all_profiles_command(self):
        default_log = self.tmp / "default.log"
        all_log = self.tmp / "all.log"
        cfg = {
            "studio": [f"echo default >> {default_log}"],
            "studio_all_profiles": [f"echo all >> {all_log}"],
        }
        r1 = self.run_game(**cfg)
        self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
        self.assertTrue(default_log.is_file())
        self.assertFalse(all_log.exists())
        r2 = self.run_game("--all-profiles", **cfg)
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertTrue(all_log.is_file())

    def test_seat3_wraps_command_with_studio_seat_3(self):
        seen = self.tmp / "seat_args.json"
        fake_seat = self.tmp / "fake_seat.py"
        fake_seat.write_text(
            f"import json, sys\nfrom pathlib import Path\nPath({str(seen)!r}).write_text(json.dumps(sys.argv[1:]))\n"
        )
        wrapper = self.tmp / "wrap.py"
        wrapper.write_text(
            "import runpy, sys\n"
            "script = sys.argv.pop(1)\n"
            "sys.path.insert(0, script.rsplit('/', 1)[0])\n"
            "import game_run\n"
            f"game_run.SEAT = game_run.Path({str(fake_seat)!r})\n"
            "sys.argv[0] = script\n"
            "game_run.main()\n"
        )
        r = self.run_game(wrapper=wrapper, seat=3)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        argv = json.loads(seen.read_text())
        self.assertEqual(argv[:2], ["--seat", "3"])


if __name__ == "__main__":
    unittest.main()
