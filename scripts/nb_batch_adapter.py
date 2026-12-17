#!/usr/bin/env python3
"""Unified ChatGPT ImageGen + Nano Banana 3 Batch Queue Adapter.

Promotes imagegen-adapter/nb_batch.sh and tools/nb_lane.py into a clean,
machine-agnostic adapter with manifest tracking for every Open-Ro game:

  - Primary route (ADR-0001 / 02-art-pipeline.md): ChatGPT ImageGen (`chatgpt-imagegen`)
  - Fallback / high-throughput batch route: Gemini Agent / Nano Banana 3 (`nb_batch.sh`)
    sent as ONE chunked batch jobs file (`jobs-<name>.json`), never serial single calls.
  - Neutral reference staging (`ref1.jpg`, ...) + blocked/franchise term prompt guard
  - Stop rules (downgrade, login, quota, 3-failure streak -> NEEDS-FALLBACK.txt / hotswap)
  - Incremental manifest tracking at `<project_root>/.openro/nb-batch-manifest.json`

Usage:
  python3 scripts/nb_batch_adapter.py enqueue --project-root DIR --lane cards --name wave1 --jobs-json in.json [--json]
  python3 scripts/nb_batch_adapter.py run --project-root DIR --jobs jobs.json [--route auto|nano-banana|chatgpt] [--json]
  python3 scripts/nb_batch_adapter.py run-queue --project-root DIR --queue-dir DIR [--route nano-banana] [--json]
  python3 scripts/nb_batch_adapter.py status --project-root DIR [--queue-dir DIR] [--json]
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any

from PIL import Image

ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,80}$")
DEFAULT_CHUNK = 16
DEFAULT_MAX_REFS = 10
SLOW_SECONDS = 180.0
FORBIDDEN_INPUT_FRAGMENTS = ("/art/ip-pack/", "/art/safe-set/originals/", "/art/safe-set/likeness/")
MANIFEST_REL = Path(".openro") / "nb-batch-manifest.json"
HOTSWAP_REL = Path(".openro") / "art_hotswap_manifest.json"
NB_SKILL_REL = Path(".agents") / "skills" / "gemini-image-gen" / "nb_batch.sh"
CHATGPT_SKILL_REL = Path(".agents") / "skills" / "chatgpt-image-gen" / "chatgpt-imagegen"


def _utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().lower()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(65536):
            h.update(chunk)
    return h.hexdigest().lower()


def _write_json_atomic(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, indent=2) + "\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


# ---------------------------------------------------------------------------
# CLI discovery (env -> PATH -> ~/.agents/skills/...)
# ---------------------------------------------------------------------------

def resolve_nb_batch_cli(explicit: Path | None = None) -> Path | None:
    if explicit is not None:
        return explicit if explicit.is_file() else None
    env_val = os.environ.get("NB_BATCH_SH") or os.environ.get("OPENRO_NB_BATCH")
    if env_val:
        p = Path(env_val).expanduser()
        return p if p.is_file() else None
    found = shutil.which("nb_batch.sh")
    if found:
        return Path(found)
    home_cand = Path.home() / NB_SKILL_REL
    return home_cand if home_cand.is_file() else None


def resolve_chatgpt_cli(explicit: Path | None = None) -> Path | None:
    if explicit is not None:
        return explicit if explicit.is_file() else None
    env_val = os.environ.get("CHATGPT_IMAGEGEN")
    if env_val:
        p = Path(env_val).expanduser()
        return p if p.is_file() else None
    found = shutil.which("chatgpt-imagegen")
    if found:
        return Path(found)
    home_cand = Path.home() / CHATGPT_SKILL_REL
    return home_cand if home_cand.is_file() else None


def check_pause_file(pause_file: Path | None = None) -> Path | None:
    cand = pause_file or (Path(os.environ["NB_PAUSE_FILE"]).expanduser() if os.environ.get("NB_PAUSE_FILE") else None)
    if cand and cand.exists():
        return cand
    return None


# ---------------------------------------------------------------------------
# Prompt guard & neutral reference staging (promoted from tools/nb_lane.py)
# ---------------------------------------------------------------------------

def load_blocked_terms(terms_file: Path | None) -> list[str]:
    if not terms_file or not terms_file.is_file():
        return []
    return [
        line.strip().lower()
        for line in terms_file.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    ]


def check_prompt_terms(prompt: str, blocked_terms: list[str] | tuple[str, ...]) -> None:
    """Fail closed if prompt contains any blocked whole word/phrase."""
    if not blocked_terms:
        return
    normalized = " " + re.sub(r"[^a-z0-9]+", " ", prompt.lower()).strip() + " "
    hits = [term for term in blocked_terms if f" {term.lower()} " in normalized]
    if hits:
        raise ValueError(f"blocked terms in prompt, not sent: {hits}")


def stage_refs(
    refs: list[Path],
    stage_root: Path,
    *,
    forbidden_fragments: tuple[str, ...] = FORBIDDEN_INPUT_FRAGMENTS,
    max_side: int = 2700,
) -> tuple[Path, list[Path]]:
    """Copy references to neutral filenames (ref1.jpg, ref2.jpg...) before upload."""
    for ref in refs:
        resolved_str = str(Path(ref).resolve()).replace("\\", "/")
        if any(frag in resolved_str for frag in forbidden_fragments):
            raise ValueError(f"refusing to send forbidden input path: {ref}")
        if not Path(ref).is_file():
            raise ValueError(f"missing reference file: {ref}")
    folder = stage_root / uuid.uuid4().hex[:12]
    folder.mkdir(parents=True, exist_ok=True)
    staged: list[Path] = []
    for idx, ref in enumerate(refs, 1):
        with Image.open(ref) as im:
            rgb = im.convert("RGB")
            rgb.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
            dest = folder / f"ref{idx}.jpg"
            rgb.save(dest, "JPEG", quality=93)
        staged.append(dest)
    return folder, staged


# ---------------------------------------------------------------------------
# Jobs schema, chunk planner & output validation (promoted from nb_batch.py)
# ---------------------------------------------------------------------------

def normalize_job(raw: dict[str, Any], default_dir: Path, source: str | None = None) -> dict[str, Any]:
    jid = str(raw.get("id", "")).strip()
    if not ID_RE.match(jid):
        raise ValueError(f"invalid job id {jid!r}")
    prompt = " ".join(str(raw.get("prompt", "")).split())
    if not prompt:
        raise ValueError(f"job {jid} has an empty prompt")
    kind = str(raw.get("kind") or "image").lower()
    if kind not in ("image", "video", "gif"):
        raise ValueError(f"job {jid}: kind must be image, video or gif, got {kind!r}")
    ext = {"image": ".png", "video": ".mp4", "gif": ".gif"}[kind]
    out_raw = raw.get("out") or str(default_dir / f"{jid}{ext}")
    out_path = Path(str(out_raw)).expanduser()
    if not out_path.is_absolute():
        out_path = (default_dir / out_path).resolve()
    else:
        out_path = out_path.resolve()
    if out_path.suffix.lower() != ext:
        raise ValueError(f"job {jid}: {kind} output must end with {ext} (got {out_path})")
    secs = int(raw.get("seconds") or 6) if kind == "video" else 0
    if kind == "video" and not 2 <= secs <= 10:
        raise ValueError(f"job {jid}: video seconds must be 2..10, got {secs}")
    refs = [str(Path(str(p)).expanduser().resolve()) for p in (raw.get("refs") or [])]
    return {
        "id": jid,
        "kind": kind,
        "seconds": secs,
        "prompt": prompt,
        "refs": refs,
        "out": str(out_path),
        "transparent": bool(raw.get("transparent")),
        "aspect": str(raw.get("aspect") or ""),
        "source": source,
    }


def load_jobs_file(path: Path, default_dir: Path | None = None) -> list[dict[str, Any]]:
    p = Path(path).resolve()
    data = json.loads(p.read_text(encoding="utf-8"))
    items = data["jobs"] if isinstance(data, dict) else data
    if not isinstance(items, list):
        raise ValueError(f"{p}: jobs must be a list or {{'jobs': [...]}}")
    jobs: list[dict[str, Any]] = []
    seen: set[str] = set()
    base = (default_dir or p.parent).resolve()
    for item in items:
        job = normalize_job(item, base, str(p))
        if job["id"] in seen:
            raise ValueError(f"{p}: duplicate job id {job['id']!r}")
        seen.add(job["id"])
        jobs.append(job)
    return jobs


def valid_output(job: dict[str, Any]) -> bool:
    p = Path(job["out"])
    if not p.is_file() or p.stat().st_size < 2000:
        return False
    kind = job.get("kind", "image")
    if kind == "video":
        ffprobe = shutil.which("ffprobe")
        if not ffprobe:
            return p.stat().st_size > 2000
        try:
            res = subprocess.run(
                [ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_name", "-of", "csv=p=0", str(p)],
                capture_output=True, text=True, timeout=20,
            )
            return res.returncode == 0 and bool(res.stdout.strip())
        except Exception:
            return False
    try:
        with Image.open(p) as im:
            im.verify()
        if kind == "gif":
            with Image.open(p) as im2:
                return im2.format == "GIF" and getattr(im2, "n_frames", 1) > 1
        return True
    except Exception:
        return False


def plan_chunks(
    jobs: list[dict[str, Any]],
    *,
    chunk: int = DEFAULT_CHUNK,
    max_refs: int = DEFAULT_MAX_REFS,
    mode: str = "zip",
    max_chars: int = 14000,
) -> list[list[dict[str, Any]]]:
    """Chunk jobs by upload cap (16 images or 1 video/gif), distinct refs, and inline size."""
    chunks: list[list[dict[str, Any]]] = []
    cur: list[dict[str, Any]] = []
    refs: set[str] = set()
    chars = 0
    for job in jobs:
        jrefs = set(job["refs"])
        r2 = refs | jrefs
        c2 = chars + len(job["prompt"]) + 120
        limit = chunk if job["kind"] == "image" else 1
        mixed = bool(cur) and ((cur[0]["kind"] == "image") != (job["kind"] == "image"))
        full = len(cur) >= limit
        if cur and (full or mixed or len(r2) > max_refs or (mode == "inline" and c2 > max_chars)):
            chunks.append(cur)
            cur, refs, chars = [], set(), 0
            r2 = jrefs
            c2 = len(job["prompt"]) + 120
        cur.append(job)
        refs = r2
        chars = c2
    if cur:
        chunks.append(cur)
    return chunks


def enqueue_jobs(
    queue_dir: Path,
    lane: str,
    name: str,
    jobs: list[dict[str, Any]],
    *,
    blocked_terms: list[str] | tuple[str, ...] = (),
) -> Path:
    """Validate, guard prompts, and write queue/<lane>/jobs-<name>.json."""
    if not ID_RE.match(lane) or not ID_RE.match(name):
        raise ValueError(f"invalid lane {lane!r} or batch name {name!r}")
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    lane_dir = (Path(queue_dir) / lane).resolve()
    for raw in jobs:
        job = normalize_job(raw, lane_dir)
        check_prompt_terms(job["prompt"], blocked_terms)
        if job["id"] in seen:
            raise ValueError(f"duplicate job id {job['id']!r}")
        seen.add(job["id"])
        normalized.append(job)
    dest = lane_dir / f"jobs-{name}.json"
    _write_json_atomic(dest, normalized)
    return dest


# ---------------------------------------------------------------------------
# Verdict classification, stop notices & manifest tracking
# ---------------------------------------------------------------------------

def _parse_last_json(text: str) -> dict[str, Any]:
    for line in reversed([ln.strip() for ln in text.splitlines()]):
        if line.startswith("{") and line.endswith("}"):
            try:
                data = json.loads(line)
                if isinstance(data, dict):
                    return data
            except ValueError:
                continue
    return {}


def classify_nb_exit(rc: int, info: dict[str, Any], out_path: Path, *, require_nb_label: bool = False) -> str:
    if rc == 0:
        if not out_path.is_file():
            return "failed"
        model = str(info.get("model") or info.get("model_self_reported") or "")
        if require_nb_label and "nano banana" not in model.lower():
            return "unverified-model"
        return "ok"
    if rc == 9:
        return "downgrade"
    if rc == 6:
        return "quota"
    if rc == 2:
        return "login"
    if rc == 8:
        return "offline"
    if rc in (5, 124):
        return "timeout"
    if rc == 3:
        return "usage"
    if rc == 4:
        err = str(info.get("error") or "")
        hints = " ".join(str(h) for h in (info.get("hints") or []))
        if re.search(r"refus|can't|cannot|unable|won't|policy|not allowed|sorry", err + " " + hints, re.I):
            return "no-image"
        return "failed"
    return "failed"


def classify_chatgpt_exit(rc: int, info: dict[str, Any], out_path: Path) -> str:
    if rc == 0 and out_path.is_file():
        return "ok"
    if rc == 9:
        return "angle_review"
    if rc == 6:
        return "quota"
    if rc == 2:
        return "login"
    if rc == 7:
        return "refused"
    if rc in (5, 124):
        return "timeout"
    if rc == 8:
        return "driver"
    if rc == 4:
        return "ui_drift"
    if rc == 3:
        return "usage"
    return "failed"


def load_manifest(project_root: Path) -> dict[str, Any]:
    path = project_root / MANIFEST_REL
    if not path.is_file():
        return {"schema": 1, "updated_at": _utc_now(), "entries": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("schema", 1)
            data.setdefault("entries", {})
            return data
    except (OSError, json.JSONDecodeError):
        pass
    return {"schema": 1, "updated_at": _utc_now(), "entries": {}}


def _rel_or_abs(path: Path, root: Path) -> str:
    rp = path.resolve()
    rr = root.resolve()
    return rp.relative_to(rr).as_posix() if rp.is_relative_to(rr) else str(rp)


def record_manifest_entry(
    project_root: Path,
    job: dict[str, Any],
    *,
    route: str,
    status: str,
    model: str | None = None,
    seconds: float | None = None,
    error: str = "",
) -> dict[str, Any]:
    manifest = load_manifest(project_root)
    out_path = Path(job["out"])
    sha = _sha256_file(out_path) if out_path.is_file() else None
    size = None
    if out_path.is_file() and job["kind"] in ("image", "gif"):
        try:
            with Image.open(out_path) as im:
                size = list(im.size)
        except Exception:
            pass
    entry = {
        "id": job["id"],
        "kind": job["kind"],
        "route": route,
        "status": status,
        "out": _rel_or_abs(out_path, project_root),
        "sha256": sha,
        "prompt_sha256": _sha256_bytes(job["prompt"].encode("utf-8")),
        "refs": [_rel_or_abs(Path(r), project_root) for r in job["refs"]],
        "model": model,
        "size": size,
        "seconds": seconds,
        "error": error[:200] if error else "",
        "updated_at": _utc_now(),
    }
    manifest["entries"][job["id"]] = entry
    manifest["updated_at"] = _utc_now()
    _write_json_atomic(project_root / MANIFEST_REL, manifest)
    return entry


def write_hotswap_manifest(project_root: Path, pending_jobs: list[dict[str, Any]], reason: str) -> Path:
    path = project_root / HOTSWAP_REL
    payload = {
        "schema": 1,
        "updated_at": _utc_now(),
        "reason": reason,
        "pending_jobs": [
            {
                "id": j["id"],
                "kind": j["kind"],
                "out": _rel_or_abs(Path(j["out"]), project_root),
                "prompt_sha256": _sha256_bytes(j["prompt"].encode("utf-8")),
            }
            for j in pending_jobs
        ],
    }
    _write_json_atomic(path, payload)
    return path


def write_stop_notice(folder: Path, stop_code: str, detail: str, remaining_ids: list[str]) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    note = f"{_utc_now()} stopped ({stop_code}): {detail}\n"
    target = folder / ("NEEDS-FALLBACK.txt" if stop_code == "fallback" else "STOPPED.txt")
    target.write_text(note + "\n".join(remaining_ids) + "\n", encoding="utf-8")
    return target


# ---------------------------------------------------------------------------
# Execution engine (ChatGPT ImageGen + Nano Banana 3 batch queue)
# ---------------------------------------------------------------------------

def _run_chatgpt_job(
    job: dict[str, Any],
    *,
    chatgpt_cli: Path,
    stage_root: Path,
    dry_run: bool = False,
    timeout: int = 360,
) -> tuple[str, dict[str, Any]]:
    """Run one image job through chatgpt-imagegen with neutral staged refs."""
    if job["kind"] != "image":
        return "unsupported", {"error": f"chatgpt-imagegen handles images only, not {job['kind']}"}
    out_path = Path(job["out"])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if dry_run:
        return "dry_run", {"model": "chatgpt-imagegen", "dry_run": True}

    folder, staged = stage_refs([Path(r) for r in job["refs"]], stage_root)
    try:
        cmd = [sys.executable, str(chatgpt_cli), job["prompt"], "--submit-method", "keyboard-button", "-o", str(out_path), "--json"]
        if staged:
            cmd += ["--mode", "edit"]
            for s in staged:
                cmd += ["--ref-image", str(s)]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        info = _parse_last_json((proc.stdout or "") + "\n" + (proc.stderr or ""))
        verdict = classify_chatgpt_exit(proc.returncode, info, out_path)
        if verdict != "ok" and "error" not in info:
            info["error"] = (proc.stderr or proc.stdout or f"exit {proc.returncode}")[-200:]
        return verdict, info
    except subprocess.TimeoutExpired:
        return "timeout", {"error": f"chatgpt-imagegen timed out after {timeout}s"}
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _run_nb_batch_file(
    jobs: list[dict[str, Any]],
    *,
    nb_cli: Path,
    work_dir: Path,
    stage_root: Path,
    chunk: int = DEFAULT_CHUNK,
    mode: str = "auto",
    force: bool = False,
    dry_run: bool = False,
    timeout: int = 2400,
) -> dict[str, Any]:
    """Run a batch of jobs through nb_batch.sh as ONE upload batch with neutral staged refs."""
    work_dir.mkdir(parents=True, exist_ok=True)
    stage_folders: list[Path] = []
    staged_jobs: list[dict[str, Any]] = []
    try:
        for j in jobs:
            folder, staged = stage_refs([Path(r) for r in j["refs"]], stage_root)
            stage_folders.append(folder)
            staged_jobs.append({**j, "refs": [str(p) for p in staged]})
        batch_file = work_dir / f"jobs-adapter-{uuid.uuid4().hex[:8]}.json"
        _write_json_atomic(batch_file, staged_jobs)
        cmd = [str(nb_cli), "--jobs", str(batch_file), "--chunk", str(chunk), "--mode", mode, "--json"]
        if force:
            cmd.append("--force")
        if dry_run:
            cmd.append("--dry-run")
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return {"ok": False, "exit": 5, "error": f"nb_batch timed out after {timeout}s", "results": {}}
        combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
        summary = _parse_last_json(combined)
        res_file = batch_file.parent / ("results-" + batch_file.stem[len("jobs-"):] + ".json")
        per_job: dict[str, dict[str, Any]] = {}
        if res_file.is_file():
            try:
                for row in json.loads(res_file.read_text(encoding="utf-8")).get("jobs", []):
                    per_job[row["id"]] = row
            except (OSError, json.JSONDecodeError):
                pass
        return {
            "ok": proc.returncode == 0,
            "exit": proc.returncode,
            "summary": summary,
            "results": per_job,
            "raw_tail": combined[-300:],
        }
    finally:
        for folder in stage_folders:
            shutil.rmtree(folder, ignore_errors=True)


def run_batch(
    project_root: Path,
    jobs: list[dict[str, Any]],
    *,
    route: str = "auto",
    blocked_terms: list[str] | tuple[str, ...] = (),
    chatgpt_cli: Path | None = None,
    nb_cli: Path | None = None,
    pause_file: Path | None = None,
    chunk: int = DEFAULT_CHUNK,
    mode: str = "auto",
    force: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Execute batch generation with ChatGPT-first -> Nano Banana 3 fallback & manifest tracking."""
    root = Path(project_root).expanduser().resolve()
    if check_pause_file(pause_file) is not None:
        return {"ok": False, "stopped": "paused", "error": "NB_PAUSE_FILE is active", "completed": [], "failed": [j["id"] for j in jobs]}

    for j in jobs:
        check_prompt_terms(j["prompt"], blocked_terms)

    pending = [j for j in jobs if force or not valid_output(j)]
    skipped = [j["id"] for j in jobs if j not in pending]
    if not pending:
        return {"ok": True, "route": route, "skipped": skipped, "completed": [], "failed": [], "staged_hotswap": []}

    stage_root = root / ".openro" / "nb-stage"
    work_dir = root / ".openro" / "nb-work"
    completed: list[str] = []
    failed: list[dict[str, Any]] = []
    staged_hotswap: list[str] = []
    remaining_for_nb: list[dict[str, Any]] = []
    stop_code: str | None = None
    stop_detail = ""

    cg_cli = resolve_chatgpt_cli(chatgpt_cli)
    nb_exe = resolve_nb_batch_cli(nb_cli)

    # Phase 1: ChatGPT ImageGen first when route is auto or chatgpt
    if route in ("auto", "chatgpt"):
        if cg_cli is None:
            if route == "chatgpt":
                write_hotswap_manifest(root, pending, "chatgpt-imagegen CLI not found")
                for j in pending:
                    record_manifest_entry(root, j, route="chatgpt-imagegen", status="staged_hotswap", error="chatgpt-imagegen CLI missing")
                return {"ok": False, "stopped": "hotswap", "completed": [], "failed": [], "staged_hotswap": [j["id"] for j in pending]}
            remaining_for_nb = list(pending)
        else:
            quota_out = False
            for idx, job in enumerate(pending):
                if quota_out or job["kind"] != "image":
                    remaining_for_nb.append(job)
                    continue
                verdict, info = _run_chatgpt_job(job, chatgpt_cli=cg_cli, stage_root=stage_root, dry_run=dry_run)
                if verdict in ("ok", "dry_run"):
                    completed.append(job["id"])
                    if not dry_run:
                        record_manifest_entry(root, job, route="chatgpt-imagegen", status="ok", model=info.get("model", "chatgpt-imagegen"), seconds=info.get("seconds_total"))
                elif verdict in ("quota", "login", "driver"):
                    quota_out = True
                    remaining_for_nb.extend(pending[idx:])
                    if route == "chatgpt":
                        reason = f"chatgpt-imagegen {verdict}: {info.get('error', '')}"
                        write_hotswap_manifest(root, remaining_for_nb, reason)
                        for rj in remaining_for_nb:
                            staged_hotswap.append(rj["id"])
                            record_manifest_entry(root, rj, route="chatgpt-imagegen", status="staged_hotswap", error=reason)
                    break
                else:
                    if route == "auto":
                        remaining_for_nb.append(job)
                    else:
                        err = str(info.get("error") or verdict)
                        failed.append({"id": job["id"], "error": err})
                        record_manifest_entry(root, job, route="chatgpt-imagegen", status="failed", error=err)
    else:
        remaining_for_nb = list(pending)

    # Phase 2: Nano Banana 3 single batch upload for remaining jobs (route auto or nano-banana)
    if remaining_for_nb and route in ("auto", "nano-banana"):
        if nb_exe is None:
            reason = "nb_batch.sh CLI not found; staged to hotswap manifest"
            write_hotswap_manifest(root, remaining_for_nb, reason)
            for j in remaining_for_nb:
                staged_hotswap.append(j["id"])
                record_manifest_entry(root, j, route="nano-banana-3", status="staged_hotswap", error=reason)
            stop_code, stop_detail = "fallback", reason
        else:
            nb_res = _run_nb_batch_file(
                remaining_for_nb,
                nb_cli=nb_exe,
                work_dir=work_dir,
                stage_root=stage_root,
                chunk=chunk,
                mode=mode,
                force=force,
                dry_run=dry_run,
            )
            rc = int(nb_res["exit"])
            per_job = nb_res.get("results") or {}
            summary = nb_res.get("summary") or {}
            if dry_run and rc == 0:
                completed.extend(j["id"] for j in remaining_for_nb)
            else:
                if rc in (2, 6, 8, 9):
                    stop_code = {2: "login", 6: "quota", 8: "offline", 9: "downgrade"}[rc]
                    stop_detail = str(summary.get("error") or nb_res.get("raw_tail") or stop_code)
                    write_stop_notice(work_dir, stop_code, stop_detail, [j["id"] for j in remaining_for_nb])
                for j in remaining_for_nb:
                    row = per_job.get(j["id"], {})
                    out_p = Path(j["out"])
                    if row.get("ok") and valid_output(j):
                        completed.append(j["id"])
                        record_manifest_entry(
                            root, j, route="nano-banana-3", status="ok",
                            model=row.get("model") or "nano-banana-3",
                            seconds=row.get("seconds"),
                        )
                    else:
                        err = str(row.get("error") or summary.get("error") or f"nb_batch exit {rc}")
                        verdict = classify_nb_exit(rc, row or summary, out_p)
                        failed.append({"id": j["id"], "error": f"{verdict}: {err}"})
                        record_manifest_entry(root, j, route="nano-banana-3", status="failed", error=err)

    return {
        "ok": not failed and not staged_hotswap and stop_code is None,
        "route": route,
        "skipped": skipped,
        "completed": completed,
        "failed": failed,
        "staged_hotswap": staged_hotswap,
        "stopped": stop_code,
        "stop_detail": stop_detail,
        "manifest": str(root / MANIFEST_REL),
    }


def collect_queue(queue_dir: Path) -> tuple[list[dict[str, Any]], dict[str, list[dict[str, Any]]], list[dict[str, str]]]:
    """Scan queue/<lane>/jobs-*.json for pending jobs."""
    q = Path(queue_dir)
    files = sorted(q.glob("*/jobs-*.json")) if q.is_dir() else []
    pending: list[dict[str, Any]] = []
    per_file: dict[str, list[dict[str, Any]]] = {}
    errors: list[dict[str, str]] = []
    for f in files:
        try:
            jobs = load_jobs_file(f)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            errors.append({"file": str(f), "error": str(exc)[:200]})
            continue
        per_file[str(f)] = jobs
        for j in jobs:
            if not valid_output(j):
                pending.append(j)
    return pending, per_file, errors


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_enq = sub.add_parser("enqueue", help="validate and enqueue jobs into queue/<lane>/jobs-<name>.json")
    p_enq.add_argument("--project-root", type=Path, required=True)
    p_enq.add_argument("--lane", required=True)
    p_enq.add_argument("--name", required=True)
    p_enq.add_argument("--jobs-json", type=Path, required=True)
    p_enq.add_argument("--queue-dir", type=Path)
    p_enq.add_argument("--terms-file", type=Path)
    p_enq.add_argument("--json", action="store_true")

    p_run = sub.add_parser("run", help="run a jobs file via ChatGPT-first or Nano Banana 3 batch")
    p_run.add_argument("--project-root", type=Path, required=True)
    p_run.add_argument("--jobs", type=Path, required=True)
    p_run.add_argument("--route", choices=("auto", "nano-banana", "chatgpt"), default="auto")
    p_run.add_argument("--chunk", type=int, default=DEFAULT_CHUNK)
    p_run.add_argument("--mode", choices=("auto", "zip", "inline"), default="auto")
    p_run.add_argument("--terms-file", type=Path)
    p_run.add_argument("--force", action="store_true")
    p_run.add_argument("--dry-run", action="store_true")
    p_run.add_argument("--json", action="store_true")

    p_rq = sub.add_parser("run-queue", help="run all pending jobs in queue/<lane>/jobs-*.json")
    p_rq.add_argument("--project-root", type=Path, required=True)
    p_rq.add_argument("--queue-dir", type=Path, required=True)
    p_rq.add_argument("--route", choices=("auto", "nano-banana", "chatgpt"), default="nano-banana")
    p_rq.add_argument("--chunk", type=int, default=DEFAULT_CHUNK)
    p_rq.add_argument("--mode", choices=("auto", "zip", "inline"), default="auto")
    p_rq.add_argument("--limit-jobs", type=int, default=0)
    p_rq.add_argument("--terms-file", type=Path)
    p_rq.add_argument("--force", action="store_true")
    p_rq.add_argument("--dry-run", action="store_true")
    p_rq.add_argument("--json", action="store_true")

    p_st = sub.add_parser("status", help="inspect manifest and queue status")
    p_st.add_argument("--project-root", type=Path, required=True)
    p_st.add_argument("--queue-dir", type=Path)
    p_st.add_argument("--json", action="store_true")

    args = ap.parse_args(argv)
    if args.cmd == "enqueue":
        qdir = args.queue_dir or (args.project_root / ".openro" / "nb-queue")
        raw = json.loads(args.jobs_json.read_text(encoding="utf-8"))
        items = raw["jobs"] if isinstance(raw, dict) else raw
        terms = load_blocked_terms(args.terms_file)
        dest = enqueue_jobs(qdir, args.lane, args.name, items, blocked_terms=terms)
        payload = {"ok": True, "jobs_file": str(dest), "count": len(items)}
        print(json.dumps(payload, indent=2) if args.json else f"enqueued {len(items)} jobs to {dest}")
        return 0

    if args.cmd == "run":
        jobs = load_jobs_file(args.jobs, args.project_root)
        terms = load_blocked_terms(args.terms_file)
        res = run_batch(
            args.project_root,
            jobs,
            route=args.route,
            blocked_terms=terms,
            chunk=args.chunk,
            mode=args.mode,
            force=args.force,
            dry_run=args.dry_run,
        )
        print(json.dumps(res, indent=2) if args.json else f"ok={res['ok']} completed={len(res['completed'])} failed={len(res['failed'])}")
        return 0 if res["ok"] else 1

    if args.cmd == "run-queue":
        pending, per_file, errors = collect_queue(args.queue_dir)
        if args.force:
            pending = [j for jobs in per_file.values() for j in jobs]
        if args.limit_jobs > 0:
            pending = pending[:args.limit_jobs]
        terms = load_blocked_terms(args.terms_file)
        res = run_batch(
            args.project_root,
            pending,
            route=args.route,
            blocked_terms=terms,
            chunk=args.chunk,
            mode=args.mode,
            force=args.force,
            dry_run=args.dry_run,
        )
        res["bad_files"] = errors
        print(json.dumps(res, indent=2) if args.json else f"ok={res['ok']} completed={len(res['completed'])} failed={len(res['failed'])}")
        return 0 if res["ok"] and not errors else 1

    if args.cmd == "status":
        manifest = load_manifest(args.project_root)
        entries = manifest.get("entries", {})
        counts = {"ok": 0, "failed": 0, "staged_hotswap": 0}
        for row in entries.values():
            st = row.get("status")
            if st in counts:
                counts[st] += 1
        q_info: dict[str, Any] = {}
        if args.queue_dir:
            pending, per_file, errors = collect_queue(args.queue_dir)
            q_info = {"files": len(per_file), "pending": len(pending), "bad_files": len(errors)}
        payload = {"ok": True, "manifest": str(args.project_root / MANIFEST_REL), "counts": counts, "queue": q_info}
        print(json.dumps(payload, indent=2) if args.json else f"manifest counts={counts} queue={q_info}")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
