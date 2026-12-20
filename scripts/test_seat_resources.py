"""Unit tests for seat_resources.py and multi-seat boxed command construction in studio_seat.py."""

from __future__ import annotations

import fcntl
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import seat_resources
import studio_seat


class SeatResourcesTest(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.tmp = Path(td.name)

    def test_vram_headroom_parses_drm_sysfs_largest_card(self):
        card0 = self.tmp / "card0" / "device"
        card1 = self.tmp / "card1" / "device"
        card0.mkdir(parents=True)
        card1.mkdir(parents=True)
        (card0 / "mem_info_vram_total").write_text(str(2 * 1024**3))
        (card0 / "mem_info_vram_used").write_text(str(1 * 1024**3))
        (card1 / "mem_info_vram_total").write_text(str(16 * 1024**3))
        (card1 / "mem_info_vram_used").write_text(str(4 * 1024**3))
        free_gb, total_gb = seat_resources.vram_headroom_gb(drm_root=self.tmp)
        self.assertAlmostEqual(free_gb, 12.0, places=3)
        self.assertAlmostEqual(total_gb, 16.0, places=3)

    def test_vram_headroom_returns_none_when_unavailable(self):
        with mock.patch.object(seat_resources.shutil, "which", return_value=None):
            self.assertEqual(seat_resources.vram_headroom_gb(drm_root=self.tmp), (None, None))

    def test_ram_available_parses_proc_meminfo(self):
        meminfo = self.tmp / "meminfo"
        meminfo.write_text("MemTotal:       32768000 kB\nMemAvailable:   16777216 kB\n")
        self.assertAlmostEqual(seat_resources.ram_available_gb(meminfo_path=meminfo), 16.0, places=3)

    def test_active_boxed_seats_skips_current_and_counts_locked(self):
        lock2 = self.tmp / "studio-seat2.lock"
        lock3 = self.tmp / "studio-seat3.lock"
        lock1 = self.tmp / "studio-seat.lock"
        with open(lock1, "a") as f1, open(lock2, "a") as f2, open(lock3, "a"):
            fcntl.flock(f1, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(f2, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.assertEqual(seat_resources.active_boxed_seats(self.tmp, current_seat=3), 1)
            self.assertEqual(seat_resources.active_boxed_seats(self.tmp, current_seat=2), 0)

    def test_wait_returns_immediately_when_no_other_boxed_seat_active(self):
        seat_resources.wait_for_resource_headroom(
            self.tmp,
            seat_num=3,
            deadline=time.monotonic(),
            active_fn=lambda _r, _s: 0,
            vram_fn=lambda: (0.1, 16.0),
            ram_fn=lambda: 0.5,
        )

    def test_wait_blocks_when_max_concurrent_reached(self):
        with self.assertRaisesRegex(TimeoutError, "active=2>=2"):
            seat_resources.wait_for_resource_headroom(
                self.tmp,
                seat_num=4,
                deadline=time.monotonic(),
                max_concurrent=2,
                poll_sec=0.01,
                active_fn=lambda _r, _s: 2,
                vram_fn=lambda: (12.0, 16.0),
                ram_fn=lambda: 20.0,
            )

    def test_wait_blocks_on_low_vram_or_ram_and_allows_when_clear(self):
        with self.assertRaisesRegex(TimeoutError, "vram=2.0G<4.0G"):
            seat_resources.wait_for_resource_headroom(
                self.tmp,
                seat_num=3,
                deadline=time.monotonic(),
                min_vram_gb=4.0,
                min_ram_gb=8.0,
                max_concurrent=2,
                poll_sec=0.01,
                active_fn=lambda _r, _s: 1,
                vram_fn=lambda: (2.0, 16.0),
                ram_fn=lambda: 16.0,
            )
        with self.assertRaisesRegex(TimeoutError, "ram=4.5G<8.0G"):
            seat_resources.wait_for_resource_headroom(
                self.tmp,
                seat_num=3,
                deadline=time.monotonic(),
                min_vram_gb=4.0,
                min_ram_gb=8.0,
                max_concurrent=2,
                poll_sec=0.01,
                active_fn=lambda _r, _s: 1,
                vram_fn=lambda: (10.0, 16.0),
                ram_fn=lambda: 4.5,
            )
        seat_resources.wait_for_resource_headroom(
            self.tmp,
            seat_num=3,
            deadline=time.monotonic(),
            min_vram_gb=4.0,
            min_ram_gb=8.0,
            max_concurrent=2,
            active_fn=lambda _r, _s: 1,
            vram_fn=lambda: (8.0, 16.0),
            ram_fn=lambda: 12.0,
        )

    def test_boxed_seat3_command_construction(self):
        vinegar = self.tmp / "vinegar_data"
        (vinegar / "seat3" / "vinegar").mkdir(parents=True)
        home = self.tmp / "home"
        home.mkdir()
        with mock.patch.object(studio_seat, "VINEGAR_DATA", vinegar), mock.patch.object(
            studio_seat.Path, "home", return_value=home
        ):
            cmd = studio_seat.boxed(["echo", "hi"], seat_num=3)
        self.assertIn(str(vinegar / "seat3" / "vinegar"), cmd)
        self.assertIn(str(vinegar / "vinegar"), cmd)
        self.assertIn(str(home / "Work" / "scratch" / "studio-seat3-runtime"), cmd)
        idx = cmd.index("STUDIO_SEAT")
        self.assertEqual(cmd[idx + 1], "3")
        self.assertIn("DISPLAY", cmd)
        self.assertEqual(cmd[cmd.index("DISPLAY") + 1], ":99")
        self.assertEqual(cmd[-3:], ["--", "echo", "hi"])


if __name__ == "__main__":
    unittest.main()
