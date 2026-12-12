#!/usr/bin/env python3
"""Live-pack integrity validator for the Open-Ro playbook plugin.

The app under src/ is parked (see playbook/PARKED.md); the product is this
pack: playbook/ + skills/ + scripts/. This gate fails CI when the pack rots:
  * every workflow file named in playbook/PLAYBOOK.md exists
  * every skill named on a workflow "Skills:" line exists in skills/openro-quality/
  * every skills/openro-quality/<name> path referenced anywhere resolves
  * every scripts/*.py path referenced in playbook/ resolves (a game repo's
    own script is written ./scripts/<name>.py, run from that repo's root,
    and is not checked here)
  * no NEW skill file mentions a parked-app tool (baseline list below; the
    parked tools do not exist for a host agent without the parked binary)

Standalone:  python3 scripts/validate_pack.py   (exit 1 + problems on stderr)
Wired into .github/workflows/live-pack.yml.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLAYBOOK = ROOT / "playbook"
SKILLS = ROOT / "skills" / "openro-quality"

PARKED_TOOL_RE = re.compile(
    r"launch_loop|ads_propose|project_publish|asset_forge_auto|asset_forge_autoproduce|blender_session_exec"
)
# Files allowed to mention parked-app tools today (annotated in PLAYBOOK.md Notes).
# A NEW mention anywhere else fails the gate: annotate it parked or re-home the step.
PARKED_TOOL_BASELINE = {
    "skills/openro-quality/aaa-roblox-workflows/SKILL.md",
    "skills/openro-quality/ads-optimizer/SKILL.md",
    "skills/openro-quality/hero-forge-quality/SKILL.md",
    "skills/openro-quality/launch-loop/SKILL.md",
    "skills/openro-quality/monetization-and-pages/SKILL.md",
    "skills/openro-quality/roblox-craft-bar/SKILL.md",
    "skills/openro-quality/studio-pipeline/SKILL.md",
    "skills/openro-quality/trending-simulator-systems/SKILL.md",
    "skills/openro-quality/vfx-model-pipeline/SKILL.md",
    "skills/openro-quality/world-craft-bar/SKILL.md",
}


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def main() -> int:
    problems: list[str] = []

    launcher = PLAYBOOK / "PLAYBOOK.md"
    if not launcher.exists():
        problems.append("playbook/PLAYBOOK.md is missing")
        launcher_text = ""
    else:
        launcher_text = _read(launcher)
    for rel in sorted(set(re.findall(r"workflows/[\w.-]+\.md", launcher_text))):
        if not (PLAYBOOK / rel).exists():
            problems.append(f"PLAYBOOK.md names {rel} but playbook/{rel} does not exist")

    skill_names = {p.name for p in SKILLS.iterdir() if p.is_dir()} if SKILLS.exists() else set()
    if not skill_names:
        problems.append("skills/openro-quality/ has no skill folders")

    md_files = sorted(PLAYBOOK.rglob("*.md")) + sorted((ROOT / "skills").rglob("*.md"))
    for path in md_files:
        rel = path.relative_to(ROOT).as_posix()
        text = _read(path)
        for token in re.findall(r"skills/openro-quality/([\w.-]+)", text):
            if token not in skill_names:
                problems.append(f"{rel} references missing skill skills/openro-quality/{token}")
        for token in re.findall(r"(?<![\w./-])scripts/[\w.-]+\.py", text):
            if not (ROOT / token).exists():
                problems.append(f"{rel} references missing script {token}")
        if path.is_relative_to(PLAYBOOK / "workflows"):
            for line in text.splitlines():
                if line.strip().startswith("Skills:"):
                    for name in re.findall(r"`([\w.-]+)`", line):
                        if name.endswith(".md"):
                            # a workflow-local template/file reference, not a skill folder
                            if not (PLAYBOOK / "workflows" / name).exists():
                                problems.append(f"{rel} names missing workflow file {name!r} on its Skills line")
                        elif name not in skill_names:
                            problems.append(f"{rel} names missing skill {name!r} on its Skills line")
        if rel.startswith("skills/") and PARKED_TOOL_RE.search(text) and rel not in PARKED_TOOL_BASELINE:
            problems.append(f"{rel} mentions a parked-app tool (not in baseline): annotate it parked or do the step by hand")

    if problems:
        for problem in problems:
            print(f"FAIL: {problem}", file=sys.stderr)
        print(f"validate_pack: {len(problems)} problem(s)", file=sys.stderr)
        return 1
    print("validate_pack: PASS (playbook links, skill registry, script paths, parked-tool baseline)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
