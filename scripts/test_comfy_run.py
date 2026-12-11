"""comfy_run against a stand-in ComfyUI server (no GPU, no model)."""
import io
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comfy_run  # noqa: E402

SEEN = {}


def _png():
    b = io.BytesIO()
    Image.new("RGB", (8, 8), (255, 0, 0)).save(b, "PNG")
    return b.getvalue()


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, obj, ctype="application/json"):
        body = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        data = self.rfile.read(int(self.headers["Content-Length"]))
        if self.path == "/upload/image":
            SEEN["upload"] = b"start.png" in data
            self._send({"name": "start.png", "subfolder": "", "type": "input"})
        elif self.path == "/prompt":
            SEEN["prompt"] = json.loads(data)["prompt"]
            self._send({"prompt_id": "p1", "number": 1, "node_errors": {}})

    def do_GET(self):
        if self.path.startswith("/history/"):
            self._send({"p1": {"status": {"status_str": "success", "completed": True},
                               "outputs": {"9": {"images": [{"filename": f"f_{i}.png", "subfolder": "", "type": "output"}
                                                            for i in range(3)]}}}})
        elif self.path.startswith("/view"):
            self._send(_png(), "image/png")


def test_run_fills_uploads_and_collects_frames(tmp_path):
    srv = HTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    start = tmp_path / "start.png"
    start.write_bytes(_png())
    wf = {"3": {"class_type": "KSampler", "inputs": {"seed": "{{SEED}}", "steps": 4}},
          "5": {"class_type": "LoadImage", "inputs": {"image": "{{START_IMAGE}}"}},
          "6": {"class_type": "CLIPTextEncode", "inputs": {"text": "{{PROMPT}}, pixel art"}}}
    meta = comfy_run.run(f"http://127.0.0.1:{srv.server_port}", wf,
                         {"SEED": "7", "START_IMAGE": str(start), "PROMPT": "goblin idle"}, tmp_path / "out", poll=0.01)
    srv.shutdown()
    assert SEEN["upload"]
    p = SEEN["prompt"]
    assert p["3"]["inputs"]["seed"] == 7
    assert p["5"]["inputs"]["image"] == "start.png"
    assert p["6"]["inputs"]["text"] == "goblin idle, pixel art"
    assert meta["frames"] == 3 and len(list((tmp_path / "out").glob("*.png"))) == 3


def test_unfilled_placeholder_stops_the_run():
    import pytest
    with pytest.raises(SystemExit):
        comfy_run.fill({"a": "{{MISSING}}"}, {"SEED": 1})
