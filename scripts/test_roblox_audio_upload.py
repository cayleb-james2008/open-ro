"""roblox_audio_upload.py against a local stand-in for Roblox's asset API."""
import json
import os
import re
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_name("roblox_audio_upload.py")
KEY = "fake-key-value"


class Roblox(BaseHTTPRequestHandler):
    uploads: list = []
    calls: list = []
    verdict: dict = {}
    drop_polls = False

    def reply(self, body, code=200):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        assert self.path == "/assets/v1/assets" and self.headers["x-api-key"] == KEY
        meta = json.loads(re.search(rb'name="request"\r\n.*?\r\n\r\n(.*?)\r\n--', raw, re.S)[1])
        content = re.search(rb'name="fileContent"; filename="[^"]+"\r\nContent-Type: audio/wav\r\n\r\n(.*?)\r\n--[^\r\n]+--', raw, re.S)[1]
        Roblox.uploads.append((meta, content))
        Roblox.calls.append("send")
        self.reply({"path": f"operations/op{len(Roblox.uploads)}"})

    def do_GET(self):
        Roblox.calls.append("ask")
        number = int(self.path.rsplit("op", 1)[1])
        if Roblox.drop_polls:
            return self.reply({"message": "not yet"}, 500)
        name = Roblox.uploads[number - 1][0]["displayName"]
        state = Roblox.verdict.get(name, "Approved")
        self.reply({"done": True, "response": {"assetId": str(1000 + number), "moderationResult": {"moderationState": state}}})

    def log_message(self, *args):
        pass


@pytest.fixture
def upload(tmp_path):
    server = ThreadingHTTPServer(("127.0.0.1", 0), Roblox)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    Roblox.uploads, Roblox.calls, Roblox.verdict, Roblox.drop_polls = [], [], {}, False
    key = tmp_path / "key"
    key.write_text(KEY + "\n")
    env = dict(os.environ, ROBLOX_CLOUD_BASE=f"http://127.0.0.1:{server.server_port}",
               ROBLOX_CLOUD_KEY_FILE=str(key), ROBLOX_CLOUD_POLL="0")
    (tmp_path / "a.wav").write_bytes(b"RIFF-a")
    (tmp_path / "b.wav").write_bytes(b"RIFF-b")
    (tmp_path / "map.json").write_text(json.dumps({"audio/a.wav": "1", "images/x.png": "2"}))

    def run(*pairs):
        done = subprocess.run([sys.executable, str(SCRIPT), "--universe", "5", "--creator-user", "9",
                               "--map", str(tmp_path / "map.json"), *pairs],
                              env=env, capture_output=True, text=True, timeout=60, cwd=tmp_path)
        assert KEY not in done.stdout + done.stderr
        return done, json.loads((tmp_path / "map.json").read_text())

    yield run
    server.shutdown()


def test_uploads_each_file_once_and_points_the_map_at_it(upload):
    done, ids = upload("audio/a.wav=a.wav", "audio/b.wav=b.wav")
    assert done.returncode == 0, done.stderr
    assert ids == {"audio/a.wav": "1001", "audio/b.wav": "1002", "images/x.png": "2"}
    meta, content = Roblox.uploads[0]
    assert content == b"RIFF-a" and meta["assetType"] == "Audio" and meta["displayName"] == "a"
    assert meta["creationContext"] == {"creator": {"userId": "9"}}

    done, ids = upload("audio/a.wav=a.wav", "audio/b.wav=b.wav")
    assert done.returncode == 0 and len(Roblox.uploads) == 2 and ids["audio/a.wav"] == "1001"


def test_a_refused_sound_keeps_the_old_id(upload):
    Roblox.verdict = {"a": "Rejected"}
    done, ids = upload("audio/a.wav=a.wav", "audio/b.wav=b.wav")
    assert done.returncode == 1 and "audio/a.wav" in done.stderr
    assert ids["audio/a.wav"] == "1" and ids["audio/b.wav"] == "1002"


def test_a_run_cut_off_while_waiting_does_not_upload_twice(upload):
    Roblox.drop_polls = True
    done, ids = upload("audio/a.wav=a.wav")
    assert done.returncode != 0 and ids["audio/a.wav"] == "1"
    Roblox.drop_polls = False
    done, ids = upload("audio/a.wav=a.wav")
    assert done.returncode == 0, done.stderr
    assert len(Roblox.uploads) == 1 and ids["audio/a.wav"] == "1001"

def test_every_sound_is_sent_before_waiting_on_any(upload):
    """Moderation takes minutes a sound, so they are reviewed side by side."""
    done, _ = upload("audio/a.wav=a.wav", "audio/b.wav=b.wav")
    assert done.returncode == 0, done.stderr
    assert Roblox.calls[:2] == ["send", "send"]
