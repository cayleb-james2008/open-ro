"""The daily round while nobody watches: failures are told, games take turns, nothing runs on, no limit is raised."""

import os
import stat
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from case import Case  # noqa: E402

from openro import limits, page, rounds, schedule, store, update  # noqa: E402


class Round(Case):
    def setUp(self):
        super().setUp()
        (self.home / "programs").mkdir()
        self.patch(mock.patch.dict(os.environ, PATH=str(self.home / "programs") + os.pathsep + os.environ.get("PATH", "")))
        os.environ.pop("OPENRO_ROUND", None)
        self.patch(mock.patch.object(update, "waiting", lambda: None))  # would ask GitHub

    def agent(self, does, name="claude"):
        """A stand-in for the agent's command. It is told which game through its second argument."""
        script = self.home / "programs" / f"{name}.py"
        store.write_text(script, f"import sys, os, pathlib, subprocess\nsys.path.insert(0, {str(rounds.store.ROOT)!r})\n"
                                 "from openro import store\n" + does)
        if os.name == "nt":
            store.write_text(self.home / "programs" / f"{name}.cmd", f'@"{sys.executable}" "{script}" %*\n')
        else:
            program = self.home / "programs" / name
            store.write_text(program, f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n')
            program.chmod(program.stat().st_mode | stat.S_IXUSR)

    def game(self, name, touched, **facts):
        slug = store.new_slug(name)
        store.write_json(store.game_dir(slug) / "game.json", {"name": name, "slug": slug, "touched": touched,
                                                              "lastPlay": {"at": store.now(), "errors": 0}, **facts})
        return slug

    def daily(self, program="claude"):
        store.save_person({"daily": {"at": "17:00", "with": program}})

    WORKS = ("open(os.environ['OPENRO_GAMES'] + '/asked', 'a').write(sys.argv[2].split()[-1].rstrip('.') + '\\n')\n"
             "sys.argv = ['ro', 'today', sys.argv[2].split()[-1].rstrip('.'), '--note', 'did things']\n"
             "from openro import cli\ncli.main(sys.argv[1:])")

    def test_a_failed_round_is_told_by_today_and_start_with_what_to_do(self):
        self.game("Lemon Island", "2026-12-22T09:00:00-05:00")
        self.daily()
        self.agent("print('Not logged in - Please run /login', file=sys.stderr)\nsys.exit(1)")
        for _ in range(3):
            self.ro("schedule", "--run")
        for words in (["today"], ["start", "--no-tools"]):
            said = self.ro(*words)
            self.assertRegex(said, r"(?i)daily round.*failed 3 times", words)
            self.assertIn("sign in", said, words)
        self.agent(self.WORKS)
        self.ro("schedule", "--run")
        self.assertNotRegex(self.ro("today"), r"(?i)daily round.*fail")

    def test_an_agent_that_ends_well_but_did_nothing_has_failed(self):
        self.game("Lemon Island", "2026-12-22T09:00:00-05:00")
        self.daily()
        self.agent("print('I could not edit anything.')")
        self.ro("schedule", "--run")
        self.assertEqual(self.code, 1)
        self.assertRegex(self.ro("today"), r"(?i)daily round.*failed")

    def test_rounds_that_never_start_are_told(self):
        self.game("Lemon Island", "2026-12-22T09:00:00-05:00")
        self.daily()
        store.write_json(rounds.state_file(), {"since": "2026-01-01T10:00:00+00:00"})
        self.assertRegex(self.ro("today"), r"(?i)daily round has not run")

    def test_a_round_that_was_cut_off_is_told(self):
        self.game("Lemon Island", "2026-12-22T09:00:00-05:00")
        self.daily()
        store.write_json(rounds.state_file(), {"since": store.now(), "tried": store.now(), "open": True})
        self.assertRegex(self.ro("today"), r"(?i)cut off")

    def test_a_cut_off_round_counts_as_a_failed_one(self):
        self.daily()
        store.write_json(rounds.state_file(), {"since": store.now(), "tried": store.now(), "open": True, "fails": 1})
        self.agent("sys.exit(1)")
        self.ro("schedule", "--run")
        self.assertEqual(rounds.state()["fails"], 3)

    def test_every_live_game_gets_its_turn(self):
        live = [self.game(name, f"2026-12-0{n}T09:00:00-05:00", stage="live") for n, name in enumerate(("One", "Two"), 1)]
        now = self.game("New Idea", "2026-12-22T09:00:00-05:00", stage="building")
        self.daily()
        self.agent(self.WORKS)
        for _ in range(3):
            self.ro("schedule", "--run")
            self.assertEqual(self.code, 0)
        self.assertEqual(sorted((self.home / "games" / "asked").read_text().split()), sorted([*live, now]))
        self.assertEqual(store.in_order(store.games())[0], now, "the round must not change which game they worked on last")

    @unittest.skipIf(os.name == "nt", "looks for the process the Unix way")
    def test_nothing_runs_on_after_a_round_is_stopped(self):
        self.daily()
        mark = self.home / "helper"
        # the helper leaves the process group, as agent apps do with their shells
        self.agent(f"child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'], start_new_session=True)\n"
                   f"pathlib.Path({str(mark)!r}).write_text(str(child.pid))\nimport time; time.sleep(60)")
        self.patch(mock.patch.object(rounds, "LONGEST", 3))
        began = time.monotonic()
        self.ro("schedule", "--run")
        self.assertLess(time.monotonic() - began, 30)
        self.assertTrue(gone(int(mark.read_text())), "the helper is still running")
        self.assertIn("stopped", (self.home / "games" / "daily.log").read_text(encoding="utf-8"))

    def test_nobody_can_raise_a_limit_while_a_round_works(self):
        self.daily()
        said = self.home / "games" / "said"
        ro = str(store.ROOT / "openro")
        self.agent("os.environ.pop('OPENRO_ROUND', None)\nout = ''\n"
                   "for words in (['allow', '--usd', '500', '--for', 'x'], ['allow', '--usd', '500', '--for', 'x', '--serve'],\n"
                   "              ['connect', 'roblox', '--forget'], ['schedule', '--off']):\n"
                   f"    done = subprocess.run([sys.executable, {ro!r}, *words], capture_output=True, text=True, timeout=20,\n"
                   "                          env={**os.environ, 'BROWSER': 'true'})\n"
                   "    out += f'{done.returncode} {done.stdout}{done.stderr}'\n"
                   f"pathlib.Path({str(said)!r}).write_text(out)")
        store.save_key("roblox", "k")
        self.ro("schedule", "--run")
        text = said.read_text()
        self.assertEqual(text.count("daily round is working"), 4, text)
        self.assertNotIn("http://127.0.0.1", text)
        self.assertEqual((limits.allowed("usd"), store.has_key("roblox"), "daily" in store.person()), (0, True, True))
        # and afterwards the person can
        with mock.patch.object(page, "open_for_person") as opened:
            self.ro("allow", "--usd", "5", "--for", "x")
        opened.assert_called_once()

    def test_in_a_round_without_the_keys_nothing_can_be_spent(self):
        store.save_person({"adult": True})
        limits.allow("usd", 50)
        with mock.patch.dict(os.environ, OPENRO_ROUND="closed"), self.assertRaises(store.Stop) as told:
            limits.reserve("usd", 5, "ads")
        self.assertIn("daily round", str(told.exception))
        self.assertEqual(limits.spent("usd"), 0)

    def test_a_round_without_the_keys_leaves_accounts_and_money_alone(self):
        slug = self.game("Lemon Island", "2026-12-22T09:00:00-05:00")
        (self.home / "private").mkdir()
        (self.home / "private" / "ads.json").write_text("cannot be read in there")
        with mock.patch.dict(os.environ, OPENRO_ROUND="closed"):
            said = self.ro("today", slug)
        self.assertNotIn("ads.json", said)
        self.assertNotRegex(said, r"(?i)damaged|delete|connect")
        self.assertIn("Money: nothing can be spent in this round", said)

    def test_claude_is_only_let_write_the_games(self):
        words = rounds.AGENTS["claude"]("ask", self.home)
        text = "\n".join(words)
        for need in ("dontAsk", "--setting-sources", "--strict-mcp-config", "Edit(//", "Read(//"):
            self.assertIn(need, text)
        allowed = words[words.index("--allowedTools") + 1:words.index("--disallowedTools")]
        self.assertFalse({"Edit", "Write", "Read", "Bash"} & set(allowed), allowed)
        self.assertNotIn("acceptEdits", text)

    def test_codex_gets_no_private_folder_and_no_way_out_of_its_sandbox(self):
        words = rounds.AGENTS["codex"]("ask", self.home)
        text = "\n".join(words)
        for never in ("--add-dir", "--approve-for-me", "danger", "bypass"):
            self.assertNotIn(never, text)
        for need in ("--ignore-user-config", "--ignore-rules", "approval_policy='never'", "'deny'"):
            self.assertIn(need, text)

    def test_only_agents_that_can_be_held_in_are_started(self):
        self.assertEqual(sorted(rounds.AGENTS), ["claude", "codex"])
        store.save_person({"daily": {"at": "17:00", "with": "opencode"}})
        self.ro("schedule", "--run")
        self.assertEqual(self.code, 1)
        self.assertRegex(self.ro("start", "--no-tools"), r"(?i)daily round.*failed")

    def test_a_link_in_place_of_the_log_is_never_read(self):
        store.save_key("roblox", "very-secret")
        (self.home / "games").mkdir(exist_ok=True)
        try:
            (self.home / "games" / "daily.log").symlink_to(self.home / "private" / "keys" / "roblox")
        except OSError:
            self.skipTest("this computer makes no links")
        self.daily()
        self.agent("print('hi')")
        self.ro("schedule", "--run")
        self.assertNotIn("very-secret", (self.home / "games" / "daily.log").read_text(encoding="utf-8"))

    def test_on_a_mac_a_protected_folder_is_refused(self):
        self.agent("print('hi')")
        with mock.patch.object(schedule.sys, "platform", "darwin"), mock.patch.object(schedule, "turn_on") as on, \
                mock.patch.object(schedule.Path, "home", lambda: self.home), \
                mock.patch.object(store, "ROOT", self.home / "Downloads" / "open-ro"), \
                mock.patch.object(schedule, "found_agents", lambda: ["claude"]):  # Windows cannot look as a Mac
            said = self.ro("schedule", "--with", "claude")
        on.assert_not_called()
        self.assertEqual(self.code, 1)
        self.assertNotIn("Set:", said)
        self.assertIn("home folder", said)

    def test_a_scheduler_that_says_no_leaves_nothing_behind(self):
        asked = []

        def call(*words, may_fail=False):
            asked.append(words)
            if not may_fail and ("enable" in words or "/Create" in words):  # the last step on Linux and on Windows
                raise store.Stop("no")
        with mock.patch.object(schedule, "_call", call), mock.patch.object(schedule.sys, "platform", "linux"), \
                mock.patch.object(schedule.shutil, "which", lambda name: name), \
                mock.patch.dict(os.environ, XDG_CONFIG_HOME=str(self.home / "config")):
            with self.assertRaises(store.Stop):
                schedule.turn_on("17:00")
        self.assertEqual(list((self.home / "config").rglob("open-ro-daily*")), [])
        self.assertTrue([words for words in asked if "/Delete" in words or "disable" in words], asked)

    def test_what_was_said_while_the_scheduler_was_set_up_stays(self):
        self.agent("print('hi')")
        def on(at):
            store.save_person({**store.person(), "callMe": "Sam"})
        with mock.patch.object(schedule, "turn_on", on):
            self.ro("schedule", "--with", "claude")
        self.assertEqual(store.person().get("callMe"), "Sam")

    def test_a_note_keeps_what_else_was_written_and_reads_old_letters(self):
        slug = self.game("Lemon Island", "2026-12-22T09:00:00-05:00")
        (store.game_dir(slug) / "notes.md").write_bytes("# Caf\u00e9\n".encode("cp1252"))
        real = store.decode
        def meanwhile(data):
            store.change_game(slug, universeId=7)
            return real(data)
        with mock.patch.object(store, "decode", meanwhile):
            self.ro("today", "--note", "done")
        self.assertEqual(self.code, 0)
        self.assertEqual(store.games()[slug].get("universeId"), 7)
        self.assertIn("Caf\u00e9", (store.game_dir(slug) / "notes.md").read_text(encoding="utf-8"))


def gone(pid):
    for _ in range(50):
        state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True, check=False).stdout.strip()
        if not state or state.startswith("Z"):
            return True
        time.sleep(0.1)
    os.kill(pid, 9)
    return False


if __name__ == "__main__":
    unittest.main()
