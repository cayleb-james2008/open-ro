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

import json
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


class _DuplicateKey(ValueError):
    pass


def _pairs_without_duplicates(pairs):
    seen = {}
    for key, value in pairs:
        if key in seen:
            raise _DuplicateKey(f"duplicate key {key!r}")
        seen[key] = value
    return seen


def _load_json_strict(path: Path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_pairs_without_duplicates)


# proposed(claude, 2026-12-15): every problem reported below keeps the factory map and registry true.
def validate_factory(root: Path = ROOT) -> list[str]:
    """Check playbook/factory.json: every path resolves and every workflow/skill/script is mapped."""
    problems: list[str] = []
    manifest_path = root / "playbook" / "factory.json"
    if not manifest_path.is_file():
        return ["playbook/factory.json is missing"]
    try:
        manifest = _load_json_strict(manifest_path)
    except (ValueError, json.JSONDecodeError) as error:
        return [f"playbook/factory.json: {error}"]
    if not isinstance(manifest, dict):
        return ["playbook/factory.json must hold an object"]
    if manifest.get("schema") != 1:
        problems.append("playbook/factory.json: schema must be 1")
    stages = manifest.get("stages")
    if not isinstance(stages, list) or not stages:
        return problems + ["playbook/factory.json: stages must be a non-empty list"]
    skills_dir = root / "skills" / "openro-quality"
    skill_names = {p.parent.name for p in skills_dir.glob("*/SKILL.md")} if skills_dir.is_dir() else set()

    gate_ids: list[str] = []
    gates = manifest.get("gates")
    if not isinstance(gates, list) or not gates:
        problems.append("playbook/factory.json: gates must be a non-empty list")
        gates = []
    gate_text = ""
    for gate in gates:
        if not isinstance(gate, dict):
            problems.append("playbook/factory.json: every gate must be an object")
            continue
        gid = gate.get("id")
        if not isinstance(gid, str) or not gid.strip():
            problems.append("playbook/factory.json: every gate needs an id")
            continue
        if gid in gate_ids:
            problems.append(f"playbook/factory.json: duplicate gate id {gid!r}")
        gate_ids.append(gid)
        if gate.get("scope") not in ("repo", "game"):
            problems.append(f"factory gate {gid}: scope must be repo or game")
        command = gate.get("command")
        if not (isinstance(command, list) and command and all(isinstance(part, str) for part in command)):
            problems.append(f"factory gate {gid}: command must be a non-empty list of strings")
        else:
            gate_text += " " + " ".join(command)
            for token in re.findall(r"scripts/[\w.-]+\.py", " ".join(command)):
                if not (root / token).is_file():
                    problems.append(f"factory gate {gid} names missing script {token}")
        if not isinstance(gate.get("blocking"), bool):
            problems.append(f"factory gate {gid}: blocking must be true or false")
        when = gate.get("when")
        if when is not None and not (isinstance(when, list) and all(isinstance(w, str) for w in when)):
            problems.append(f"factory gate {gid}: when must be a list of relative paths")

    stage_ids: list[str] = []
    used_workflows: set[str] = set()
    used_skills: set[str] = set()
    listed_scripts: set[str] = set()
    for stage in stages:
        if not isinstance(stage, dict):
            problems.append("playbook/factory.json: every stage must be an object")
            continue
        sid = stage.get("id")
        if not isinstance(sid, str) or not sid.strip():
            problems.append("playbook/factory.json: every stage needs an id")
            continue
        if sid in stage_ids:
            problems.append(f"playbook/factory.json: duplicate stage id {sid!r}")
        stage_ids.append(sid)
        for key in ("title", "purpose", "done"):
            if not str(stage.get(key, "")).strip():
                problems.append(f"factory stage {sid}: missing {key}")
        for wf in stage.get("workflows", []):
            used_workflows.add(wf)
            if not (root / wf).is_file():
                problems.append(f"factory stage {sid} names missing workflow {wf}")
        for skill in stage.get("skills", []):
            used_skills.add(skill)
            if skill not in skill_names:
                problems.append(f"factory stage {sid} names missing skill {skill!r}")
        for script in stage.get("scripts", []):
            listed_scripts.add(script)
            if not (root / "scripts" / script).is_file():
                problems.append(f"factory stage {sid} names missing script scripts/{script}")
        for gid in stage.get("gates", []):
            if gid not in gate_ids:
                problems.append(f"factory stage {sid} names unknown gate {gid!r}")
        if not isinstance(stage.get("commands", []), list):
            problems.append(f"factory stage {sid}: commands must be a list")
        for item in ("evidence",):
            if not isinstance(stage.get(item, []), list):
                problems.append(f"factory stage {sid}: {item} must be a list")
    for sid in manifest.get("loop", []):
        if sid not in stage_ids:
            problems.append(f"playbook/factory.json: loop names unknown stage {sid!r}")

    templates = manifest.get("templates") or {}
    template = templates.get("new_game")
    if not template or not (root / template / "default.project.json").is_file():
        problems.append(f"playbook/factory.json: templates.new_game {template!r} has no default.project.json")
    for script in manifest.get("pack_scripts", []):
        listed_scripts.add(script)
        if not (root / "scripts" / script).is_file():
            problems.append(f"playbook/factory.json: pack script scripts/{script} is missing")
    references = manifest.get("references", [])
    for ref in references:
        used_workflows.add(ref)
        if not (root / ref).is_file():
            problems.append(f"playbook/factory.json: reference {ref} is missing")
    for wf in sorted((root / "playbook" / "workflows").glob("*.md")):
        rel = wf.relative_to(root).as_posix()
        if rel not in used_workflows:
            problems.append(f"workflow {rel} is not mapped to any factory stage")
    for skill in sorted(skill_names - used_skills):
        problems.append(f"skill {skill} is not named by any factory stage")
    for script in sorted((root / "scripts").glob("*.py")):
        if script.name.startswith("test_"):
            continue
        if script.name not in listed_scripts and f"scripts/{script.name}" not in gate_text:
            problems.append(f"script scripts/{script.name} is not named in playbook/factory.json")
    return problems


def validate_games(root: Path = ROOT) -> list[str]:
    """Check playbook/games.json: no duplicate keys, fields well-formed, notes exist."""
    problems: list[str] = []
    path = root / "playbook" / "games.json"
    if not path.is_file():
        return ["playbook/games.json is missing"]
    try:
        games = _load_json_strict(path)
    except (ValueError, json.JSONDecodeError) as error:
        return [f"playbook/games.json: {error}"]
    if not isinstance(games, dict) or not games:
        return ["playbook/games.json must hold a non-empty object"]
    for key, entry in games.items():
        if not isinstance(entry, dict):
            problems.append(f"games.json {key}: entry must be an object")
            continue
        if not str(entry.get("dir", "")).strip():
            problems.append(f"games.json {key}: missing dir")
        for field in ("checks", "studio"):
            if field in entry:
                value = entry[field]
                if not (isinstance(value, list) and value and all(isinstance(c, str) and c.strip() for c in value)):
                    problems.append(f"games.json {key}: {field} must be a non-empty list of commands")
        for field in ("build", "out"):
            if field in entry and not (isinstance(entry[field], str) and entry[field].strip()):
                problems.append(f"games.json {key}: {field} must be a non-empty string")
        for field in ("state", "preset"):
            rel = entry.get(field)
            if rel and not (root / rel).is_file():
                problems.append(f"games.json {key}: {field} note {rel} does not exist")
        seat = entry.get("seat", 1)
        if not (isinstance(seat, int) and not isinstance(seat, bool) and seat >= 1):
            problems.append(f"games.json {key}: seat must be an integer >= 1 (the Studio sign-in the game is played on)")
        for field in ("universeId", "placeId", "groupId"):
            if field in entry and not (isinstance(entry[field], int) and not isinstance(entry[field], bool)):
                problems.append(f"games.json {key}: {field} must be an integer")
        panel = entry.get("panel")
        if panel is not None and not isinstance(panel, dict):
            problems.append(f"games.json {key}: panel must be an object")
        if not entry.get("state"):
            problems.append(f"games.json {key}: missing state note (playbook/state/<game>.md)")
    return problems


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

    problems.extend(validate_factory(ROOT))
    problems.extend(validate_games(ROOT))

    if problems:
        for problem in problems:
            print(f"FAIL: {problem}", file=sys.stderr)
        print(f"validate_pack: {len(problems)} problem(s)", file=sys.stderr)
        return 1
    print("validate_pack: PASS (playbook links, skill registry, script paths, parked-tool baseline, factory manifest, games registry)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
