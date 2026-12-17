---
type: reference
status: active
updated: 2026-12-17
---

# Open-Ro Coding Standards & Review Rubric

This document holds **engineering judgement calls** for Two-Axis Code Review, Merge Danger classification, and the Trust Ladder. Mechanical checks live in [`scripts/validate_pack.py`](scripts/validate_pack.py), [`scripts/vault_lint.py`](scripts/vault_lint.py), and `scripts/verify_invariants.py` — run them rather than checking invariants by eye.

## 1. Deep Modules & Repo Hygiene

- **Keep interfaces small, push complexity inward:** Prefer cohesive domain modules (`scripts/studio_seat.py`, `scripts/factory_gates.py`, `scripts/factory_signals.py`, `scripts/server_safety_audit.py`) over scattered micro-helpers.
- **Deletion test:** Do not add thin single-use wrapper scripts or pass-through modules. If a script adds CLI/manifest ceremony without concentrating real logic or verification, inline it or fold it into its parent module.
- **Do not feed `scripts/factory.py`:** `scripts/factory.py` is capped at `<= 1,550` lines ([`ADR-0003`](docs/adr/0003-trust-ladder-and-factory-decomposition.md)). Extract new orchestration domains into sibling modules rather than appending inline.
- **Zero machine-specific paths:** Never commit `/home/<user>` paths into active docs, ADRs, rules, workflows, presets, decisions, or non-test scripts. Use repo-relative paths or `~/...` with `Path.expanduser()` / env overrides (`FACTORY_HOME`, `GAME_RUN_HOME`).
- **Vault & pack sync:** Use relative Markdown links (never wikilinks), include `type`/`status`/`updated` frontmatter on notes in `playbook/` and `decisions/ART-*.md`, link new docs from [`Home.md`](Home.md), and register every non-test `scripts/*.py` in [`playbook/factory.json`](playbook/factory.json).
- **Test isolation:** Never open a real X11 display, invoke real `flatpak`, or write to `~/.local/share/openro` in unit tests ([`conftest.py`](conftest.py)).

## 2. Two-Axis Code Review Protocol

Review every substantive change to Open-Ro scripts, workflows, or Roblox game code along both axes:

1. **Axis 1 — Standards:**
   - Uses exact [`GLOSSARY.md`](GLOSSARY.md) terminology and clean deep-module seams.
   - Fails closed on missing files, malformed JSON, or revoked Studio tokens (`studio_seat.py` exit `76`).
   - Leaves zero `/home/<user>` leaks, zero broken relative links, zero unregistered scripts, and clean temporary directories in tests.
   - For Luau edits: server authority on all currency/inventory mutations, `pcall`-wrapped DataStore writes, no Studio mocks on player paths, and no 2027 Roblox API regressions.
2. **Axis 2 — Spec & Player-Impact Goal:**
   - Directly advances player retention, game feel, craft parity (`>= 8.0`), or defect prevention.
   - Obeys [`SCOPE.md`](SCOPE.md) without silently reviving parked IDE tools, third-party UGC suits, procedural icons, or narrowing `ART-018` Real IP.
   - Proves the real user path (offline checks -> headless Studio dual-viewport captures -> blind Player Panel) rather than stopping at unit stubs.
3. **Review Footer:** Always state **Door** (`Two-Way`, `One-Way (Tested Update)`, or `One-Way (Owner Gate)`), **Blast Radius**, and exact verification commands run.

## 3. Merge Danger Classification

| Door | Examples | Blast Radius | Required Gate / Authority |
|---|---|---|---|
| **Two-Way** | Docs, ADRs, static audit scripts, pytest/Lune tests, behavior-preserving script decomposition, local Rojo builds, headless captures, player panel runs | Repo-local / scratch | Run `scripts/verify_invariants.py` (or `vault_lint.py` + `validate_pack.py` + `pytest`); land autonomously. |
| **One-Way (Tested Update)** | Publishing an update to an active live Roblox game (`scripts/game_run.py <game> --publish`) | Live players & live saves | Full offline gate stack + dual-viewport Studio captures (`1920x1080` & `844x390`) + two-pass Player Panel (`claude-agent/sonnet`) + post-publish `live_diff.py`. Authorized by owner (2026-12-14, [`standing-rules.md`](playbook/rules/standing-rules.md)). |
| **One-Way (Owner Gate)** | Any Robux or real-money spend, ad campaigns/budgets, Robux price changes, first public release of a new game, Discord posts, deleting/renaming owner art, changing `ART-018`, modifying harness gates without origin tags | External / financial / irreversible | **Stop and ask the owner in chat** for that specific action. |

## 4. Trust Ladder (Checks Over Prose)

Whenever a live bug, playtest defect, or API deprecation is fixed, move enforcement down to the lowest fast deterministic layer that catches it:

| Level | Mechanism | Speed | What It Catches |
|---|---|---|---|
| **L0 — Prose** | Workflow bullets, PR notes | N/A | Judgement and taste only; never rely on L0 alone for mechanical invariants. |
| **L1 — Game Unit Specs** | `lune run`, `stylua`, `selene`, `bash tools/verify.sh` | Seconds | Pure economy math, save migrations, schema invariants, UI/logic contracts. |
| **L2 — Factory Static Gates** | `validate_pack.py`, `vault_lint.py`, `escaped_defect_audit.py`, `server_safety_audit.py`, `roblox_deadline_audit.py`, `verify_invariants.py` | Seconds | Broken links, unregistered scripts, god-file growth, machine paths, money/save bugs, graduated Studio defects, 2027 Roblox API risks. |
| **L3 — Headless Studio & Bar** | `studio_seat.py`, `verify_captures.py` (`1920x1080` + `844x390`), `bar_check.py` (`>= 8.0`) | Minutes | Real rendering, phone layout/readability, camera/sightlines, visual parity against reference. |
| **L4 — Blind Player & Live Parity** | Two-pass `player_panel.py` (`claude-agent/sonnet`), `live_diff.py`, `factory_signals.py` | 10–20m | Onboarding confusion, dead buttons, pacing drops, post-release regressions. |
