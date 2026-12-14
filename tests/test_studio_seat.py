"""Publishing jumps the Studio queue; everything else waits its turn."""
import os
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
        self.env = dict(os.environ, STUDIO_SEAT_DIR=str(self.dir), STUDIO_SEAT_BUSY=f"test -e {self.busy}")
        self.log = self.dir / "order.log"

    def start(self, name, *flags, hold=0.0):
        code = f"import time; open({str(self.log)!r}, 'a').write({name!r} + '\\n'); time.sleep({hold})"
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


if __name__ == "__main__":
    unittest.main()
