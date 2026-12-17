#!/usr/bin/env python3
"""Deterministic 11-pillar + 9-measurable-check Roblox game quality rubric auditor.

Inspects a Roblox game repository across every pillar of
`playbook/rules/game-quality-rubric.md` plus the 9 Weak-Prompt -> Measurable
Requirement engineering checks.

File scope is strictly limited to authored game code (`src/`), tests (`tests/`),
and active QA/verification tooling (`tools/*.py`, `tools/*.sh`), explicitly skipping
vendor packages (`Packages/`, `ServerPackages/`), docs, art build scripts, and
build artifacts so vendor libraries never rubber-stamp scores.

Usage:
  python3 scripts/game_quality_audit.py --game-root <path> --json
  python3 scripts/game_quality_audit.py --game-root <path> --md-out audit.md
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

QA_TOOL_RE = re.compile(
    r"^(?:verify|studio_verify|hygiene_gate|safe_publish_gate|test_.*|studio_.*|check_.*|frame_floor_gate)\.(?:py|sh|luau)$",
    re.IGNORECASE,
)

# Each signal entry: (signal_id, scope, same_file, description, required_all_regexes)
# scope in {"all", "src", "ui_client", "server", "shared", "qa", "ui_qa"}
SignalSpec = tuple[str, str, bool, str, tuple[re.Pattern[str], ...]]


def _sig(sid: str, scope: str, desc: str, *patterns: str, same_file: bool = True) -> SignalSpec:
    return (sid, scope, same_file, desc, tuple(re.compile(p, re.IGNORECASE) for p in patterns))


def _strip_luau_comments(text: str) -> str:
    """Remove Luau block/line comments while keeping `--!strict` directives."""
    text = re.sub(r"--\[\[[\s\S]*?\]\]", "", text)
    return re.sub(r"--(?!!(?:strict|nonstrict|native)\b)[^\n]*", "", text)


MEASURABLE_CHECKS: list[dict[str, Any]] = [
    {
        "id": "satisfying_ui",
        "weak_prompt": "Satisfying UI",
        "requirement": "Spring button animations, hover feedback, press compression & synchronized click SFX",
        "signals": [
            _sig("spring_tween", "ui_client", "Spring or Back.Out/TweenService UI animation", r"\bSpring(?:Util)?\b|\bTweenService\b|\bBack\.Out\b"),
            _sig("hover_feedback", "ui_client", "Hover feedback with scale/glow response", r"\bMouseEnter\b", r"hover|1\.0[2-8]|Scale|Tween"),
            _sig("press_compression", "ui_client", "Press compression (<1.0 squash) on click", r"\bMouseButton1Down\b|\bInputBegan\b", r"0\.9[0-8]|squash|PressScale|pressScale"),
            _sig("click_sfx", "ui_client", "Synchronized click/hover UI SFX", r"playClick|clickSfx|ui_click|ui_hover|SoundPlayer|AudioDirector|SoundService"),
        ],
    },
    {
        "id": "fast_gameplay",
        "weak_prompt": "Fast gameplay",
        "requirement": "<=5s target for first meaningful interaction after control",
        "signals": [
            _sig("ftue_fast_start", "src", "Fast FTUE / immediate first action (<5s)", r"FTUE|FirstRun|first_?win|autoFight|StarterGuide|Onboarding"),
            _sig("low_downtime", "src", "Auto-advance / quick-roll / instant skip pacing", r"autoAdvance|autoContinue|QuickRoll|SkipAnimation|InstantSkip|BattleSkip"),
        ],
    },
    {
        "id": "exciting_rewards",
        "weak_prompt": "Exciting rewards",
        "requirement": "Rarity-scaled reveals, particles, SFX, & animated reward counters",
        "signals": [
            _sig("rarity_reveal", "ui_client", "Rarity-scaled reveal tiers", r"\b(?:Mythic|Secret|Celestial)\b", r"CutIn|reveal|Summon"),
            _sig("rarity_particles", "ui_client", "Rarity result particles / burst / rim glow", r"ParticleEmitter|confetti|Spark|LootFountain|RimGlow|ShineSweep", r"Mythic|Secret|Celestial|Rarity"),
            _sig("reward_sfx", "src", "Rarity/reward SFX fanfare", r"summon_mythic|summon_secret|fanfare|rewardSfx|RewardFanfare|reveal.*sfx"),
            _sig("animated_counters", "ui_client", "Animated reward/currency roll-up counters", r"AnimatedCounter|countUp|rollUp|CounterTween|PopScale"),
        ],
    },
    {
        "id": "alive_world",
        "weak_prompt": "Alive world",
        "requirement": "Ambient motion, idle animations, environmental particles, & interactive props",
        "signals": [
            _sig("ambient_motion", "ui_client", "Frame-driven ambient world/backdrop motion", r"\b(?:Heartbeat|RenderStepped)\b", r"sway|bob|oscillat|breathe|Parallax|LandmarkMotion|CreatureMotion|Backdrop"),
            _sig("idle_anim", "ui_client", "Idle / character breathing animation loop", r"\b(?:Animator|LoadAnimation|PixelSprite|CreatureMotion)\b", r"idle|breathe"),
            _sig("env_particles", "ui_client", "Environmental particles / weather / atmosphere", r"ParticleEmitter|WorldAtmosphere|WinterBackdropFx|flakes|Snow"),
            _sig("interactive_props", "src", "Interactive props / landmarks / shrines", r"ProximityPrompt|ClickDetector|ZoneLandmarks|Shrine|GiftPack|FiringLine"),
        ],
    },
    {
        "id": "fun_progression",
        "weak_prompt": "Fun progression",
        "requirement": "Nested core + meta loops, visible milestones, & meaningful upgrade choices",
        "signals": [
            _sig("nested_loops", "src", "Nested meta loops (Rebirth + Evolve/Relics/Gauntlet)", r"Rebirth|Ascend", r"Evolve|Evolution|Relic|FrostGauntlet|Raid", same_file=False),
            _sig("milestones_pity", "src", "Visible milestones & pity tracking", r"pity|PityThreshold|HardPity", r"Milestone|Goals|Quests|Journey", same_file=False),
            _sig("upgrade_choices", "src", "Meaningful upgrade / boon / trait choices", r"SkillTree|Trait|Boon|Upgrade|Draft"),
        ],
    },
    {
        "id": "mobile_friendly",
        "weak_prompt": "Mobile-friendly",
        "requirement": "Adaptive layouts, thumb-friendly controls, >=44x44 touch-safe areas, zero overlaps",
        "signals": [
            _sig("adaptive_layout", "ui_client", "Adaptive mobile layout (844x390 / ViewportSize / constraints)", r"844|390|ViewportSize|AbsoluteSize|UIAspectRatioConstraint|isPhone|HudLayout"),
            _sig("touch_safe_44", "ui_qa", "Touch-safe >=44x44 button size floor", r"\b(?:44|68|72)\b", r"minButton|TouchTarget|TapTarget|UISizeConstraint|buttonSize|HudLayout|BUTTON|tap", same_file=False),
            _sig("overlap_verification", "qa", "Programmatic UI overlap / Studio viewport verification", r"overlap|studio_verify|verify_captures|test_ui_navigation|test_ui_"),
        ],
    },
    {
        "id": "polished",
        "weak_prompt": "Polished",
        "requirement": "Zero abrupt transitions, inconsistent spacing, missing feedback, or placeholder assets",
        "signals": [
            _sig("smooth_transitions", "ui_client", "Consistent layout tokens & TweenInfo transitions", r"UIPadding|UIListLayout|UIGridLayout", r"TweenInfo|EasingStyle"),
            _sig("modal_fade_pop", "ui_client", "Animated modal/loading pop-in or fade transitions", r"\b(?:popIn|fadeOut|CanvasGroup|GroupTransparency)\b"),
            _sig("asset_verification", "qa", "Asset lock / hygiene / capture verification gates", r"asset_lock|hygiene|frame_floor_gate|studio_verify|safe_publish_gate"),
        ],
    },
    {
        "id": "scalable",
        "weak_prompt": "Scalable",
        "requirement": "Centralized data registries (Config/*) defining items, zones, enemies, & rewards",
        "signals": [
            _sig("config_registries", "shared", "Centralized Config/* / shared typed data registries", r"export type|return\s*\{"),
            _sig("strict_schemas", "shared", "Strict Luau schemas & remote packet definitions", r"--!strict", r"Packets|Remotes|Types", same_file=False),
        ],
    },
    {
        "id": "engaging",
        "weak_prompt": "Engaging",
        "requirement": "Clear immediate (session-start), session-length, & long-term objectives",
        "signals": [
            _sig("immediate_goals", "src", "Immediate daily / starter / playtime goals", r"DailyQuest|DailyReward|Playtime|StarterPack"),
            _sig("session_modes", "src", "Session-length modes (Gauntlet / Raids / Tower / Draft)", r"FrostGauntlet|Raid|Tower|Draft|WorldBoss"),
            _sig("long_term_goals", "src", "Long-term collection / prestige / mastery goals", r"Codex|Index|Mastery|Leaderboard|Rebirth|Prestige"),
        ],
    },
]

PILLAR_SPECS: list[dict[str, Any]] = [
    {
        "id": "gameplay_pacing",
        "title": "1. Gameplay Pacing",
        "checks": ["fast_gameplay"],
        "signals": [
            _sig("pacing_flow", "src", "Frictionless <=5s first interaction / skip / auto pacing", r"autoFight|autoAdvance|QuickRoll|SkipAnimation|FTUE|first_?win"),
            _sig("escalation", "src", "Escalating wave / stage / tower progression", r"recommendedPower|Stage|TowerFloor|Wave"),
        ],
    },
    {
        "id": "ui_visual_design",
        "title": "2. UI Visual Design",
        "checks": ["polished"],
        "signals": [
            _sig("visual_hierarchy", "ui_client", "Iconographic / rarity-coded / layered UI styling", r"UIStroke|UIGradient|UICorner", r"CardArt|AnimeCard|Rarity|AssetIds"),
            _sig("visual_widgets", "ui_client", "Visual progress bars, badges, and asset-backed buttons", r"StatBar|TactileButton|ScreenHelpers|UiTokens"),
        ],
    },
    {
        "id": "ux_player_interaction",
        "title": "3. UX & Player Interaction",
        "checks": ["mobile_friendly"],
        "signals": [
            _sig("mobile_ux", "ui_qa", "Mobile-first 844x390 & >=44x44 touch safety", r"844|390", r"\b44\b|isPhone|ViewportSize|HudLayout|UIAspectRatioConstraint"),
            _sig("contextual_flow", "ui_client", "Contextual guidance / one-tap GO routing / diegetic hints", r"getDefeatNextStep|FixNow|GO|ProximityPrompt|TutorialOverlay"),
        ],
    },
    {
        "id": "animation_motion_design",
        "title": "4. Animation & Motion Design",
        "checks": ["satisfying_ui"],
        "signals": [
            _sig("spring_motion", "ui_client", "Spring / overshoot / squash & stretch / stagger", r"Spring|Back\.Out|popIn|staggerChildren|shimmerSweep|squash"),
            _sig("kinetic_feedback", "ui_client", "Animated bars / secondary motion / reduced-motion guard", r"BarFill|AnimatedCounter|reducedMotion|PixelSprite|CreatureMotion"),
        ],
    },
    {
        "id": "game_feel_av_feedback",
        "title": "5. Game Feel & Audiovisual Feedback",
        "checks": ["exciting_rewards"],
        "signals": [
            _sig("juice_impact", "ui_client", "Camera impulse / hitstop / particle bursts / recoil", r"shake|hitstop|impulse|recoil|CinematicCutIn|TitanFx"),
            _sig("av_sync", "ui_client", "Audio-visual synchronization & animated reward roll-ups", r"AnimatedCounter|countUp|rollUp", r"Sound|Audio|SFX", same_file=False),
        ],
    },
    {
        "id": "gameplay_loops_mechanics",
        "title": "6. Gameplay Loops & Mechanics",
        "checks": ["fun_progression"],
        "signals": [
            _sig("core_meta_loop", "src", "Core + meta + push-your-luck / risk-reward loops", r"FrostGauntlet|CashOut|Draft|Raid|Tower|PackRip|BattleLoop"),
            _sig("combinatorial_depth", "src", "Synergies / traits / skill trees / relics", r"Synerg|Trait|SkillTree|Relic|Element|Boon"),
        ],
    },
    {
        "id": "progression_reward_design",
        "title": "7. Progression & Reward Design",
        "checks": ["fun_progression", "exciting_rewards"],
        "signals": [
            _sig("pity_and_prestige", "src", "Hard pity + prestige / rebirth / evolution ladders", r"pity|Pity", r"Rebirth|Ascend|Evolve|Milestone", same_file=False),
            _sig("collection_chase", "src", "Codex / collection / mutations / secret chase items", r"Index|Codex", r"Secret|Celestial|Mutation|Border", same_file=False),
        ],
    },
    {
        "id": "world_design_aesthetics",
        "title": "8. World Design & Aesthetics",
        "checks": ["alive_world"],
        "signals": [
            _sig("environmental_art", "ui_client", "Silhouettes / themed zones / atmospheric backdrop", r"ZoneLandmarks|SanctumBackdrop|Parallax|Atmosphere|Lighting"),
            _sig("ambient_life", "ui_client", "Environmental particles / ambient motion / living props", r"ParticleEmitter|WorldAtmosphere|LandmarkMotion|CreatureMotion|ProximityPrompt"),
        ],
    },
    {
        "id": "social_viral_mechanics",
        "title": "9. Social & Viral Mechanics",
        "checks": ["engaging"],
        "signals": [
            _sig("server_broadcast", "server", "Server-wide rare-pull / world-event FireAllClients or MessagingService broadcast", r"FireAllClients|MessagingService", r"Broadcast|Announcement|Mythic|Secret|RarePull|AdminSurge|WorldBoss"),
            _sig("leaderboards_flex", "server", "OrderedDataStore leaderboards or squad inspect flex", r"OrderedDataStore|LeaderboardService|GetSortedAsync|SquadInspect"),
        ],
    },
    {
        "id": "retention_live_ops",
        "title": "10. Retention & Live Operations",
        "checks": ["engaging", "fast_gameplay"],
        "signals": [
            _sig("liveops_cadence", "src", "Seasonal events / UpdateLog / rotating packs / promo codes", r"WinterEvent|UpdateLog|Events", r"PromoCode|RedeemCode|Codes|AdminSurge|Daily", same_file=False),
            _sig("ftue_reengagement", "src", "Away / comeback catch-up + daily playtime rewards", r"Away|Offline|CatchUp", r"Daily|Playtime|Onboarding|Starter", same_file=False),
        ],
    },
    {
        "id": "technical_quality",
        "title": "11. Technical Quality & Implementation",
        "checks": ["scalable", "polished"],
        "signals": [
            _sig("server_authority", "server", "Server-authoritative service + remote packet validation", r"Service\b|init\.server", r"RemoteEvent|RemoteFunction|Packets|Remotes"),
            _sig("static_and_tests", "qa", "Automated Lune/pytest suite + selene/luau-lsp static checks", r"selene", r"luau-lsp|stylua|lune"),
        ],
    },
]


def _classify_scope(rel_posix: str) -> set[str]:
    low = rel_posix.lower()
    scopes = {"all"}
    if low.startswith("src/"):
        scopes.add("src")
        if low.startswith(("src/ui/", "src/client/")) or ".client." in low:
            scopes.update({"ui_client", "ui_qa"})
        if low.startswith("src/server/") or ".server." in low:
            scopes.add("server")
        if low.startswith("src/shared/"):
            scopes.add("shared")
    elif low.startswith(("tests/", "tools/")):
        scopes.update({"qa", "ui_qa"})
    return scopes


def _collect_source_files(game_root: Path) -> list[tuple[str, set[str], str]]:
    """Read authored game source/test/QA files only (no vendor packages/docs/art)."""
    files: list[tuple[str, set[str], str]] = []
    if not game_root.is_dir():
        return files

    for folder, exts, qa_only in (
        ("src", {".luau", ".lua"}, False),
        ("tests", {".luau", ".lua", ".py"}, False),
        ("tools", {".py", ".sh", ".luau"}, True),
    ):
        sub = game_root / folder
        if not sub.is_dir():
            continue
        for path in sorted(sub.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in exts:
                continue
            if qa_only and not QA_TOOL_RE.match(path.name):
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            rel = path.relative_to(game_root).as_posix()
            cleaned = _strip_luau_comments(text) if path.suffix.lower() in {".luau", ".lua"} else text
            files.append((rel, _classify_scope(rel), cleaned))
    return files


def _eval_signals(
    signals: list[SignalSpec],
    files: list[tuple[str, set[str], str]],
) -> tuple[list[str], list[str], list[str]]:
    """Evaluate compound signals within their required scope."""
    matched: list[str] = []
    missing: list[str] = []
    evidence_files: list[str] = []
    seen_files: set[str] = set()

    for sid, scope, same_file, desc, regexes in signals:
        if same_file:
            hit_files = [
                rel
                for rel, scopes, content in files
                if scope in scopes and all(rx.search(content) for rx in regexes)
            ]
        else:
            scoped = [(rel, content) for rel, scopes, content in files if scope in scopes]
            hit_files = []
            all_present = True
            for rx in regexes:
                part_hits = [rel for rel, content in scoped if rx.search(content)]
                if not part_hits:
                    all_present = False
                    break
                hit_files.extend(part_hits[:2])
            if not all_present:
                hit_files = []
        if hit_files:
            matched.append(f"{sid}: {desc}")
            for rel in hit_files[:3]:
                if rel not in seen_files:
                    seen_files.add(rel)
                    evidence_files.append(rel)
        else:
            missing.append(f"{sid}: {desc}")
    return matched, missing, evidence_files


def audit_game(game_root: Path) -> dict[str, Any]:
    """Run deterministic 11-pillar + 9-measurable-check audit on a game root."""
    root = game_root.resolve()
    if not root.is_dir():
        return {
            "ok": False,
            "game": root.name,
            "file_count": 0,
            "overall_score": 0.0,
            "pillar_count": len(PILLAR_SPECS),
            "pillars_passed": 0,
            "check_count": len(MEASURABLE_CHECKS),
            "checks_passed": 0,
            "pillars": [],
            "measurable_checks": [],
            "matched_files": [],
            "missing_dirs": ["src", "tests", "tools"],
            "missing_signals": [f"game directory not found: {root.name}"],
        }

    files = _collect_source_files(root)
    config_files = [
        rel for rel, _, _ in files
        if rel.lower().startswith("src/shared/config/") or (rel.lower().startswith("src/shared/") and "config" in rel.lower())
    ]

    check_results: list[dict[str, Any]] = []
    checks_by_id: dict[str, dict[str, Any]] = {}
    all_matched_files: set[str] = set()
    all_missing_signals: list[str] = []

    for spec in MEASURABLE_CHECKS:
        matched, missing, ev_files = _eval_signals(spec["signals"], files)
        # Scalable config_registries requires >=3 shared config modules
        if spec["id"] == "scalable":
            has_cfg = any(s.startswith("config_registries:") for s in matched)
            if len(config_files) < 3 and has_cfg:
                matched = [m for m in matched if not m.startswith("config_registries:")]
                missing.insert(0, f"config_registries: expected >=3 shared Config modules, found {len(config_files)}")
        total = max(len(spec["signals"]), 1)
        score = round(10.0 * len(matched) / total, 1)
        passed = len(missing) == 0
        rec = {
            "id": spec["id"],
            "weak_prompt": spec["weak_prompt"],
            "requirement": spec["requirement"],
            "score": score,
            "passed": passed,
            "matched_signals": matched,
            "missing_signals": missing,
            "evidence_files": ev_files,
        }
        check_results.append(rec)
        checks_by_id[spec["id"]] = rec
        all_matched_files.update(ev_files)
        all_missing_signals.extend(f"[{spec['id']}] {m}" for m in missing)

    pillar_results: list[dict[str, Any]] = []
    for spec in PILLAR_SPECS:
        matched, missing, ev_files = _eval_signals(spec["signals"], files)
        linked_checks = [checks_by_id[cid] for cid in spec["checks"] if cid in checks_by_id]
        sig_score = 10.0 * len(matched) / max(len(spec["signals"]), 1)
        chk_score = (sum(c["score"] for c in linked_checks) / max(len(linked_checks), 1)) if linked_checks else sig_score
        # For Social & Viral Mechanics, weight the dedicated server-broadcast + leaderboard signals directly
        if spec["id"] == "social_viral_mechanics":
            score = round(sig_score, 1)
        else:
            score = round((sig_score * 0.6) + (chk_score * 0.4), 1)
        combined_files = sorted(set(ev_files) | {f for c in linked_checks for f in c["evidence_files"]})[:6]
        all_matched_files.update(combined_files)
        for m in missing:
            all_missing_signals.append(f"[{spec['id']}] {m}")
        pillar_results.append(
            {
                "id": spec["id"],
                "title": spec["title"],
                "score": score,
                "passed": score >= 7.0 and not missing,
                "matched_signals": matched,
                "missing_signals": missing,
                "matched_files": combined_files,
            }
        )

    overall_score = round(sum(p["score"] for p in pillar_results) / max(len(pillar_results), 1), 2)
    checks_passed = sum(1 for c in check_results if c["passed"])
    pillars_passed = sum(1 for p in pillar_results if p["passed"])
    missing_dirs = [d for d in ("src", "tests", "tools") if not (root / d).is_dir()]

    return {
        "ok": len(files) > 0 and checks_passed == len(check_results) and pillars_passed == len(pillar_results),
        "game": root.name,
        "file_count": len(files),
        "overall_score": overall_score,
        "pillar_count": len(pillar_results),
        "pillars_passed": pillars_passed,
        "check_count": len(check_results),
        "checks_passed": checks_passed,
        "pillars": pillar_results,
        "measurable_checks": check_results,
        "matched_files": sorted(all_matched_files),
        "missing_dirs": missing_dirs,
        "missing_signals": all_missing_signals,
    }


def render_markdown(report: dict[str, Any]) -> str:
    """Format an audit_game() report as a readable Markdown scorecard."""
    lines = [
        f"# Game Quality Rubric Audit — `{report['game']}`",
        "",
        f"- **Overall Score:** `{report['overall_score']}/10` "
        f"({report.get('pillars_passed', 0)}/{report['pillar_count']} pillars >=7.0, "
        f"{report.get('checks_passed', 0)}/{report['check_count']} measurable checks passing, "
        f"{report['file_count']} files scanned)",
        "",
        "## 11-Pillar Scorecard",
        "",
        "| Pillar | Score | Status | Matched Evidence | Missing Signals |",
        "|---|---:|---|---|---|",
    ]
    for p in report["pillars"]:
        status = "PASS" if p["passed"] else "GAP"
        ev = ", ".join(f"`{f}`" for f in p["matched_files"][:3]) or "—"
        miss = "; ".join(p["missing_signals"][:2]) or "—"
        lines.append(f"| {p['title']} | {p['score']}/10 | {status} | {ev} | {miss} |")

    lines.extend([
        "",
        "## Weak Prompt -> Measurable Requirement Checks",
        "",
        "| Weak Prompt | Measurable Requirement | Score | Status | Evidence Files |",
        "|---|---|---:|---|---|",
    ])
    for c in report["measurable_checks"]:
        status = "PASS" if c["passed"] else "GAP"
        ev = ", ".join(f"`{f}`" for f in c["evidence_files"][:3]) or "—"
        lines.append(f"| {c['weak_prompt']} | {c['requirement']} | {c['score']}/10 | {status} | {ev} |")

    if report["missing_signals"]:
        lines.extend(["", "## Missing Signals", ""])
        lines.extend(f"- {item}" for item in report["missing_signals"])
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit a Roblox game against the 11-pillar quality rubric.")
    parser.add_argument("--game-root", required=True, help="Path to the Roblox game directory")
    parser.add_argument("--json", action="store_true", help="Print JSON output")
    parser.add_argument("--md-out", help="Optional path to write the Markdown scorecard")
    parser.add_argument("--min-score", type=float, default=0.0, help="Optional minimum overall_score to exit 0")
    args = parser.parse_args(argv)

    report = audit_game(Path(args.game_root))
    md = render_markdown(report)
    if args.md_out:
        out_p = Path(args.md_out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(md, encoding="utf-8")

    if args.json:
        payload = dict(report)
        payload["markdown"] = md
        print(json.dumps(payload, indent=2))
    else:
        print(md, end="")

    if report["file_count"] == 0:
        return 1
    if args.min_score > 0.0 and report["overall_score"] < args.min_score:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
