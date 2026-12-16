#!/usr/bin/env python3
"""Phone readability check for Roblox UI Luau code: TextSize literals only.

A canvas-scaled HUD draws smaller than its code numbers. The drawn size is
canvas TextSize x UIScale: a 1200x600 phone canvas at scale 0.65 (844x390)
draws TextSize 12 at about 7.8 px, under the 11 pt phone text floor. This
checker scans a Luau UI tree for numeric TextSize literals, reports a
histogram of the literals found, and fails when any literal draws below the
floor at the stated phone scale. It also warns (without failing) when the
old hard-coded top bar heights 36 or 58 appear on a line that also mentions
GuiService / topbar code: read the inset at runtime instead
(GuiService.TopbarInset / ScreenInsets = CoreUISafeInsets).

Honest limits: this checks literals only. TextSize = SomeToken.value,
TextSize = txtSz and function-valued TextSize are counted as non-literal
and never judged. It cannot see tap-target sizes, contrast, or what a
variable holds at runtime; those need Studio captures (see
playbook/workflows/13-ui-taste-and-presets.md). Line comments and quoted
strings are stripped before scanning, so mentions inside either do not count.

Usage:
  python3 scripts/ui_readability_check.py --root <game-root-or-src-ui-tree>
  python3 scripts/ui_readability_check.py --root src/ui --phone-scale 0.65 --floor 11
  python3 scripts/ui_readability_check.py --root src/ui --json
  python3 scripts/ui_readability_check.py src/ui          # positional root also works
  python3 scripts/ui_readability_check.py --self-test

Exit codes: 0 = no literal draws below the floor, 1 = at least one does,
2 = bad arguments or a missing root. Top bar warnings never change the exit
code. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from pathlib import Path

LUAU_EXTS = {".luau", ".lua"}
SKIP_DIRS = {
    ".git",
    ".svn",
    "node_modules",
    "target",
    "dist",
    "build",
    "__pycache__",
    ".venv",
    "venv",
    "vendor",
    "Packages",
    "ServerPackages",
    "DevPackages",
}

TEXTSIZE_LITERAL_RE = re.compile(r"\bTextSize\s*=\s*(\d+(?:\.\d+)?)")
TEXTSIZE_ANY_RE = re.compile(r"\bTextSize\s*=")
TOPBAR_CONTEXT_RE = re.compile(
    r"GuiService|GetGuiInset|TopbarInset|TopbarSafeInsets|topbar", re.I
)
TOPBAR_VALUE_RE = re.compile(r"\b(?:36|58)(?:\.0+)?\b")
LONG_COMMENT_RE = re.compile(r"--\[(=*)\[(.*?)\]\1\]", re.S)
STRING_RE = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|`[^`]*`')


def _blank(text: str) -> str:
    """Blank long comments, quoted strings, and line comments, keeping lines."""

    def _keep_newlines(match: re.Match[str]) -> str:
        return "".join("\n" if ch == "\n" else " " for ch in match.group(0))

    text = LONG_COMMENT_RE.sub(_keep_newlines, text)
    lines = []
    for line in text.splitlines():
        line = STRING_RE.sub(lambda m: " " * len(m.group(0)), line)
        cut = line.find("--")
        if cut >= 0:
            line = line[:cut]
        lines.append(line)
    return "\n".join(lines)


def _iter_files(root: Path):
    if root.is_file():
        if root.suffix.lower() in LUAU_EXTS:
            yield root
        return
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in LUAU_EXTS:
            continue
        parts = path.relative_to(root).parts[:-1]
        if any(part in SKIP_DIRS or part.startswith(".") for part in parts):
            continue
        yield path


def scan_root(root: Path, phone_scale: float, floor: float) -> dict:
    """Scan root (file or tree) and return the report dict used by --json."""
    root = Path(root)
    histogram: dict[float, int] = {}
    per_file: list[dict] = []
    topbar_warnings: list[dict] = []
    total_literals = 0
    total_nonliteral = 0
    below_total = 0
    files_scanned = 0

    for path in _iter_files(root):
        files_scanned += 1
        rel = path.name if path == root else path.relative_to(root).as_posix()
        text = path.read_text(encoding="utf-8", errors="ignore")
        code = _blank(text)
        sites: list[dict] = []
        file_literals = 0
        file_nonliteral = 0
        for lineno, line in enumerate(code.splitlines(), start=1):
            literals = TEXTSIZE_LITERAL_RE.findall(line)
            any_count = len(TEXTSIZE_ANY_RE.findall(line))
            file_literals += len(literals)
            file_nonliteral += max(0, any_count - len(literals))
            for raw in literals:
                value = float(raw)
                drawn = value * phone_scale
                histogram[value] = histogram.get(value, 0) + 1
                if drawn < floor - 1e-9:
                    sites.append(
                        {
                            "line": lineno,
                            "canvas": value,
                            "drawn": round(drawn, 2),
                        }
                    )
            if TOPBAR_CONTEXT_RE.search(line):
                for match in TOPBAR_VALUE_RE.finditer(line):
                    topbar_warnings.append(
                        {
                            "path": rel,
                            "line": lineno,
                            "value": int(float(match.group(0))),
                            "code": line.strip()[:120],
                        }
                    )
        total_literals += file_literals
        total_nonliteral += file_nonliteral
        below_total += len(sites)
        per_file.append(
            {
                "path": rel,
                "literals": file_literals,
                "nonliteral": file_nonliteral,
                "below_floor": len(sites),
                "sites": sites,
            }
        )

    hist = [
        {
            "canvas": value,
            "drawn": round(value * phone_scale, 2),
            "count": histogram[value],
        }
        for value in sorted(histogram)
    ]
    return {
        "root": str(root),
        "files_scanned": files_scanned,
        "phone_scale": phone_scale,
        "floor": floor,
        "min_canvas_textsize": round(floor / phone_scale, 2) if phone_scale else None,
        "textsize_literals": total_literals,
        "textsize_nonliteral": total_nonliteral,
        "below_floor_count": below_total,
        "ok": below_total == 0,
        "error_count": below_total,
        "problems": [f"{entry['path']}:{site['line']} TextSize {site['canvas']:g} draws {site['drawn']:g}pt on a phone "
                     f"(floor {floor:g})" for entry in per_file for site in entry["sites"]][:5],
        "histogram": hist,
        "per_file": per_file,
        "topbar_warnings": topbar_warnings,
        "topbar_warning_count": len(topbar_warnings),
        "note": "TextSize literals only; token/variable/function TextSize is counted, not judged.",
    }


def format_human(report: dict, max_sites_per_file: int = 5) -> str:
    lines = [
        "UI readability check (TextSize literals only)",
        f"Root: {report['root']}",
        f"Phone scale: {report['phone_scale']:g}  Drawn-text floor: {report['floor']:g}pt  "
        f"Min canvas TextSize: {report['min_canvas_textsize']}",
        f"Files scanned: {report['files_scanned']}  TextSize literals: {report['textsize_literals']} "
        f"({report['textsize_nonliteral']} non-literal sites not checked)",
        f"Below floor: {report['below_floor_count']}",
        "",
        "Histogram (canvas TextSize -> drawn x count):",
    ]
    if report["histogram"]:
        for entry in report["histogram"]:
            canvas = entry["canvas"]
            canvas_s = str(int(canvas)) if float(canvas).is_integer() else str(canvas)
            lines.append(f"  {canvas_s} -> {entry['drawn']:g} x{entry['count']}")
    else:
        lines.append("  (no TextSize literals found)")
    lines.append("")
    lines.append("Below-floor sites by file:")
    shown = False
    for entry in report["per_file"]:
        if not entry["below_floor"]:
            continue
        shown = True
        lines.append(
            f"  {entry['path']}: {entry['below_floor']} below floor ({entry['literals']} literals)"
        )
        for site in entry["sites"][:max_sites_per_file]:
            canvas = site["canvas"]
            canvas_s = str(int(canvas)) if float(canvas).is_integer() else str(canvas)
            lines.append(
                f"    line {site['line']}: TextSize {canvas_s} -> {site['drawn']:g} drawn"
            )
        extra = entry["below_floor"] - max_sites_per_file
        if extra > 0:
            lines.append(f"    ... +{extra} more")
    if not shown:
        lines.append("  (none)")
    lines.append("")
    lines.append(
        f"Topbar warnings (hard-coded 36/58 near GuiService/topbar code): "
        f"{report['topbar_warning_count']} (warnings do not change the exit code)"
    )
    for warning in report["topbar_warnings"]:
        lines.append(f"  {warning['path']}:{warning['line']}: {warning['value']}  {warning['code']}")
    lines.append("")
    lines.append("Result: " + ("PASS" if report["ok"] else "FAIL"))
    return "\n".join(lines) + "\n"


def run_self_test() -> int:
    """Tiny end-to-end fixture check; returns 0 only if every case holds."""
    cases: list[tuple[str, bool]] = []
    with tempfile.TemporaryDirectory(prefix="ui-readability-") as td:
        root = Path(td)
        (root / "Clean.luau").write_text(
            "local a = { TextSize = 22 }\nlocal b = { TextSize = UiTokens.TEXT.caption }\n",
            encoding="utf-8",
        )
        clean = scan_root(root, 0.65, 11.0)
        cases.append(("clean tree passes", clean["ok"] and clean["below_floor_count"] == 0))
        cases.append(("non-literal counted, not judged", clean["textsize_nonliteral"] == 1))

        (root / "Dirty.luau").write_text("local c = { TextSize = 12 }\n", encoding="utf-8")
        dirty = scan_root(root, 0.65, 11.0)
        cases.append(("sub-floor literal fails", not dirty["ok"] and dirty["below_floor_count"] == 1))

        (root / "Topbar.luau").write_text(
            "local TOPBAR_H = 58\nlocal c = Color3.fromRGB(58, 66, 92)\n", encoding="utf-8"
        )
        warned = scan_root(root, 0.65, 11.0)
        cases.append(("topbar 58 warns once", warned["topbar_warning_count"] == 1))

    failed = [name for name, ok in cases if not ok]
    for name, ok in cases:
        print(f"self-test [{'ok' if ok else 'FAIL'}] {name}")
    if failed:
        print(f"self-test: FAIL ({len(failed)} case(s))")
        return 1
    print(f"self-test: PASS ({len(cases)} cases)")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Fail when a TextSize literal draws below the phone text floor."
    )
    parser.add_argument("root_pos", nargs="?", help="Root to scan (same as --root).")
    parser.add_argument("--root", default=None, help="Game root or src/ui tree to scan.")
    parser.add_argument("--phone-scale", type=float, default=0.65)
    parser.add_argument("--floor", type=float, default=11.0)
    parser.add_argument("--json", action="store_true", help="Emit the report as JSON.")
    parser.add_argument("--self-test", action="store_true", help="Run built-in fixture checks.")
    args = parser.parse_args(argv)

    if args.self_test:
        return run_self_test()
    root_arg = args.root or args.root_pos
    if not root_arg:
        parser.error("--root <game-root-or-src-ui-tree> is required")
    if args.phone_scale <= 0 or args.floor <= 0:
        parser.error("--phone-scale and --floor must be positive")
    root = Path(root_arg)
    if not root.exists():
        print(f"error: root not found: {root}", file=sys.stderr)
        return 2

    report = scan_root(root, args.phone_scale, args.floor)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        sys.stdout.write(format_human(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())