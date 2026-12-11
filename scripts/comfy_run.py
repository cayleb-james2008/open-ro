#!/usr/bin/env python3
"""Run a saved ComfyUI workflow on the local ComfyUI server and collect its PNG frames.

  python3 scripts/comfy_run.py workflows/comfy/wan22_flf2v_pixel.api.json \
      --set START_IMAGE=out/prep/start_frame.png --set END_IMAGE=out/prep/start_frame.png \
      --set PROMPT="pixel art goblin idle, breathing, ears twitch" --set SEED=7 --set LENGTH=33 \
      -o out/clip_seed7

The workflow is ComfyUI's API-format export (Workflow > Export (API)) with placeholders
written as string values: "{{START_IMAGE}}", "{{END_IMAGE}}", "{{PROMPT}}", "{{NEGATIVE}}",
"{{SEED}}", "{{LENGTH}}", "{{WIDTH}}", "{{HEIGHT}}" (any NAME works). A value that is
exactly "{{NAME}}" becomes a number when the --set value is a number. An *_IMAGE or
*_VIDEO value is a local file: it is uploaded to ComfyUI first and the placeholder becomes
its name (LoadVideo reads it from input/ like LoadImage does).
End the workflow in SaveImage so every frame comes back as a PNG (no video file needed);
a SaveGLB output (Hunyuan3D shape) comes back as its .glb the same way.
Standard library only; talks to http://127.0.0.1:8188 unless --server says otherwise.
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import sys
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path


def _req(url: str, data: bytes | None = None, headers: dict | None = None, timeout: float = 60):
    r = urllib.request.Request(url, data=data, headers=headers or {})
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        return resp.read()


def upload_image(server: str, path: Path) -> str:
    boundary = uuid.uuid4().hex
    ctype = mimetypes.guess_type(path.name)[0] or "image/png"
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{path.name}\"\r\n"
            f"Content-Type: {ctype}\r\n\r\n").encode() + path.read_bytes() + \
        f"\r\n--{boundary}\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\ntrue\r\n--{boundary}--\r\n".encode()
    out = json.loads(_req(f"{server}/upload/image", body, {"Content-Type": f"multipart/form-data; boundary={boundary}"}))
    return out["name"] if not out.get("subfolder") else f"{out['subfolder']}/{out['name']}"


def fill(node, values: dict):
    if isinstance(node, dict):
        return {k: fill(v, values) for k, v in node.items()}
    if isinstance(node, list):
        return [fill(v, values) for v in node]
    if isinstance(node, str) and "{{" in node:
        for name, val in values.items():
            tag = "{{" + name + "}}"
            if node == tag:
                return val
            node = node.replace(tag, str(val))
        if "{{" in node:
            raise SystemExit(f"placeholder left unfilled: {node}")
    return node


def _typed(v: str):
    try:
        return int(v)
    except ValueError:
        try:
            return float(v)
        except ValueError:
            return v


def run(server: str, workflow: dict, sets: dict[str, str], out: Path, timeout: float = 3600, poll: float = 2.0) -> dict:
    values = {}
    for k, v in sets.items():
        # ComfyUI's /upload/image takes any file into input/, so control videos go the same way
        values[k] = upload_image(server, Path(v)) if k.endswith(("_IMAGE", "_VIDEO")) else _typed(v)
    prompt = fill(workflow, values)
    client = uuid.uuid4().hex
    res = json.loads(_req(f"{server}/prompt", json.dumps({"prompt": prompt, "client_id": client}).encode(),
                          {"Content-Type": "application/json"}))
    if res.get("node_errors"):
        raise SystemExit(f"ComfyUI refused the workflow: {json.dumps(res['node_errors'])[:800]}")
    pid = res["prompt_id"]
    start = time.time()
    while True:
        hist = json.loads(_req(f"{server}/history/{pid}"))
        if pid in hist:
            entry = hist[pid]
            status = entry.get("status", {})
            if status.get("status_str") == "error":
                raise SystemExit(f"ComfyUI run failed: {json.dumps(status.get('messages', []))[:800]}")
            if status.get("completed", True):
                break
        if time.time() - start > timeout:
            raise SystemExit("ComfyUI run timed out")
        time.sleep(poll)
    out.mkdir(parents=True, exist_ok=True)
    saved = []
    for node_id, outputs in sorted(entry.get("outputs", {}).items()):
        # images, plus any other saved file (SaveGLB reports its mesh under its own key)
        files = [f for v in outputs.values() if isinstance(v, list) for f in v
                 if isinstance(f, dict) and f.get("filename")]
        for img in files:
            q = urllib.parse.urlencode({"filename": img["filename"], "subfolder": img.get("subfolder", ""),
                                        "type": img.get("type", "output")})
            dest = out / f"{len(saved):05d}_{img['filename']}"
            dest.write_bytes(_req(f"{server}/view?{q}"))
            saved.append(dest.name)
    meta = {"promptId": pid, "seconds": round(time.time() - start, 1), "frames": len(saved),
            "values": {k: (str(v)) for k, v in values.items()}}
    (out / "run.json").write_text(json.dumps(meta, indent=1))
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("workflow")
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--server", default="http://127.0.0.1:8188")
    ap.add_argument("--timeout", type=float, default=3600)
    a = ap.parse_args(argv)
    sets = dict(s.split("=", 1) for s in a.set)
    wf = json.loads(Path(a.workflow).read_text())
    print(json.dumps(run(a.server.rstrip("/"), wf, sets, Path(a.out), a.timeout)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
