#!/usr/bin/env python3
"""Vault lint for Open-Ro (Obsidian vault + GitHub repo). Standard library only.

Fails (exit 1, one problem per line) when:
* a relative Markdown link in any *.md outside ignored folders does not
  resolve on disk (directory links count when the directory exists;
  http(s):, mailto: and pure #anchor links are ignored), or
* a note in playbook/ or decisions/ART-* lacks type/status/updated
  frontmatter properties, or
* a .base file is not parseable as simple YAML (basic indentation and
  colon check).

Usage: python3 scripts/vault_lint.py [ROOT]   (default: repo root)
"""

from __future__ import annotations

import os
import re
import sys
import urllib.parse
from pathlib import Path

IGNORED_DIR_NAMES = {
    ".git",
    ".obsidian",
    ".trash",
    ".venv",
    "__pycache__",
    ".pytest_cache",
    "target",
    "node_modules",
    "graphify-out",
}
IGNORED_PREFIXES = {
    ("tools", "hunyuan-voxel"),
    ("tools", "voxel-viewer"),
    ("frontend", "node_modules"),
}
REQUIRED_PROPERTIES = ("type", "status", "updated")
LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]*)\)")
SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")


def _ignored(root: Path, path: Path) -> bool:
    try:
        parts = path.relative_to(root).parts
    except ValueError:
        return True
    if any(part in IGNORED_DIR_NAMES for part in parts):
        return True
    return len(parts) >= 2 and parts[:2] in IGNORED_PREFIXES


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def _fence_stripped_lines(text: str) -> list[str]:
    out: list[str] = []
    marker = None
    for line in text.splitlines():
        stripped = line.lstrip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            current = stripped[:3]
            if marker is None:
                marker = current
            elif current == marker:
                marker = None
            out.append("")
            continue
        out.append("" if marker is not None else line)
    return out


def _link_dest(raw: str) -> str:
    raw = raw.strip()
    if raw.startswith("<") and ">" in raw:
        return raw[1 : raw.index(">")]
    parts = raw.split()
    token = parts[0] if parts else ""
    return token.strip("\"'")


def check_links(root: Path, path: Path, problems: list[str]) -> None:
    rel = path.relative_to(root).as_posix()
    for lineno, line in enumerate(_fence_stripped_lines(_read(path)), 1):
        for match in LINK_RE.finditer(line):
            dest = _link_dest(match.group(1))
            if not dest or dest.startswith("#") or dest.startswith("//"):
                continue
            if SCHEME_RE.match(dest):  # http:, https:, mailto:, ...
                continue
            target_part = urllib.parse.unquote(dest.split("#", 1)[0])
            if not target_part:
                continue
            if target_part.startswith("/"):
                target = root / target_part.lstrip("/")
            else:
                target = path.parent / target_part
            target = Path(os.path.normpath(str(target)))
            ok = target.is_dir() if target_part.endswith("/") else target.exists()
            if not ok:
                problems.append(f"{rel}:{lineno}: unresolved link ({dest})")


def _frontmatter_keys(text: str) -> dict[str, str] | None:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    keys: dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return keys
        match = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if match:
            keys[match.group(1)] = match.group(2).strip()
    return None


def check_frontmatter(root: Path, problems: list[str]) -> None:
    targets: list[Path] = []
    playbook = root / "playbook"
    if playbook.is_dir():
        targets += sorted(playbook.rglob("*.md"))
    decisions = root / "decisions"
    if decisions.is_dir():
        targets += sorted(decisions.glob("ART-*.md"))
    for path in targets:
        if _ignored(root, path):
            continue
        rel = path.relative_to(root).as_posix()
        keys = _frontmatter_keys(_read(path))
        if keys is None:
            problems.append(f"{rel}: missing frontmatter (type/status/updated)")
            continue
        missing = [name for name in REQUIRED_PROPERTIES if not keys.get(name)]
        if missing:
            problems.append(
                f"{rel}: frontmatter lacks {'/'.join(missing)} (type/status/updated)"
            )


def check_base(root: Path, path: Path, problems: list[str]) -> None:
    rel = path.relative_to(root).as_posix()
    for lineno, line in enumerate(_read(path).splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent_text = line[: len(line) - len(line.lstrip())]
        if "\t" in indent_text:
            problems.append(f"{rel}:{lineno}: tab indentation in .base file")
            continue
        indent = len(line) - len(line.lstrip(" "))
        if indent % 2:
            problems.append(f"{rel}:{lineno}: odd indentation in .base file")
            continue
        if stripped == "-" or stripped.startswith("- "):
            continue  # list item: scalar or nested key, both fine here
        if ":" not in stripped:
            problems.append(f"{rel}:{lineno}: not a key: value line in .base file")
            continue
        key = stripped.split(":", 1)[0].strip().strip("\"'")
        if not key or " " in key:
            problems.append(f"{rel}:{lineno}: bad key in .base file")


def lint(root) -> list[str]:
    root = Path(root)
    problems: list[str] = []
    md_files = sorted(p for p in root.rglob("*.md") if not _ignored(root, p))
    for path in md_files:
        check_links(root, path, problems)
    check_frontmatter(root, problems)
    for path in sorted(root.rglob("*.base")):
        if not _ignored(root, path):
            check_base(root, path, problems)
    return problems


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    root = Path(args[0]).resolve() if args else Path(__file__).resolve().parent.parent
    problems = lint(root)
    if problems:
        for problem in problems:
            print(problem)
        print(f"vault_lint: {len(problems)} problem(s)")
        return 1
    print("vault_lint: PASS (links, frontmatter, .base files)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())