"""`./ro study --video`: pictures of somebody playing, from a link or from a recording."""

from __future__ import annotations

import contextlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from openro import cli, store, study  # noqa: E402


class Video(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)
        change = mock.patch.dict(os.environ, OPENRO_GAMES=f"{temp.name}/games", OPENRO_HOME=f"{temp.name}/home")
        change.start()
        self.addCleanup(change.stop)
        store.save_game("lemon-hill", {"name": "Lemon Hill"})

    def ro(self, *words):
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            code = cli.main(["study", *words])
        return code or 0, said.getvalue(), store.game_dir("lemon-hill") / "bar" / "video"

    def test_frames_of_a_video_behind_a_link(self):
        asked = []

        def fetch(address, limit):
            asked.append(address)
            if "maxres2" in address:
                raise store.Stop("not there")
            return b"picture"
        with mock.patch.object(study.toolbox, "fetch", fetch):
            code, said, home = self.ro("--video", "https://youtu.be/aqz-KE-bpKQ?t=3")
        self.assertEqual(code, 0, said)
        self.assertEqual(len(list(home.glob("aqz-KE-bpKQ-*.jpg"))), 3)
        self.assertIn("https://i.ytimg.com/vi/aqz-KE-bpKQ/hq2.jpg", asked)

    def test_frames_of_a_recording(self):
        (self.temp / "my play.mp4").write_bytes(b"x")
        from openro import video
        with mock.patch.object(video, "about", return_value={"seconds": 120.0}), \
                mock.patch.object(video, "ffmpeg") as cut:
            code, said, home = self.ro("--video", str(self.temp / "my play.mp4"))
        self.assertEqual(code, 0, said)
        self.assertIn("fps=1/10", cut.call_args[0][cut.call_args[0].index("-vf") + 1])
        self.assertIn(str(home / "my-play.png"), said)

    def test_something_else_is_said_plainly(self):
        code, said, _ = self.ro("--video", "https://example.com/watch")
        self.assertEqual(code, 1)
        self.assertIn("YouTube link or a video file", said)


if __name__ == "__main__":
    unittest.main()
