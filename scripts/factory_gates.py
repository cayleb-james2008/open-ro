#!/usr/bin/env python3
"""Factory gate planning, execution, input fingerprinting and freshness.

Extracted from scripts/factory.py (ADR-0003 Phase 2, ticket O3) with zero
behaviour drift: subprocess timeout/tree-kill handling, Rojo $path and
gate-script SHA-256 input fingerprinting, JSON summary truncation,
checksummed evidence, quick-vs-full preservation, and loudness-only
readiness classification live here behind an explicit root/home-injected
interface. Strictly acyclic: this module never imports factory.py.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import studio_seat
import validate_pack

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_HOME = Path(os.environ.get("FACTORY_HOME", "~/Work/scratch/factory")).expanduser()
GATE_TIMEOUT = 300
# proposed(claude, 2026-12-15): loudness is fixed by re-uploading audio, so it must not stop build and playtesting.
QUALITY_ONLY = {"audio_suite"}
INPUT_DIRS = ("src", "tests", "tools", "scripts", "assets", "game/src", "game/tests", "art/audio", "audio",
              "Packages", "ServerPackages", ".openro/art-reviews")
CACHE_TYPES = {".pyc", ".log", ".bak", ".orig", ".swp", ".tmp"}



def kill_tree(pid: int) -> None:
    """End a child and everything it started: a check's shell alone would leave its work running."""
    for p in list(studio_seat.tree(pid)):
        try:
            os.kill(p, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass


def git_info(repo: Path) -> dict:
    info = {"repo": False, "head": None, "dirty": None}
    if not (repo / ".git").exists():
        return info
    info["repo"] = True
    head = subprocess.run(["git", "-C", str(repo), "rev-parse", "--short", "HEAD"],
                          capture_output=True, text=True)
    if head.returncode == 0:
        info["head"] = head.stdout.strip()
    status = subprocess.run(["git", "-C", str(repo), "status", "--porcelain"],
                            capture_output=True, text=True)
    if status.returncode == 0:
        info["dirty"] = len([line for line in status.stdout.splitlines() if line.strip()])
    return info


def run_command(argv: list[str], cwd: Path, timeout: int = GATE_TIMEOUT) -> dict:
    start = time.monotonic()
    tried = [sys.executable if i == 0 and part == "python3" else part for i, part in enumerate(argv)]
    try:
        with subprocess.Popen(tried, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                              errors="replace", stdin=subprocess.DEVNULL) as proc:
            try:
                out, err = proc.communicate(timeout=timeout)
            except BaseException:
                kill_tree(proc.pid)
                raise
        return {
            "exit_code": proc.returncode,
            "stdout": out or "",
            "stderr": err or "",
            "seconds": round(time.monotonic() - start, 2),
            "timeout": False,
        }
    except subprocess.TimeoutExpired:
        return {
            "exit_code": None,
            "stdout": "",
            "stderr": f"timed out after {timeout}s",
            "seconds": round(time.monotonic() - start, 2),
            "timeout": True,
        }
    except OSError as error:
        return {
            "exit_code": None,
            "stdout": "",
            "stderr": str(error),
            "seconds": round(time.monotonic() - start, 2),
            "timeout": False,
        }


def parse_json_output(text: str) -> dict | None:
    stripped = text.strip()
    if not stripped:
        return None
    try:
        data = json.loads(stripped)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start >= 0 and end > start:
        try:
            data = json.loads(stripped[start:end + 1])
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            return None
    return None


def summarize_gate_output(data: dict | None, stdout: str, stderr: str) -> tuple[dict | None, str | None]:
    """Compact, bounded summary of a gate's JSON (when it printed one) and a tail for failures."""
    summary: dict | None = None
    if data is not None:
        summary = {}
        for key in ("ok", "score", "grade", "min_score", "error_count", "warning_count",
                    "asset_count", "uploaded_count", "total_files", "passing_files",
                    "checked", "passed", "failed", "loudness_only"):
            if key in data and not isinstance(data[key], (list, dict)):
                summary[key] = data[key]
        for key in ("errors", "warnings", "problems"):
            value = data.get(key)
            if isinstance(value, list):
                label = "problem_samples" if key == "problems" else f"{key[:-1]}_samples"
                summary[label] = [str(v)[:240] for v in value[:5]]
        pending = data.get("pending")
        if isinstance(pending, list):
            summary["pending_count"] = len(pending)
        if isinstance(data.get("categories"), dict):
            summary["categories"] = data["categories"]
        if isinstance(data.get("codebase"), dict):
            slop = {}
            code = data["codebase"]
            for key in ("files_scanned", "test_files_scanned", "code_lines"):
                if key in code:
                    slop[key] = code[key]
            for key, value in code.items():
                if isinstance(value, dict) and "count" in value:
                    slop[key] = value["count"]
            summary["codebase"] = slop
        if isinstance(data.get("verification"), dict):
            verification = data["verification"]
            summary["has_tests"] = verification.get("has_tests")
            summary["has_feature_map"] = verification.get("has_feature_map")
        if isinstance(data.get("layers"), list):
            summary["layers"] = {layer.get("id"): f"{layer.get('earned')}/{layer.get('max')}"
                                 for layer in data["layers"] if isinstance(layer, dict)}
        if isinstance(data.get("missing_test_classes"), list):
            summary["missing_test_classes"] = data["missing_test_classes"][:12]
    combined = ((stderr or "") + ("\n" + stdout if stdout else "")).strip()
    tail = combined[-900:] if combined else None
    return summary, tail


def expand_command(command: list[str], *, root: Path, repo_dir: Path | None, game: str | None) -> list[str]:
    out = []
    for part in command:
        value = str(part)
        if repo_dir is not None:
            value = value.replace("{game_dir}", str(repo_dir))
        if game:
            value = value.replace("{game}", game)
        value = value.replace("{root}", str(root))
        out.append(value)
    return out


def source_id(repo: Path, game: dict, manifest: dict, *, root: Path = ROOT) -> str:
    """Identify the actual local build inputs, including edits in non-git projects."""
    h = hashlib.sha256(json.dumps([str(repo.resolve()), game, manifest["gates"]], sort_keys=True).encode())

    def add(label: str, path: Path) -> None:
        h.update(label.encode() + b"\0")
        if path.is_symlink():
            raise ValueError(f"input symlink not supported: {label}")
        with path.open("rb") as stream:
            digest = hashlib.sha256()
            for block in iter(lambda: stream.read(1 << 20), b""):
                digest.update(block)
            h.update(digest.digest())

    def add_tree(folder: Path) -> None:
        # Rojo builds .txt, .csv and more, so every file counts except caches and hidden files.
        for path in sorted(folder.rglob("*")):
            parts = path.relative_to(folder).parts
            if (path.is_file() and path.suffix.lower() not in CACHE_TYPES
                    and not any(p.startswith(".") or p == "__pycache__" for p in parts)):
                add(os.path.relpath(path, repo), path)

    for directory in INPUT_DIRS:
        folder = repo / directory
        if folder.is_symlink():
            raise ValueError(f"input symlink not supported: {directory}")
        if folder.is_dir():
            add_tree(folder)
    covered = [(repo / d).resolve() for d in INPUT_DIRS]
    for target in project_paths(repo):
        if not any(target == d or target.is_relative_to(d) for d in covered):
            if target.is_dir():
                add_tree(target)
            elif target.is_file():
                add(os.path.relpath(target, repo), target)
    for pattern in ("*.project.json", "assets.lock*.json", "asset_map*.json", "wally.lock", "*.toml",
                    "bar_contract.json", ".openro/art-manifest.json", "docs/feature-map.md", "features/README.md"):
        for path in sorted(repo.glob(pattern)):
            add(str(path.relative_to(repo)), path)
    for name in ("asset_lock", "asset_map"):
        if game.get(name):
            path = Path(game[name]).expanduser()
            if not path.is_absolute():
                path = repo / path
            if path.is_file():
                add(name, path)
    for name in game.get("build_inputs", []):
        add(name, repo / Path(name).expanduser())
    for gate in manifest["gates"]:
        if gate["scope"] == "game":
            for arg in gate["command"]:
                if re.fullmatch(r"scripts/[\w.-]+\.py", arg) and (root / arg).is_file():
                    add(arg, root / arg)
    return h.hexdigest()


def project_paths(repo: Path):
    """Every $path the game's Rojo project files build from."""
    for project in sorted(repo.glob("*.project.json")):
        try:
            nodes = [validate_pack._load_json_strict(project).get("tree")]
        except (OSError, ValueError, AttributeError):
            continue
        while nodes:
            node = nodes.pop()
            if isinstance(node, dict):
                path = node.get("$path")
                path = path.get("optional") if isinstance(path, dict) else path
                if isinstance(path, str):
                    yield (project.parent / path).resolve()
                nodes.extend(value for value in node.values() if isinstance(value, dict))


def gate_plan(manifest: dict, scope: str, key: str, repo: Path | None, game: dict, *, root: Path = ROOT, stage: str | None = None) -> list:
    stage_gates: set[str] | None = None
    if stage:
        row = next((s for s in manifest.get("stages", []) if s.get("id") == stage), None)
        if row is None:
            raise ValueError(f"unknown stage {stage!r}")
        stage_gates = set(row.get("gates", []))
    plan = []
    for gate in manifest["gates"]:
        if gate["scope"] != scope:
            continue
        if stage_gates is not None and gate["id"] not in stage_gates:
            continue
        args = expand_command(gate["command"], root=root, repo_dir=repo, game=key)
        applies = True
        if repo is not None:
            when = gate.get("when", [])
            if gate["id"] == "release_parity":
                lock = repo / Path(game.get("asset_lock", "assets.lock.json")).expanduser()
                args = [str(lock) if part == "{asset_lock}" else part for part in args]
                if game.get("asset_map"):
                    args.extend(["--mapping", str(repo / Path(game["asset_map"]).expanduser()), "--strict"])
                # A configured lock is required even when the file is missing.
                applies = bool(game.get("asset_lock") or game.get("asset_map") or lock.exists())
                for field in ("placeId", "universeId"):
                    if game.get(field):
                        args.extend(["--" + field, str(game[field])])
            else:
                applies = not when or any((repo / path).exists() for path in when)
        plan.append((gate, args if applies else None))
    return plan


def execute_gate(job, cwd: Path = ROOT, timeout: int = GATE_TIMEOUT) -> dict:
    gate, argv = job
    entry = {"id": gate["id"], "title": gate.get("title", gate["id"]), "blocking": gate["blocking"],
             "status": "skip", "exit_code": None, "seconds": 0.0, "summary": None, "tail": None}
    if not argv:
        entry["note"] = "no matching input"
        return entry
    result = run_command(argv, cwd, timeout)
    entry.update(exit_code=result["exit_code"], seconds=result["seconds"])
    data = parse_json_output(result["stdout"]) if "--json" in argv else None
    summary, tail = summarize_gate_output(data, result["stdout"], result["stderr"])
    entry["summary"] = summary
    ok = result["exit_code"] == 0
    if "--json" in argv:
        if not data or data.get("ok") is not True:
            ok = False
            tail = tail if result["exit_code"] else "expected a JSON report with ok=true"
        if summary:
            samples = summary.get("error_samples") or summary.get("problem_samples")
            if samples:
                tail = "\n".join(samples)
            if summary.get("missing_test_classes") and not ok and not samples:
                tail = "Missing: " + ", ".join(summary["missing_test_classes"])
    entry["status"] = "pass" if ok else "fail"
    if not ok:
        entry["tail"] = tail or f"exit {result['exit_code']}"
    return entry


def agrees_with_full(full: dict | None, quick: dict) -> bool:
    """A quick run over the same inputs, where every gate it ran came out as it did in the full run."""
    if (quick["full"] or not full or full.get("full") is not True or full.get("checksum") != checksum(full)
            or full.get("source_sha256") != quick["source_sha256"]):
        return False
    seen = {row.get("id"): row.get("status") for row in full.get("gates", [])}
    return all(seen.get(row["id"]) == row["status"] for row in quick["gates"])


def _atomic_write(path: Path, text: str) -> None:
    """Standalone fallback writer so this module runs without factory.py."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)



def run_gate_set(manifest: dict, *, scope: str, key: str, repo_dir: Path | None,
                 full_checks: list[str] | None = None, write: bool = True, game: dict | None = None,
                 root: Path = ROOT, home: Path | None = None, write_fn=None, stage: str | None = None) -> dict:
    start = time.monotonic()
    game = game or {}
    plan = gate_plan(manifest, scope, key, repo_dir, game, root=root, stage=stage)
    before = source_id(repo_dir, game, manifest, root=root) if repo_dir else None
    info = git_info(repo_dir) if repo_dir else None
    # Only the read-only audits can overlap. Game checks share build files.
    with ThreadPoolExecutor(max_workers=3) as pool:
        entries = list(pool.map(lambda job: execute_gate(job, cwd=root), plan))
    for i, command in enumerate(full_checks or [], 1):
        job = ({"id": f"game_check_{i}", "title": command[:120], "blocking": True}, ["sh", "-c", command])
        entries.append(execute_gate(job, repo_dir, 1800))
    if repo_dir and (before != source_id(repo_dir, game, manifest, root=root) or info["head"] != git_info(repo_dir)["head"]):
        entries.append({"id": "inputs", "blocking": True, "status": "fail", "seconds": 0,
                        "tail": "game inputs changed during checks; run again"})
    now = dt.datetime.now().astimezone()
    report = {
        "schema": 2, "kind": scope, "game": key if scope == "game" else None,
        "dir": str(repo_dir) if repo_dir else None, "at": now.isoformat(), "git": info,
        "source_sha256": before, "full": bool(full_checks),
        "seconds": round(time.monotonic() - start, 2), "gates": entries,
        "ok": (any(e["blocking"] and e["status"] == "pass" for e in entries)
               and not any(e["status"] == "fail" and e["blocking"] for e in entries)),
        "totals": {s: sum(e["status"] == s for e in entries) for s in ("pass", "fail", "skip")},
    }
    base = DEFAULT_HOME if home is None else home
    writer = _atomic_write if write_fn is None else write_fn
    if write:
        folder = base / "gates" / key
        path = folder / f"{now:%Y%m%d-%H%M%S-%f}-{os.getpid()}.json"
        report["evidence"] = str(path)
        report["checksum"] = checksum(report)
        text = json.dumps(report, indent=2) + "\n"
        writer(path, text)
        if not agrees_with_full(read_latest_gate(key, home=base), report):  # else `next` would ask for --full again
            writer(folder / "latest.json", text)
    return report


def print_gate_report(report: dict) -> None:
    label = report.get("game") or "pack"
    print(f"factory gate: {label} -> {'PASS' if report['ok'] else 'FAIL'} "
          f"({report['totals']['pass']} pass, {report['totals']['fail']} fail, {report['totals']['skip']} skip)")
    for entry in report["gates"]:
        mark = {"pass": "PASS", "fail": "FAIL", "skip": "SKIP"}[entry["status"]]
        summary = entry.get("summary") or {}
        detail = ""
        if entry["status"] == "fail" and entry.get("tail"):
            detail = " :: " + entry["tail"].splitlines()[0][:200]
        elif summary:
            bits = []
            for key in ("ok", "score", "grade", "error_count", "warning_count", "asset_count",
                        "total_files", "passing_files"):
                if key in summary:
                    bits.append(f"{key}={summary[key]}")
            if "codebase" in summary:
                code = summary["codebase"]
                bits.append("slop=" + ",".join(
                    f"{k}:{v}" for k, v in code.items()
                    if k not in ("files_scanned", "test_files_scanned", "code_lines") and v
                ))
            detail = " :: " + " ".join(bits)
        print(f"  [{mark}] {entry['id']} (blocking={str(entry['blocking']).lower()}, {entry['seconds']}s){detail}")
    if report.get("evidence"):
        print(f"  evidence: {report['evidence']}")


def checksum(report: dict) -> str:
    """Catches a truncated or hand-edited report. Not tamper-proofing: whoever can edit it can recompute it."""
    body = {k: v for k, v in report.items() if k != "checksum"}
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


def read_latest_gate(key: str, *, home: Path | None = None) -> dict | None:
    base = DEFAULT_HOME if home is None else home
    path = base / "gates" / key / "latest.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (ValueError, OSError):
        return None


def gate_status(manifest: dict, key: str, game: dict, report: dict | None, *, root: Path = ROOT) -> dict | None:
    if report is None:
        return None
    repo = Path(str(game.get("dir", ""))).expanduser()
    full = report.get("full") is True
    plan = gate_plan(manifest, "game", key, repo, game, root=root)
    expected = [(g["id"], g["blocking"], bool(args)) for g, args in plan]
    if full:
        expected += [(f"game_check_{i}", True, True) for i, _ in enumerate(game.get("checks", []), 1)]
    entries = report.get("gates")
    invalid = (report.get("checksum") != checksum(report)
               or report.get("schema") != 2 or report.get("game") != key or report.get("kind") != "game"
               or not expected or not isinstance(entries, list) or len(entries) != len(expected))
    failed, notes, loud_only = [], [], []
    if not invalid:
        for (name, blocking, applies), row in zip(expected, entries):
            if (not isinstance(row, dict) or row.get("id") != name or row.get("blocking") is not blocking
                    or (not applies and row.get("status") != "skip")):
                invalid = True
                break
            if applies and blocking and (row.get("status") != "pass" or row.get("exit_code") != 0):
                failed.append(name)
                summary = row.get("summary") if isinstance(row.get("summary"), dict) else {}
                note = str(row.get("tail") or name)[:300]
                if name in QUALITY_ONLY and {"total_files", "passing_files"} <= summary.keys():
                    note = (f"{summary['total_files'] - summary['passing_files']} of {summary['total_files']} sounds "
                            f"are too loud, too quiet or clip, e.g. {note.splitlines()[0]}")
                notes.append(note)
                loud_only.append(name in QUALITY_ONLY and summary.get("loudness_only") is True)
    try:
        invalid |= (not repo.is_dir() or report.get("source_sha256") != source_id(repo, game, manifest, root=root))
    except (ValueError, OSError):
        invalid = True
    return {"at": report.get("at"), "ok": not invalid and report.get("ok") is True and not failed,
            "stale": invalid, "full": full, "failed": failed, "details": notes,
            "quality_only": bool(failed) and all(loud_only),
            "evidence": report.get("evidence")}


def gate_text(gate: dict | None) -> str:
    if gate is None:
        return "never run"
    state = "stale" if gate["stale"] else "PASS" if gate["ok"] else "FAIL"
    return (state + (" full" if gate.get("full") else "") + f" at {gate.get('at')}"
            + (f" failing: {', '.join(gate['failed'])}" if gate.get("failed") else ""))
