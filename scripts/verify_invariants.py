#!/usr/bin/env python3
"""Unified repo invariants gate for the Open-Ro pack (O2, ADR-0003).

One deterministic check that the pack, the vault, the strategic spine, the
factory line ceiling, machine-path hygiene and the 2027 Roblox API deadlines
all still hold:

  validate_pack          scripts/validate_pack.py exits 0 at the repo root
  vault_lint             vault_lint.lint(root) reports zero problems
  strategic_spine        GLOSSARY/SCOPE/CODING_STANDARDS + ADR-0001..0003 exist
                         with substance and are linked from AGENTS.md/Home.md
  factory_line_ceiling   scripts/factory.py stays at or under 1,550 lines
  no_machine_home_paths  zero machine-specific home-directory paths on the
                         governed surface (docs, playbook, decisions, scripts)
  roblox_deadline_audit  scripts/roblox_deadline_audit.py clean on active games

    python3 scripts/verify_invariants.py [--root DIR] [--game-root DIR]...
            [--skip-games] [--json]
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

_SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = _SCRIPT_DIR.parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

try:
    import launch_package_gate as lpg
except ImportError:  # pragma: no cover - module ships beside this file
    lpg = None
try:
    import roblox_deadline_audit as rda
except ImportError:  # pragma: no cover - module ships beside this file
    rda = None
try:
    import vault_lint
except ImportError:  # pragma: no cover - module ships beside this file
    vault_lint = None

FACTORY_MAX_LINES = 1550
HOME_PATH_RE = re.compile(r"/home/[A-Za-z0-9_.-]+(?:/|$|\s)")
SPINE_FILES = [
    "GLOSSARY.md",
    "SCOPE.md",
    "CODING_STANDARDS.md",
    "docs/adr/0001-real-ip-and-art-pipeline.md",
    "docs/adr/0002-studio-seat-and-player-panel-bar.md",
    "docs/adr/0003-trust-ladder-and-factory-decomposition.md",
]
ROOT_SPINE = SPINE_FILES[:3]
GOVERNED_FILES = [
    "AGENTS.md", "Home.md", "README.md",
    "GLOSSARY.md", "SCOPE.md", "CODING_STANDARDS.md",
    "playbook/factory.json", "playbook/PLAYBOOK.md",
]
GOVERNED_GLOBS = [
    "docs/adr/*.md", "playbook/rules/*.md", "playbook/workflows/*.md",
    "playbook/presets/*.md", "decisions/*.md",
]
LINK_DEST_RE = re.compile(r"\]\(([^)]+)\)")


def _read_lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8", errors="replace").splitlines()


def _check(check_id: str, problems: list[str], detail: str = "", **extra) -> dict:
    entry = {"id": check_id, "ok": not problems, "detail": detail, "problems": problems}
    entry.update(extra)
    return entry


def _check_validate_pack(root: Path) -> dict:
    script = root / "scripts" / "validate_pack.py"
    if not script.is_file():
        return _check("validate_pack", [f"scripts/validate_pack.py is missing under {root}"])
    try:
        out = subprocess.run([sys.executable, str(script)], cwd=root,
                             capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as error:
        return _check("validate_pack", [f"validate_pack could not run: {error}"])
    if out.returncode == 0:
        return _check("validate_pack", [], "exit 0")
    lines = [line for line in (out.stderr + "\n" + out.stdout).splitlines() if line.strip()]
    return _check("validate_pack", lines[-20:] or [f"validate_pack exited {out.returncode}"])


def _check_vault_lint(root: Path) -> dict:
    if vault_lint is None:
        return _check("vault_lint", ["vault_lint module is unavailable"])
    try:
        problems = vault_lint.lint(root)
    except Exception as error:  # a lint crash is a failed check, never a pass
        return _check("vault_lint", [f"vault_lint raised: {error}"])
    return _check("vault_lint", list(problems), "0 problems" if not problems else "")


def _check_strategic_spine(root: Path) -> dict:
    problems: list[str] = []
    for rel in SPINE_FILES:
        path = root / rel
        if not path.is_file():
            problems.append(f"{rel}: missing")
        elif len(_read_lines(path)) < 10:
            problems.append(f"{rel}: under 10 lines")
    for rel in ("AGENTS.md", "Home.md"):
        path = root / rel
        if not path.is_file():
            problems.append(f"{rel}: missing")
            continue
        dests = {d.strip().split("#")[0].removeprefix("./")
                 for d in LINK_DEST_RE.findall(path.read_text(encoding="utf-8", errors="replace"))}
        for name in ROOT_SPINE:
            if name not in dests:
                problems.append(f"{rel}: does not link {name}")
    return _check("strategic_spine", problems,
                  "spine present and linked" if not problems else "")


def _check_factory_line_ceiling(root: Path) -> dict:
    path = root / "scripts" / "factory.py"
    if not path.is_file():
        return _check("factory_line_ceiling", ["scripts/factory.py is missing"])
    count = len(_read_lines(path))
    detail = f"{count}/{FACTORY_MAX_LINES} lines"
    if count > FACTORY_MAX_LINES:
        return _check("factory_line_ceiling",
                      [f"scripts/factory.py has {count} lines (ceiling {FACTORY_MAX_LINES})"],
                      detail)
    return _check("factory_line_ceiling", [], detail)


def governed_files(root: Path) -> list[Path]:
    files: dict[str, Path] = {}
    for rel in GOVERNED_FILES:
        path = root / rel
        if path.is_file():
            files[rel] = path
    for pattern in GOVERNED_GLOBS:
        for path in sorted(root.glob(pattern)):
            if path.is_file():
                files[path.relative_to(root).as_posix()] = path
    scripts_dir = root / "scripts"
    if scripts_dir.is_dir():
        for path in sorted(scripts_dir.glob("*.py")):
            if path.is_file() and not path.name.startswith("test_"):
                files[path.relative_to(root).as_posix()] = path
    return [files[rel] for rel in sorted(files)]


def _check_no_machine_home_paths(root: Path) -> dict:
    problems: list[str] = []
    files = governed_files(root)
    for path in files:
        rel = path.relative_to(root).as_posix()
        for lineno, line in enumerate(_read_lines(path), 1):
            if HOME_PATH_RE.search(line):
                problems.append(f"{rel}:{lineno}: machine-specific home path")
    return _check("no_machine_home_paths", problems, f"scanned {len(files)} governed files")


def _check_roblox_deadline_audit(root: Path, game_roots, skip_games: bool) -> dict:
    if skip_games:
        return _check("roblox_deadline_audit", [], "skipped (--skip-games)", skipped=[])
    if rda is None:
        return _check("roblox_deadline_audit",
                      ["roblox_deadline_audit module is unavailable"], skipped=[])
    if game_roots is None:
        games_json = root / "playbook" / "games.json"
        if games_json.is_file():
            try:
                resolved = rda.active_game_roots(games_json)
            except (OSError, ValueError, json.JSONDecodeError) as error:
                return _check(
                    "roblox_deadline_audit",
                    [f"cannot read {games_json.relative_to(root).as_posix()}: {error}"],
                    skipped=[],
                )
        else:
            resolved = []
        existing = [p for p in resolved if p.is_dir()]
        missing = [str(p) for p in resolved if not p.is_dir()]
        if not existing:
            return _check("roblox_deadline_audit", [],
                          "no active game checkouts on disk (all skipped)", skipped=missing)
        report = rda.audit_roots(existing)
        return _check("roblox_deadline_audit", list(report["errors"]),
                      f"audited {len(existing)} game root(s), {report['total_files']} files",
                      skipped=missing)

    resolved = [Path(p) for p in game_roots]
    if not resolved:
        return _check("roblox_deadline_audit", [], "no explicit game roots supplied", skipped=[])
    report = rda.audit_roots(resolved)
    missing = [str(p) for p in resolved if not p.is_dir()]
    return _check("roblox_deadline_audit", list(report["errors"]),
                  f"audited {len(resolved)} game root(s), {report['total_files']} files",
                  skipped=missing)


def _check_launch_package_audit(root: Path, game_roots, skip_games: bool) -> dict:
    if lpg is None:
        return _check("launch_package_audit", ["launch_package_gate module is unavailable"], skipped=[])
    if skip_games:
        return _check("launch_package_audit", [], "skipped (--skip-games)", skipped=[])
    if game_roots is None:
        games_json = root / "playbook" / "games.json"
        if games_json.is_file():
            if rda is None:
                return _check("launch_package_audit", ["roblox_deadline_audit module is unavailable"], skipped=[])
            try:
                resolved = rda.active_game_roots(games_json)
            except (OSError, ValueError, json.JSONDecodeError) as error:
                return _check(
                    "launch_package_audit",
                    [f"cannot read {games_json.relative_to(root).as_posix()}: {error}"],
                    skipped=[],
                )
        else:
            resolved = []
        existing = [p for p in resolved if p.is_dir()]
        opted_in = [p for p in existing if lpg.has_launch_manifest(p)]
        not_opted = [str(p) for p in existing if not lpg.has_launch_manifest(p)]
        if not opted_in:
            return _check("launch_package_audit", [],
                          "no launch_package.json manifests on disk (all skipped)", skipped=not_opted)
        problems: list[str] = []
        for gdir in opted_in:
            rep = lpg.audit_launch_package(gdir)
            if not rep.get("ok"):
                problems.extend(f"{gdir.name}: {err}" for err in rep.get("errors", []))
        return _check("launch_package_audit", problems,
                      f"audited {len(opted_in)} launch package(s)", skipped=not_opted)

    resolved = [Path(p) for p in game_roots]
    if not resolved:
        return _check("launch_package_audit", [], "no explicit game roots supplied", skipped=[])
    problems = []
    for gdir in resolved:
        rep = lpg.audit_launch_package(gdir)
        if not rep.get("ok"):
            problems.extend(f"{gdir.name}: {err}" for err in rep.get("errors", []))
    return _check("launch_package_audit", problems,
                  f"audited {len(resolved)} explicit launch package(s)", skipped=[])


def check_all(root: Path, game_roots: list[Path] | None = None,
              skip_games: bool = False) -> dict:
    root = Path(root)
    checks = [
        _check_validate_pack(root),
        _check_vault_lint(root),
        _check_strategic_spine(root),
        _check_factory_line_ceiling(root),
        _check_no_machine_home_paths(root),
        _check_roblox_deadline_audit(root, game_roots, skip_games),
        _check_launch_package_audit(root, game_roots, skip_games),
    ]
    errors = [f"[{c['id']}] {p}" for c in checks for p in c["problems"]]
    passed = sum(1 for c in checks if c["ok"])
    return {"ok": passed == len(checks), "checked": len(checks), "passed": passed,
            "failed": len(checks) - passed, "error_count": len(errors),
            "errors": errors, "checks": checks}


def main(argv: list | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Unified repo invariants gate (pack, vault, spine, ceiling, "
                    "machine paths, 2027 Roblox API deadlines).",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", default=str(REPO_ROOT), metavar="DIR",
                        help="repo root (default: this script's repo)")
    parser.add_argument("--game-root", action="append", default=[], metavar="DIR",
                        help="game checkout to audit instead of games.json actives")
    parser.add_argument("--skip-games", action="store_true",
                        help="skip the Roblox deadline audit check")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    game_roots = [Path(p).expanduser() for p in args.game_root] if args.game_root else None
    report = check_all(Path(args.root).expanduser(), game_roots=game_roots,
                       skip_games=args.skip_games)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for check in report["checks"]:
            status = "PASS" if check["ok"] else "FAIL"
            print(f"{status} {check['id']}" + (f": {check['detail']}" if check["detail"] else ""))
            for problem in check["problems"]:
                print(f"  - {problem}")
        print(f"{'PASS' if report['ok'] else 'FAIL'} verify_invariants: "
              f"{report['passed']}/{report['checked']} checks passed")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())