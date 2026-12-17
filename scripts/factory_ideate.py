#!/usr/bin/env python3
"""Proactive Roblox Game & Feature Ideator for Open-Ro.

Synthesizes active Signal Inbox items, funnel drop-offs, radar backlog/deadlines,
and game state into rubric-scored NLSpecs with an adversarial critic pass:
  - ideate_game(slug, offline=True)
  - ideate_challenge(idea, game=None, offline=True)
  - ideate_next_game(offline=True)

Default --offline is deterministic; --live uses player_panel.ask_model with
opencode-go/muse-ember-1.1-free (proposer) + claude-agent/sonnet (critic).
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Callable

import factory_metrics
import factory_signals
import radar
from validate_pack import _load_json_strict

ROOT = Path(__file__).resolve().parents[1]

PROPOSER_MODEL = "opencode-go/muse-ember-1.1-free"
CRITIC_MODEL = "claude-agent/sonnet"

AXES = (
    "d1_retention_lift",
    "arpu_monetization_lift",
    "viral_discoverability",
    "build_speed_leverage",
    "verifiability",
)

GAME_SLOTS = ("core_loop", "monetization_flex", "polish_feel")
CHALLENGE_MUTATIONS = ("tighter_core_loop", "viral_monetization_twist", "fastest_high_leverage_cut")


def _score_axes(scores: dict[str, Any]) -> dict[str, Any]:
    clean: dict[str, float] = {}
    for axis in AXES:
        val = scores.get(axis, 6.0)
        try:
            num = float(val)
        except (TypeError, ValueError):
            num = 6.0
        clean[axis] = round(max(1.0, min(10.0, num)), 1)
    weights = {
        "d1_retention_lift": 0.25,
        "arpu_monetization_lift": 0.20,
        "viral_discoverability": 0.15,
        "build_speed_leverage": 0.20,
        "verifiability": 0.20,
    }
    total = sum(clean[a] * weights[a] for a in AXES)
    return {**clean, "total_score": round(total, 2)}


def _load_games(games_path: Path | None = None) -> dict[str, dict]:
    path = Path(games_path) if games_path is not None else factory_signals.default_games_path()
    if not path.is_file():
        return {}
    try:
        data = _load_json_strict(path)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _resolve_slug(slug: str, games: dict[str, dict]) -> str:
    low = re.sub(r"[^a-z0-9-]+", "-", slug.strip().lower()).strip("-")
    for key, entry in games.items():
        if low == key or low in entry.get("aliases", []):
            return key
    return low or slug


def _read_state_note(slug: str, entry: dict) -> dict[str, Any]:
    rel = entry.get("state") or f"playbook/state/{slug}.md"
    path = ROOT / rel
    if not path.is_file():
        return {"path": str(rel), "exists": False, "open_items": [], "summary": ""}
    text = path.read_text(encoding="utf-8", errors="replace")
    section = ""
    open_items: list[str] = []
    now_items: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("## "):
            section = line[3:].strip().lower()
            continue
        if line.startswith("- "):
            if section == "open":
                open_items.append(line[2:].strip())
            elif section == "now":
                now_items.append(line[2:].strip())
    return {
        "path": str(rel),
        "exists": True,
        "now_items": now_items[:5],
        "open_items": open_items[:8],
        "summary": " | ".join(now_items[:2] or open_items[:2]),
    }


def _discover_luau_modules(entry: dict, limit: int = 24) -> list[str]:
    raw_dir = entry.get("dir")
    if not raw_dir:
        return []
    repo = Path(str(raw_dir)).expanduser()
    if not repo.is_dir():
        return []
    found: list[str] = []
    for base_name in ("src", "game/src"):
        src_dir = repo / base_name
        if not src_dir.is_dir():
            continue
        for p in sorted(src_dir.rglob("*.luau")):
            found.append(p.relative_to(repo).as_posix())
            if len(found) >= limit:
                return found
    return found


def _pick_modules(modules: list[str], keywords: tuple[str, ...], defaults: list[str]) -> list[str]:
    if not modules:
        return defaults
    hits = [m for m in modules if any(k in m.lower() for k in keywords)]
    if hits:
        return hits[:4]
    return modules[:3]


def _gather_radar_context(radar_tree: Path | None = None) -> dict[str, Any]:
    if radar_tree is not None and Path(radar_tree).is_dir():
        t = Path(radar_tree)
        backlog_path = t / "playbook" / "radar" / "backlog.md"
        backlog = [line[6:] for line in backlog_path.read_text(encoding="utf-8", errors="replace").splitlines()
                   if line.startswith("- [ ] ")] if backlog_path.is_file() else []
        deadlines_raw = factory_signals._read_json(t / "playbook" / "radar" / "deadlines.json", []) or []
        deadlines = [d for d in deadlines_raw if isinstance(d, dict)]
    else:
        backlog = radar.open_backlog()
        deadlines = radar.upcoming_deadlines()
    return {"backlog": backlog[:8], "deadlines": deadlines[:6]}


def _gather_game_context(
    slug: str,
    *,
    home: Path | None = None,
    games_path: Path | None = None,
    radar_tree: Path | None = None,
) -> dict[str, Any]:
    fhome = Path(home).expanduser() if home is not None else factory_signals.default_factory_home()
    games = _load_games(games_path)
    key = _resolve_slug(slug, games)
    entry = games.get(key, {})
    state = _read_state_note(key, entry)
    modules = _discover_luau_modules(entry)
    inbox_signals = [
        s for s in factory_signals.rank_inbox(top_k=20, home=fhome)
        if s.get("game") in (key, "portfolio")
    ]
    metrics = factory_metrics.latest(fhome, key)
    radar_ctx = _gather_radar_context(radar_tree)
    wiki_info = {"path": None, "markdown": ""}
    try:
        wiki_res = factory_signals.build_player_wiki(key, home=fhome, games_path=games_path, radar_tree=radar_tree)
        wiki_info = {"path": wiki_res.get("path"), "markdown": wiki_res.get("markdown", "")}
    except (OSError, ValueError):
        pass
    return {
        "game": key,
        "entry": entry,
        "state": state,
        "modules": modules,
        "signals": inbox_signals[:8],
        "metrics": metrics,
        "radar": radar_ctx,
        "wiki": wiki_info,
    }


ONE_WAY_PATTERN = re.compile(
    r"\b(?:datastore|setasync|updateasync|processreceipt|receipt|gamepass|game\s*pass|devproduct|"
    r"developer\s*product|economy|robux|monetiz\w*|publish|release|games\.json|currency|save\s*data|billing)\b",
    re.I,
)
SHARED_CORE_PATTERN = re.compile(
    r"\b(?:coreloop|core\s*loop|progression|config|serverscriptservice|shared|replicatedstorage|template|scaffold)\b",
    re.I,
)


def classify_merge_danger(spec: dict[str, Any]) -> dict[str, Any]:
    """Classify a Roblox NLSpec by Door Type (1-way vs 2-way) x Blast Radius -> Review Depth."""
    modules = spec.get("target_luau_modules") or []
    text = " ".join([
        str(spec.get("title") or ""),
        str(spec.get("nlspec") or ""),
        str(spec.get("slot") or ""),
        str(spec.get("mutation_type") or ""),
        " ".join(str(m) for m in modules),
    ])
    one_way_hits = sorted(set(m.group(0).lower() for m in ONE_WAY_PATTERN.finditer(text)))
    shared_hits = sorted(set(m.group(0).lower() for m in SHARED_CORE_PATTERN.finditer(text)))

    if one_way_hits:
        door_type = "1-way"
        blast_radius = "large"
        review_depth = "adversarial"
    elif shared_hits or len(modules) >= 3:
        door_type = "2-way"
        blast_radius = "large" if len(modules) >= 4 else "medium"
        review_depth = "adversarial" if blast_radius == "large" else "standard"
    else:
        door_type = "2-way"
        blast_radius = "small"
        review_depth = "fast"

    return {
        "door_type": door_type,
        "blast_radius": blast_radius,
        "review_depth": review_depth,
        "triggers": one_way_hits or shared_hits or ["isolated_ui_or_feel"],
    }


def build_smart_zone_tickets(spec: dict[str, Any], game: str | None) -> list[dict[str, Any]]:
    """Break an NLSpec into 2-4 smart-zone-bounded vertical-slice tracer-bullet tickets."""
    slug = game or spec.get("slug") or "game"
    modules = list(spec.get("target_luau_modules") or ["src/ServerScriptService/CoreLoop.server.luau"])
    server_mods = [m for m in modules if "server" in m.lower() or "config" in m.lower()] or modules[:1]
    client_mods = [m for m in modules if "client" in m.lower() or "ui" in m.lower() or "hud" in m.lower()] or modules[-1:]
    spec_title = str(spec.get("title") or spec.get("name") or "feature")[:60]

    tickets = [
        {
            "id": "T1-server-contract",
            "title": f"Server contract & Lune spec for: {spec_title}",
            "scope": "small-smart-zone",
            "target_paths": server_mods[:2],
            "verify_cmd": f"python3 scripts/factory.py gate {slug} --full",
        },
        {
            "id": "T2-client-vertical-slice",
            "title": f"Mobile-first (844x390) UI & feedback slice for: {spec_title}",
            "scope": "small-smart-zone",
            "target_paths": client_mods[:2],
            "verify_cmd": f"python3 scripts/ui_readability_check.py --root <game_dir> --json",
        },
        {
            "id": "T3-panel-and-followup",
            "title": f"Player panel verification & post-release check for {slug}",
            "scope": "small-smart-zone",
            "target_paths": ["tests/", f"playbook/state/{slug}.md"],
            "verify_cmd": f"python3 scripts/factory.py follow-up schedule {slug} && python3 scripts/factory.py follow-up check-due",
        },
    ]
    return tickets


def build_review_axes(spec: dict[str, Any], game: str | None) -> dict[str, list[str]]:
    """Dual-axis Spec vs Standards review checklist for an NLSpec."""
    criteria = [str(c) for c in (spec.get("holdout_acceptance_criteria") or [])]
    metric_check = str(spec.get("post_release_metric_check") or "")
    spec_checks = criteria[:3]
    if metric_check:
        spec_checks.append(f"Post-release metric: {metric_check}")
    if not spec_checks:
        spec_checks = [f"Player-visible behavior in {game or 'game'} matches NLSpec end-to-end."]

    danger = spec.get("merge_danger") or classify_merge_danger(spec)
    standards_checks = [
        "Server authority & DataStore safety: `scripts/server_safety_audit.py` reports 0 errors.",
        "Escaped-defect & test-suite pyramid: `scripts/escaped_defect_audit.py` + `scripts/test_suite_meta_audit.py` pass.",
        "Phone readability (844x390 at 0.65 scale): `scripts/ui_readability_check.py` reports 0 violations <11pt.",
        f"Merge danger ({danger['door_type']} / {danger['blast_radius']}): review depth = {danger['review_depth']}.",
    ]
    return {
        "spec_checks": spec_checks,
        "standards_checks": standards_checks,
    }


def _enrich_spec(spec: dict[str, Any], game: str | None) -> dict[str, Any]:
    spec["merge_danger"] = classify_merge_danger(spec)
    spec["tickets"] = build_smart_zone_tickets(spec, game)
    spec["review_axes"] = build_review_axes(spec, game)
    return spec


def _adversarial_critic_pass(spec: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    """Deterministic adversarial critic hardening an NLSpec before build."""
    nlspec_low = (spec.get("nlspec", "") + " " + spec.get("title", "")).lower()
    blind_spots: list[str] = []
    constraints: list[str] = []

    if any(w in nlspec_low for w in ("reward", "cash", "gem", "currency", "robux", "pass", "shop", "summon")):
        blind_spots.append("Client-reported amounts or unverified pass grants can be spoofed by exploiters.")
        constraints.append("Compute rewards and verify gamepass/receipt grants exclusively on the server before SaveData.")
    if any(w in nlspec_low for w in ("ui", "button", "shop", "hud", "prompt", "modal", "screen", "tap")):
        blind_spots.append("844x390 phone viewports frequently clip labels or make tap targets < 38px.")
        constraints.append("Require >=11pt effective phone text (0.65 scale) and verified tap hitboxes at 844x390.")
    if any(w in nlspec_low for w in ("transition", "telepor", "stage", "snipe", "wave", "battle")):
        blind_spots.append("Async transition states can hang on black screens or double-trigger retries.")
        constraints.append("Enforce atomic state transitions with a <=1.0s fallback recovery and single-flight debounce.")
    if not blind_spots:
        blind_spots.append("Feature may add complexity without moving first-minute reward velocity or D1 return.")
        constraints.append("Keep change behind an observable funnel event and verify via Lune spec + Studio capture.")

    if context.get("signals"):
        top_sig = context["signals"][0]
        if top_sig.get("kind") in ("script_error", "REGRESSION", "dead_button"):
            constraints.append(f"Resolve active {top_sig['kind']} ({top_sig['title'][:80]}) before shipping new surface area.")

    return {
        "model": "offline-critic",
        "verdict": "hardened",
        "blind_spots": blind_spots[:3],
        "hardened_constraints": constraints[:3],
    }


def _offline_game_specs(ctx: dict[str, Any]) -> list[dict[str, Any]]:
    game = ctx["game"]
    sigs = ctx["signals"]
    metrics = ctx["metrics"] or {}
    state_open = ctx["state"].get("open_items", [])
    modules = ctx["modules"]
    radar_items = ctx["radar"].get("backlog", [])

    top_sig = sigs[0] if sigs else None
    sig_hint = top_sig["title"] if top_sig else (state_open[0] if state_open else f"tighten first-60s reward loop in {game}")
    worst = max(metrics.get("transitions") or [], key=lambda t: t.get("lost", 0), default=None)
    exit_pct = metrics.get("first_minute_exit_pct")
    ctr_pct = metrics.get("ctr_pct")

    funnel_note = (
        f"Current funnel drop: {worst['from']} -> {worst['to']} ({worst['conversion_pct']}% conversion, {worst['lost']} lost)."
        if worst else "No funnel export yet; instrument joined -> first_reward -> core_action -> second_session."
    )
    exit_note = f" First-minute exit is {exit_pct}%." if isinstance(exit_pct, (int, float)) else ""
    ctr_note = f" Observed CTR is {ctr_pct}%." if isinstance(ctr_pct, (int, float)) else ""
    radar_note = f" Radar opportunity: {radar_items[0][:100]}." if radar_items else ""

    core_spec = {
        "slot": "core_loop",
        "title": f"Fix-first 60s loop acceleration & recovery for {game}",
        "nlspec": (
            f"Address top active friction ({sig_hint}). {funnel_note}{exit_note} "
            f"Deliver an immediate first reward within 15 seconds of spawn, guarantee atomic stage/action transitions "
            f"with a 1-second recovery fallback, and surface a clear next-best-action CTA when a player fails or stalls."
        ),
        "target_luau_modules": _pick_modules(
            modules,
            ("loop", "round", "stage", "battle", "snipe", "server", "game", "config"),
            ["src/ServerScriptService/CoreLoop.server.luau", "src/ReplicatedStorage/Config/Progression.luau"],
        ),
        "holdout_acceptance_criteria": [
            "Lune spec proves server-authoritative reward pacing and failure recovery without Studio mocks.",
            "Player panel (01, 07, 08) reaches first reward in <=4 turns with zero stuck states or black screens.",
            "Zero script errors during 20-turn Studio Play Solo session at 1920x1080 and 844x390.",
        ],
        "post_release_metric_check": (
            f"Reduce first_minute_exit_pct below 30% and raise core funnel conversion >= +5 pp within 48h; "
            f"verify via `python3 scripts/factory.py follow-up check-due`."
        ),
        "scores": _score_axes({
            "d1_retention_lift": 9.0 if (exit_pct and exit_pct > 35) or sigs else 8.0,
            "arpu_monetization_lift": 6.5,
            "viral_discoverability": 6.5,
            "build_speed_leverage": 8.5,
            "verifiability": 9.0,
        }),
    }

    monetization_spec = {
        "slot": "monetization_flex",
        "title": f"Transparent Robux value + social flex upgrade loop for {game}",
        "nlspec": (
            f"Show real Robux prices alongside soft-currency costs on every shop card and multi-pull/boost CTA.{ctr_note} "
            f"Add one high-utility starter bundle or flex pass (e.g., 2x Speed / VIP Aura / Auto-Action) with a visible "
            f"in-world badge/aura so buyers broadcast status in the lobby, driving organic peer envy."
        ),
        "target_luau_modules": _pick_modules(
            modules,
            ("shop", "pass", "monet", "product", "store", "market", "econ", "aura"),
            ["src/ServerScriptService/MonetizationService.server.luau", "src/StarterPlayer/StarterPlayerScripts/ShopUI.client.luau"],
        ),
        "holdout_acceptance_criteria": [
            "server_safety_audit passes with 0 findings (server validates ProcessReceipt and pass ownership).",
            "Careful Spender persona (08) identifies exact Robux cost and clear gameplay benefit without guessing.",
            "All shop buttons respond within 1 frame on 844x390 phone layout with >=11pt readable labels.",
        ],
        "post_release_metric_check": (
            f"Track net_robux and shop conversion step in factory_metrics over 72h; require zero server_safety regressions."
        ),
        "scores": _score_axes({
            "d1_retention_lift": 7.0,
            "arpu_monetization_lift": 9.2,
            "viral_discoverability": 7.5,
            "build_speed_leverage": 8.0,
            "verifiability": 8.5,
        }),
    }

    polish_spec = {
        "slot": "polish_feel",
        "title": f"Dead-button elimination, tactile hit-feedback & phone HUD pass for {game}",
        "nlspec": (
            f"Audit every interactive button and post-action reveal so zero taps feel dead.{radar_note} "
            f"Add immediate press tween, anticipation/impact SFX, explicit loading/result states, and phone-safe "
            f"(844x390) HUD spacing so every reward reveal feels punchy and legible."
        ),
        "target_luau_modules": _pick_modules(
            modules,
            ("ui", "hud", "card", "client", "vfx", "audio", "fx", "feel"),
            ["src/StarterPlayer/StarterPlayerScripts/HudFeedback.client.luau", "src/ReplicatedStorage/Shared/FeelJuice.luau"],
        ),
        "holdout_acceptance_criteria": [
            "ui_readability_check passes at 0.65 phone scale with 0 violations under 11pt.",
            "Replay Vision player panel reports 0 dead_button or unconfirmed-tap blockers across desktop and phone.",
            "bar_check.py passes overall_passed=true against reference captures.",
        ],
        "post_release_metric_check": (
            f"Monitor CTR ({ctr_pct if ctr_pct is not None else 'baseline'}% -> >=3.0%) and 1st-min exit via `follow-up check-due`."
        ),
        "scores": _score_axes({
            "d1_retention_lift": 8.2,
            "arpu_monetization_lift": 6.8,
            "viral_discoverability": 8.0 if (ctr_pct is not None and ctr_pct < 2.5) else 7.2,
            "build_speed_leverage": 8.5,
            "verifiability": 9.0,
        }),
    }

    specs = [core_spec, monetization_spec, polish_spec]
    for sp in specs:
        sp["critic_pass"] = _adversarial_critic_pass(sp, ctx)
        _enrich_spec(sp, game)
    return specs


def _challenge_blind_spots(idea: str, ctx: dict[str, Any] | None) -> list[str]:
    low = idea.lower()
    spots = []
    if not any(w in low for w in ("second", "minute", "loop", "reward", "fast", "hook")):
        spots.append("Time-to-first-reward is unspecified; Roblox 16+ audiences bounce within 60s without an instant hook.")
    if not any(w in low for w in ("robux", "pass", "monet", "shop", "vip", "bundle", "flex")):
        spots.append("No explicit monetization or social flex vector is attached to the core loop.")
    if not any(w in low for w in ("friend", "trade", "co-op", "steal", "share", "leaderboard", "social", "viral")):
        spots.append("Solo-only framing misses Roblox co-play/envy loops that drive organic D1 return and invites.")
    if not any(w in low for w in ("server", "verify", "test", "metric", "gate")):
        spots.append("Missing server-authority boundary and measurable post-release acceptance check.")
    if ctx and ctx.get("signals"):
        spots.append(f"Active game signal must be resolved alongside this idea: {ctx['signals'][0]['title'][:90]}.")
    return spots[:4]


def _offline_challenge_mutations(idea: str, ctx: dict[str, Any] | None) -> list[dict[str, Any]]:
    modules = ctx["modules"] if ctx else []
    game_label = ctx["game"] if ctx else "target-game"
    clean_idea = idea.strip()

    mutations = [
        {
            "mutation_type": "tighter_core_loop",
            "title": f"30-second risk/reward micro-loop around: {clean_idea[:60]}",
            "pitch": "Compress setup so players hit their first exciting choice, risk, and payout inside 30 seconds, with instant replay.",
            "nlspec": (
                f"Refocus '{clean_idea}' into a repeatable 30-second micro-loop: (1) instant entry with zero modal walls, "
                f"(2) one clear risk/timing escalation that rewards skill or nerve, (3) immediate payout reveal that feeds "
                f"a visible collection/upgrade bar, and (4) 1-tap rematch or cash-out."
            ),
            "why_stronger": "Cuts dead onboarding time, reduces 1st-minute exits, and creates short-form clippable tension moments.",
            "target_luau_modules": _pick_modules(
                modules, ("loop", "round", "server", "config"),
                ["src/ServerScriptService/LoopController.server.luau", "src/ReplicatedStorage/Config/LoopRules.luau"],
            ),
            "holdout_acceptance_criteria": [
                "First reward triggers within <=15s / <=3 player turns in Studio Play Solo.",
                "Server validates all payout/escalation state transitions with Lune unit specs.",
            ],
            "post_release_metric_check": f"Measure first_minute_exit_pct (<35%) and core conversion in {game_label} over 48h.",
            "scores": _score_axes({
                "d1_retention_lift": 9.2,
                "arpu_monetization_lift": 7.0,
                "viral_discoverability": 8.0,
                "build_speed_leverage": 8.5,
                "verifiability": 9.0,
            }),
        },
        {
            "mutation_type": "viral_monetization_twist",
            "title": f"Public flex + server-wide boost twist on: {clean_idea[:55]}",
            "pitch": "Turn individual progression into a visible server spectacle (server-wide luck/speed boost + rare visual flex) to spark peer envy and gifting.",
            "nlspec": (
                f"Augment '{clean_idea}' with a dual Robux + social flex hook: players can activate a visible server-wide "
                f"event/multiplier (announced in world + banner) or unlock an unmistakable cosmetic/aura tier displayed above their base/avatar."
            ),
            "why_stronger": "Creates organic word-of-mouth in lobbies and converts high-intent spenders without paywalling the core loop.",
            "target_luau_modules": _pick_modules(
                modules, ("shop", "pass", "aura", "event", "monet"),
                ["src/ServerScriptService/ServerBoostEvent.server.luau", "src/StarterPlayer/StarterPlayerScripts/FlexBanner.client.luau"],
            ),
            "holdout_acceptance_criteria": [
                "server_safety_audit passes with 0 trust-boundary issues on receipt/product grants.",
                "Careful Spender persona sees exact Robux price and server-wide benefit before clicking.",
            ],
            "post_release_metric_check": f"Track earned_robux delta and D1 return in {game_label} after release.",
            "scores": _score_axes({
                "d1_retention_lift": 7.8,
                "arpu_monetization_lift": 9.4,
                "viral_discoverability": 8.8,
                "build_speed_leverage": 7.5,
                "verifiability": 8.5,
            }),
        },
        {
            "mutation_type": "fastest_high_leverage_cut",
            "title": f"1-day vertical slice MVP of: {clean_idea[:60]}",
            "pitch": "Cut 70% of secondary menus/content and ship only the single signature mechanic + 1 progression sink behind full gates.",
            "nlspec": (
                f"Scope '{clean_idea}' to one playable arena/station, one upgrade sink, one Robux starter pass, and one crisp "
                f"reveal screen. Defer secondary worlds, crafting trees, and extra currencies until metrics prove >60% first-loop completion."
            ),
            "why_stronger": "Ships in hours instead of days, isolates signal cleanly in live analytics, and avoids unverified scope bloat.",
            "target_luau_modules": _pick_modules(
                modules, ("config", "init", "main", "loop"),
                ["src/ReplicatedStorage/Config/MvpConfig.luau", "src/ServerScriptService/MvpLoop.server.luau"],
            ),
            "holdout_acceptance_criteria": [
                "`factory.py gate --full` passes cleanly with zero Studio mocks.",
                "Phone (844x390) and Desktop (1920x1080) captures show complete end-to-end loop in <=10 turns.",
            ],
            "post_release_metric_check": "Run `factory.py follow-up check-due` 24h after publish to validate parity + baseline funnel.",
            "scores": _score_axes({
                "d1_retention_lift": 7.6,
                "arpu_monetization_lift": 7.2,
                "viral_discoverability": 7.4,
                "build_speed_leverage": 9.6,
                "verifiability": 9.5,
            }),
        },
    ]
    for m in mutations:
        m["critic_pass"] = _adversarial_critic_pass(m, ctx or {"signals": []})
        _enrich_spec(m, ctx["game"] if ctx else None)
    return mutations


def _offline_next_games(games: dict[str, dict], radar_ctx: dict[str, Any], signals: list[dict]) -> list[dict[str, Any]]:
    candidates = [
        {
            "base_slug": "fuse-or-bust",
            "name": "Fuse or Bust",
            "genre": "Risk-Reward Collector / Simulator",
            "hook": "Press-your-luck fusion machine where players bet collected anime/meme relics to double rarity before the core overloads—or cash out for lobby flex.",
            "why_now": "Combines high-tension 20-second clippable reveals with instant server-authoritative progression and co-op lobby cheering.",
            "scores": {"d1_retention_lift": 8.8, "arpu_monetization_lift": 9.0, "viral_discoverability": 9.1, "build_speed_leverage": 8.6, "verifiability": 9.2},
        },
        {
            "base_slug": "aura-auction-arena",
            "name": "Aura Auction Arena",
            "genre": "Social Bidding & PvE Flex",
            "hook": "Fast 45-second live server auctions for rare procedural auras and companions earned from quick boss dashes, with live lobby showcase podiums.",
            "why_now": "Turns server player count directly into social excitement, high ARPU bidding sinks, and repeatable co-play sessions.",
            "scores": {"d1_retention_lift": 8.5, "arpu_monetization_lift": 9.3, "viral_discoverability": 8.7, "build_speed_leverage": 7.9, "verifiability": 8.8},
        },
        {
            "base_slug": "heist-relay-tycoon",
            "name": "Heist Relay Tycoon",
            "genre": "Co-op Escape & Base Upgrade",
            "hook": "Grab-and-dash vault runs where friends pass loot bags like a baton while hazards escalate, banking haul into an expandable trophy vault.",
            "why_now": "Leverages Roblox intentional co-play joins and short-form funny wipeouts while keeping the base tycoon loop dirt-simple to build.",
            "scores": {"d1_retention_lift": 9.0, "arpu_monetization_lift": 8.2, "viral_discoverability": 9.2, "build_speed_leverage": 8.4, "verifiability": 8.9},
        },
    ]

    used = set(games.keys()) | {a for g in games.values() for a in g.get("aliases", [])}
    proposals: list[dict[str, Any]] = []
    radar_note = radar_ctx["backlog"][0][:90] if radar_ctx.get("backlog") else "latest Roblox platform best practices"
    signal_lesson = signals[0]["title"][:80] if signals else "zero black-screen transitions and explicit Robux pricing"

    for c in candidates:
        slug = c["base_slug"]
        n = 2
        while slug in used:
            slug = f"{c['base_slug']}-{n}"
            n += 1
        used.add(slug)
        spec = {
            "slug": slug,
            "name": c["name"],
            "genre": c["genre"],
            "hook": c["hook"],
            "why_now": f"{c['why_now']} Incorporates factory lesson ({signal_lesson}) and radar item ({radar_note}).",
            "scaffold_command": f'python3 scripts/factory.py scaffold ~/Desktop/Open-Ro/games/{slug} --name "{c["name"]}" --slug {slug} --register',
            "nlspec": (
                f"Build {c['name']} ({c['genre']}) on the Open-Ro new-game template: {c['hook']} "
                f"Server owns all RNG, currency, and pass grants; UI ships mobile-first (844x390) with >=11pt text, "
                f"transparent Robux prices, and atomic transitions with 1-second recovery."
            ),
            "target_luau_modules": [
                "src/ReplicatedStorage/Config/GameConfig.luau",
                "src/ServerScriptService/CoreLoop.server.luau",
                "src/ServerScriptService/EconomyService.server.luau",
                "src/StarterPlayer/StarterPlayerScripts/MainHud.client.luau",
            ],
            "holdout_acceptance_criteria": [
                "`factory.py gate --full` passes with 0 server_safety, escaped_defect, or ui_readability failures.",
                "Player panel (01, 07, 08) completes first reward within 4 turns and reports 0 blockers.",
                "bar_check.py certifies desktop.png and mobile.png against genre reference.",
            ],
            "post_release_metric_check": "Schedule 24h follow-up (`factory.py follow-up schedule`) and target <35% 1st-min exit & >2.5% CTR.",
            "scores": _score_axes(c["scores"]),
        }
        spec["critic_pass"] = _adversarial_critic_pass(spec, {"signals": signals})
        _enrich_spec(spec, slug)
        proposals.append(spec)
    return proposals


def _ask_live_json(ask_fn: Callable, model: str, prompt: str) -> dict | None:
    try:
        res = ask_fn(model, None, prompt)
        return res if isinstance(res, dict) else None
    except Exception:
        return None


def _apply_live_refinement(
    items: list[dict],
    *,
    kind: str,
    context_summary: str,
    ask_fn: Callable,
    proposer_model: str,
    critic_model: str,
) -> tuple[list[dict], str]:
    """Run proposer (muse-ember) + critic (claude-agent/sonnet) via player_panel.ask_model."""
    prop_prompt = (
        f"You are the Open-Ro Lead Game Proposer ({kind}). Improve these 3 Roblox NLSpecs using the live context.\n"
        f"Context: {context_summary[:1800]}\n"
        f"Drafts: {json.dumps([{k: i[k] for k in i if k in ('slot', 'mutation_type', 'slug', 'title', 'name', 'nlspec')} for i in items])}\n"
        'Return ONLY JSON: {"items": [{"title": "...", "nlspec": "...", "post_release_metric_check": "..."}]}'
    )
    prop_res = _ask_live_json(ask_fn, proposer_model, prop_prompt)
    used_live = False
    if prop_res and isinstance(prop_res.get("items"), list):
        used_live = True
        for idx, patch in enumerate(prop_res["items"][:len(items)]):
            if not isinstance(patch, dict):
                continue
            if str(patch.get("title") or "").strip():
                items[idx]["title"] = str(patch["title"]).strip()[:180]
            if str(patch.get("nlspec") or "").strip():
                items[idx]["nlspec"] = str(patch["nlspec"]).strip()[:1200]
            if str(patch.get("post_release_metric_check") or "").strip():
                items[idx]["post_release_metric_check"] = str(patch["post_release_metric_check"]).strip()[:300]

    crit_prompt = (
        f"You are the Adversarial Roblox Critic ({critic_model}). Attack blind spots (exploits, 844x390 phone UI, "
        f"weak D1/ARPU, slow verification) and score each item 1-10 on {', '.join(AXES)}.\n"
        f"Items: {json.dumps([{k: i.get(k) for k in ('title', 'name', 'nlspec')} for i in items])}\n"
        'Return ONLY JSON: {"reviews": [{"verdict": "hardened|revise", "blind_spots": ["..."], '
        '"hardened_constraints": ["..."], "scores": {"d1_retention_lift": 8, "arpu_monetization_lift": 7, '
        '"viral_discoverability": 7, "build_speed_leverage": 8, "verifiability": 9}}]}'
    )
    crit_res = _ask_live_json(ask_fn, critic_model, crit_prompt)
    if crit_res and isinstance(crit_res.get("reviews"), list):
        used_live = True
        for idx, rev in enumerate(crit_res["reviews"][:len(items)]):
            if not isinstance(rev, dict):
                continue
            if isinstance(rev.get("scores"), dict):
                items[idx]["scores"] = _score_axes(rev["scores"])
            items[idx]["critic_pass"] = {
                "model": critic_model,
                "verdict": str(rev.get("verdict") or "hardened"),
                "blind_spots": [str(x)[:200] for x in (rev.get("blind_spots") or [])[:3]] or items[idx]["critic_pass"]["blind_spots"],
                "hardened_constraints": [str(x)[:200] for x in (rev.get("hardened_constraints") or [])[:3]] or items[idx]["critic_pass"]["hardened_constraints"],
            }

    return items, ("live" if used_live else "live_fallback_offline")


def ideate_game(
    slug: str,
    *,
    offline: bool = True,
    home: Path | None = None,
    games_path: Path | None = None,
    radar_tree: Path | None = None,
    ask_fn: Callable | None = None,
) -> dict[str, Any]:
    """Synthesize active signals, funnel drop-offs, radar items, and game state into 3 NLSpecs."""
    ctx = _gather_game_context(slug, home=home, games_path=games_path, radar_tree=radar_tree)
    specs = _offline_game_specs(ctx)
    mode = "offline"
    if not offline:
        if ask_fn is None:
            import player_panel
            ask_fn = player_panel.ask_model
        summary = json.dumps({
            "game": ctx["game"],
            "signals": [{"kind": s.get("kind"), "title": s.get("title")} for s in ctx["signals"][:4]],
            "metrics": ctx["metrics"],
            "state_open": ctx["state"].get("open_items", [])[:4],
        })
        specs, mode = _apply_live_refinement(
            specs,
            kind="game_nlspecs",
            context_summary=summary,
            ask_fn=ask_fn,
            proposer_model=PROPOSER_MODEL,
            critic_model=CRITIC_MODEL,
        )
    return {
        "kind": "ideate_game",
        "game": ctx["game"],
        "mode": mode,
        "context": {
            "signal_count": len(ctx["signals"]),
            "has_metrics": ctx["metrics"] is not None,
            "state_exists": ctx["state"]["exists"],
            "radar_backlog_count": len(ctx["radar"]["backlog"]),
            "wiki_path": (ctx.get("wiki") or {}).get("path"),
        },
        "specs": [_enrich_spec(sp, ctx["game"]) for sp in specs],
    }


def ideate_challenge(
    idea: str,
    *,
    game: str | None = None,
    offline: bool = True,
    home: Path | None = None,
    games_path: Path | None = None,
    radar_tree: Path | None = None,
    ask_fn: Callable | None = None,
) -> dict[str, Any]:
    """Critique blind spots in an idea and produce 3 stronger mutations scored on 5 Roblox axes."""
    if not str(idea or "").strip():
        raise ValueError("idea must be non-empty")
    ctx = _gather_game_context(game, home=home, games_path=games_path, radar_tree=radar_tree) if game else None
    blind_spots = _challenge_blind_spots(idea, ctx)
    mutations = _offline_challenge_mutations(idea, ctx)
    mode = "offline"
    if not offline:
        if ask_fn is None:
            import player_panel
            ask_fn = player_panel.ask_model
        summary = json.dumps({"idea": idea, "game": ctx["game"] if ctx else None, "blind_spots": blind_spots})
        mutations, mode = _apply_live_refinement(
            mutations,
            kind="idea_challenge",
            context_summary=summary,
            ask_fn=ask_fn,
            proposer_model=PROPOSER_MODEL,
            critic_model=CRITIC_MODEL,
        )
    return {
        "kind": "ideate_challenge",
        "idea": idea.strip(),
        "game": ctx["game"] if ctx else None,
        "mode": mode,
        "axes": list(AXES),
        "blind_spots": blind_spots,
        "mutations": [_enrich_spec(m, ctx["game"] if ctx else None) for m in mutations],
    }


def ideate_next_game(
    *,
    offline: bool = True,
    home: Path | None = None,
    games_path: Path | None = None,
    radar_tree: Path | None = None,
    ask_fn: Callable | None = None,
) -> dict[str, Any]:
    """Propose top 3 next-game mutations with NLSpecs ready for factory.py scaffold."""
    fhome = Path(home).expanduser() if home is not None else factory_signals.default_factory_home()
    games = _load_games(games_path)
    radar_ctx = _gather_radar_context(radar_tree)
    signals = factory_signals.rank_inbox(top_k=6, home=fhome)
    proposals = _offline_next_games(games, radar_ctx, signals)
    mode = "offline"
    if not offline:
        if ask_fn is None:
            import player_panel
            ask_fn = player_panel.ask_model
        summary = json.dumps({
            "existing_games": sorted(games.keys()),
            "top_signals": [s.get("title") for s in signals[:3]],
            "radar_backlog": radar_ctx["backlog"][:4],
        })
        proposals, mode = _apply_live_refinement(
            proposals,
            kind="next_game",
            context_summary=summary,
            ask_fn=ask_fn,
            proposer_model=PROPOSER_MODEL,
            critic_model=CRITIC_MODEL,
        )
    proposals = [_enrich_spec(p, p.get("slug")) for p in proposals]
    proposals.sort(key=lambda p: -p["scores"]["total_score"])
    return {
        "kind": "ideate_next_game",
        "mode": mode,
        "axes": list(AXES),
        "proposals": proposals,
    }
