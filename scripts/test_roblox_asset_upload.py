"""roblox_asset_upload.py against a local stand-in for Roblox's asset API."""
import json
import os
import re
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_name("roblox_asset_upload.py")
KEY = "fake-key-value"


class Roblox(BaseHTTPRequestHandler):
    uploads: list = []  # (request json, file bytes, filename, content type)
    calls: list = []
    verdict: dict = {}  # display name -> moderation state
    errors: dict = {}  # display name -> operation error
    drop_polls = False
    delay = 0.0  # seconds before answering a poll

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
        name, mime, content = re.search(
            rb'name="fileContent"; filename="([^"]+)"\r\nContent-Type: ([^\r]+)\r\n\r\n(.*?)\r\n--[^\r\n]+--', raw, re.S).groups()
        Roblox.uploads.append((meta, content, name.decode(), mime.decode()))
        Roblox.calls.append("send")
        self.reply({"path": f"operations/op{len(Roblox.uploads)}"})

    def do_GET(self):
        Roblox.calls.append("ask")
        time.sleep(Roblox.delay)
        if Roblox.drop_polls:
            return self.reply({"message": "not yet"}, 500)
        path = self.path.split("?")[0]
        if path.startswith("/assets/v1/assets/"):
            meta = Roblox.uploads[int(path.rsplit("/", 1)[1]) - 1001][0]
            return self.reply({"creationContext": meta["creationContext"],
                               "moderationResult": {"moderationState": Roblox.verdict.get(meta["displayName"], "Approved")}})
        number = int(re.search(r"(\d+)$", path)[1])
        meta = Roblox.uploads[number - 1][0]
        if path.startswith("/assets/v1/operations/image"):
            return self.reply({"done": True, "response": {"assetId": str(5000 + number)}})
        if meta["displayName"] in Roblox.errors:
            return self.reply({"done": True, "error": {"message": Roblox.errors[meta["displayName"]]}})
        out = {"done": True, "response": {"assetId": str(1000 + number), "moderationResult": {
            "moderationState": Roblox.verdict.get(meta["displayName"], "Approved")}}}
        if meta["assetType"] == "Decal":
            out["metadata"] = {"childOperations": [f"operations/image{number}"]}
        self.reply(out)

    def log_message(self, *args):
        pass


@pytest.fixture
def upload(tmp_path):
    server = ThreadingHTTPServer(("127.0.0.1", 0), Roblox)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    Roblox.uploads, Roblox.calls, Roblox.verdict, Roblox.errors, Roblox.drop_polls = [], [], {}, {}, False
    Roblox.delay = 0.0
    key = tmp_path / "key"
    key.write_text(KEY + "\n")
    env = dict(os.environ, ROBLOX_CLOUD_BASE=f"http://127.0.0.1:{server.server_port}",
               ROBLOX_CLOUD_KEY_FILE=str(key), ROBLOX_CLOUD_POLL="0")
    for name, data in {"a.wav": b"RIFF-a", "b.wav": b"RIFF-b", "c.mp3": b"ID3-c",
                       "icon.png": b"PNG-icon", "photo.JPG": b"JPG-photo"}.items():
        (tmp_path / name).write_bytes(data)
    (tmp_path / "map.json").write_text(json.dumps({"audio/a.wav": "1", "images/x.png": "2"}))

    def run(*pairs, creator=("--creator-user", "9")):
        done = subprocess.run([sys.executable, str(SCRIPT), "--universe", "5", *creator,
                               "--map", str(tmp_path / "map.json"), *pairs],
                              env=env, capture_output=True, text=True, timeout=60, cwd=tmp_path)
        assert KEY not in done.stdout + done.stderr
        return done, json.loads((tmp_path / "map.json").read_text())

    run.record = tmp_path / "map.json.uploads.json"
    yield run
    server.shutdown()


def test_uploads_each_file_once_and_points_the_map_at_it(upload):
    done, ids = upload("audio/a.wav=a.wav", "audio/b.wav=b.wav")
    assert done.returncode == 0, done.stderr
    assert ids == {"audio/a.wav": "1001", "audio/b.wav": "1002", "images/x.png": "2"}
    meta, content = Roblox.uploads[0][:2]
    assert content == b"RIFF-a" and meta["assetType"] == "Audio" and meta["displayName"] == "a"
    assert meta["creationContext"] == {"creator": {"userId": "9"}}

    done, ids = upload("audio/a.wav=a.wav", "audio/b.wav=b.wav")
    assert done.returncode == 0 and len(Roblox.uploads) == 2 and ids["audio/a.wav"] == "1001"


def test_images_go_up_as_decals_and_the_map_gets_the_image_id(upload):
    done, ids = upload("images/icon.png=icon.png", "images/photo.jpg=photo.JPG", "audio/c.mp3=c.mp3")
    assert done.returncode == 0, done.stderr
    assert ids["images/icon.png"] == "5001" and ids["images/photo.jpg"] == "5002" and ids["audio/c.mp3"] == "1003"
    assert [(u[0]["assetType"], u[2], u[3]) for u in Roblox.uploads] == [
        ("Decal", "icon.png", "image/png"), ("Decal", "photo.JPG", "image/jpeg"), ("Audio", "c.mp3", "audio/mpeg")]
    done, _ = upload("images/icon.png=icon.png")
    assert done.returncode == 0 and len(Roblox.uploads) == 3


def test_another_creator_uploads_again(upload):
    upload("audio/a.wav=a.wav")
    done, ids = upload("audio/a.wav=a.wav", creator=("--creator-group", "9"))
    assert done.returncode == 0, done.stderr
    assert len(Roblox.uploads) == 2 and ids["audio/a.wav"] == "1002"
    assert [r["creator"] for r in json.loads(upload.record.read_text()).values()] == [{"groupId": "9"}]


@pytest.mark.parametrize("creator,uploads", [(("--creator-user", "9"), 1), (("--creator-group", "4"), 2)])
def test_a_record_from_before_creators_asks_roblox_who_owns_it(upload, creator, uploads):
    upload("audio/a.wav=a.wav")
    record = json.loads(upload.record.read_text())
    for row in record.values():
        del row["creator"]
    upload.record.write_text(json.dumps(record))
    done, _ = upload("audio/a.wav=a.wav", creator=creator)
    assert done.returncode == 0, done.stderr
    assert len(Roblox.uploads) == uploads


@pytest.mark.parametrize("state", ["Rejected", "MODERATION_STATE_REJECTED"])
def test_a_refused_sound_keeps_the_old_id_and_is_not_sent_again(upload, state):
    Roblox.verdict = {"a": state, "b": "MODERATION_STATE_APPROVED"}
    done, ids = upload("audio/a.wav=a.wav", "audio/b.wav=b.wav")
    assert done.returncode == 1 and "refused by moderation" in done.stderr
    assert ids["audio/a.wav"] == "1" and ids["audio/b.wav"] == "1002"
    done, _ = upload("audio/a.wav=a.wav")
    assert done.returncode == 1 and len(Roblox.uploads) == 2


def test_a_failed_operation_is_tried_again_next_time(upload):
    Roblox.errors = {"a": "Internal server error"}
    done, ids = upload("audio/a.wav=a.wav", "audio/b.wav=b.wav")
    assert done.returncode == 1 and "upload failed" in done.stderr and "Internal server error" in done.stderr
    assert ids["audio/a.wav"] == "1" and ids["audio/b.wav"] == "1002"
    Roblox.errors = {}
    done, ids = upload("audio/a.wav=a.wav")
    assert done.returncode == 0, done.stderr
    assert len(Roblox.uploads) == 3 and ids["audio/a.wav"] == "1003"


def test_an_operation_refused_by_moderation_stays_refused(upload):
    Roblox.errors = {"a": "Asset failed moderation"}
    upload("audio/a.wav=a.wav")
    done, _ = upload("audio/a.wav=a.wav")
    assert done.returncode == 1 and len(Roblox.uploads) == 1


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


def test_two_runs_on_one_map_keep_each_others_ids(upload):
    Roblox.delay = 0.5
    results = []
    runs = [threading.Thread(target=lambda pair=pair: results.append(upload(pair))) for pair in
            ("audio/a.wav=a.wav", "audio/b.wav=b.wav")]
    for run in runs:
        run.start()
    for run in runs:
        run.join()
    assert [done.returncode for done, _ in results] == [0, 0]
    ids = json.loads(upload.record.with_name("map.json").read_text())
    assert {ids["audio/a.wav"], ids["audio/b.wav"]} == {"1001", "1002"}, ids
    assert len(json.loads(upload.record.read_text())) == 2  # neither upload is forgotten, so neither is sent again
