"""Tripo 3D Subscription + Blender 5.x Retopo Bridge for Open-Ro.

Streamlined Image-to-3D pipeline (zero local neural weights):
  1. 2D Concept Plate (isolated on pure #FFFFFF / transparent alpha)
  2. Tripo 3D Generation:
     - Default: `tripo_studio` via Open-Ro's embedded shared headless Camoufox profile
     - Optional: `tripo_api` via Tripo OpenAPI v3 (`https://openapi.tripo3d.ai/v3`)
     - Pre-generated: `--input-glb <path>`
  3. Headless Blender (`openro_mesh_retopo.py`) -> UV/PBR preservation,
     Roblox stud scaling & pivot, FileMesh v2.00 (.mesh), `.glb`, `.fbx`,
     and Studio QA turnaround PNGs.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = (
    SCRIPT_DIR.parent
    if (SCRIPT_DIR.parent / "assets" / "r6_reference").is_dir()
    else SCRIPT_DIR.parents[1]
)
RETOPO_SCRIPT = SCRIPT_DIR / "openro_mesh_retopo.py"
CAMOUFOX_HELPER = REPO_ROOT / "src" / "camoufox_browser.py"

TRIPO_V3_BASE = "https://openapi.tripo3d.ai/v3"
DEFAULT_TRIPO_MODEL = "v3.1-20260211"

KINDS = ("prop", "weapon", "accessory", "hair", "garment", "egg", "tree")
DEFAULT_MAX_TRIS: dict[str, int] = {
    "accessory": 3800,
    "hair": 3500,
    "garment": 6500,
    "weapon": 5200,
    "egg": 5500,
    "prop": 6000,
    "tree": 7500,
}


def _emit_trace(
    kind: str,
    title: str,
    detail: str,
    *,
    role: str = "world_artist",
    tool_name: str = "tripo-3d",
    status: str = "done",
    preview_image: str | None = None,
) -> None:
    payload: dict[str, Any] = {
        "kind": kind,
        "role": role,
        "title": title,
        "detail": detail,
        "toolName": tool_name,
        "status": status,
    }
    if preview_image:
        payload["previewImage"] = preview_image
    print(f"OPENRO_TRACE:{json.dumps(payload, separators=(',', ':'))}", flush=True)


def _extract_trailing_json(stdout: str) -> dict[str, Any]:
    """Extract the last valid top-level JSON object from stdout, tolerating trailing lines (e.g. `Blender quit`)."""
    decoder = json.JSONDecoder()
    best: dict[str, Any] | None = None
    best_with_status: dict[str, Any] | None = None
    for idx, ch in enumerate(stdout):
        if ch != "{":
            continue
        try:
            obj, _end = decoder.raw_decode(stdout, idx)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            best = obj
            if any(k in obj for k in ("ok", "craft_grade", "mesh", "triangle_count")):
                best_with_status = obj
    chosen = best_with_status if best_with_status is not None else best
    if chosen is not None:
        return chosen
    tail = stdout[-600:]
    raise RuntimeError(f"Expected JSON object on stdout, got:\n{tail}")


def _resolve_tripo_api_key() -> str | None:
    for env_name in ("OPENRO_TRIPO_API_KEY", "TRIPO_API_KEY"):
        val = os.environ.get(env_name, "").strip()
        if val:
            return val
    # Shared OpenRO secrets directory lookup (matches Rust SecretStore)
    candidates: list[Path] = []
    if os.environ.get("OPENRO_SECRETS_DIR", "").strip():
        candidates.append(Path(os.environ["OPENRO_SECRETS_DIR"].strip()) / "tripo_api_key")
    if os.environ.get("OPENRO_DATA_DIR", "").strip():
        candidates.append(Path(os.environ["OPENRO_DATA_DIR"].strip()) / "secrets" / "tripo_api_key")
    for p in candidates:
        try:
            if p.is_file():
                val = p.read_text(encoding="utf-8").strip()
                if val:
                    return val
        except OSError:
            pass
    return None


def _tripo_api_request(method: str, url: str, api_key: str, data: bytes | None = None, content_type: str | None = None) -> dict[str, Any]:
    headers = {"Authorization": f"Bearer {api_key}"}
    if content_type:
        headers["Content-Type"] = content_type
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        sanitized = body.replace(api_key, "••••")
        raise RuntimeError(f"Tripo OpenAPI HTTP {exc.code}: {sanitized[:300]}") from exc


def _tripo_api_generate_glb(
    image_path: Path,
    out_glb: Path,
    *,
    model: str = DEFAULT_TRIPO_MODEL,
    face_limit: int = 0,
    timeout_secs: int = 240,
) -> dict[str, Any]:
    api_key = _resolve_tripo_api_key()
    if not api_key:
        raise RuntimeError(
            "Tripo OpenAPI v3 selected, but no key found (configure in Settings or pass OPENRO_TRIPO_API_KEY)."
        )
    boundary = f"----openro{int(time.time() * 1000):x}"
    ext = image_path.suffix.lower()
    mime = "image/jpeg" if ext in (".jpg", ".jpeg") else ("image/webp" if ext == ".webp" else "image/png")
    img_bytes = image_path.read_bytes()
    mp_body = b"".join([
        f"--{boundary}\r\n".encode("utf-8"),
        f'Content-Disposition: form-data; name="file"; filename="{image_path.name}"\r\n'.encode("utf-8"),
        f"Content-Type: {mime}\r\n\r\n".encode("utf-8"),
        img_bytes,
        f"\r\n--{boundary}--\r\n".encode("utf-8"),
    ])
    up = _tripo_api_request(
        "POST",
        f"{TRIPO_V3_BASE}/files",
        api_key,
        data=mp_body,
        content_type=f"multipart/form-data; boundary={boundary}",
    )
    file_token = (up.get("data") or {}).get("file_token") or (up.get("data") or {}).get("image_token")
    if not file_token:
        raise RuntimeError(f"Tripo OpenAPI v3 upload returned no file_token: {up}")

    payload: dict[str, Any] = {
        "input": {"file_token": file_token},
        "model": model or DEFAULT_TRIPO_MODEL,
        "texture": True,
        "pbr": True,
        "texture_quality": "standard",
        "enable_image_autofix": False,
    }
    if face_limit > 0:
        payload["face_limit"] = int(face_limit)
    sub = _tripo_api_request(
        "POST",
        f"{TRIPO_V3_BASE}/generation/image-to-model",
        api_key,
        data=json.dumps(payload).encode("utf-8"),
        content_type="application/json",
    )
    task_id = (sub.get("data") or {}).get("task_id")
    if not task_id:
        raise RuntimeError(f"Tripo OpenAPI v3 task submission failed: {sub}")

    deadline = time.monotonic() + max(30, timeout_secs)
    model_url = None
    while time.monotonic() < deadline:
        poll = _tripo_api_request("GET", f"{TRIPO_V3_BASE}/tasks/{task_id}", api_key)
        data = poll.get("data") or {}
        status = str(data.get("status") or "").lower()
        if status == "success":
            out_obj = data.get("output") or {}
            model_url = out_obj.get("model_url") or out_obj.get("pbr_model") or out_obj.get("model")
            break
        if status in ("failed", "cancelled", "banned", "expired"):
            raise RuntimeError(f"Tripo task {task_id} {status}: {data.get('message', 'error')}")
        time.sleep(2.0)

    if not model_url:
        raise RuntimeError(f"Tripo task {task_id} did not return a GLB URL within {timeout_secs}s")

    out_glb.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(model_url, timeout=60) as dl:
        out_glb.write_bytes(dl.read())
    return {
        "ok": True,
        "provider": "tripo_api",
        "model": model,
        "task_id": task_id,
        "raw_glb": str(out_glb),
        "pbr_textured": True,
    }


def tripo_generate_glb(
    image_path: Path,
    out_glb: Path,
    *,
    provider: str = "tripo_studio",
    model: str = DEFAULT_TRIPO_MODEL,
    face_limit: int = 0,
    timeout_secs: int = 240,
) -> dict[str, Any]:
    """Generate a textured PBR GLB using Tripo Studio (shared Camoufox default) or Tripo OpenAPI v3."""
    prov = (provider or "tripo_studio").strip().lower().replace("-", "_")
    if prov in ("tripo_api",):
        return _tripo_api_generate_glb(
            image_path,
            out_glb,
            model=model,
            face_limit=face_limit,
            timeout_secs=timeout_secs,
        )
    if prov in ("tripo", "tripo_studio"):
        if not CAMOUFOX_HELPER.is_file():
            raise RuntimeError(f"Missing embedded shared Camoufox helper at {CAMOUFOX_HELPER}")
        camoufox_py = sys.executable
        for cand in (
            os.environ.get("OPENRO_CAMOUFOX_PYTHON", "").strip(),
            str(Path.home() / "Work" / "services" / "shared-browser" / ".venv" / "bin" / "python"),
        ):
            if cand and Path(cand).is_file():
                camoufox_py = cand
                break
        out_glb.parent.mkdir(parents=True, exist_ok=True)
        proc = subprocess.run(
            [
                camoufox_py,
                str(CAMOUFOX_HELPER),
                "tripo-generate",
                "--out",
                str(out_glb),
                "--image",
                str(image_path),
                "--timeout",
                str(timeout_secs),
            ],
            capture_output=True,
            text=True,
            timeout=timeout_secs + 45,
        )
        try:
            res = _extract_trailing_json(proc.stdout)
        except Exception as exc:
            raise RuntimeError(
                f"Tripo Studio (Camoufox) failed (exit {proc.returncode}): {proc.stderr[-600:]}"
            ) from exc
        if not res.get("ok") or not out_glb.is_file():
            raise RuntimeError(res.get("message") or res.get("error") or "Tripo Studio generation failed")
        res["pbr_textured"] = True
        res["raw_glb"] = str(out_glb)
        return res
    raise ValueError(
        f"Unsupported 3D provider '{provider}'. Local neural generators were removed; use 'tripo_studio' or 'tripo_api'."
    )


def check_availability(provider: str = "tripo_studio") -> dict[str, Any]:
    blender_bin = shutil.which("blender") or "/usr/bin/blender"
    blender_ok = Path(blender_bin).is_file()
    camoufox_ok = False
    if CAMOUFOX_HELPER.is_file():
        p = subprocess.run([sys.executable, str(CAMOUFOX_HELPER), "status"], capture_output=True, text=True)
        if p.returncode == 0:
            try:
                camoufox_ok = bool(_extract_trailing_json(p.stdout).get("camoufox_installed"))
            except Exception:
                camoufox_ok = False
    has_api_key = _resolve_tripo_api_key() is not None
    return {
        "available": blender_ok and (camoufox_ok or has_api_key),
        "default_provider": provider,
        "blender_ok": blender_ok,
        "camoufox_ok": camoufox_ok,
        "has_tripo_api_key": has_api_key,
        "local_image3d_removed": True,
    }


def forge_mesh_from_image(
    *,
    image_path: Path,
    name: str,
    kind: str,
    out_dir: Path,
    provider: str = "tripo_studio",
    model: str = DEFAULT_TRIPO_MODEL,
    input_glb: Path | None = None,
    max_tris: int | None = None,
    target_height_studs: float | None = None,
    attachment: str | None = None,
    flip_front: bool = False,
    skip_retopo: bool = False,
    skip_render: bool = False,
) -> dict[str, Any]:
    image_path = image_path.resolve()
    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    eff_max_tris = int(max_tris if max_tris is not None else DEFAULT_MAX_TRIS.get(kind, 5000))
    raw_glb = out_dir / f"{name}_tripo_raw.glb"

    if input_glb is not None:
        src_glb = input_glb.resolve()
        if not src_glb.is_file():
            raise FileNotFoundError(f"Pre-generated GLB not found: {src_glb}")
        shutil.copy2(src_glb, raw_glb)
        infer_info: dict[str, Any] = {"provider": "external_glb", "pbr_textured": True, "raw_glb": str(raw_glb)}
    else:
        _emit_trace("tool_call", f"Tripo 3D ({provider}): {name}", f"Generating {kind} GLB from {image_path.name}", status="running")
        infer_info = tripo_generate_glb(
            image_path,
            raw_glb,
            provider=provider,
            model=model,
            face_limit=eff_max_tris,
        )

    if skip_retopo:
        payload = {"ok": True, "name": name, "kind": kind, **infer_info}
        (out_dir / f"{name}_manifest.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return payload

    blender_args = [
        "blender",
        "--background",
        "--python-exit-code",
        "1",
        "--python",
        str(RETOPO_SCRIPT),
        "--",
        "--input-glb",
        str(raw_glb),
        "--concept-png",
        str(image_path),
        "--name",
        name,
        "--kind",
        kind,
        "--out-dir",
        str(out_dir),
        "--max-tris",
        str(eff_max_tris),
    ]
    if infer_info.get("pbr_textured"):
        blender_args.append("--preserve-pbr")
    if target_height_studs is not None:
        blender_args.extend(["--target-height-studs", str(target_height_studs)])
    if attachment:
        blender_args.extend(["--attachment", attachment])
    if flip_front:
        blender_args.append("--flip-front")
    if skip_render:
        blender_args.append("--skip-render")

    bproc = subprocess.run(blender_args, capture_output=True, text=True, timeout=600)
    if bproc.returncode != 0:
        raise RuntimeError(
            f"openro_mesh_retopo.py failed (exit {bproc.returncode}):\n{bproc.stderr[-1200:]}\n{bproc.stdout[-800:]}"
        )
    retopo_info = _extract_trailing_json(bproc.stdout)

    manifest = {
        "ok": True,
        "name": name,
        "kind": kind,
        "source_image": str(image_path),
        "raw_glb": str(raw_glb),
        **infer_info,
        **retopo_info,
    }
    (out_dir / f"{name}_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Tripo 3D Subscription + Blender Retopo Bridge")
    parser.add_argument("--check", action="store_true", help="Check Tripo + Blender availability and exit")
    parser.add_argument("--provider", default="tripo_studio", choices=("tripo_studio", "tripo_api"))
    parser.add_argument("--model", default=DEFAULT_TRIPO_MODEL)
    parser.add_argument("--image", help="Path to 2D concept image")
    parser.add_argument("--input-glb", type=Path, default=None, help="Skip Tripo fetch and retopo an existing GLB")
    parser.add_argument("--name", help="Output asset slug")
    parser.add_argument("--kind", default="prop", choices=KINDS)
    parser.add_argument("--out-dir", help="Output directory")
    parser.add_argument("--max-tris", type=int, default=None)
    parser.add_argument("--target-height-studs", type=float, default=None)
    parser.add_argument("--attachment", default=None)
    parser.add_argument("--flip-front", action="store_true")
    parser.add_argument("--skip-retopo", action="store_true")
    parser.add_argument("--skip-render", action="store_true")
    args = parser.parse_args(argv)

    if args.check:
        res = check_availability(provider=args.provider)
        print(json.dumps(res, indent=2))
        return 0 if res["available"] else 1

    if not args.image or not args.name or not args.out_dir:
        parser.error("--image, --name, and --out-dir are required unless --check is set")

    res = forge_mesh_from_image(
        image_path=Path(args.image),
        name=args.name,
        kind=args.kind,
        out_dir=Path(args.out_dir),
        provider=args.provider,
        model=args.model,
        input_glb=args.input_glb,
        max_tris=args.max_tris,
        target_height_studs=args.target_height_studs,
        attachment=args.attachment,
        flip_front=args.flip_front,
        skip_retopo=args.skip_retopo,
        skip_render=args.skip_render,
    )
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
