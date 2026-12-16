#!/usr/bin/env python3
"""Fail when player-facing text borrows another game's or franchise's name."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BORROWED = re.compile(
    r"\b(pok[eé]mon|pikachu|naruto|goku|dragon ?ball|one piece|disney|marvel|mario|"
    r"minecraft|fortnite|adopt me|blox fruits|grow a garden|steal a brainrot)\b",
    re.IGNORECASE,
)


def main() -> int:
    files = [ROOT / "default.project.json", *ROOT.glob("*.md")]
    files += [*ROOT.glob("src/**/*.luau"), *ROOT.glob("docs/**/*.md")]
    hits = [
        f"{path.relative_to(ROOT)}:{number}: {match.group(0)}"
        for path in files
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        for match in BORROWED.finditer(line)
    ]
    for hit in hits:
        print(f"FAIL borrowed name {hit}")
    if not hits:
        print(f"PASS check_names ({len(files)} files)")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
