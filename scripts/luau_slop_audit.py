#!/usr/bin/env python3
"""Read-only Trust Pyramid anti-slop and Studio-mock audit for Roblox/Luau repos.

Detects high-signal Roblox/Luau quality and verification blind spots using only
the Python standard library:
  1. Codebase hygiene  - >1,000-line non-test files, RunService:IsStudio() mocks,
                         legacy wait() / tiny task.wait() / wait clusters,
                         workaround comments, duplicate entry scripts/remote handlers
  2. Static analysis   - detected Luau/Roblox checks and --!nocheck /
                         luacheck: ignore / :: any type bypasses
  3. Verification      - tests and user-POV game feature maps
                         (features/README.md or docs/feature-map.md)

Usage:
  python3 scripts/luau_slop_audit.py [PATH] [--json] [--max-lines N]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

SKIP_DIRS = {
    ".git",
    "node_modules",
    "target",
    "dist",
    "build",
    "__pycache__",
    ".venv",
    "venv",
    "vendor",
    "_archive",
    "archive",
    "scratch",
    "coverage",
    "Packages",
    "ServerPackages",
    "DevPackages",
    "roblox_packages",
    "luau_packages",
    "lune_packages",
}

LUAU_EXTS = {".luau", ".lua"}
TEST_DIRS = {"tests", "test", "spec", "specs", "__tests__"}
OVERSIZED_FILE_LINES = 1000
MAX_FILE_BYTES = 1024 * 1024
MAX_SAMPLES = 12
TINY_WAIT_SECONDS = 0.1
WAIT_CLUSTER_COUNT = 3
WAIT_CLUSTER_WINDOW = 20

SENSITIVE_NAME_RE = re.compile(
    r"^(?:.*(?:secret|credential|wallet).*|id_(?:rsa|ed25519).*)$",
    re.I,
)
SENSITIVE_EXTS = {".pem", ".key", ".p12", ".pfx", ".jks", ".kdbx"}

STUDIO_MOCK_RE = re.compile(r"[:.]IsStudio\s*\(\s*\)")
LEGACY_WAIT_RE = re.compile(r"(?<![.\w:])wait\s*\(")
TASK_WAIT_CALL_RE = re.compile(r"\btask\.wait\s*\(([^)]*)\)")
NUMERIC_LITERAL_RE = re.compile(r"^(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")
ANY_CAST_RE = re.compile(r"::\s*any\b")
TYPE_BYPASS_COMMENT_RE = re.compile(r"(?:--!nocheck\b|luacheck:\s*ignore\b)", re.I)
WORKAROUND_RE = re.compile(
    r"\b(?:workaround|quick[- ]fix|hack|temporary\s+fix|temp\s+fix|do\s+not\s+remove|don't\s+remove|fixme)\b",
    re.I,
)
LONG_BRACKET_START_RE = re.compile(r"\[(=*)\[")
ON_SERVER_EVENT_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_.]*(?:\[[\"'][^\"']+[\"']\])?)\s*\.\s*OnServerEvent\s*:\s*Connect\b")
ON_SERVER_INVOKE_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_.]*(?:\[[\"'][^\"']+[\"']\])?)\s*\.\s*OnServerInvoke\s*=")
# Roblox Studio-beta APIs (Dec 2026) that do not work in live servers yet:
# ParticleEmitter2D (UI Particles beta, Nov 19 2026) and the ParticleEmitter
# Detail / Warp / Alpha Erosion beta (Dec 4 2026). Live players see the plain
# particle, so the base particle has to look finished without them.
BETA_PARTICLE_PROPS = (
    "DetailEnabled|DetailContent|DetailScrollSpeedX|DetailScrollSpeedY|DetailRotSpeed|"
    "WarpEnabled|WarpContent|BaseWarpStrength|DetailWarpStrength|WarpScrollSpeedX|WarpScrollSpeedY|"
    "WarpRotSpeed|AlphaErosion"
)
# Checked on code with strings blanked and comments removed.
BETA_PROP_RE = re.compile(
    rf"\.\s*(?:{BETA_PARTICLE_PROPS})\b"
    rf"|(?<!local )(?<![\w.])(?:{BETA_PARTICLE_PROPS})\s*=(?!=)"
    r"|\bParticleEmitter2D\b"
)
# The class name used as a string, e.g. Instance.new("ParticleEmitter2D") or IsA("ParticleEmitter2D").
BETA_CLASS_STRING_RE = re.compile(r"[\"'`]ParticleEmitter2D[\"'`]")
BETA_HIT_STRIP = " .=\"'`"
GENERIC_REMOTE_VARS = {
    "remote",
    "event",
    "ev",
    "rf",
    "re",
    "fn",
    "func",
    "handler",
    "signal",
    "item",
    "obj",
    "v",
}


def is_sensitive_name(name: str) -> bool:
    """Deny-by-default for hidden dotfiles/dotdirs and secret/key/wallet names."""
    if name.startswith("."):
        return True
    low = name.lower()
    if any(low.endswith(ext) for ext in SENSITIVE_EXTS):
        return True
    return bool(SENSITIVE_NAME_RE.match(name))


def _scrub_home(text: str) -> str:
    home = str(Path.home())
    out = text.replace(home, "~") if home else text
    return re.sub(r"/(?:home|Users)/[A-Za-z0-9_.-]+", "~", out)


def _no_symlink_components(path: Path, root: Path) -> bool:
    try:
        rel = path.relative_to(root)
    except ValueError:
        return False
    cur = root
    for part in rel.parts:
        cur = cur / part
        try:
            if cur.is_symlink():
                return False
        except OSError:
            return False
    try:
        return path.resolve().is_relative_to(root)
    except OSError:
        return False


def _is_local_file(path: Path, root: Path) -> bool:
    if not _no_symlink_components(path, root):
        return False
    try:
        return path.is_file()
    except OSError:
        return False


def _read_local_text(path: Path, root: Path) -> str | None:
    if not _is_local_file(path, root):
        return None
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            return None
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def _iter_files(root: Path):
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        base = Path(dirpath)
        kept = []
        for d in sorted(dirnames):
            if d in SKIP_DIRS or is_sensitive_name(d):
                continue
            cand = base / d
            if cand.is_symlink() or not _no_symlink_components(cand, root):
                continue
            kept.append(d)
        dirnames[:] = kept
        for fname in sorted(filenames):
            if is_sensitive_name(fname):
                continue
            p = base / fname
            if p.is_symlink() or not _no_symlink_components(p, root):
                continue
            yield p


def _is_test_luau(rel: Path) -> bool:
    parts = [part.lower() for part in rel.parts[:-1]]
    if any(part in TEST_DIRS for part in parts):
        return True
    low = rel.name.lower()
    return (
        low.startswith("test_")
        or low.endswith("_test.luau")
        or low.endswith("_test.lua")
        or ".test." in low
        or ".spec." in low
    )


def _is_ambient_type_file(path: Path) -> bool:
    low = path.name.lower()
    return low.endswith(".d.luau") or low.endswith(".d.lua")


def _is_feature_map(rel_posix: str) -> bool:
    return (
        rel_posix == "features/README.md"
        or rel_posix.endswith("/features/README.md")
        or rel_posix == "docs/feature-map.md"
        or rel_posix.endswith("/docs/feature-map.md")
    )


def _detect_static_checks(root: Path) -> list[str]:
    checks: set[str] = set()
    if _is_local_file(root / ".luaurc", root):
        checks.add("luaurc")
    if _is_local_file(root / "selene.toml", root):
        checks.add("selene")
    if _is_local_file(root / "stylua.toml", root) or _is_local_file(root / ".stylua.toml", root):
        checks.add("stylua")
    if _is_local_file(root / "tools" / "verify.sh", root) or _is_local_file(root / "verify.sh", root):
        checks.add("verify-script")
    workflows = root / ".github" / "workflows"
    if _no_symlink_components(workflows, root) and workflows.is_dir():
        if any(_is_local_file(w, root) for w in workflows.glob("*.y*ml")):
            checks.add("ci")
    return sorted(checks)


def _scan_luau_lines(lines: list[str]) -> list[tuple[str, str]]:
    """Split each Luau line into (code_without_strings, comment_text).

    Handles quoted strings ('...', "...", `...`), long strings [[...]], line
    comments (-- ...), and block comments (--[[ ... ]] / --[=[ ... ]=]).
    """
    result: list[tuple[str, str]] = []
    block_close: str | None = None
    in_block_comment = False

    for line in lines:
        code_chars: list[str] = []
        comment_chars: list[str] = []
        i = 0
        n = len(line)

        while i < n:
            if block_close is not None:
                idx = line.find(block_close, i)
                if idx == -1:
                    if in_block_comment:
                        comment_chars.append(line[i:])
                    i = n
                    break
                end = idx + len(block_close)
                if in_block_comment:
                    comment_chars.append(line[i:end])
                else:
                    code_chars.append('""')
                i = end
                block_close = None
                in_block_comment = False
                continue

            ch = line[i]
            if ch == "-" and i + 1 < n and line[i + 1] == "-":
                m = LONG_BRACKET_START_RE.match(line, i + 2)
                if m:
                    eq = m.group(1)
                    block_close = f"]{eq}]"
                    in_block_comment = True
                    comment_chars.append(line[i : m.end()])
                    i = m.end()
                    continue
                comment_chars.append(line[i:])
                break

            if ch in ("'", '"', "`"):
                quote = ch
                code_chars.append(quote)
                i += 1
                while i < n:
                    c = line[i]
                    if c == "\\" and i + 1 < n:
                        i += 2
                        continue
                    if c == quote:
                        i += 1
                        break
                    i += 1
                code_chars.append(quote)
                continue

            if ch == "[":
                m = LONG_BRACKET_START_RE.match(line, i)
                if m:
                    eq = m.group(1)
                    block_close = f"]{eq}]"
                    in_block_comment = False
                    i = m.end()
                    continue

            code_chars.append(ch)
            i += 1

        result.append(("".join(code_chars), "".join(comment_chars)))

    return result


def _is_tiny_wait_arg(arg_text: str) -> bool:
    stripped = arg_text.strip()
    if not stripped:
        return True
    if NUMERIC_LITERAL_RE.match(stripped):
        try:
            return float(stripped) <= TINY_WAIT_SECONDS
        except ValueError:
            return False
    return False


def audit_luau_repo(target: Path, *, max_lines: int = OVERSIZED_FILE_LINES) -> dict[str, Any]:
    root = target.expanduser().resolve()
    if not root.exists():
        raise ValueError(f"path does not exist: {_scrub_home(str(target))}")
    if not root.is_dir():
        raise ValueError(f"path is not a directory: {_scrub_home(str(target))}")
    if max_lines < 1:
        raise ValueError("max_lines must be >= 1")

    detected_checks = _detect_static_checks(root)

    files_scanned = 0
    test_files_scanned = 0
    code_lines = 0
    comment_lines = 0

    oversized_entries: list[tuple[int, str]] = []
    studio_mocks: list[str] = []
    wait_hacks: list[str] = []
    type_bypasses: list[str] = []
    workaround_comments: list[str] = []
    beta_only_apis: list[str] = []
    entry_scripts_by_name: dict[str, list[str]] = {}
    remote_bindings: dict[str, list[str]] = {}

    feature_maps: list[str] = []
    has_tests = False

    for p in _iter_files(root):
        rel = p.relative_to(root)
        rel_posix = rel.as_posix()

        if _is_feature_map(rel_posix):
            feature_maps.append(rel_posix)
            continue

        if p.suffix.lower() not in LUAU_EXTS:
            continue
        if _is_ambient_type_file(p):
            continue

        is_test = _is_test_luau(rel)
        if is_test:
            has_tests = True
            test_files_scanned += 1
            continue

        text = _read_local_text(p, root)
        if text is None:
            continue

        files_scanned += 1
        low_name = p.name.lower()
        if low_name.endswith((".server.luau", ".client.luau", ".server.lua", ".client.lua")):
            entry_scripts_by_name.setdefault(p.name, []).append(rel_posix)
        all_lines = text.splitlines()
        if len(all_lines) > max_lines:
            oversized_entries.append((len(all_lines), f"{rel_posix} ({len(all_lines)} lines)"))

        parsed = _scan_luau_lines(all_lines)
        non_tiny_task_wait_lines: list[int] = []

        for lineno, (code_part, comment_part) in enumerate(parsed, 1):
            has_code = bool(code_part.strip())
            has_comment = bool(comment_part.strip())
            if has_code:
                code_lines += 1
            elif has_comment:
                comment_lines += 1

            if has_comment:
                if TYPE_BYPASS_COMMENT_RE.search(comment_part):
                    type_bypasses.append(f"{rel_posix}:{lineno}")
                if WORKAROUND_RE.search(comment_part):
                    workaround_comments.append(f"{rel_posix}:{lineno}")

            if has_code:
                beta_hit = BETA_PROP_RE.search(code_part)
                if beta_hit is None:
                    raw = all_lines[lineno - 1]
                    if has_comment and raw.endswith(comment_part):
                        raw = raw[: len(raw) - len(comment_part)]
                    beta_hit = BETA_CLASS_STRING_RE.search(raw)
                if beta_hit:
                    beta_only_apis.append(f"{rel_posix}:{lineno} ({beta_hit.group(0).strip(BETA_HIT_STRIP)})")
                if STUDIO_MOCK_RE.search(code_part):
                    studio_mocks.append(f"{rel_posix}:{lineno}")
                if ANY_CAST_RE.search(code_part):
                    type_bypasses.append(f"{rel_posix}:{lineno}")
                for m_ev in ON_SERVER_EVENT_RE.finditer(code_part):
                    target_expr = m_ev.group(1)
                    if "." in target_expr or "[" in target_expr or target_expr.lower() not in GENERIC_REMOTE_VARS:
                        remote_bindings.setdefault(f"OnServerEvent:{target_expr}", []).append(f"{rel_posix}:{lineno}")
                for m_inv in ON_SERVER_INVOKE_RE.finditer(code_part):
                    target_expr = m_inv.group(1)
                    if "." in target_expr or "[" in target_expr or target_expr.lower() not in GENERIC_REMOTE_VARS:
                        remote_bindings.setdefault(f"OnServerInvoke:{target_expr}", []).append(f"{rel_posix}:{lineno}")

                flagged_wait_line = False
                if LEGACY_WAIT_RE.search(code_part):
                    wait_hacks.append(f"{rel_posix}:{lineno} (legacy wait)")
                    flagged_wait_line = True

                for match in TASK_WAIT_CALL_RE.finditer(code_part):
                    arg_text = match.group(1)
                    if _is_tiny_wait_arg(arg_text):
                        if not flagged_wait_line:
                            label = "task.wait()" if not arg_text.strip() else f"task.wait({arg_text.strip()})"
                            wait_hacks.append(f"{rel_posix}:{lineno} ({label})")
                            flagged_wait_line = True
                    else:
                        non_tiny_task_wait_lines.append(lineno)

        # Flag clusters of >= WAIT_CLUSTER_COUNT non-tiny task.wait calls within WAIT_CLUSTER_WINDOW lines.
        idx = 0
        while idx < len(non_tiny_task_wait_lines):
            start_line = non_tiny_task_wait_lines[idx]
            end_idx = idx
            while (
                end_idx + 1 < len(non_tiny_task_wait_lines)
                and non_tiny_task_wait_lines[end_idx + 1] - start_line <= WAIT_CLUSTER_WINDOW
            ):
                end_idx += 1
            cluster_len = end_idx - idx + 1
            if cluster_len >= WAIT_CLUSTER_COUNT:
                span = non_tiny_task_wait_lines[end_idx] - start_line + 1
                wait_hacks.append(
                    f"{rel_posix}:{start_line} (task.wait cluster: {cluster_len} calls in {span}L)"
                )
                idx = end_idx + 1
            else:
                idx += 1

    if has_tests and "tests" not in detected_checks:
        detected_checks = sorted(set(detected_checks) | {"tests"})

    duplicate_handlers: list[str] = []
    for script_name, paths in sorted(entry_scripts_by_name.items()):
        if len(paths) > 1:
            duplicate_handlers.append(f"{script_name} ({', '.join(paths)})")
    for remote_key, locs in sorted(remote_bindings.items()):
        if len(locs) > 1:
            duplicate_handlers.append(f"{remote_key} ({', '.join(locs)})")

    oversized_entries.sort(key=lambda item: (-item[0], item[1]))
    oversized_files = [entry for _, entry in oversized_entries]
    has_feature_map = bool(feature_maps)
    comment_ratio = round(comment_lines / max(1, code_lines + comment_lines), 3)

    recommendations: list[dict[str, str]] = []
    if duplicate_handlers:
        recommendations.append(
            {
                "layer": "1-codebase",
                "action": (
                    f"Remove {len(duplicate_handlers)} duplicate entry script(s) or remote handler binding(s) "
                    "to prevent double-firing merges, purchases, or rewards."
                ),
            }
        )
    if beta_only_apis:
        recommendations.append(
            {
                "layer": "1-codebase",
                "action": (
                    f"{len(beta_only_apis)} use(s) of Studio-beta particle APIs (ParticleEmitter2D, Detail/Warp/"
                    "AlphaErosion) that live servers do not run yet: confirm each base particle looks finished "
                    "with the beta off, or keep it out of the release."
                ),
            }
        )
    if studio_mocks:
        recommendations.append(
            {
                "layer": "1-codebase",
                "action": (
                    f"Audit {len(studio_mocks)} RunService:IsStudio() branch(es) in production Luau; "
                    "prove live-server behavior and fake only Roblox edge APIs in test harnesses."
                ),
            }
        )
    if oversized_files:
        recommendations.append(
            {
                "layer": "1-codebase",
                "action": (
                    f"Decompose {len(oversized_files)} Luau file(s) over {max_lines} lines "
                    "into deeper, focused modules (thermo-nuclear / codebase-design bar)."
                ),
            }
        )
    if wait_hacks or workaround_comments:
        parts = []
        if wait_hacks:
            parts.append(f"{len(wait_hacks)} wait hack(s)")
        if workaround_comments:
            parts.append(f"{len(workaround_comments)} workaround comment(s)")
        recommendations.append(
            {
                "layer": "1-codebase",
                "action": (
                    f"Replace {' and '.join(parts)} with event/signal-driven waits or root-cause fixes "
                    "so agents do not copy timing hacks."
                ),
            }
        )
    if type_bypasses:
        recommendations.append(
            {
                "layer": "2-static",
                "action": (
                    f"Eliminate {len(type_bypasses)} Luau type/lint bypass(es) "
                    "(--!nocheck, luacheck: ignore, :: any) and restore --!strict typing."
                ),
            }
        )
    if not any(c in detected_checks for c in ("luaurc", "selene")):
        recommendations.append(
            {
                "layer": "2-static",
                "action": "Add .luaurc (strict mode) and/or selene.toml so Luau bugs fail statically before Studio playtest.",
            }
        )
    if not has_feature_map:
        recommendations.append(
            {
                "layer": "3-verification",
                "action": (
                    "Add a user-POV game feature map at features/README.md or docs/feature-map.md "
                    "(template: playbook/workflows/templates/game-feature-map.md)."
                ),
            }
        )

    recommendations.sort(key=lambda item: item["layer"])

    return {
        "ok": True,
        "target": root.name,
        "codebase": {
            "files_scanned": files_scanned,
            "test_files_scanned": test_files_scanned,
            "code_lines": code_lines,
            "comment_lines": comment_lines,
            "comment_ratio": comment_ratio,
            "oversized_files": {
                "count": len(oversized_files),
                "threshold": max_lines,
                "samples": oversized_files[:MAX_SAMPLES],
            },
            "studio_mocks": {"count": len(studio_mocks), "samples": studio_mocks[:MAX_SAMPLES]},
            "wait_hacks": {"count": len(wait_hacks), "samples": wait_hacks[:MAX_SAMPLES]},
            "type_bypasses": {"count": len(type_bypasses), "samples": type_bypasses[:MAX_SAMPLES]},
            "workaround_comments": {
                "count": len(workaround_comments),
                "samples": workaround_comments[:MAX_SAMPLES],
            },
            "duplicate_handlers": {
                "count": len(duplicate_handlers),
                "samples": duplicate_handlers[:MAX_SAMPLES],
            },
            "beta_only_apis": {"count": len(beta_only_apis), "samples": beta_only_apis[:MAX_SAMPLES]},
        },
        "static": {
            "detected_checks": detected_checks,
        },
        "verification": {
            "has_tests": has_tests,
            "has_feature_map": has_feature_map,
            "feature_maps": feature_maps[:MAX_SAMPLES],
        },
        "recommendations": recommendations,
    }


def format_human(report: dict[str, Any]) -> str:
    cb = report["codebase"]
    st = report["static"]
    vr = report["verification"]
    threshold = cb["oversized_files"]["threshold"]
    lines = [
        f"Luau Trust Pyramid Audit — {report['target']}",
        (
            f"  1. Codebase      {cb['files_scanned']} Luau files "
            f"({cb['oversized_files']['count']} >{threshold}L), "
            f"{cb['comment_ratio']:.1%} comments, "
            f"{cb['studio_mocks']['count']} Studio mocks, "
            f"{cb['wait_hacks']['count']} wait hacks, "
            f"{cb['workaround_comments']['count']} workaround comments, "
            f"{cb['duplicate_handlers']['count']} duplicate handlers, "
            f"{cb['beta_only_apis']['count']} beta-only APIs"
        ),
        (
            f"  2. Static        checks={', '.join(st['detected_checks']) or 'none'}, "
            f"type_bypasses={cb['type_bypasses']['count']}"
        ),
        (
            f"  3. Verification  tests={'yes' if vr['has_tests'] else 'no'} "
            f"({cb['test_files_scanned']} files), "
            f"feature-map={'yes' if vr['has_feature_map'] else 'no'}"
        ),
    ]

    sample_groups = [
        ("oversized_files", cb["oversized_files"]["count"], cb["oversized_files"]["samples"]),
        ("studio_mocks", cb["studio_mocks"]["count"], cb["studio_mocks"]["samples"]),
        ("wait_hacks", cb["wait_hacks"]["count"], cb["wait_hacks"]["samples"]),
        ("type_bypasses", cb["type_bypasses"]["count"], cb["type_bypasses"]["samples"]),
        ("workaround_comments", cb["workaround_comments"]["count"], cb["workaround_comments"]["samples"]),
        ("duplicate_handlers", cb["duplicate_handlers"]["count"], cb["duplicate_handlers"]["samples"]),
        ("beta_only_apis", cb["beta_only_apis"]["count"], cb["beta_only_apis"]["samples"]),
    ]
    non_empty = [(name, count, items) for name, count, items in sample_groups if count > 0 and items]
    if non_empty:
        lines.append("  Top findings:")
        for name, count, items in non_empty:
            shown = items[:3]
            preview = ", ".join(shown)
            more = f" (+{count - len(shown)} more)" if count > len(shown) else ""
            lines.append(f"    {name}: {preview}{more}")

    if report["recommendations"]:
        lines.append("  Next moves (highest pyramid layer first):")
        for rec in report["recommendations"]:
            lines.append(f"    [{rec['layer']}] {rec['action']}")
    else:
        lines.append("  Next moves: clean baseline across all Trust Pyramid layers.")

    return "\n".join(lines)


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        description="Read-only Trust Pyramid anti-slop and Studio-mock audit for Roblox/Luau repositories"
    )
    ap.add_argument(
        "path",
        nargs="?",
        default=".",
        help="Repository directory to audit (default: current directory)",
    )
    ap.add_argument("--json", action="store_true", help="Emit JSON report")
    ap.add_argument(
        "--max-lines",
        type=int,
        default=OVERSIZED_FILE_LINES,
        help=f"Line threshold for oversized non-test Luau files (default: {OVERSIZED_FILE_LINES})",
    )
    return ap.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        report = audit_luau_repo(Path(args.path), max_lines=args.max_lines)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(format_human(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())