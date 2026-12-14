import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import video_to_r6  # noqa: E402


class VideoToR6Test(unittest.TestCase):
    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
    def test_a_clip_is_cut_to_the_asked_window(self):
        work = Path(tempfile.mkdtemp())
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=duration=6:size=320x240:rate=30",
                        str(work / "in.webm")], check=True)
        clip = video_to_r6.cut(str(work / "in.webm"), 2.0, 4.0, work)
        probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                str(clip)], capture_output=True, text=True, check=True)
        self.assertAlmostEqual(float(probe.stdout), 2.0, delta=0.2)

    def test_the_web_page_ships_with_its_license(self):
        for name in ("retarget.js", "roblox.js", "capture.js", "run.html", "LICENSE", "UPSTREAM.md"):
            self.assertTrue((video_to_r6.WEB / name).is_file(), name)


if __name__ == "__main__":
    unittest.main()
