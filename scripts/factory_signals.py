#!/usr/bin/env python3
"""Open-Ro Signal Inbox, Replay Vision behavioral scanner, and Post-Release Follow-Up Checks.

Harvests local factory signals into FACTORY_HOME/signals/ (never inside a public git repo):
  - Gate reports (FACTORY_HOME/gates/<game>/latest.json)
  - Player panel REPORT.md + results.json (~/Work/scratch/player-panel/*/REPORT.md and proof/*/panel-*/REPORT.md)
  - Sanitized Discord friction counts (~/Work/scratch/openro-games/reports/*.md, zero raw handles/IDs)
  - Funnel drops from factory_metrics.latest (>35% 1st-min exit, <2.5% CTR, negative conversion delta)
  - Upcoming 60-day deadlines from playbook/radar/deadlines.md or deadlines.json

Clusters semantically (area + game + token-Jaccard >= 0.35), ranks with an attention budget
that learns from dismiss vs resolve outcomes, and runs post-release SignalReportCheck follow-ups.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import factory_metrics
import radar
from validate_pack import _load_json_strict

ROOT = Path(__file__).resolve().parents[1]

STOPWORDS = {
    "a", "an", "the", "to", "for", "of", "and", "or", "in", "on", "with", "at", "by", "from",
    "is", "are", "was", "were", "be", "been", "being", "it", "this", "that", "these", "those",
    "as", "into", "when", "while", "during", "after", "before", "no", "not", "only", "still",
    "game", "player", "players", "fix", "check", "test", "issue", "issues",
}

SEVERITY_WEIGHT = {
    "blocker": 100.0,
    "regression": 105.0,
    "major": 60.0,
    "minor": 25.0,
    "polish": 10.0,
}

DEAD_BUTTON_RE = re.compile(
    r"\b(?:did nothing|dead button|unresponsive|no visible effect|no effect|black screen|"
    r"never recovered|tap registered|missed tap|frozen|did not respond|nothing happened)\b",
    re.I,
)
SCRIPT_ERROR_SECTION_RE = re.compile(r"^##\s+Errors from the game's scripts during play\s*$", re.I)
FIXES_SECTION_RE = re.compile(r"^##\s+Fix these, in order\s*$", re.I)
EACH_PLAYER_SECTION_RE = re.compile(r"^##\s+Each player\s*$", re.I)
NUMBERED_FIX_RE = re.compile(r"^\s*(\d+)\.\s+\*\*(.+?)\*\*:\s*(.+)$")
HOME_PATH_RE = re.compile(r"/home/[^/\s]+")
DISCORD_ID_RE = re.compile(r"<@!?\d+>|@\w+|\b\d{17,20}\b")

FRICTION_CATEGORIES = {
    "crash": re.compile(r"\b(?:crash|freeze|froze|stuck|black screen|disconnect|kick)\b", re.I),
    "save": re.compile(r"\b(?:save|data loss|lost|reset|wiped|rollback|inventory)\b", re.I),
    "shop": re.compile(r"\b(?:shop|robux|gamepass|pass|price|buy|purchase|summon|pay|refund)\b", re.I),
    "ui": re.compile(r"\b(?:ui|button|tap|click|menu|screen|text|font|overlap|mobile|phone)\b", re.I),
    "balance": re.compile(r"\b(?:nerf|buff|hard|impossible|grind|rate|odds|op|unfair|slow)\b", re.I),
    "lag": re.compile(r"\b(?:lag|fps|ping|delay|slow|stutter)\b", re.I),
}

GATE_AREAS = {
    "server_safety": "scripting",
    "escaped_defect": "verify",
    "meta_audit": "verify",
    "slop_audit": "build",
    "ui_readability": "art",
    "audio_suite": "art",
    "release_parity": "release",
    "validate_pack": "learn",
    "vault_lint": "learn",
}


def default_factory_home() -> Path:
    return Path(os.environ.get("FACTORY_HOME", "~/Work/scratch/factory")).expanduser()


def default_run_home() -> Path:
    return Path(os.environ.get("GAME_RUN_HOME", "~/Work/scratch")).expanduser()


def default_data_home() -> Path:
    return Path(os.environ.get("GAME_RUN_HOME", "~/.local/share/openro")).expanduser()


def default_panel_dir() -> Path:
    return Path(os.environ.get("OPENRO_PANEL_HOME", "~/Work/scratch/player-panel")).expanduser()


def default_reports_dir() -> Path:
    return default_run_home() / "openro-games" / "reports"


def default_games_path() -> Path:
    return Path(os.environ.get("FACTORY_GAMES", str(ROOT / "playbook" / "games.json"))).expanduser()


# proposed(antigravity, 2026-12-17): refuse writing signal inbox state inside a git repository
# so player-derived signals and local telemetry never leak into public repos.
def _assert_outside_git_repo(path: Path) -> None:
    resolved = path.resolve()
    for folder in (resolved, *resolved.parents):
        if (folder / ".git" / "HEAD").is_file() or (folder / ".git").is_file():
            raise ValueError(f"refusing to write signal state inside git repository: {path}")


def signals_dir(home: Path | None = None) -> Path:
    base = Path(home).expanduser() if home is not None else default_factory_home()
    out = base / "signals"
    _assert_outside_git_repo(out)
    return out


def wiki_dir(home: Path | None = None) -> Path:
    base = Path(home).expanduser() if home is not None else default_factory_home()
    out = base / "wiki"
    _assert_outside_git_repo(out)
    return out


def _atomic_write(path: Path, text: str) -> None:
    _assert_outside_git_repo(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _read_json(path: Path, default: Any) -> Any:
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _sanitize_text(text: str) -> str:
    cleaned = HOME_PATH_RE.sub("~", str(text))
    cleaned = DISCORD_ID_RE.sub("[redacted]", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def _utc_now(now: dt.datetime | None = None) -> dt.datetime:
    if now is None:
        return dt.datetime.now(dt.timezone.utc)
    if now.tzinfo is None:
        return now.replace(tzinfo=dt.timezone.utc)
    return now.astimezone(dt.timezone.utc)


def _parse_iso_dt(value: str | None) -> dt.datetime | None:
    if not value or not isinstance(value, str):
        return None
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed.astimezone(dt.timezone.utc)
    except ValueError:
        return None


def tokenize(text: str) -> set[str]:
    tokens = {
        tok
        for tok in re.findall(r"[a-z0-9]+", str(text).lower())
        if len(tok) > 1 and tok not in STOPWORDS
    }
    return tokens


def token_jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _load_games_safe(games_path: Path | None = None) -> dict[str, dict]:
    path = Path(games_path) if games_path is not None else default_games_path()
    if not path.is_file():
        return {}
    try:
        data = _load_json_strict(path)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _infer_game_from_panel_path(report_path: Path, games: dict[str, dict]) -> str:
    parts = report_path.parts
    if "proof" in parts:
        idx = parts.index("proof")
        if idx + 1 < len(parts):
            return parts[idx + 1]
    folder_name = report_path.parent.name.lower()
    for slug, entry in games.items():
        if folder_name.startswith(slug) or any(folder_name.startswith(a) for a in entry.get("aliases", [])):
            return slug
    # Common abbreviations used in scratch panel runs
    abbrevs = {
        "apx-": "anime-pixel-x",
        "sfp-": "snipe-for-packs",
        "uacg-": "untitled-anime-card-game",
        "sas-": "steal-and-smith",
    }
    for prefix, slug in abbrevs.items():
        if folder_name.startswith(prefix):
            return slug
    return "unknown"


def _harvest_gates(home: Path, now_iso: str) -> list[dict]:
    signals: list[dict] = []
    gates_root = home / "gates"
    if not gates_root.is_dir():
        return signals
    for game_dir in sorted(gates_root.iterdir()):
        if not game_dir.is_dir():
            continue
        latest = game_dir / "latest.json"
        if not latest.is_file():
            continue
        data = _read_json(latest, None)
        if not isinstance(data, dict):
            continue
        game = str(data.get("game") or game_dir.name)
        seen_at = str(data.get("at") or now_iso)
        for entry in data.get("gates", []):
            if not isinstance(entry, dict) or entry.get("status") != "fail":
                continue
            gid = str(entry.get("id") or "gate")
            blocking = bool(entry.get("blocking"))
            tail = _sanitize_text(str(entry.get("tail") or entry.get("title") or gid))[:220]
            signals.append({
                "source": "gate",
                "source_ref": str(latest),
                "game": game,
                "area": GATE_AREAS.get(gid, "verify"),
                "kind": "gate_fail",
                "severity": "blocker" if blocking else "major",
                "title": f"Gate {gid} failed for {game}",
                "summary": f"{gid}: {tail}",
                "seen_at": seen_at,
                "tags": ["gate", gid],
                "metrics": {"blocking": blocking, "exit_code": entry.get("exit_code")},
            })
    return signals


def _harvest_panel_report(report_path: Path, games: dict[str, dict], now_iso: str) -> list[dict]:
    signals: list[dict] = []
    try:
        text = report_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return signals
    folder = report_path.parent
    panel_meta = _read_json(folder / "panel.json", {})
    results_meta = _read_json(folder / "results.json", {})
    game = str(
        (panel_meta.get("game") if isinstance(panel_meta, dict) else None)
        or _infer_game_from_panel_path(report_path, games)
    )
    mtime_iso = dt.datetime.fromtimestamp(report_path.stat().st_mtime, tz=dt.timezone.utc).isoformat()
    seen_at = mtime_iso or now_iso
    weak_aim = "often misses small buttons" in text.lower()

    # Cross-reference structured fixes if results.json/panel.json is present
    structured_fixes: dict[str, dict] = {}
    for src in (results_meta, panel_meta):
        if isinstance(src, dict) and isinstance(src.get("fixes"), list):
            for fx in src["fixes"]:
                if isinstance(fx, dict) and fx.get("fix"):
                    structured_fixes[str(fx["fix"]).strip()] = fx

    section = ""
    found_script_errors: set[str] = set()
    found_fix_titles: set[str] = set()

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if SCRIPT_ERROR_SECTION_RE.match(line):
            section = "errors"
            continue
        if FIXES_SECTION_RE.match(line):
            section = "fixes"
            continue
        if EACH_PLAYER_SECTION_RE.match(line):
            section = "players"
            continue
        if line.startswith("## "):
            section = ""
            continue

        if section == "errors" and line.startswith("- "):
            err = _sanitize_text(line[2:])
            if not err or err in found_script_errors:
                continue
            found_script_errors.add(err)
            signals.append({
                "source": "player_panel",
                "source_ref": str(report_path),
                "game": game,
                "area": "scripting",
                "kind": "script_error",
                "severity": "blocker",
                "title": f"Runtime script error in {game}",
                "summary": err[:240],
                "seen_at": seen_at,
                "tags": ["script_error", "replay_vision"],
                "metrics": {},
            })
        elif section == "fixes":
            m = NUMBERED_FIX_RE.match(raw_line)
            if not m:
                continue
            fix_title = m.group(2).strip()
            fix_why = m.group(3).strip()
            if fix_title in found_fix_titles:
                continue
            found_fix_titles.add(fix_title)
            meta = structured_fixes.get(fix_title, {})
            sev = str(meta.get("severity") or "")
            combined = f"{fix_title} {fix_why}"
            is_dead_button = bool(DEAD_BUTTON_RE.search(combined))
            is_script_err = fix_title.lower().startswith("fix the script error:")
            if not sev:
                if is_script_err or re.search(r"\b(black screen|cannot continue|stuck|never recovered|0 of \d+)\b", combined, re.I):
                    sev = "blocker"
                else:
                    sev = "major"
            if sev == "polish" and not is_dead_button:
                continue
            if is_script_err:
                err_body = _sanitize_text(fix_title.split(":", 1)[1])
                if err_body in found_script_errors:
                    continue
                found_script_errors.add(err_body)
                signals.append({
                    "source": "player_panel",
                    "source_ref": str(report_path),
                    "game": game,
                    "area": "scripting",
                    "kind": "script_error",
                    "severity": "blocker",
                    "title": f"Runtime script error in {game}",
                    "summary": err_body[:240],
                    "seen_at": seen_at,
                    "tags": ["script_error", "replay_vision"],
                    "metrics": {},
                })
                continue
            tags = ["replay_vision"]
            kind = "panel_finding"
            area = "core_loop"
            if is_dead_button:
                tags.append("dead_button")
                kind = "dead_button"
                area = "ui"
            elif re.search(r"\b(robux|price|shop|pass|summon|spend|gem)\b", combined, re.I):
                area = "monetization"
            elif re.search(r"\b(ui|hud|button|label|text|mobile|phone|screen)\b", combined, re.I):
                area = "ui"
            signals.append({
                "source": "player_panel",
                "source_ref": str(report_path),
                "game": game,
                "area": area,
                "kind": kind,
                "severity": sev if sev in ("blocker", "major") else "major",
                "title": _sanitize_text(fix_title)[:180],
                "summary": _sanitize_text(fix_why)[:240],
                "seen_at": seen_at,
                "tags": tags,
                "metrics": {"unconfirmed_aim": weak_aim and is_dead_button},
            })

    # Also check for dead-button / zero-stay / stuck behavioral signals from table/summary if no fixes emitted
    stay_match = re.search(r"Stayed to the end:\s*(\d+)\s+of\s+(\d+)", text)
    if stay_match and int(stay_match.group(2)) > 0 and int(stay_match.group(1)) == 0 and not found_fix_titles:
        signals.append({
            "source": "player_panel",
            "source_ref": str(report_path),
            "game": game,
            "area": "core_loop",
            "kind": "dead_button" if DEAD_BUTTON_RE.search(text) else "early_quit",
            "severity": "blocker",
            "title": f"0 of {stay_match.group(2)} players stayed in {game}",
            "summary": "All synthetic personas quit before the session ended in Replay Vision check.",
            "seen_at": seen_at,
            "tags": ["replay_vision", "early_quit"],
            "metrics": {"stayed": 0, "total": int(stay_match.group(2))},
        })

    # Harvest explicit script_errors from results.json if REPORT.md lacked that section
    if isinstance(results_meta, dict) and isinstance(results_meta.get("players"), list):
        for p in results_meta["players"]:
            if not isinstance(p, dict):
                continue
            for err in p.get("script_errors", []) or []:
                clean_err = _sanitize_text(str(err))
                if clean_err and clean_err not in found_script_errors:
                    found_script_errors.add(clean_err)
                    signals.append({
                        "source": "player_panel",
                        "source_ref": str(report_path),
                        "game": game,
                        "area": "scripting",
                        "kind": "script_error",
                        "severity": "blocker",
                        "title": f"Runtime script error in {game}",
                        "summary": clean_err[:240],
                        "seen_at": seen_at,
                        "tags": ["script_error", "replay_vision"],
                        "metrics": {},
                    })

    return signals


def _harvest_panels(home: Path, panel_dir: Path, games: dict[str, dict], now_iso: str) -> list[dict]:
    signals: list[dict] = []
    seen_paths: set[Path] = set()
    candidates: list[Path] = []
    if panel_dir.is_dir():
        candidates.extend(sorted(panel_dir.glob("*/REPORT.md")))
    proof_dir = home / "proof"
    if proof_dir.is_dir():
        candidates.extend(sorted(proof_dir.glob("*/*/panel-*/REPORT.md")))
    for report_path in candidates:
        resolved = report_path.resolve()
        if resolved in seen_paths or not report_path.is_file():
            continue
        seen_paths.add(resolved)
        signals.extend(_harvest_panel_report(report_path, games, now_iso))
    return signals


def _harvest_discord_reports(reports_dir: Path, now_iso: str) -> list[dict]:
    """Extract ONLY sanitized aggregate friction counts from member reports (untrusted data)."""
    signals: list[dict] = []
    if not reports_dir.is_dir():
        return signals
    for md in sorted(reports_dir.glob("*.md")):
        try:
            text = md.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        game = md.stem
        mtime_iso = dt.datetime.fromtimestamp(md.stat().st_mtime, tz=dt.timezone.utc).isoformat()
        section = "general"
        section_counts: dict[str, int] = {}
        category_counts: dict[str, int] = {}
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line or line.startswith("# "):
                continue
            if line.startswith("## "):
                sec_name = line[3:].split("(", 1)[0].strip().lower()
                section = re.sub(r"[^a-z0-9_-]+", "-", sec_name).strip("-") or "general"
                continue
            low = line.lower()
            if low.startswith("written by members of the public") or re.match(r"^nothing in the last \d+ days\.?$", low):
                continue
            # Count one item per non-empty report line without retaining any raw member text/handles/IDs.
            section_counts[section] = section_counts.get(section, 0) + 1
            for cat, pat in FRICTION_CATEGORIES.items():
                if pat.search(line):
                    category_counts[cat] = category_counts.get(cat, 0) + 1
        total_items = sum(section_counts.values())
        if total_items <= 0:
            continue
        sec_summary = ", ".join(f"{k}={v}" for k, v in sorted(section_counts.items()))
        cat_summary = ", ".join(f"{k}={v}" for k, v in sorted(category_counts.items()))
        summary = f"Aggregate counts only ({total_items} items: {sec_summary})"
        if cat_summary:
            summary += f"; categories: {cat_summary}"
        bug_count = section_counts.get("bug-reports", 0)
        sev = "blocker" if bug_count >= 5 else ("major" if bug_count >= 1 or total_items >= 3 else "minor")
        signals.append({
            "source": "discord_friction",
            "source_ref": str(md),
            "game": game,
            "area": "community",
            "kind": "friction_count",
            "severity": sev,
            "title": f"Player report friction counts for {game}",
            "summary": summary,
            "seen_at": mtime_iso or now_iso,
            "tags": ["community", "sanitized_counts", *sorted(category_counts.keys())],
            "metrics": {"total_items": total_items, "sections": section_counts, "categories": category_counts},
        })
    return signals


def _harvest_metrics(home: Path, games: dict[str, dict], now_iso: str) -> list[dict]:
    signals: list[dict] = []
    keys = set(games.keys())
    metrics_root = home / "metrics"
    if metrics_root.is_dir():
        keys.update(p.name for p in metrics_root.iterdir() if p.is_dir())
    for key in sorted(keys):
        latest = factory_metrics.latest(home, key)
        if not latest:
            continue
        end_date = str(latest.get("end") or now_iso)
        ver = latest.get("version")
        exit_pct = latest.get("first_minute_exit_pct")
        if isinstance(exit_pct, (int, float)) and exit_pct > 35.0:
            signals.append({
                "source": "metrics",
                "source_ref": f"metrics/{key}/v{ver}",
                "game": key,
                "area": "onboarding",
                "kind": "funnel_drop",
                "severity": "blocker" if exit_pct >= 50.0 else "major",
                "title": f"High 1st-min exit ({exit_pct:.1f}%) in {key} v{ver}",
                "summary": f"First-minute exit is {exit_pct:.1f}% (>35% threshold). {latest.get('action', '')}".strip(),
                "seen_at": end_date,
                "tags": ["metrics", "first_minute_exit"],
                "metrics": {"version": ver, "first_minute_exit_pct": exit_pct},
            })
        ctr = latest.get("ctr_pct")
        impr = latest.get("impressions", 0)
        if isinstance(ctr, (int, float)) and impr > 0 and ctr < 2.5:
            signals.append({
                "source": "metrics",
                "source_ref": f"metrics/{key}/v{ver}",
                "game": key,
                "area": "growth",
                "kind": "low_ctr",
                "severity": "major",
                "title": f"Low CTR ({ctr:.2f}%) in {key} v{ver}",
                "summary": f"Thumbnail/icon CTR is {ctr:.2f}% (<2.5% threshold) across {impr} impressions.",
                "seen_at": end_date,
                "tags": ["metrics", "ctr"],
                "metrics": {"version": ver, "ctr_pct": ctr, "impressions": impr},
            })
        comp = latest.get("comparison")
        if isinstance(comp, dict) and isinstance(comp.get("delta_pp"), (int, float)) and comp["delta_pp"] < 0:
            delta = comp["delta_pp"]
            signals.append({
                "source": "metrics",
                "source_ref": f"metrics/{key}/v{ver}",
                "game": key,
                "area": "core_loop",
                "kind": "conversion_regression",
                "severity": "blocker" if delta <= -10.0 else "major",
                "title": f"Funnel conversion drop ({delta:+.2f} pp) in {key} v{ver}",
                "summary": (
                    f"{comp.get('from')} -> {comp.get('to')} fell {delta:+.2f} pp "
                    f"vs v{comp.get('previous_version')} ({comp.get('previous_end')})."
                ),
                "seen_at": end_date,
                "tags": ["metrics", "conversion_drop"],
                "metrics": comp,
            })
    return signals


def _parse_deadlines_md(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    rows: list[dict] = []
    date_re = re.compile(r"\b(20\d{2}-\d{2}-\d{2})\b")
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("---"):
            continue
        m = date_re.search(line)
        if not m:
            continue
        date_str = m.group(1)
        claim = re.sub(r"^[-*|>\s]+", "", line)
        claim = re.sub(r"\s*\|\s*", " ", claim).strip()
        rows.append({"date": date_str, "claim": claim, "url": ""})
    return rows


def _harvest_deadlines(radar_tree: Path | None, now: dt.datetime) -> list[dict]:
    signals: list[dict] = []
    today = _utc_now(now).date()
    horizon = today + dt.timedelta(days=60)
    roots: list[Path] = []
    if radar_tree is not None:
        roots.append(Path(radar_tree))
    else:
        t = radar.tree_path()
        if t.is_dir():
            roots.append(t)
        roots.append(ROOT)

    items: list[dict] = []
    seen_claims: set[tuple[str, str]] = set()
    for base in roots:
        json_path = base / "playbook" / "radar" / "deadlines.json"
        if json_path.is_file():
            for row in _read_json(json_path, []) or []:
                if isinstance(row, dict) and row.get("date") and row.get("claim"):
                    key = (str(row["date"]), str(row["claim"]))
                    if key not in seen_claims:
                        seen_claims.add(key)
                        items.append(row)
        md_path = base / "playbook" / "radar" / "deadlines.md"
        for row in _parse_deadlines_md(md_path):
            key = (row["date"], row["claim"])
            if key not in seen_claims:
                seen_claims.add(key)
                items.append(row)
        if items:
            break  # prefer freshest tree when available

    for row in items:
        try:
            due = dt.date.fromisoformat(str(row["date"]))
        except ValueError:
            continue
        if not (today <= due <= horizon):
            continue
        days_left = (due - today).days
        claim = _sanitize_text(str(row["claim"]))[:220]
        signals.append({
            "source": "radar_deadline",
            "source_ref": "playbook/radar/deadlines",
            "game": "portfolio",
            "area": "platform",
            "kind": "deadline",
            "severity": "blocker" if days_left <= 7 else ("major" if days_left <= 21 else "minor"),
            "title": f"Roblox deadline {due.isoformat()} ({days_left}d)",
            "summary": claim,
            "seen_at": due.isoformat(),
            "tags": ["deadline", "platform"],
            "metrics": {"date": due.isoformat(), "days_left": days_left, "url": str(row.get("url") or "")},
        })
    return signals


def _cluster_id(area: str, game: str, seed_text: str) -> str:
    tokens = sorted(tokenize(seed_text))[:8]
    raw = f"{area}|{game}|{' '.join(tokens) or seed_text.lower()[:80]}"
    return "sig-" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:10]


def cluster_signals(raw_signals: list[dict], existing_clusters: list[dict] | None = None, *, threshold: float = 0.35) -> list[dict]:
    """Group raw signals by (area, game, token-Jaccard >= 0.35) while preserving feedback state."""
    existing_by_id = {c["id"]: c for c in (existing_clusters or []) if isinstance(c, dict) and c.get("id")}
    clusters: list[dict] = []

    for sig in raw_signals:
        area = str(sig.get("area") or "general")
        game = str(sig.get("game") or "unknown")
        text = f"{sig.get('title', '')} {sig.get('summary', '')}"
        tokens = tokenize(text)
        matched = None
        best_sim = 0.0
        for cl in clusters:
            if cl["area"] == area and cl["game"] == game:
                sim = token_jaccard(tokens, cl["_tokens"])
                if sim >= threshold and sim >= best_sim:
                    best_sim = sim
                    matched = cl
        if matched is None:
            cid = _cluster_id(area, game, text)
            while any(c["id"] == cid for c in clusters):
                cid = "sig-" + hashlib.sha1(f"{cid}:{len(clusters)}".encode()).hexdigest()[:10]
            matched = {
                "id": cid,
                "game": game,
                "area": area,
                "kind": sig.get("kind", "signal"),
                "severity": sig.get("severity", "minor"),
                "title": sig.get("title", ""),
                "summary": sig.get("summary", ""),
                "sources": [sig.get("source", "unknown")],
                "source_refs": [sig.get("source_ref", "")],
                "tags": sorted(set(sig.get("tags", []))),
                "occurrences": 1,
                "first_seen": sig.get("seen_at", ""),
                "last_seen": sig.get("seen_at", ""),
                "metrics": dict(sig.get("metrics") or {}),
                "status": "open",
                "_tokens": set(tokens),
            }
            clusters.append(matched)
        else:
            matched["occurrences"] += 1
            if sig.get("source") and sig["source"] not in matched["sources"]:
                matched["sources"].append(sig["source"])
            if sig.get("source_ref") and sig["source_ref"] not in matched["source_refs"]:
                matched["source_refs"].append(sig["source_ref"])
            matched["tags"] = sorted(set(matched["tags"]) | set(sig.get("tags", [])))
            if SEVERITY_WEIGHT.get(sig.get("severity", "minor"), 0) > SEVERITY_WEIGHT.get(matched["severity"], 0):
                matched["severity"] = sig["severity"]
                matched["title"] = sig.get("title", matched["title"])
                matched["summary"] = sig.get("summary", matched["summary"])
            if sig.get("kind") == "REGRESSION":
                matched["kind"] = "REGRESSION"
            seen = str(sig.get("seen_at") or "")
            if seen and (not matched["last_seen"] or seen > matched["last_seen"]):
                matched["last_seen"] = seen
            if seen and (not matched["first_seen"] or seen < matched["first_seen"]):
                matched["first_seen"] = seen
            matched["_tokens"] |= tokens

    out: list[dict] = []
    for cl in clusters:
        cl.pop("_tokens", None)
        prior = existing_by_id.get(cl["id"])
        if prior:
            prior_status = prior.get("status", "open")
            if prior_status == "dismissed":
                cl["status"] = "dismissed"
                cl["dismiss_reason"] = prior.get("dismiss_reason", "")
                cl["updated_at"] = prior.get("updated_at")
            elif prior_status == "resolved":
                resolved_at = _parse_iso_dt(prior.get("updated_at"))
                last_seen = _parse_iso_dt(cl.get("last_seen"))
                # Re-open only if a strictly newer run produced the same issue after resolution.
                if resolved_at and last_seen and last_seen > resolved_at:
                    cl["status"] = "open"
                    cl["reopened_from"] = prior.get("updated_at")
                else:
                    cl["status"] = "resolved"
                    cl["resolve_note"] = prior.get("resolve_note", "")
                    cl["updated_at"] = prior.get("updated_at")
        out.append(cl)
    return out


def load_inbox(home: Path | None = None) -> dict:
    sdir = signals_dir(home)
    data = _read_json(sdir / "inbox.json", {"schema": 1, "updated_at": None, "signals": []})
    if not isinstance(data, dict) or not isinstance(data.get("signals"), list):
        return {"schema": 1, "updated_at": None, "signals": []}
    return data


def save_inbox(inbox: dict, home: Path | None = None) -> Path:
    sdir = signals_dir(home)
    path = sdir / "inbox.json"
    _atomic_write(path, json.dumps(inbox, indent=2) + "\n")
    return path


def load_feedback(home: Path | None = None) -> dict:
    sdir = signals_dir(home)
    data = _read_json(sdir / "feedback.json", {"schema": 1, "area_kind": {}, "tokens": {}, "history": []})
    if not isinstance(data, dict):
        return {"schema": 1, "area_kind": {}, "tokens": {}, "history": []}
    data.setdefault("area_kind", {})
    data.setdefault("tokens", {})
    data.setdefault("history", [])
    return data


def save_feedback(feedback: dict, home: Path | None = None) -> Path:
    sdir = signals_dir(home)
    path = sdir / "feedback.json"
    _atomic_write(path, json.dumps(feedback, indent=2) + "\n")
    return path


def _feedback_adjustment(signal: dict, feedback: dict) -> float:
    key = f"{signal.get('area')}:{signal.get('kind')}"
    bucket = (feedback.get("area_kind") or {}).get(key, {})
    resolved = int(bucket.get("resolved", 0))
    dismissed = int(bucket.get("dismissed", 0))
    adj = max(-25.0, min(25.0, (resolved * 6.0) - (dismissed * 8.0)))

    tok_map = feedback.get("tokens") or {}
    tok_scores = []
    for tok in tokenize(f"{signal.get('title', '')} {signal.get('summary', '')}"):
        tb = tok_map.get(tok)
        if isinstance(tb, dict):
            tok_scores.append((int(tb.get("resolved", 0)) * 2.5) - (int(tb.get("dismissed", 0)) * 3.5))
    if tok_scores:
        adj += max(-15.0, min(15.0, sum(tok_scores) / len(tok_scores)))
    return round(adj, 2)


def score_signal(signal: dict, feedback: dict | None = None) -> float:
    sev = str(signal.get("severity") or "minor").lower()
    kind = str(signal.get("kind") or "")
    base = SEVERITY_WEIGHT.get(kind.lower(), SEVERITY_WEIGHT.get(sev, 25.0))
    if kind == "REGRESSION":
        base = 120.0
    elif kind == "script_error":
        base += 15.0
    elif kind == "dead_button":
        base += 12.0 if not (signal.get("metrics") or {}).get("unconfirmed_aim") else 4.0
    elif kind in ("funnel_drop", "conversion_regression"):
        base += 10.0
    occ = max(1, int(signal.get("occurrences") or 1))
    recurrence_boost = round(8.0 * math.log1p(occ - 1), 2)
    adj = _feedback_adjustment(signal, feedback or {})
    return round(base + recurrence_boost + adj, 2)


def rank_inbox(top_k: int = 5, *, home: Path | None = None, include_closed: bool = False) -> list[dict]:
    inbox = load_inbox(home)
    feedback = load_feedback(home)
    items = []
    for sig in inbox.get("signals", []):
        if not isinstance(sig, dict):
            continue
        if not include_closed and sig.get("status", "open") != "open":
            continue
        ranked = {**sig, "score": score_signal(sig, feedback)}
        items.append(ranked)
    items.sort(key=lambda s: (-float(s["score"]), -int(s.get("occurrences", 1)), str(s.get("id", ""))))
    return items[:top_k] if top_k > 0 else items


def add_signal_to_inbox(signal: dict, *, home: Path | None = None) -> dict:
    """Insert or merge a single signal into inbox.json immediately (used by release follow-ups)."""
    inbox = load_inbox(home)
    existing = list(inbox.get("signals", []))
    raw_list: list[dict] = []
    for item in existing:
        if item.get("status", "open") == "open":
            raw_list.append({
                "source": (item.get("sources") or ["inbox"])[0],
                "source_ref": (item.get("source_refs") or [""])[0],
                "game": item.get("game", "unknown"),
                "area": item.get("area", "general"),
                "kind": item.get("kind", "signal"),
                "severity": item.get("severity", "minor"),
                "title": item.get("title", ""),
                "summary": item.get("summary", ""),
                "seen_at": item.get("last_seen", ""),
                "tags": item.get("tags", []),
                "metrics": item.get("metrics", {}),
            })
    raw_list.append(signal)
    closed = [item for item in existing if item.get("status", "open") != "open"]
    merged = cluster_signals(raw_list, existing)
    closed_ids = {c.get("id") for c in merged}
    for c in closed:
        if c.get("id") not in closed_ids:
            merged.append(c)
    inbox["signals"] = merged
    inbox["updated_at"] = _utc_now().isoformat()
    save_inbox(inbox, home)
    feedback = load_feedback(home)
    scored = sorted(
        [{**s, "score": score_signal(s, feedback)} for s in merged if s.get("status", "open") == "open"],
        key=lambda x: -x["score"],
    )
    return scored[0] if scored else signal


def _record_feedback(signal: dict, outcome: str, reason: str, home: Path | None = None) -> dict:
    fb = load_feedback(home)
    key = f"{signal.get('area')}:{signal.get('kind')}"
    bucket = fb["area_kind"].setdefault(key, {"resolved": 0, "dismissed": 0})
    bucket[outcome] = int(bucket.get(outcome, 0)) + 1
    for tok in sorted(tokenize(f"{signal.get('title', '')} {signal.get('summary', '')}"))[:12]:
        tb = fb["tokens"].setdefault(tok, {"resolved": 0, "dismissed": 0})
        tb[outcome] = int(tb.get(outcome, 0)) + 1
    fb["history"] = (fb.get("history") or [])[-199:] + [{
        "at": _utc_now().isoformat(),
        "id": signal.get("id"),
        "game": signal.get("game"),
        "area": signal.get("area"),
        "kind": signal.get("kind"),
        "outcome": outcome,
        "note": _sanitize_text(reason)[:200],
    }]
    save_feedback(fb, home)
    return fb


def _find_signal(signals: list[dict], signal_id: str) -> dict:
    matches = [s for s in signals if s.get("id") == signal_id]
    if not matches:
        matches = [s for s in signals if str(s.get("id", "")).startswith(signal_id)]
    if not matches:
        raise ValueError(f"signal not found: {signal_id}")
    if len(matches) > 1:
        raise ValueError(f"ambiguous signal prefix {signal_id!r}: matches {[m['id'] for m in matches]}")
    return matches[0]


def dismiss_signal(signal_id: str, reason: str = "", *, home: Path | None = None) -> dict:
    inbox = load_inbox(home)
    sig = _find_signal(inbox.get("signals", []), signal_id)
    sig["status"] = "dismissed"
    sig["dismiss_reason"] = _sanitize_text(reason)[:240]
    sig["updated_at"] = _utc_now().isoformat()
    save_inbox(inbox, home)
    _record_feedback(sig, "dismissed", reason, home)
    return sig


def resolve_signal(signal_id: str, note: str = "", *, home: Path | None = None) -> dict:
    inbox = load_inbox(home)
    sig = _find_signal(inbox.get("signals", []), signal_id)
    sig["status"] = "resolved"
    sig["resolve_note"] = _sanitize_text(note)[:240]
    sig["updated_at"] = _utc_now().isoformat()
    save_inbox(inbox, home)
    _record_feedback(sig, "resolved", note, home)
    return sig


def scan_all(
    *,
    home: Path | None = None,
    games_path: Path | None = None,
    panel_dir: Path | None = None,
    reports_dir: Path | None = None,
    radar_tree: Path | None = None,
    now: dt.datetime | None = None,
) -> dict:
    """Harvest all signal sources, cluster semantically, rank, and persist inbox.json."""
    fhome = Path(home).expanduser() if home is not None else default_factory_home()
    pdir = Path(panel_dir).expanduser() if panel_dir is not None else default_panel_dir()
    rdir = Path(reports_dir).expanduser() if reports_dir is not None else default_reports_dir()
    now_dt = _utc_now(now)
    now_iso = now_dt.isoformat()
    games = _load_games_safe(games_path)

    raw: list[dict] = []
    raw.extend(_harvest_gates(fhome, now_iso))
    raw.extend(_harvest_panels(fhome, pdir, games, now_iso))
    raw.extend(_harvest_discord_reports(rdir, now_iso))
    raw.extend(_harvest_metrics(fhome, games, now_iso))
    raw.extend(_harvest_deadlines(radar_tree, now_dt))

    prior = load_inbox(fhome)
    prior_signals = prior.get("signals", [])
    # Keep active manual REGRESSION signals from follow-up checks if not harvested from files
    manual_open = [
        s for s in prior_signals
        if isinstance(s, dict) and s.get("kind") == "REGRESSION" and s.get("status", "open") == "open"
    ]
    for m in manual_open:
        raw.append({
            "source": "release_followup",
            "source_ref": (m.get("source_refs") or ["followup"])[0],
            "game": m.get("game", "unknown"),
            "area": m.get("area", "release"),
            "kind": "REGRESSION",
            "severity": m.get("severity", "blocker"),
            "title": m.get("title", ""),
            "summary": m.get("summary", ""),
            "seen_at": m.get("last_seen", now_iso),
            "tags": m.get("tags", ["regression"]),
            "metrics": m.get("metrics", {}),
        })

    clustered = cluster_signals(raw, prior_signals)
    inbox = {"schema": 1, "updated_at": now_iso, "raw_count": len(raw), "signals": clustered}
    save_inbox(inbox, fhome)
    ranked = rank_inbox(top_k=5, home=fhome)
    return {
        "updated_at": now_iso,
        "raw_count": len(raw),
        "cluster_count": len(clustered),
        "open_count": sum(1 for s in clustered if s.get("status", "open") == "open"),
        "top": ranked,
        "signals": clustered,
    }


def _read_publish_history(data_home: Path | None = None, run_home: Path | None = None) -> list[dict]:
    dhome = Path(data_home).expanduser() if data_home is not None else default_data_home()
    rhome = Path(run_home).expanduser() if run_home is not None else default_run_home()
    rows: list[dict] = []
    seen: set[tuple[Any, Any, Any]] = set()
    for log in dict.fromkeys((rhome / "game-runs.jsonl", dhome / "game-runs.jsonl")):
        if not log.is_file():
            continue
        for line in log.read_bytes().decode("utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(row, dict) and row.get("game"):
                key = (row.get("game"), row.get("version"), row.get("sha256"))
                if key not in seen:
                    seen.add(key)
                    rows.append(row)
    return rows


def _followups_path(home: Path | None = None) -> Path:
    return signals_dir(home) / "followups.json"


def _load_followups(home: Path | None = None) -> dict:
    data = _read_json(_followups_path(home), {"schema": 1, "checks": []})
    if not isinstance(data, dict) or not isinstance(data.get("checks"), list):
        return {"schema": 1, "checks": []}
    return data


def _save_followups(data: dict, home: Path | None = None) -> Path:
    path = _followups_path(home)
    _atomic_write(path, json.dumps(data, indent=2) + "\n")
    return path


def schedule_release_followup(
    game: str | None = None,
    *,
    version: int | None = None,
    delay_hours: float = 24.0,
    home: Path | None = None,
    data_home: Path | None = None,
    run_home: Path | None = None,
    now: dt.datetime | None = None,
) -> list[dict]:
    """Schedule SignalReportCheck follow-ups from game-runs.jsonl releases."""
    fhome = Path(home).expanduser() if home is not None else default_factory_home()
    rows = _read_publish_history(data_home, run_home)
    latest_by_game: dict[str, dict] = {}
    for row in rows:
        g = str(row.get("game"))
        if game and g != game:
            continue
        if version is not None and row.get("version") != version:
            continue
        latest_by_game[g] = row

    now_dt = _utc_now(now)
    store = _load_followups(fhome)
    checks = store["checks"]
    scheduled: list[dict] = []

    for g, row in sorted(latest_by_game.items()):
        ver = row.get("version")
        sha = row.get("sha256")
        existing = next((c for c in checks if c.get("game") == g and c.get("version") == ver and c.get("status") == "pending"), None)
        if existing:
            scheduled.append(existing)
            continue
        pub_dt = _parse_iso_dt(row.get("at")) or now_dt
        due_dt = (now_dt if delay_hours <= 0 else pub_dt + dt.timedelta(hours=float(delay_hours)))
        entry = {
            "id": f"fup-{g}-v{ver}",
            "game": g,
            "version": ver,
            "sha256": sha,
            "published_at": row.get("at"),
            "due_at": due_dt.isoformat(),
            "status": "pending",
            "created_at": now_dt.isoformat(),
        }
        checks.append(entry)
        scheduled.append(entry)

    _save_followups(store, fhome)
    return scheduled


def _check_parity_receipt(home: Path, game: str, version: Any, sha: str | None, game_entry: dict) -> dict:
    if not sha:
        return {"ok": False, "reason": "release sha256 missing in game-runs.jsonl"}
    live_path = home / "proof" / game / sha / "live.json"
    if not live_path.is_file():
        return {"ok": False, "reason": f"missing live.json parity receipt at {live_path}"}
    live = _read_json(live_path, {})
    if not isinstance(live, dict) or live.get("ok") is not True:
        return {"ok": False, "reason": "live.json parity check did not pass"}
    if live.get("sha256") != sha or (version is not None and live.get("version") != version):
        return {"ok": False, "reason": f"live.json version/sha mismatch (got v{live.get('version')})"}
    if int(live.get("same", 0) or 0) <= 0:
        return {"ok": False, "reason": "live.json reports 0 matching scripts"}
    if game_entry.get("placeId") and live.get("place") and live.get("place") != game_entry["placeId"]:
        return {"ok": False, "reason": "live.json placeId mismatch"}
    if game_entry.get("universeId") and live.get("universe") and live.get("universe") != game_entry["universeId"]:
        return {"ok": False, "reason": "live.json universeId mismatch"}
    return {"ok": True, "path": str(live_path), "same": live.get("same")}


def _check_metrics_regression(home: Path, game: str, version: Any) -> dict:
    obs, _broken = factory_metrics.observations(home, game)
    if not obs:
        return {"ok": True, "status": "no_metrics"}
    current = next((r for r in obs if version is None or r.get("version") == version), None)
    if current is None:
        return {"ok": True, "status": "no_metrics_for_version"}
    prior = next((r for r in obs if r.get("version") != current.get("version") and r.get("version", 0) < current.get("version", 0)), None)
    summary = factory_metrics.latest(home, game, current.get("version"), current=current)
    reasons: list[str] = []
    if summary and isinstance(summary.get("comparison"), dict):
        delta_pp = summary["comparison"].get("delta_pp")
        if isinstance(delta_pp, (int, float)) and delta_pp < 0:
            reasons.append(f"funnel conversion delta {delta_pp:+.2f} pp vs v{summary['comparison'].get('previous_version')}")
    if prior:
        cur_exit = current.get("first_minute_exit_pct")
        pre_exit = prior.get("first_minute_exit_pct")
        if isinstance(cur_exit, (int, float)) and isinstance(pre_exit, (int, float)) and (cur_exit - pre_exit) > 5.0:
            reasons.append(f"1st-min exit rose {cur_exit - pre_exit:+.1f} pp ({pre_exit}% -> {cur_exit}%)")
        cur_d1 = current.get("d1_pct")
        pre_d1 = prior.get("d1_pct")
        if isinstance(cur_d1, (int, float)) and isinstance(pre_d1, (int, float)) and (cur_d1 - pre_d1) < -2.0:
            reasons.append(f"D1 retention dropped {cur_d1 - pre_d1:+.1f} pp ({pre_d1}% -> {cur_d1}%)")
        if current.get("impressions") and prior.get("impressions"):
            cur_ctr = 100.0 * current["clicks"] / current["impressions"]
            pre_ctr = 100.0 * prior["clicks"] / prior["impressions"]
            if (cur_ctr - pre_ctr) <= -0.5:
                reasons.append(f"CTR dropped {cur_ctr - pre_ctr:+.2f} pp ({pre_ctr:.2f}% -> {cur_ctr:.2f}%)")
    if reasons:
        return {"ok": False, "reason": "; ".join(reasons)}
    return {"ok": True, "status": "clean", "version": current.get("version")}


def _check_fresh_gate(home: Path, game: str, published_at: str | None) -> dict:
    gate_path = home / "gates" / game / "latest.json"
    if not gate_path.is_file():
        return {"ok": False, "reason": f"missing gate report at {gate_path}"}
    report = _read_json(gate_path, None)
    if not isinstance(report, dict) or report.get("ok") is not True:
        failed = [g.get("id") for g in (report or {}).get("gates", []) if isinstance(g, dict) and g.get("status") == "fail"]
        return {"ok": False, "reason": f"latest gate failed ({', '.join(map(str, failed)) or 'ok=false'})"}
    if "checksum" in report:
        body = {k: v for k, v in report.items() if k != "checksum"}
        expected = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
        if report["checksum"] != expected:
            return {"ok": False, "reason": "latest gate checksum mismatch"}
    pub_dt = _parse_iso_dt(published_at)
    gate_dt = _parse_iso_dt(report.get("at"))
    if pub_dt and gate_dt and gate_dt < pub_dt - dt.timedelta(hours=24):
        return {"ok": False, "reason": f"gate report ({report.get('at')}) is stale relative to publish ({published_at})"}
    return {"ok": True, "at": report.get("at")}


def check_due_followups(
    *,
    home: Path | None = None,
    games_path: Path | None = None,
    now: dt.datetime | None = None,
) -> list[dict]:
    """Run all due SignalReportCheck follow-ups and emit REGRESSION signals on failure."""
    fhome = Path(home).expanduser() if home is not None else default_factory_home()
    now_dt = _utc_now(now)
    games = _load_games_safe(games_path)
    store = _load_followups(fhome)
    results: list[dict] = []

    for item in store["checks"]:
        if item.get("status") != "pending":
            continue
        due_dt = _parse_iso_dt(item.get("due_at"))
        if due_dt and due_dt > now_dt:
            continue
        game = str(item.get("game") or "")
        version = item.get("version")
        sha = item.get("sha256")
        entry = games.get(game, {})

        parity = _check_parity_receipt(fhome, game, version, sha, entry)
        metrics_chk = _check_metrics_regression(fhome, game, version)
        gate_chk = _check_fresh_gate(fhome, game, item.get("published_at"))

        failures: list[str] = []
        if not parity["ok"]:
            failures.append(f"parity: {parity['reason']}")
        if not metrics_chk["ok"]:
            failures.append(f"metrics: {metrics_chk['reason']}")
        if not gate_chk["ok"]:
            failures.append(f"gate: {gate_chk['reason']}")

        item["checked_at"] = now_dt.isoformat()
        item["checks"] = {"parity": parity, "metrics": metrics_chk, "gate": gate_chk}
        if failures:
            item["status"] = "failed"
            item["failures"] = failures
            sig = add_signal_to_inbox(
                {
                    "source": "release_followup",
                    "source_ref": item["id"],
                    "game": game,
                    "area": "release",
                    "kind": "REGRESSION",
                    "severity": "blocker",
                    "title": f"REGRESSION in {game} v{version} post-release check",
                    "summary": "; ".join(failures),
                    "seen_at": now_dt.isoformat(),
                    "tags": ["regression", "post_release", "followup"],
                    "metrics": {"version": version, "sha256": sha, "failures": failures},
                },
                home=fhome,
            )
            item["emitted_signal_id"] = sig.get("id")
        else:
            item["status"] = "passed"
            item["failures"] = []
        results.append(item)

    _save_followups(store, fhome)
    return results


@dataclass
class SignalReportCheck:
    """Post-release verification controller tying game-runs.jsonl to parity, metrics, and gates."""

    home: Path | None = None
    games_path: Path | None = None
    data_home: Path | None = None
    run_home: Path | None = None

    def schedule(self, game: str | None = None, *, version: int | None = None, delay_hours: float = 24.0,
                 now: dt.datetime | None = None) -> list[dict]:
        return schedule_release_followup(
            game, version=version, delay_hours=delay_hours,
            home=self.home, data_home=self.data_home, run_home=self.run_home, now=now,
        )

    def check_due(self, *, now: dt.datetime | None = None) -> list[dict]:
        return check_due_followups(home=self.home, games_path=self.games_path, now=now)


def build_player_wiki(
    game: str,
    *,
    home: Path | None = None,
    games_path: Path | None = None,
    panel_dir: Path | None = None,
    reports_dir: Path | None = None,
    radar_tree: Path | None = None,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    """Distill recurring panel findings, sanitized friction counts, and funnel metrics into FACTORY_HOME/wiki/<game>.md."""
    fhome = Path(home).expanduser() if home is not None else default_factory_home()
    wdir = wiki_dir(fhome)
    out_path = wdir / f"{game}.md"
    _assert_outside_git_repo(out_path)

    inbox = load_inbox(fhome)
    if not inbox.get("signals"):
        scan_all(
            home=fhome,
            games_path=games_path,
            panel_dir=panel_dir,
            reports_dir=reports_dir,
            radar_tree=radar_tree,
            now=now,
        )
        inbox = load_inbox(fhome)

    feedback = load_feedback(fhome)
    game_signals = [
        {**s, "score": score_signal(s, feedback)}
        for s in inbox.get("signals", [])
        if isinstance(s, dict) and s.get("game") == game
    ]
    game_signals.sort(key=lambda s: (-float(s["score"]), -int(s.get("occurrences", 1)), str(s.get("id", ""))))

    open_sigs = [s for s in game_signals if s.get("status", "open") == "open"]
    panel_findings = [s for s in open_sigs if "player_panel" in (s.get("sources") or []) or s.get("kind") in ("dead_button", "script_error", "panel_finding")]
    friction_themes = [s for s in game_signals if s.get("kind") == "friction_count" or "community" in (s.get("sources") or []) or "discord_friction" in (s.get("sources") or [])]
    latest_metrics = factory_metrics.latest(fhome, game)

    now_iso = _utc_now(now).isoformat()
    lines: list[str] = [
        f"# Player Pulse Wiki: {game}",
        "",
        f"Updated: {now_iso}",
        "",
        "> Private local distillation (`FACTORY_HOME/wiki`). Member reports are reduced to sanitized counts only.",
        "",
        "## Recurring Panel Findings",
    ]
    if panel_findings:
        for sig in panel_findings[:8]:
            tags = ", ".join(sig.get("tags") or [])
            lines.append(
                f"- [{sig.get('severity', 'major').upper()}] ({sig.get('occurrences', 1)}x, score={sig.get('score')}) "
                f"{_sanitize_text(sig.get('title', ''))} — {_sanitize_text(sig.get('summary', ''))}"
                + (f" [{tags}]" if tags else "")
            )
    else:
        lines.append("- No open player panel findings.")

    lines += ["", "## Sanitized Community Friction Themes"]
    if friction_themes:
        for sig in friction_themes[:5]:
            lines.append(f"- {_sanitize_text(sig.get('title', ''))}: {_sanitize_text(sig.get('summary', ''))}")
    else:
        lines.append("- No community friction counts recorded.")

    lines += ["", "## Live Funnel Metrics"]
    if latest_metrics:
        lines.append(
            f"- Version: v{latest_metrics.get('version')} ({latest_metrics.get('source')}, {latest_metrics.get('start')}..{latest_metrics.get('end')})"
        )
        if latest_metrics.get("first_minute_exit_pct") is not None:
            lines.append(f"- 1st-min exit: {latest_metrics['first_minute_exit_pct']}%")
        if latest_metrics.get("ctr_pct") is not None:
            lines.append(f"- CTR: {latest_metrics['ctr_pct']}%")
        if latest_metrics.get("d1_pct") is not None:
            lines.append(f"- D1 retention: {latest_metrics['d1_pct']}%")
        if latest_metrics.get("net_robux") is not None:
            lines.append(f"- Net Robux: {latest_metrics['net_robux']}")
        if latest_metrics.get("action"):
            lines.append(f"- Recommended action: {_sanitize_text(latest_metrics['action'])}")
        for tr in (latest_metrics.get("transitions") or [])[:6]:
            lines.append(f"  - {tr['from']} -> {tr['to']}: {tr['conversion_pct']}% ({tr['lost']} lost)")
    else:
        lines.append("- No funnel metrics recorded yet.")

    lines += ["", "## Top Active Signals"]
    if open_sigs:
        for sig in open_sigs[:8]:
            lines.append(f"- `{sig.get('id')}` [{sig.get('severity')}] {sig.get('area')}/{sig.get('kind')}: {_sanitize_text(sig.get('title', ''))}")
    else:
        lines.append("- Inbox clear for this game.")

    markdown = "\n".join(lines) + "\n"
    _atomic_write(out_path, markdown)
    return {
        "game": game,
        "path": str(out_path),
        "signal_count": len(open_sigs),
        "panel_finding_count": len(panel_findings),
        "has_metrics": latest_metrics is not None,
        "markdown": markdown,
    }
