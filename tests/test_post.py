"""Posting, tried in a real browser against small copies of the three sites."""

import contextlib
import http.server
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from openro import cli, post, store  # noqa: E402
from openro.post import browser, sites  # noqa: E402

TELL = "<script>const tell = (what) => fetch('/told', { method: 'POST', body: JSON.stringify(what) });</script>"
TIKTOK = TELL + """<a href="/@lemon.game"><img alt="me" width=20 height=20></a>
<button id=left onclick="this.remove(); more.hidden = false">Discard</button><div role=dialog id=more hidden><button onclick="more.remove()">Discard</button></div>
<input type=file style="display:none" onchange="setTimeout(open_, 300, this.files[0].name)">
<div id=edit hidden><div id=words contenteditable=true style="width:300px;height:80px"></div>
 <div id=further onclick="hidden_.hidden = false">Show more</div>
 <div id=hidden_ hidden><div><span>Disclose post content</span><div><input type=checkbox id=own style="opacity:0;width:1px" onchange="brand.hidden = !this.checked"></div></div>
  <div id=brand hidden><label>Your brand <input type=checkbox id=mine></label></div></div>
 <button data-e2e=post_video_button id=post disabled onclick="sure.hidden = false">Post</button></div>
<div id=sure hidden style="position:fixed;inset:0;background:#fff"><button onclick="tell({ site: 'tiktok', text: words.innerText.trim(), own: own.checked, mine: mine.checked, file }); sure.remove(); document.body.append('Video published')">Post now</button></div>
<script>let file; const open_ = (name) => { file = name; edit.hidden = false; words.innerText = name; setTimeout(() => { post.disabled = false }, 700) };</script>"""
YOUTUBE = TELL + """<div id="entity-name">Lemon Games</div><input type=file style="display:none" onchange="file = this.files[0].name; one.hidden = false; setTimeout(() => { busy.remove() }, 2500)">
<div id=one hidden><div id="title-textarea"><div id="textbox" class=t contenteditable=true style="width:300px;height:30px"></div></div>
 <div id="description-textarea"><div id="textbox" class=d contenteditable=true style="width:300px;height:60px"></div></div>
 <tp-yt-paper-radio-button name="VIDEO_MADE_FOR_KIDS_MFK" onclick="kids = true">Yes</tp-yt-paper-radio-button>
 <tp-yt-paper-radio-button name="VIDEO_MADE_FOR_KIDS_NOT_MFK" onclick="kids = false">No</tp-yt-paper-radio-button>
 <button id="next-button" onclick="if (++steps === 3) last.hidden = false">Next</button><p id=busy>Uploading 40%</p></div>
<div id=last hidden><tp-yt-paper-radio-button name="PUBLIC" onclick="open_ = true">Public</tp-yt-paper-radio-button><a href="https://youtu.be/abc123">link</a>
 <button id="done-button" onclick="tell({ site: 'youtube', title: document.querySelector('.t').innerText.trim(), text: document.querySelector('.d').innerText.trim(), kids, open_, file }); document.body.append('Video published')">Publish</button></div>
<script>let file, kids, open_ = false, steps = 0;</script>"""
INSTAGRAM = TELL + """<a href="/lemongames/"><img alt="lemongames's profile picture" width=20 height=20></a>
<a onclick="menu.hidden = false"><svg aria-label="New post" width=24 height=24><rect width=24 height=24 /></svg></a><div id=menu hidden><span role=menuitem onclick="menu.hidden = true; box.hidden = false">Post</span></div>
<div role=dialog id=box hidden><input type=file style="display:none" onchange="file = this.files[0].name; crop.hidden = false">
 <div id=crop hidden><button onclick="this.remove()">OK</button><button onclick="shapes.hidden = false"><svg aria-label="Select crop" width=20 height=20><rect width=20 height=20 /></svg></button><div id=shapes hidden><span onclick="shape = '9:16'">9:16</span></div>
 <div role=button onclick="if (++steps === 2) { words.hidden = false; crop.hidden = true }">Next</div></div>
 <div id=words hidden><div contenteditable=true id=text aria-label="Write a caption..." style="width:300px;height:80px"></div>
 <div role=button onclick="tell({ site: 'instagram', text: text.innerText.trim(), shape, file }); box.hidden = true; document.body.append('Your reel has been shared.')">Share</div></div></div>
<script>let file, shape = 'square', steps = 0;</script>"""
PAGES = {"/tiktok": TIKTOK, "/youtube": YOUTUBE, "/instagram": INSTAGRAM, "/login": "<input name=username>",
         "/out": "<script>location.href = '/login'</script>", "/changed": INSTAGRAM.replace("Select crop", "Trim")}


def headless() -> str:
    shells = sorted((Path.home() / ".cache/ms-playwright").glob("chromium_headless_shell-*/*/chrome-headless-shell"))
    if shells:
        return str(shells[-1])
    try:
        return browser.program()
    except store.Stop:
        return ""


class Site(http.server.BaseHTTPRequestHandler):
    told: list = []

    def do_GET(self):
        page = PAGES.get(self.path.split("?")[0], "")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(page.encode())

    def do_POST(self):
        self.told.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.send_response(204)
        self.end_headers()

    def log_message(self, *_):
        pass


@unittest.skipUnless(headless(), "there is no browser here")
class Posting(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = tempfile.TemporaryDirectory()
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            port = free.getsockname()[1]
        cls.browser = subprocess.Popen([headless(), "--headless", "--no-sandbox", "--disable-gpu", "--no-first-run",
                                        "--password-store=basic", "--use-mock-keychain", "--disable-dev-shm-usage", f"--remote-debugging-port={port}", f"--user-data-dir={cls.home.name}/profile",
                                        "about:blank"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        cls.at = f"http://127.0.0.1:{port}"
        for _ in range(300):  # its first start on a fresh computer can take most of a minute
            with contextlib.suppress(OSError):
                urllib.request.urlopen(f"{cls.at}/json/version", timeout=2).close()
                return
            time.sleep(0.2)
        cls.tearDownClass()
        raise unittest.SkipTest("the browser here never started to listen")

    @classmethod
    def tearDownClass(cls):
        cls.browser.terminate()
        try:
            cls.browser.wait(10)
        except subprocess.TimeoutExpired:
            cls.browser.kill()
        cls.server.shutdown()
        cls.server.server_close()
        with contextlib.suppress(OSError):
            cls.home.cleanup()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        change = mock.patch.dict(os.environ, OPENRO_GAMES=f"{self.temp.name}/games", OPENRO_HOME=f"{self.temp.name}/private", OPENRO_BROWSER=self.at)
        change.start()
        self.addCleanup(change.stop)
        store.save_game("lemon-island", {"name": "Lemon Island", "slug": "lemon-island"})
        self.video = store.game_dir("lemon-island") / "media" / "story.mp4"
        self.video.parent.mkdir(parents=True, exist_ok=True)
        self.video.write_bytes(b"a video")
        Site.told.clear()
        for name in post.SITES:
            self.page(name, f"/{name}")

    def page(self, name, path):
        change = mock.patch.object(type(sites.SITES[name]), "page", f"http://127.0.0.1:{self.server.server_port}{path}")
        change.start()
        self.addCleanup(change.stop)

    def ro(self, *words):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = cli.main(["post", *words])
        return code, out.getvalue()

    def told(self):
        time.sleep(0.4)
        return {row["site"]: row for row in Site.told}

    TEXT = "He never opened it again.\nPlay it free on Roblox #roblox #robloxstory"

    def test_everything_but_the_last_press(self):
        code, said = self.ro("story.mp4", "--text", self.TEXT)
        self.assertEqual(code, 0, said)
        self.assertEqual(self.told(), {})
        self.assertIn("TikTok: ready to post as @lemon.game, not posted yet", said)
        self.assertIn("Instagram: ready to post as @lemongames", said)
        self.assertEqual(len(list((self.video.parent / "posted").glob("*.png"))), 3)
        self.assertFalse(store.read_lines(post.book("lemon-island")))
        code, said = self.ro("story.mp4", "--text", self.TEXT, "--yes")  # goes on in the same windows
        self.assertEqual(code, 0, said)
        told = self.told()
        self.assertEqual(set(told), {"tiktok", "youtube", "instagram"})
        for row in told.values():
            self.assertEqual(" ".join(row["text"].split()), " ".join(self.TEXT.split()))
            self.assertEqual(row["file"], "story.mp4")
        self.assertTrue(told["tiktok"]["own"] and told["tiktok"]["mine"], "TikTok was not told that it is about one's own game")
        self.assertEqual((told["youtube"]["title"], told["youtube"]["kids"], told["youtube"]["open_"]), ("He never opened it again.", False, True))
        self.assertEqual(told["instagram"]["shape"], "9:16")
        self.assertIn("https://youtu.be/abc123", said)

    def test_nothing_is_posted_twice(self):
        self.assertEqual(self.ro("story.mp4", "--text", self.TEXT, "--on", "tiktok", "--yes")[0], 0)
        code, said = self.ro("story.mp4", "--text", self.TEXT, "--on", "tiktok", "--yes")
        self.assertEqual((code, len(Site.told)), (0, 1), said)
        self.assertIn("was posted there before", said)
        self.assertIn("story.mp4", self.ro()[1])

    def test_nobody_is_signed_in(self):
        self.page("tiktok", "/out")
        code, said = self.ro("story.mp4", "--text", self.TEXT, "--on", "tiktok", "--yes")
        self.assertEqual(code, 1)
        self.assertIn("nobody is signed in", said)
        self.assertIn("./ro post --sign-in --on tiktok", said)

    def test_a_site_that_looks_different_now(self):
        self.page("instagram", "/changed")
        with mock.patch.object(browser.Tab.press, "__defaults__", (2, False)), mock.patch.object(time, "monotonic", lambda clock=time.monotonic: clock() * 12):
            code, said = self.ro("story.mp4", "--text", self.TEXT, "--on", "instagram", "--yes")
        self.assertEqual(code, 1, said)
        self.assertIn("I could not find the button for the shape of the video", said)
        self.assertIn("finish this one in the browser window yourself", said)
        self.assertEqual(self.told(), {})

    def test_from_13_to_15_only_youtube_is_filled_in(self):
        store.save_person({"age": "13-15"})
        code, said = self.ro("story.mp4", "--text", self.TEXT, "--yes")
        self.assertEqual((code, set(self.told())), (0, {"youtube"}), said)
        self.assertIn("uses YouTube only", said)

    def test_another_site_is_used_when_it_is_named(self):
        store.save_person({"age": "13-15"})
        code, said = self.ro("story.mp4", "--text", self.TEXT, "--on", "tiktok")
        self.assertEqual(code, 0, said)
        self.assertIn("TikTok: ready to post", said)
        self.assertIn("nobody they do not know", said)
        self.assertIn('switch on "AI-generated content"', said)

    def test_children_do_not_post(self):
        store.save_person({"age": "under-13"})
        code, said = self.ro("story.mp4", "--text", self.TEXT, "--yes")
        self.assertEqual(code, 1)
        self.assertIn("A parent can post", said)


if __name__ == "__main__":
    unittest.main()