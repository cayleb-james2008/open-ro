"""The daily round: what the computer's own scheduler is told, and what happens when it starts a round.

With OPENRO_TEST_SCHEDULER=1 it is also put into this computer's real scheduler, started there and taken out again.
"""

import contextlib
import io
import os
import plistlib
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from openro import cli, schedule, store  # noqa: E402

SPACE = "{http://schemas.microsoft.com/windows/2004/02/mit/task}"


class Schedule(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        (self.home / "programs").mkdir()
        patch = mock.patch.dict(os.environ, OPENRO_GAMES=str(self.home / "games"), OPENRO_HOME=str(self.home / "private"),
                                XDG_CONFIG_HOME=str(self.home / "config"),
                                PATH=str(self.home / "programs") + os.pathsep + os.environ.get("PATH", ""))
        patch.start()
        self.addCleanup(patch.stop)

    def agent(self, does="print('I made the lemons bigger.')"):
        """A stand-in for the agent's command, on Windows as a .cmd file like the real ones."""
        script = self.home / "programs" / "claude.py"
        store.write_text(script, "import sys, pathlib\npathlib.Path(__file__).with_name('asked').write_text(sys.argv[2])\n" + does)
        if os.name == "nt":
            store.write_text(self.home / "programs" / "claude.cmd", f'@"{sys.executable}" "{script}" %*\n')
        else:
            program = self.home / "programs" / "claude"
            store.write_text(program, f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n')
            program.chmod(program.stat().st_mode | stat.S_IXUSR)

    def do(self, *words):
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            code = cli.main(["schedule", *words])
        return code, said.getvalue()

    def told(self, system):
        """Everything this kind of computer's scheduler is given, without giving it."""
        calls, texts = [], []

        def call(*words, may_fail=False):
            calls.append(words)
            texts.extend(Path(word).read_bytes() for word in words if word.endswith((".xml", ".plist")) and Path(word).is_file())
        with mock.patch.object(schedule, "_call", call), mock.patch.object(schedule.sys, "platform", system), \
                mock.patch.object(schedule.Path, "home", lambda: self.home), \
                mock.patch.object(schedule.shutil, "which", lambda name: name), \
                mock.patch.object(schedule.os, "getuid", lambda: 501, create=True):
            if system == "win32":
                with mock.patch.object(schedule, "os", mock.Mock(wraps=os, name="nt", environ=os.environ)) as fake:
                    fake.name = "nt"
                    schedule.turn_on("17:30")
            else:
                schedule.turn_on("17:30")
        return calls, texts

    @unittest.skipIf(os.name == "nt", "the other two only make sense away from Windows")
    def test_mac_and_linux_get_the_time_and_the_command(self):
        calls, texts = self.told("darwin")
        told = plistlib.loads(texts[-1])
        self.assertEqual((told["StartCalendarInterval"], told["ProgramArguments"][-2:]), ({"Hour": 17, "Minute": 30}, ["schedule", "--run"]))
        self.assertEqual(calls[-1][:2], ("launchctl", "bootstrap"))
        self.told("linux")
        units = self.home / "config" / "systemd" / "user"
        self.assertIn("OnCalendar=*-*-* 17:30:00\nPersistent=true", (units / "open-ro-daily.timer").read_text())
        self.assertIn('"schedule" "--run"', (units / "open-ro-daily.service").read_text())

    def test_windows_makes_up_for_a_missed_time_and_runs_on_a_battery(self):
        calls, texts = self.told("win32")
        task = ElementTree.fromstring(texts[0].decode("utf-16").split("?>", 1)[1])
        found = {one.tag.replace(SPACE, ""): one.text for one in task.iter()}
        self.assertEqual(found["StartBoundary"], "2026-01-01T17:30:00")
        self.assertEqual((found["StartWhenAvailable"], found["DisallowStartIfOnBatteries"], found["StopIfGoingOnBatteries"]),
                         ("true", "false", "false"))
        self.assertTrue(found["Arguments"].endswith("schedule --run") and str(ROOT) in found["Arguments"], found["Arguments"])
        self.assertEqual(calls[0][:5], ("schtasks", "/Create", "/F", "/TN", "open-ro-daily"))

    def test_a_round_asks_the_agent_and_keeps_what_it_said(self):
        self.agent()
        store.save_person({"daily": {"at": "17:00", "with": "claude"}})
        self.assertEqual(self.do("--run")[0], 0)
        self.assertIn("I made the lemons bigger.", (self.home / "games" / "daily.log").read_text(encoding="utf-8"))
        self.assertTrue((self.home / "programs" / "asked").read_text().startswith(schedule.ASK))

    def test_an_agent_that_is_gone_is_written_down(self):
        store.save_person({"daily": {"at": "17:00", "with": "codex"}})
        with mock.patch.object(schedule.shutil, "which", lambda name: None):
            self.assertEqual(self.do("--run")[0], 1)
        self.assertIn("codex is not on this computer any more", (self.home / "games" / "daily.log").read_text(encoding="utf-8"))

    def test_only_one_of_the_two_ways_is_on(self):
        self.agent()
        with mock.patch.object(schedule, "turn_on") as on, mock.patch.object(schedule, "turn_off") as off:
            self.assertIn("every day at 18:00", self.do("--at", "18:00", "--with", "claude")[1])
            on.assert_called_once_with("18:00")
            self.do("--app")
            off.assert_called_once_with()
            self.assertEqual(store.person()["daily"], {"at": "17:00", "with": "app"})
            self.do("--off")
        self.assertNotIn("daily", store.person())

    @unittest.skipUnless(os.environ.get("OPENRO_TEST_SCHEDULER"), "changes this computer's scheduler for a moment")
    def test_the_real_scheduler_starts_a_round(self):
        self.agent()
        started = {"nt": ["schtasks", "/Run", "/TN", "open-ro-daily-test"]}.get(os.name) or (
            ["launchctl", "kickstart", f"gui/{os.getuid()}/open-ro-daily-test"] if sys.platform == "darwin"
            else ["systemctl", "--user", "start", "--no-block", "open-ro-daily-test.service"])
        here = {name: os.environ[name] for name in ("OPENRO_GAMES", "OPENRO_HOME", "PATH")}
        # The scheduler does not pass this test's settings on, so a small program sets them and then does what it was told.
        inner = self.home / "round.py"
        store.write_text(inner, f"import os, runpy, sys\nos.environ.update({here!r})\nsys.argv = {[str(ROOT / 'openro'), 'schedule', '--run']!r}\n"
                                "runpy.run_path(sys.argv[0], run_name='__main__')\n")
        os.environ.pop("XDG_CONFIG_HOME")
        with mock.patch.object(schedule, "NAME", "open-ro-daily-test"), \
                mock.patch.object(schedule, "_command", lambda: [sys.executable, str(inner)]):
            self.do("--with", "claude")
            try:
                subprocess.run(started, check=True, timeout=60)
                log, end = self.home / "games" / "daily.log", time.monotonic() + 60
                while not log.is_file() and time.monotonic() < end:
                    time.sleep(0.5)
                self.assertIn("I made the lemons bigger.", log.read_text(encoding="utf-8"))
            finally:
                self.do("--off")
        self.assertFalse(shutil.which("systemctl") and list((Path.home() / ".config/systemd/user").glob("open-ro-daily-test*")))


if __name__ == "__main__":
    unittest.main()