"""Updating: the new version arrives whole or not at all, and nothing a person made is ever lost by it."""

import io
import os
import re
import shutil
import subprocess
import sys
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from case import RIGHTS, ROOT, Case  # noqa: E402

from openro import store, toolbox, update  # noqa: E402

CAME = {"START.md": "start 1", "AGENTS.md": "agents 1", "ro": "ro 1", "openro/__init__.py": 'VERSION = "9.0.0"\n', "openro/gone.py": "old",
        "playbook/PLAYBOOK.md": "guide 1", "playbook/same.md": "same", ".obsidian/app.json": "{}", "skills/open-ro/SKILL.md": "skill 1"}
NEXT = {**CAME, "START.md": "start 2", "AGENTS.md": "agents 2", "ro": "ro 2", "openro/__init__.py": 'VERSION = "9.1.0"\n',
        "playbook/PLAYBOOK.md": "guide 2", "playbook/new.md": "new"}
del NEXT["openro/gone.py"]


def packed(files, extra=()):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as box:
        for name, text in files.items():
            info = zipfile.ZipInfo(f"open-ro-x/{name}")
            info.external_attr = (0o755 if name == "ro" else 0o644) << 16
            box.writestr(info, text)
        for info, text in extra:
            box.writestr(info, text)
    return out.getvalue()


class Folder(Case):
    """Open-Ro's folder with version 9.0.0 in it, a game, and a stand-in for GitHub that has the versions after it."""

    def setUp(self):
        super().setUp()
        self.root = self.home / "open-ro"
        self.patch(mock.patch.dict(os.environ, OPENRO_GAMES=str(self.root / "my-games")))
        self.patch(mock.patch.object(store, "ROOT", self.root))
        self.patch(mock.patch.object(update, "VERSION", "9.0.0"))
        self.newest = self.patch(mock.patch.object(update, "newest", return_value="9.1.0"))
        self.patch(mock.patch.object(toolbox, "fetch", self.fetch))
        self.online = {"9.0.0": packed(CAME), "9.1.0": packed({**NEXT, "my-games/lemon/game.json": "broken"}),
                       "9.2.0": packed({**NEXT, "openro/__init__.py": 'VERSION = "9.2.0"\n', "playbook/PLAYBOOK.md": "guide 3"})}
        self.write({**CAME, "my-games/lemon/game.json": "{}", "mine.txt": "mine"})

    def fetch(self, url, limit):
        found = self.online.get(re.search(r"/v([\d.]+)\.zip$", url)[1])
        if found is None:
            raise store.Stop("404")
        return found

    def write(self, files):
        for name, text in files.items():
            store.write_text(self.root / name, text)

    def read(self, name):
        path = self.root / name
        return path.read_text(encoding="utf-8") if path.is_file() else None

    def all(self):
        """Every file that is not kept aside for the way back."""
        return {path.relative_to(self.root).as_posix(): path.read_text(encoding="utf-8") for path in self.root.rglob("*")
                if path.is_file() and path.relative_to(self.root).parts[0] not in (update.OLD, ".git")}


class Both:
    """What holds for every folder, however it came to this computer."""

    def test_new_files_come_old_ones_go_and_the_games_stay(self):
        said = self.ro("update")
        self.assertEqual(self.all(), {**NEXT, "my-games/lemon/game.json": "{}", "mine.txt": "mine"})
        self.assertNotIn("KEPT", said)
        self.assertNotIn("CHANGED", said)
        if os.name == "posix":
            self.assertTrue(os.access(self.root / "ro", os.X_OK))

    def test_what_a_person_added_or_changed_is_never_lost(self):
        """Their notes in the vault, their own skills, their settings: twice, because the second update deleted the only copy."""
        mine = {".obsidian/workspace.json": "tabs", "playbook/my/idea.md": "an idea", "skills/mine/SKILL.md": "a trick",
                "playbook/same.md": "same, and my remark"}
        self.write({**mine, "AGENTS.md": "agents 1, and my rule", "openro/patch.py": "mine too", "playbook/PLAYBOOK.md": "guide 1\r\n"[:-2]})
        said = self.ro("update")
        self.assertEqual({name: self.read(name) for name in mine}, mine)
        self.assertEqual((self.read("AGENTS.md"), self.read("openro/patch.py")), ("agents 2", None))
        aside = self.root / "my-games/changed-files/9.0.0"
        self.assertEqual((aside / "AGENTS.md").read_text(), "agents 1, and my rule")
        self.assertEqual((aside / "openro/patch.py").read_text(), "mine too")
        self.assertRegex(said, r"KEPT .*\.obsidian/workspace\.json, playbook/my/idea\.md, playbook/same\.md, skills/mine/SKILL\.md")
        self.assertRegex(said, r"CHANGED HERE .*AGENTS\.md, openro/patch\.py\. .*changed-files")
        self.newest.return_value = "9.2.0"
        self.ro("update")
        self.assertEqual((self.read("playbook/PLAYBOOK.md"), {name: self.read(name) for name in mine}), ("guide 3", mine))

    def test_when_nobody_knows_what_the_old_version_came_with(self):
        del self.online["9.0.0"]
        self.write({"playbook/idea.md": "an idea", "AGENTS.md": "agents 1, and my rule"})
        said = self.ro("update")
        self.assertEqual((self.read("playbook/idea.md"), self.read("AGENTS.md")), ("an idea", "agents 2"))
        self.assertEqual(self.read("my-games/changed-files/9.0.0/AGENTS.md"), "agents 1, and my rule")
        self.assertIn("could not be checked", said)

    def test_a_file_where_the_new_version_has_a_folder(self):
        self.write({"playbook/new.md/idea.md": "an idea"})
        self.ro("update")
        self.assertEqual((self.read("playbook/new.md"), self.read("my-games/changed-files/9.0.0/playbook/new.md/idea.md")), ("new", "an idea"))

    def test_back_and_forth(self):
        self.write({"skills/mine/SKILL.md": "a trick"})
        self.ro("update")
        self.write({"skills/mine/SKILL.md": "a better trick", "playbook/later.md": "made after it"})
        self.assertIn("Back to 9.0.0", self.ro("update", "--undo"))
        mine = {"skills/mine/SKILL.md": "a better trick", "playbook/later.md": "made after it", "my-games/lemon/game.json": "{}", "mine.txt": "mine"}
        self.assertEqual(self.all(), {**CAME, **mine})
        self.assertIsNone(update.waiting(), "a version the person went back from is not offered again the next day")
        self.newest.return_value = "9.2.0"
        (store.private_home() / "newest.json").write_text('{"asked": "2020-01-01", "unwanted": "9.1.0"}')
        self.assertEqual(update.waiting(), "9.2.0")
        self.assertIn("Back to 9.1.0", self.ro("update", "--undo"))
        self.assertEqual(self.all(), {**NEXT, **mine})


class Update(Both, Folder):
    def test_a_bad_download_changes_nothing(self):
        link = zipfile.ZipInfo("open-ro-x/link")
        link.external_attr = 0o120777 << 16
        before = self.all()
        for data in (b"not a zip", self.online["9.2.0"], packed({**NEXT, "../../outside.txt": "x"}), packed({**NEXT, "C:/x": "x"}),
                     packed(NEXT, [(link, "/etc/passwd")])):
            with self.subTest(data=data[:40]):
                self.online["9.1.0"] = data
                self.assertIn("Nothing was changed", self.ro("update"))
                self.assertEqual((self.code, self.all()), (1, before))
        self.assertFalse((self.root.parent / "outside.txt").exists())

    def test_a_file_in_use_halfway_puts_everything_back(self):
        self.write({"AGENTS.md": "agents 1, and my rule"})
        before, rename = self.all(), Path.rename
        for held in range(1, 9):
            moved = []

            def stubborn(path, target, held=held, moved=moved):
                moved.append(path)
                if len(moved) == held:
                    raise PermissionError("in use")
                return rename(path, target)
            with self.subTest(held=held), mock.patch.object(Path, "rename", stubborn):
                self.assertIn("nothing was changed", self.ro("update"))
            self.assertEqual(self.all(), before)

    def test_the_computer_stops_in_the_middle(self):
        """At every single step: the person's own files are still there, and the next try puts the rest in place."""
        mine = {"playbook/idea.md": "an idea", "skills/mine/SKILL.md": "a trick"}
        for name, data in self.online.items():
            (self.home / f"v{name}.zip").write_bytes(data)
        for step in range(1, 12):
            shutil.rmtree(self.root)
            self.write({**CAME, **mine})
            code = f"""
import os, pathlib, re
from openro import store, toolbox, update
store.ROOT, step = pathlib.Path({str(self.root)!r}), [{step}]
toolbox.fetch = lambda url, limit: (pathlib.Path({str(self.home)!r}) / re.search(r"v[0-9.]+zip", url)[0]).read_bytes()
def cut(real):
    def move(*words):
        step[0] -= 1
        if not step[0]: os._exit(9)
        return real(*words)
    return move
pathlib.Path.rename, os.replace = cut(pathlib.Path.rename), cut(os.replace)
update.install("9.1.0", store.ROOT)
"""
            run = self.other(code)
            run.communicate()
            if run.returncode == 0:
                break
            with self.subTest(step=step):
                self.assertTrue(self.read("ro"))
                if not (self.root / "openro").is_dir():
                    self.assertEqual((self.root / update.OLD / "openro/gone.py").read_text(), "old", "where ro looks for it")
                self.ro("update")
                self.assertEqual(self.all(), {**NEXT, **mine})
        self.assertGreater(step, 8)

    @unittest.skipIf(os.name == "nt", "ro.cmd does the same there")
    def test_ro_finds_the_program_again(self):
        (self.root / update.OLD).mkdir()
        shutil.rmtree(self.root / "openro")
        shutil.copytree(ROOT / "openro", self.root / update.OLD / "openro", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copyfile(ROOT / "ro", self.root / "ro")
        done = subprocess.run(["sh", str(self.root / "ro"), "--version"], capture_output=True, text=True, timeout=60)
        self.assertRegex(done.stdout, r"Open-Ro \d", done.stderr)

    def test_another_run_was_faster(self):
        self.ro("update")
        self.assertIn("newest version: 9.1.0", self.ro("update"))
        self.assertEqual((self.root / update.OLD / "START.md").read_text(), "start 1", "the way back still leads to the old one")
        with store.only_one("update"):
            self.assertIn("busy with update", self.ro("update"))


class OnceADay(Case):
    def setUp(self):
        super().setUp()
        self.newest = self.patch(mock.patch.object(update, "newest", return_value="99.1.0"))
        self.file = store.private_home() / "newest.json"

    def test_asks_once_a_day_and_being_offline_is_fine(self):
        self.newest.side_effect = store.Stop("offline")
        self.assertEqual((update.waiting(), update.waiting(), self.newest.call_count), (None, None, 1))
        self.file.unlink()
        self.newest.side_effect = None
        self.assertEqual(update.waiting(), "99.1.0")

    def test_an_odd_file_never_stops_the_day(self):
        for text in ("[]", "{", '{"asked": 5, "version": ["x"]}', f'{{"asked": "{store.today()}", "version": "9.x"}}'):
            store.write_text(self.file, text)
            self.assertIn(update.waiting(), (None, "99.1.0"), text)

    @unittest.skipUnless(RIGHTS, "needs a folder that cannot be written")
    def test_where_it_cannot_be_written_down(self):
        store.private_home().chmod(0o500)
        self.addCleanup(store.private_home().chmod, 0o700)
        self.assertEqual(update.waiting(), "99.1.0")


@unittest.skipUnless(shutil.which("git"), "needs git")
class ByGit(Both, Folder):
    """The folder came from `git clone --depth 1`."""

    def setUp(self):
        super().setUp()
        self.patch(mock.patch.dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
                                   GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t"))
        upstream = self.home / "upstream"
        self.patch(mock.patch.object(update, "HOME", upstream.as_uri()))
        shutil.rmtree(self.root)
        upstream.mkdir()
        self.git(upstream, "init", "-q", "-b", "main")
        self.release(upstream, CAME)
        self.git(upstream, "tag", "v9.0.0")
        self.git(self.home, "clone", "-q", "--depth", "1", upstream.as_uri(), "open-ro")
        self.release(upstream, NEXT)
        self.git(upstream, "tag", "v9.1.0")
        self.release(upstream, {"START.md": "unfinished work"})
        self.write({"my-games/lemon/game.json": "{}", "mine.txt": "mine"})

    def git(self, where, *words):
        done = subprocess.run(["git", *words], cwd=where, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def release(self, upstream, files):
        shutil.rmtree(upstream / "openro", ignore_errors=True)
        for name, text in {**files, ".gitignore": "my-games/\n.version-*\n"}.items():
            store.write_text(upstream / name, text)
        (upstream / "ro").chmod(0o755)
        self.git(upstream, "add", "-A")
        self.git(upstream, "commit", "-qm", "x")

    def all(self):
        found = super().all()
        found.pop(".gitignore")
        return found

    def test_git_moves_on_to_the_release_and_back(self):
        self.write({"skills/mine/SKILL.md": "a trick"})
        self.ro("update")
        self.assertEqual((self.read("START.md"), self.read("skills/mine/SKILL.md")), ("start 2", "a trick"))
        self.assertEqual(self.git(self.root, "status", "--porcelain", "-uno"), "", "git sees no change")
        self.assertIn("Back to 9.0.0", self.ro("update", "--undo"))
        self.assertEqual((self.read("START.md"), self.git(self.root, "status", "--porcelain", "-uno")), ("start 1", ""))
        self.assertIn("Back to 9.1.0", self.ro("update", "--undo"))


if __name__ == "__main__":
    unittest.main()