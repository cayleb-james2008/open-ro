"""Every command ends in words, not in a crash: missing files, a full disk, odd letters, a reader that has seen enough."""

import errno
import os
import subprocess
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from case import RIGHTS, ROOT, Case  # noqa: E402

from openro import me, store  # noqa: E402


class Commands(Case):
    def said_after(self, problem):
        with mock.patch.object(me, "run", side_effect=problem):
            said = self.ro("me")
        self.assertEqual(self.code, 1)
        self.assertNotIn("Traceback", said)
        return said

    def test_what_the_computer_refuses_is_one_plain_sentence(self):
        self.assertIn("nofile.luau", self.said_after(FileNotFoundError(errno.ENOENT, "No such file", "nofile.luau")))
        said = self.said_after(PermissionError(errno.EACCES, "Permission denied", "game.json"))
        self.assertIn("game.json", said)
        self.assertIn("sandbox", said)
        self.assertIn("disk is full", self.said_after(OSError(errno.ENOSPC, "No space left on device", "x")))
        self.assertIn("did not finish within 300 seconds",
                      self.said_after(subprocess.TimeoutExpired(["/tools/rojo", "build", "SECRET-VALUE"], 300)))

    def test_the_address_of_a_website_is_never_shown(self):
        said = self.said_after(urllib.error.HTTPError("https://x.test/hooks/SECRET-VALUE", 401, "Unauthorized", {}, None))
        self.assertIn("Unauthorized", said)
        self.assertNotIn("SECRET", said)
        self.assertIn("Check it", self.said_after(TimeoutError("timed out")))

    def test_letters_that_cannot_be_read_are_never_shown(self):
        said = self.said_after(UnicodeDecodeError("utf-8", b"SECRET-VALUE\xff", 12, 13, "invalid start byte"))
        self.assertIn("UTF-8", said)
        self.assertNotIn("SECRET", said)

    def test_a_real_mistake_in_the_program_is_not_hidden(self):
        with mock.patch.object(me, "run", side_effect=KeyError("x")), self.assertRaises(KeyError):
            self.ro("me")

    def test_a_reader_that_has_seen_enough(self):
        run = subprocess.Popen([sys.executable, "-B", str(ROOT / "openro"), "--help"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        run.stdout.close()
        self.addCleanup(run.stderr.close)
        self.assertNotIn("Broken", run.stderr.read())
        run.wait(30)
        run = subprocess.Popen([sys.executable, "-B", str(ROOT / "openro"), "me"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        run.stdout.close()
        self.addCleanup(run.stderr.close)
        self.assertEqual(run.stderr.read(), "")
        run.wait(30)

    def test_folders_that_are_no_folders(self):
        store.write_text(self.home / "file", "x")
        for name in ("OPENRO_GAMES", "OPENRO_HOME"):
            with self.subTest(name), mock.patch.dict(os.environ, {name: str(self.home / "file")}):
                said = self.ro("me", "--note", "likes lemons") + self.ro("allow", "--none")
                self.assertEqual(self.code, 1 if name == "OPENRO_HOME" else 0, said)

    @unittest.skipUnless(RIGHTS, "needs a folder that cannot be written")
    def test_a_games_folder_that_cannot_be_written(self):
        store.games_home().mkdir()
        store.games_home().chmod(0o500)
        self.addCleanup(store.games_home().chmod, 0o700)
        said = self.ro("new", "Lemon Island")
        self.assertIn("lemon-island", said)
        self.assertEqual(self.code, 1)


if __name__ == "__main__":
    unittest.main()