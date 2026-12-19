"""Publishing jumps the Studio queue; everything else waits its turn."""
import os
import shlex
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

SEAT = Path(__file__).resolve().parents[1] / "scripts" / "studio_seat.py"


class StudioSeatTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.busy = self.dir / "busy"  # stands in for "a Studio is open"
        self.env = dict(os.environ, STUDIO_SEAT_DIR=str(self.dir), STUDIO_SEAT_BUSY=f"test -e {self.busy}",
                        STUDIO_SEAT_LOGS=str(self.dir))  # never read this machine's real sign-in
        self.env.pop("STUDIO_SEAT_JOB", None)  # these tests may themselves run inside a seat job
        self.log = self.dir / "order.log"
        self.fake_flatpak()  # never this machine's flatpak, and CI has none

    def fake_flatpak(self):
        self.ps_file = self.dir / "ps.txt"
        self.ps_file.write_text("")
        self.kills = self.dir / "kills.log"
        flatpak = self.dir / "flatpak"
        flatpak.write_text(
            "#!/bin/sh\n"
            f"if [ \"$1\" = ps ]; then cat {shlex.quote(str(self.ps_file))}\n"
            f"elif [ \"$1\" = kill ]; then echo \"$2\" >> {shlex.quote(str(self.kills))}\n"
            "fi\nexit 0\n")
        flatpak.chmod(0o755)
        self.env["PATH"] = f"{self.dir}:{self.env['PATH']}"

    def spawn_process(self, place, mark=None):
        env = dict(self.env, STUDIO_SEAT_JOB=mark) if mark else self.env
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", str(place)], env=env,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: (proc.kill(), proc.wait()))
        return proc

    def add_instance(self, instance, pid):
        with open(self.ps_file, "a") as f:
            f.write(f"{instance}\t{pid}\torg.vinegarhq.Vinegar\n")

    def leftover_job_code(self, place, instance, ret=0, extra=(), sleep=0):
        pidfile = self.dir / f"{instance}.pid"
        lines = [
            "import subprocess, sys, time",
            f"p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)', {str(place)!r}], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)",
            f"open({str(pidfile)!r}, 'w').write(str(p.pid))",
            f"with open({str(self.ps_file)!r}, 'a') as f:",
            f"    f.write({instance!r} + '\\t' + str(p.pid) + '\\torg.vinegarhq.Vinegar\\n')",
        ]
        for name, pid in extra:
            lines.append(f"with open({str(self.ps_file)!r}, 'a') as f: "
                         f"f.write({name!r} + '\\t' + str({pid}) + '\\torg.vinegarhq.Vinegar\\n')")
        if sleep:
            lines.append(f"time.sleep({sleep})")
        lines.append(f"sys.exit({ret})")
        self.addCleanup(lambda: self._stop_pidfile(pidfile))
        return "\n".join(lines) + "\n"

    def _stop_pidfile(self, pidfile):
        try:
            os.kill(int(pidfile.read_text()), 15)
        except (OSError, ValueError):
            pass

    def start(self, name, *flags, hold=0.0):
        code = f"import time; open({str(self.log)!r}, 'a').write({name!r} + '\\n'); time.sleep({hold})"
        if "--wait" not in flags:
            flags = (*flags, "--wait", "30")  # these tests exercise queueing; fast-fail is tested below
        return subprocess.Popen([sys.executable, str(SEAT), *flags, "--", sys.executable, "-c", code], env=self.env)

    def test_publish_runs_before_a_job_that_was_waiting_longer(self):
        jobs = [self.start("first", hold=3)]
        time.sleep(1)
        jobs.append(self.start("capture"))
        time.sleep(1)
        jobs.append(self.start("publish", "--publish"))
        for job in jobs:
            self.assertEqual(job.wait(timeout=30), 0)
        self.assertEqual(self.log.read_text().split(), ["first", "publish", "capture"])

    def test_waits_out_a_studio_that_never_took_the_seat_without_holding_it(self):
        self.busy.touch()
        job = self.start("capture")
        time.sleep(1.5)
        self.assertFalse(self.log.exists(), "started while another Studio was open")
        self.assertEqual(self.start("closer", "--reuse").wait(timeout=10), 0)  # no deadlock
        self.busy.unlink()
        self.assertEqual(job.wait(timeout=30), 0)
        self.assertEqual(self.log.read_text().split(), ["closer", "capture"])

    def test_waiting_jobs_run_in_the_order_they_asked(self):
        jobs = [self.start("first", hold=4)]
        names = ["a", "b", "c", "d", "e"]
        for name in names:
            time.sleep(0.6)
            jobs.append(self.start(name, hold=0.6))
        for job in jobs:
            self.assertEqual(job.wait(timeout=30), 0)
        self.assertEqual(self.log.read_text().split(), ["first", *names])
        self.assertIn("held", (self.dir / "studio-seat.log").read_text())

    def test_seat_2_does_not_wait_for_seat_1_and_never_publishes(self):
        refused = subprocess.run([sys.executable, str(SEAT), "--seat", "2", "--publish", "--", "true"],
                                 env=self.env, capture_output=True, text=True)
        self.assertEqual(refused.returncode, 2)
        self.assertIn("publish on seat 1", refused.stderr)
        sys.path.insert(0, str(SEAT.parent))
        import studio_seat
        with patch.dict(os.environ, self.env):
            with studio_seat.held(False, wait=2, root=self.dir):
                self.busy.touch()  # seat 1 is taken and its Studio is open
                with studio_seat.held(False, wait=2, root=self.dir, number=2):
                    pass

    def test_a_job_inside_seat_2_never_takes_seat_1(self):
        sys.path.insert(0, str(SEAT.parent))
        import studio_seat
        with patch.dict(os.environ, self.env):
            with studio_seat.held(False, wait=2, root=self.dir):  # seat 1 is taken
                with patch.dict(os.environ, {"STUDIO_SEAT": "2"}):
                    with studio_seat.held(False, wait=2, root=self.dir):
                        pass
                    with self.assertRaises(SystemExit):
                        with studio_seat.held(True, wait=2, root=self.dir):
                            pass

    def test_a_fresh_sign_in_is_given_time_to_reach_disk(self):
        sys.path.insert(0, str(SEAT.parent))
        import studio_seat
        (self.dir / "x_Studio_1.log").write_text("2026-01-01T00:00:00Z,Retrieved new access token\n")
        stamp = 1767225600.0
        os.utime(self.dir / "x_Studio_1.log", (stamp, stamp))
        self.assertAlmostEqual(studio_seat.token_save_wait(self.dir, now=lambda: stamp + 5), 30, delta=1)
        self.assertEqual(studio_seat.token_save_wait(self.dir, now=lambda: stamp + 100), 0)

    def studio_log(self, *lines):
        (self.dir / "x_Studio_1.log").write_text("".join(f"{line}\n" for line in lines))

    def seat(self, *args):
        return subprocess.run([sys.executable, str(SEAT), *args], env=self.env, capture_output=True, text=True, timeout=60)

    def test_a_signed_out_studio_stops_the_job_before_it_starts(self):
        ok, bad = "2026-01-01T00:00:01Z,x login [end][success]", "2026-01-01T00:00:02Z,x Token has been revoked"
        self.studio_log(ok, bad)
        out = self.seat("--", "true")
        self.assertEqual(out.returncode, 76, out.stderr)
        self.assertEqual(self.seat("--signin", "--", "true").returncode, 0)  # the job that signs back in may run
        for n in range(25):  # later starts that say nothing about the sign-in must not hide the failure
            (self.dir / f"y{n}_Studio_2.log").write_text("2026-01-01T00:00:09Z,x Authenticated : NO\n")
        self.assertEqual(self.seat("--", "true").returncode, 76)
        for n in range(25):
            (self.dir / f"y{n}_Studio_2.log").unlink()
        self.studio_log(bad, "2026-01-01T00:00:03Z,x login [end][success]")
        self.assertEqual(self.seat("--", "true").returncode, 0)

    def test_a_leftover_window_with_no_studio_in_it_does_not_block_the_queue(self):
        self.fake_flatpak()
        flatpak = self.dir / "flatpak"
        flatpak.write_text(flatpak.read_text().replace('>> ', '>> ').replace(
            "fi\nexit 0", f"rm -f {shlex.quote(str(self.busy))}\nfi\nexit 0"))
        self.busy.touch()
        # a place under /tmp that an earlier job opened, and no Studio process left in it
        idle = self.spawn_process(self.dir / "place.rbxlx", mark="earlier-job")
        self.add_instance("stale1", idle.pid)
        self.env["STUDIO_SEAT_EMPTY_SEC"] = "1"
        out = self.seat("--wait", "20", "--", "true")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(self.kills.read_text().split(), ["stale1"])

    def test_a_window_no_seat_job_opened_is_never_closed_for_being_empty(self):
        self.fake_flatpak()
        self.busy.touch()
        idle = self.spawn_process(self.dir / "place.rbxlx")  # his own, opened on a scratch build
        self.add_instance("owner1", idle.pid)
        self.env["STUDIO_SEAT_EMPTY_SEC"] = "0"
        out = self.seat("--wait", "3", "--", "true")
        self.assertEqual(out.returncode, 75, out.stderr)
        self.assertFalse(self.kills.exists())

    def test_a_sign_in_job_closes_only_the_window_it_opened(self):
        # Someone else opens Studio while the job runs. flatpak gives a job's environment to what runs in the
        # window, not to the bwrap it is listed by, so the job's stand-in has the mark only on a child.
        self.fake_flatpak()
        owner = self.spawn_process(Path.home() / "Documents" / "owner-place.rbxlx")
        pids = self.dir / "window.pids"
        window = ("import os, subprocess, sys, time\n"
                  "env = dict(os.environ, STUDIO_SEAT_JOB=sys.argv[1]) if sys.argv[1] else os.environ\n"
                  "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'], env=env)\n"
                  f"open({str(pids)!r}, 'w').write(f'{{os.getpid()}} {{p.pid}}')\n"
                  "time.sleep(60)")
        code = ("import os, subprocess, sys, time\n"
                "env = {k: v for k, v in os.environ.items() if k != 'STUDIO_SEAT_JOB'}\n"
                f"w = subprocess.Popen([sys.executable, '-c', {window!r}, os.environ.get('STUDIO_SEAT_JOB', '')],"
                " env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
                f"while not os.path.exists({str(pids)!r}) or not open({str(pids)!r}).read(): time.sleep(0.05)\n"
                f"with open({str(self.ps_file)!r}, 'a') as f:\n"
                "    f.write('mine\\t' + str(w.pid) + '\\torg.vinegarhq.Vinegar\\n')\n"
                f"    f.write('owner1\\t{owner.pid}\\torg.vinegarhq.Vinegar\\n')")
        self.addCleanup(lambda: [subprocess.run(["kill", p], capture_output=True)
                                 for p in (pids.read_text().split() if pids.exists() else [])])
        out = self.seat("--signin", "--", sys.executable, "-c", code)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(self.kills.read_text().split(), ["mine"])

    def test_a_window_holding_a_studio_the_job_did_not_launch_is_left_open(self):
        # Vinegar runs one copy: what he opens while a job's window is up starts inside that window.
        job_place, his = str(self.dir / "place.rbxlx"), str(Path.home() / "Documents" / "his-game.rbxlx")
        same_name = str(Path.home() / "Documents" / "place.rbxlx")
        for studios, kept in (([job_place], False), ([job_place, his], True), ([his], True), ([None], True),
                              ([same_name], True)):
            with self.subTest(studios=studios):
                self.fake_flatpak()
                self.kills.unlink(missing_ok=True)
                pids = self.dir / "window.pids"
                pids.unlink(missing_ok=True)
                # sh named like Studio stands in for each Studio process; the window was launched on job_place
                window = ("import os, subprocess, sys, time\n"
                          "made = [subprocess.Popen(['RobloxStudioBeta.exe', '-c', 'sleep 60; :', 'x', *([p] if p else [])],"
                          f" executable='/bin/sh') for p in {studios!r}]\n"
                          f"open({str(pids)!r}, 'w').write(' '.join(str(p) for p in [os.getpid(), *(m.pid for m in made)]))\n"
                          "time.sleep(60)")
                code = ("import os, subprocess, sys, time\n"
                        f"w = subprocess.Popen([sys.executable, '-c', {window!r}, {job_place!r}],"
                        " stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
                        f"while not os.path.exists({str(pids)!r}) or not open({str(pids)!r}).read(): time.sleep(0.05)\n"
                        f"open({str(self.ps_file)!r}, 'a').write('win\\t' + str(w.pid) + '\\torg.vinegarhq.Vinegar\\n')")
                out = self.seat("--", sys.executable, "-c", code)
                for pid in pids.read_text().split():
                    subprocess.run(["kill", pid], capture_output=True)
                self.assertEqual(out.returncode, 0, out.stderr)
                self.assertEqual(self.kills.exists(), not kept, out.stderr)
                if kept:
                    self.assertIn("leaving window win open", out.stderr)

    def test_a_bare_close_from_inside_a_job_stops_only_what_that_job_opened(self):
        self.fake_flatpak()
        owner = self.spawn_process(Path.home() / "Documents" / "owner-place.rbxlx")
        # --reuse: nothing is closed when the job ends, so every kill seen is the job's own --close
        code = (self.leftover_job_code(self.dir / "place.rbxlx", "mine", extra=[("owner1", owner.pid)])
                .replace("sys.exit(0)\n", f"sys.exit(subprocess.call([sys.executable, {str(SEAT)!r}, '--close']))\n"))
        out = self.seat("--reuse", "--", sys.executable, "-c", code)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(self.kills.read_text().split(), ["mine"])

    def test_a_signed_out_seat_2_stops_its_job(self):
        self.studio_log("2026-01-01T00:00:01Z,x login [end][success]", "2026-01-01T00:00:02Z,x Token has been revoked")
        out = self.seat("--seat", "2", "--", "true")
        self.assertEqual(out.returncode, 76, out.stderr)
        self.assertIn("seat 2 is signed out", out.stderr)

    def test_a_leftover_whose_listed_pid_has_exited_is_still_closed(self):
        self.fake_flatpak()
        gone = subprocess.Popen(["true"])
        gone.wait()
        pidfile = self.dir / "child.pid"
        place = str(self.dir / "place.rbxlx")
        code = ("import subprocess, sys\n"
                f"p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)', {place!r}],"
                " stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
                f"open({str(pidfile)!r}, 'w').write(str(p.pid))\n"
                f"open({str(self.ps_file)!r}, 'a').write('auto1\\t{gone.pid}\\t' + str(p.pid) + '\\torg.vinegarhq.Vinegar\\n')")
        out = self.seat("--", sys.executable, "-c", code)
        self.addCleanup(lambda: subprocess.run(["kill", pidfile.read_text()], capture_output=True))
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(self.kills.read_text().split(), ["auto1"])

    def test_a_bare_close_leaves_another_jobs_studio_alone(self):
        holder = subprocess.Popen(["flock", str(self.dir / "studio-seat.lock"), "sleep", "4"])
        time.sleep(0.5)
        out = self.seat("--close")
        holder.wait()
        self.assertEqual(out.returncode, 2)
        self.assertIn("holds the seat", out.stderr)

    def test_a_job_over_its_limit_is_asked_to_stop_and_can_clean_up(self):
        mark = self.dir / "cleaned"
        flatpak = self.dir / "flatpak"  # the leftover-close step must not reach the real Studio
        flatpak.write_text("#!/bin/sh\nexit 0\n")
        flatpak.chmod(0o755)
        self.env["PATH"] = f"{self.dir}:{self.env['PATH']}"
        code = ("import signal, sys, time; signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))\n"
                f"try: time.sleep(30)\nfinally: open({str(mark)!r}, 'w').close()")
        self.assertEqual(self.seat("--limit", "1", "--", sys.executable, "-c", code).returncode, 124)
        self.assertTrue(mark.exists())

    def test_closing_studio_waits_for_the_new_sign_in_to_be_saved(self):
        sys.path.insert(0, str(SEAT.parent))
        import studio_seat
        calls = []
        with patch.object(studio_seat, "token_save_wait", return_value=12), \
                patch.object(studio_seat.time, "sleep", lambda s: calls.append(("sleep", s))), \
                patch.object(studio_seat.subprocess, "run", lambda cmd, **k: calls.append(("run", cmd))):
            studio_seat.close_studio(["42"])
        self.assertEqual(calls, [("sleep", 12), ("run", ["flatpak", "kill", "42"])])

    def test_a_job_that_leaves_studio_open_has_it_closed_after_success(self):
        self.fake_flatpak()
        code = self.leftover_job_code(self.dir / "place.rbxlx", "auto1")
        out = self.seat("--", sys.executable, "-c", code)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(self.kills.read_text().split(), ["auto1"])

    def test_a_failed_job_still_closes_studio_it_left_open(self):
        self.fake_flatpak()
        code = self.leftover_job_code(self.dir / "place.rbxlx", "auto1", ret=7)
        out = self.seat("--", sys.executable, "-c", code)
        self.assertEqual(out.returncode, 7, out.stderr)
        self.assertEqual(self.kills.read_text().split(), ["auto1"])

    def test_an_over_limit_job_closes_only_studio_it_opened(self):
        self.fake_flatpak()
        pre = self.spawn_process(self.dir / "pre" / "place.rbxlx")
        self.add_instance("pre1", pre.pid)
        owner = self.spawn_process(Path.home() / "Documents" / "owner-place.rbxlx")
        code = self.leftover_job_code(self.dir / "place.rbxlx", "auto1", sleep=30,
                                      extra=[("owner1", owner.pid)])
        out = self.seat("--limit", "1", "--", sys.executable, "-c", code)
        self.assertEqual(out.returncode, 124, out.stderr)
        self.assertEqual(self.kills.read_text().split(), ["auto1"])

    def test_never_closes_a_studio_that_was_already_open_or_not_in_scratch(self):
        self.fake_flatpak()
        pre = self.spawn_process(self.dir / "pre" / "place.rbxlx")
        self.add_instance("pre1", pre.pid)
        owner = self.spawn_process(Path.home() / "Documents" / "owner-place.rbxlx")
        code = self.leftover_job_code(self.dir / "place.rbxlx", "auto1", extra=[("owner1", owner.pid)])
        out = self.seat("--", sys.executable, "-c", code)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(self.kills.read_text().split(), ["auto1"])

    def test_closes_a_build_a_capture_job_left_open(self):
        self.fake_flatpak()
        code = self.leftover_job_code(Path.home() / "Desktop" / "some-game" / "build" / "Game.rbxlx", "auto1")
        out = self.seat("--", sys.executable, "-c", code)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(self.kills.read_text().split(), ["auto1"])

    def test_closes_a_leftover_opened_from_work_scratch(self):
        self.fake_flatpak()
        place = Path.home() / "Work" / "scratch" / "some-job" / "place.rbxlx"
        code = self.leftover_job_code(place, "auto1")
        out = self.seat("--", sys.executable, "-c", code)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(self.kills.read_text().split(), ["auto1"])

    def test_a_reuse_job_never_closes_studio(self):
        self.fake_flatpak()
        code = self.leftover_job_code(self.dir / "place.rbxlx", "auto1")
        out = self.seat("--reuse", "--", sys.executable, "-c", code)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertFalse(self.kills.exists())

    def test_a_ticket_left_by_a_dead_job_blocks_nobody(self):
        (self.dir / "studio-queue").mkdir()
        (self.dir / "studio-queue" / "00000000000000000001-1").touch()
        self.assertEqual(self.start("next").wait(timeout=10), 0)

    def test_plain_flock_users_and_the_wrapper_exclude_each_other(self):
        holder = subprocess.Popen(["flock", str(self.dir / "studio-seat.lock"), "sleep", "2"])
        time.sleep(0.5)
        started = time.time()
        self.assertEqual(self.start("after").wait(timeout=30), 0)
        holder.wait()
        self.assertGreater(time.time() - started, 1.0)

    def test_exit_code_passes_through_and_timeout_gives_up(self):
        fail = subprocess.run([sys.executable, str(SEAT), "--", "false"], env=self.env)
        self.assertEqual(fail.returncode, 1)
        holder = subprocess.Popen(["flock", str(self.dir / "studio-seat.lock"), "sleep", "4"])
        time.sleep(0.5)
        gave_up = subprocess.run([sys.executable, str(SEAT), "--wait", "1", "--", "true"], env=self.env, capture_output=True)
        holder.wait()
        self.assertEqual(gave_up.returncode, 75)

    def test_take_ticket_prefixes_fast_before_normal(self):
        sys.path.insert(0, str(SEAT.parent))
        import studio_seat

        n_path, n_fd = studio_seat.take_ticket(self.dir, fast=False)
        f_path, f_fd = studio_seat.take_ticket(self.dir, fast=True)
        try:
            self.assertTrue(n_path.name.startswith("1-"), n_path.name)
            self.assertTrue(f_path.name.startswith("0-"), f_path.name)
            self.assertLess(f_path.name, n_path.name)
        finally:
            n_fd.close()
            f_fd.close()

    def test_fast_and_short_limit_jump_ahead_of_normal_unless_no_fast(self):
        jobs = [self.start("first", hold=3)]
        time.sleep(0.6)
        jobs.append(self.start("panel", "--limit", "1800"))
        time.sleep(0.6)
        jobs.append(self.start("no_fast_short", "--limit", "120", "--no-fast"))
        time.sleep(0.6)
        jobs.append(self.start("fast_flag", "--fast"))
        time.sleep(0.4)
        jobs.append(self.start("auto_fast", "--limit", "300"))
        for job in jobs:
            self.assertEqual(job.wait(timeout=30), 0)
        self.assertEqual(
            self.log.read_text().split(),
            ["first", "fast_flag", "auto_fast", "panel", "no_fast_short"],
        )

    def test_publish_still_jumps_ahead_of_fast(self):
        jobs = [self.start("first", hold=3)]
        time.sleep(0.6)
        jobs.append(self.start("fast", "--fast"))
        time.sleep(0.6)
        jobs.append(self.start("publish", "--publish"))
        for job in jobs:
            self.assertEqual(job.wait(timeout=30), 0)
        self.assertEqual(self.log.read_text().split(), ["first", "publish", "fast"])

    def test_aged_normal_ticket_beats_fresh_fast_under_anti_starvation(self):
        self.env["STUDIO_SEAT_STARVE_SEC"] = "1"
        jobs = [self.start("first", hold=3)]
        time.sleep(0.5)
        jobs.append(self.start("aged_panel", "--limit", "1800"))
        time.sleep(1.3)  # aged_panel has now waited >= 1s
        jobs.append(self.start("fresh_fast", "--fast"))
        for job in jobs:
            self.assertEqual(job.wait(timeout=30), 0)
        self.assertEqual(self.log.read_text().split(), ["first", "aged_panel", "fresh_fast"])

    def hold_seat(self, seconds=10):
        lock = self.dir / "studio-seat.lock"
        holder = subprocess.Popen(
            [sys.executable, "-c",
             "import fcntl, sys, time\n"
             "f = open(sys.argv[1], 'a')\n"
             "fcntl.flock(f, fcntl.LOCK_EX)\n"
             "print('locked', flush=True)\n"
             "time.sleep(float(sys.argv[2]))\n",
             str(lock), str(seconds)],
            stdout=subprocess.PIPE, text=True)
        self.addCleanup(lambda: (holder.kill(), holder.wait()))
        self.assertEqual(holder.stdout.readline().strip(), "locked")
        return holder

    def test_busy_seat_by_default_reports_holder_and_exits_75_fast(self):
        holder = self.hold_seat(10)
        started = time.monotonic()
        out = self.seat("--", "true")
        elapsed = time.monotonic() - started
        self.assertEqual(out.returncode, 75, out.stderr)
        self.assertLess(elapsed, 5)
        self.assertFalse(self.log.exists())  # the job never ran
        self.assertIn(f"seat 1 is busy", out.stderr)
        self.assertIn(f"held by PID {holder.pid}", out.stderr)
        self.assertIn("for ", out.stderr)
        self.assertIn("fcntl", out.stderr)  # the holder's /proc/<pid>/cmdline
        self.assertIn("queue position 1/1", out.stderr)

    def test_busy_seat_reports_holder_file_pid_command_and_held_time(self):
        job = self.start("holder", hold=3)
        time.sleep(0.8)
        out = self.seat("--", "true")
        self.assertEqual(out.returncode, 75, out.stderr)
        self.assertIn(f"held by PID {job.pid}", out.stderr)
        self.assertIn("time.sleep(3)", out.stderr)
        self.assertRegex(out.stderr, r"for [01]s")
        self.assertIn("queue position 1/1", out.stderr)
        self.assertEqual(job.wait(timeout=30), 0)

    def test_explicit_wait_flag_queues_and_prints_holder_immediately(self):
        holder = self.hold_seat(1.5)
        started = time.monotonic()
        out = self.seat("--wait", "10", "--", "echo", "ran")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertGreaterEqual(time.monotonic() - started, 1.0)
        self.assertIn("held by PID", out.stderr)
        self.assertIn("ran", out.stdout)
        holder.wait(timeout=10)

    def test_wait_env_opts_into_queueing(self):
        env = dict(self.env, STUDIO_SEAT_WAIT="10")
        holder = self.hold_seat(1.5)
        out = subprocess.run([sys.executable, str(SEAT), "--", "echo", "envran"], env=env,
                             capture_output=True, text=True, timeout=20)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("held by PID", out.stderr)
        self.assertIn("envran", out.stdout)
        holder.wait(timeout=10)

    def test_my_turn_anti_starvation_no_deadlock_between_normal_and_fast(self):
        sys.path.insert(0, str(SEAT.parent))
        import studio_seat

        n_path, n_fd = studio_seat.take_ticket(self.dir, fast=False)
        time.sleep(0.05)
        f_path, f_fd = studio_seat.take_ticket(self.dir, fast=True)
        try:
            now = time.time()
            # Before starvation threshold: fast goes first, normal yields.
            self.assertTrue(studio_seat.my_turn(f_path, starve_sec=900, now=now))
            self.assertFalse(studio_seat.my_turn(n_path, starve_sec=900, now=now))
            # Past starvation threshold: aged normal goes first, fresh fast yields (no deadlock).
            later = now + 905
            self.assertTrue(studio_seat.my_turn(n_path, starve_sec=900, now=later))
            self.assertFalse(studio_seat.my_turn(f_path, starve_sec=900, now=later))
        finally:
            n_fd.close()
            f_fd.close()


if __name__ == "__main__":
    unittest.main()
