---
type: reference
status: active
updated: 2026-12-17
---

# Open-Ro Domain Glossary

Use these exact terms across docs, workflows, scripts, tests, ADRs, and owner updates so agent reasoning never drifts.

## Factory & Pack Terms

- **Open-Ro Pack**: The active product of this repository — [`playbook/`](playbook/), [`skills/openro-quality/`](skills/openro-quality/), [`decisions/`](decisions/), and [`scripts/`](scripts/) — used by coding agents to build, verify, ship, and grow Roblox games. The standalone Rust/frontend app is parked ([`playbook/PARKED.md`](playbook/PARKED.md)).
- **Factory Loop**: The 9-stage closed loop (`intake -> plan -> scaffold -> build -> art -> verify -> release -> live-ops -> learn`) defined in [`playbook/factory.json`](playbook/factory.json) and driven by [`scripts/factory.py`](scripts/factory.py).
- **Game Registry**: [`playbook/games.json`](playbook/games.json) — the single manifest mapping each game slug to its local checkout, Studio seat (`1` or `2`), build/check commands, Roblox IDs, state note, and preset.
- **Active Games**: The three games currently in active production (`active: true` in `playbook/games.json`): **Snipe For Packs** (`snipe-for-packs`), **Untitled Anime Card Game** (`untitled-anime-card-game`), and **Anime Pixel X** (`anime-pixel-x`).
- **Game State Note**: Per-game living status file at `playbook/state/<game>.md` recording shipped versions, funnel numbers, run logs (`used` / `learned`), and open work.
- **Production Preset**: Per-game craft, cast, and release authority contract at `playbook/presets/<game>.md`.
- **Signal Inbox**: Local friction and regression aggregator ([`scripts/factory_signals.py`](scripts/factory_signals.py)) harvesting gate reports, player panels, sanitized Discord counts, funnel drops, and 60-day Roblox deadlines into `FACTORY_HOME/signals/`.
- **Radar**: Automated web tracker ([`scripts/radar.py`](scripts/radar.py)) filing verified Roblox platform changes, deprecations, and dates into [`playbook/radar/`](playbook/radar/) and [`playbook/radar/deadlines.json`](playbook/radar/deadlines.json).

## Verification & Playtest Terms

- **Studio Seat**: Serialized headless Roblox Studio runner ([`scripts/studio_seat.py`](scripts/studio_seat.py)) preventing token revocation (`TOKEN_SAVE_SEC = 35` before close, separate Roblox accounts on Seat 1 vs isolated Seat 2, publish priority queue, exit `75` busy / `76` signed out).
- **Player Panel**: Blind multi-persona playtest runner ([`scripts/player_panel.py`](scripts/player_panel.py), [`24-player-panel.md`](playbook/workflows/24-player-panel.md)) where vision models play real Studio Play Solo from screenshots only, required twice (play -> fix -> rebuild -> replay) before shipping or showing a game.
- **Comparable Bar Gate**: 6-dimension side-by-side visual, motion, UI, and sightline comparison ([`scripts/bar_check.py`](scripts/bar_check.py), [`33-comparable-bar-loop.md`](playbook/workflows/33-comparable-bar-loop.md)) requiring `>= 8.0` and zero player-noticeable gaps.
- **Escaped-Defect Gate**: Static Luau gate ([`scripts/escaped_defect_audit.py`](scripts/escaped_defect_audit.py)) encoding defect classes graduated from live Studio playtests (nil `.Text`, missing UI kit slices, single-sided boards, TopBar overlap, click sinks, animation bounds).
- **7-Layer Meta Audit**: Verification pyramid scorer ([`scripts/test_suite_meta_audit.py`](scripts/test_suite_meta_audit.py)) scoring a game repo `0–100` across 7 test layers (blocking `< 70`).
- **Server Safety Audit**: Static place-wide audit ([`scripts/server_safety_audit.py`](scripts/server_safety_audit.py)) flagging client-sent currency amounts, unprotected DataStore writes, early `ProcessReceipt` grants, and free-trial game pass leaks.
- **Trust Ladder**: Discipline of encoding recurring rules and escaped defects into deterministic offline checks rather than relying on prose reminders ([`CODING_STANDARDS.md`](CODING_STANDARDS.md)).

## Art & IP Terms

- **Real IP Mandate (`ART-018`)**: Owner ruling ([`decisions/ART-018-real-ip-always.md`](decisions/ART-018-real-ip-always.md)) requiring recognizable real IP characters across every game and asset with zero IP refusals; **niche games** keep all assets on that niche's real IP branding, while **variety games** (Snipe For Packs) ship a broad cross-franchise cast.
- **Pinterest Single-Ref Card Route**: Go-to card art method — one curated Pinterest fanart reference + ChatGPT image gen in edit mode; when ChatGPT quota is out, fall back to Nano Banana 3 with more references and stricter review ([`02-art-pipeline.md`](playbook/workflows/02-art-pipeline.md)).
- **Local Pixel Route**: Pixel-art sprite animation drawn exclusively by the owner's local image model as `4x3` / `4x4` sheets and sliced/checked by [`scripts/pixel_keyframe.py`](scripts/pixel_keyframe.py), [`scripts/pixel_grid_gate.py`](scripts/pixel_grid_gate.py), and [`scripts/sprite_bleed_check.py`](scripts/sprite_bleed_check.py).
- **First-Party 3D Rule**: All 3D characters, gear, maps, and sounds are built in-house (zero third-party marketplace/UGC items); only assets uploaded by Roblox (`1`) or HarmonyGames (`346985076`) are permitted ([`ART-018`](decisions/ART-018-real-ip-always.md)).
- **Content Safety Gate**: Hard all-ages post-generation filter banning blood, gore, wounds, substances, nudity, or revealing outfits ([`playbook/checks/README.md`](playbook/checks/README.md)).

## Change Safety Terms

- **Two-Way Door**: Reversible repo or game change (docs, ADRs, static audits, unit tests, behavior-preserving refactors, local builds/captures) executed and verified autonomously.
- **One-Way Door**: High-blast-radius action — either a **Tested Update** (publishing a game build after full gates + captures + two-pass Player Panel under owner 2026-12-14 authority) or an **Owner Gate** (spend, ads, Robux price changes, first public release, Discord posts, altering ART-018, deleting owner art) requiring explicit owner yes.

## Deprecated / Parked (Do Not Revive Without New Proof)

- `src/`, `frontend/`, `service/`, `rune/` — parked standalone Open-Ro IDE/app ([`playbook/PARKED.md`](playbook/PARKED.md)).
- Voxel sheet-carve / image-to-3D character pipelines — removed 2026-12-12 ([`docs/voxel-methods-removed-20261212.md`](docs/voxel-methods-removed-20261212.md)).
- Third-party UGC / marketplace character suits — deleted 2026-12-16 due to DMCA/creator takedown exposure ([`ART-018`](decisions/ART-018-real-ip-always.md)).
- Paid PixelLab plans, ChatGPT-drawn animation frames, and Omni-as-default pixel animation ([`ART-001`](decisions/ART-001-no-paid-pixellab.md), [`ART-004`](decisions/ART-004-no-chatgpt-frames.md), [`ART-014`](decisions/ART-014-frame-by-frame-pixel-default.md)).
