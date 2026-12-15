---
type: workflow
status: active
updated: 2026-12-14
---

# Game Test-Suite Meta-Workflow (7-Layer Pyramid & Recursive Graduation)

Skills: `studio-pipeline`, `game-feel-juice`, `ui-critic-rubric`, `roblox-craft-bar`, `world-craft-bar`, `content-safety`.
Tools: `scripts/test_suite_meta_audit.py`, `scripts/escaped_defect_audit.py`, `scripts/persona_playtest.py`, `scripts/blender_scene_grader.py`, `scripts/anim_filmstrip_check.py`, `scripts/character_verify_sheet.py`, `scripts/anime_icon_sheet.py`, `scripts/map_quality_audit.py`, `scripts/discord_server_provision.py`, `scripts/gameplay_video.py`, `scripts/verify_captures.py`, `scripts/luau_slop_audit.py`, `scripts/release_parity.py`, `audio_suite_audit.py`.

owner(2026-12-13): "remember each iteration comes with improvements to our vault, to open-ros workflows and how we produce games by default so every single time we make a game, the next ones coming out faster, and better." / "Also aim to build the open-ro workflow for building the test suites for games better, not just building better test suites for the individual games themselves. You need to apply meta learning/recursive self improvement to all your work."

## Swarm Model Routing (Default)
owner(2026-12-13): "Gemini 4 Neon for the hard work, 3d models, design, code, etc... and use hydrogen 4 for reviews or faster tasks"
- **Build / Hard Craft (`gemini-4-neon-high`):** 3D stepped-voxel modeling, UI/art direction, complex Luau architecture (`R15CatalogBuilder`, `RenderStepped` FK, Weather map transformations, Audio mastering), and meta-tool creation.
- **Cold Verification / Fast Reviews (`gemini-4-hydrogen-high`):** Independent cold adversarial verification, `read_file` screenshot/filmstrip grading, content-safety checks, and fast pre-flight QA sweeps.

## The 7-Layer Roblox Game Verification Pyramid

Every Open-Ro game is scored `0-100` across all 7 layers via `python3 scripts/test_suite_meta_audit.py audit --game-root <dir> --json`:

1. **Layer 1 — Economy & Probability Monte-Carlo (`sim` + Copy Hygiene, 15 pts):**
   - Run the game's economy simulation (`./scripts/sim_economy.py --check` or `./.loop/verify sim`) proving progression pacing, chase odds, and pity curves.
   - Run copy/naming hygiene (`./scripts/check_names.py` / `playbook/checks/name-gate/NameGate.luau`) ensuring zero forbidden strings or accidental `"Discord"` wording in store copy.
2. **Layer 2 — Real-Module Server/Client Specs & Edge Fakes (`tests/*.spec.luau`, 15 pts):**
   - Require real `Server`/`Client`/`Shared` Luau modules under Lune with edge-only Roblox API fakes (never Studio mocks masking live code paths) and run `stylua --check` + `selene` + `scripts/luau_slop_audit.py`.
3. **Layer 3 — Core-Loop, Card-Flip Casino Ladder, R15 Rig & Weather E2E State Transitions (15 pts):**
   - Assert core progression loops: **Pixel-Art Card-Flip Multiplier Deck** (Silver/Gold/Diamond cards multiplying together, **ZERO 3D dice cubes**), **Glowing Seal Capsule / Cosmic Egg `[1 in ___]` Iterative Casino Escalation Ladder**, **Clean Top-3-Cards-Only Multi-Banner Summon UI** (no painted backdrop art behind featured cards), and offline cap.
   - Assert R15 rig joint integrity (`Motor6D` count `>= 15`, `baseC0` caching, `RenderStepped` FK for anchored NPCs) and dynamic Weather map transformations (`Clear`/`Snowfall`/`Rainstorm`, physical `SnowCap` coverage, player-following emitters, Low-FX scaling).
4. **Layer 4 — Frame-by-Frame Video & Filmstrip Motion Gates (15 pts):**
   - Record smooth 24fps MP4 clips per motion/feature AND extract 6-frame labeled contact sheets (`t=0.4s`, etc.) via `python3 scripts/anim_filmstrip_check.py video-to-sheet --video clip.mp4 --frames 6 --min-motion-delta 0.35 --out sheet.png --json` (or `check --frames ...` on PNG bursts; rejects `BAD_VIDEO`, `BLANK_FRAME`, and `STATIC_ANIMATION`).
5. **Layer 5 — Visual UI, ViewportFrame, Icon & Map Quality Audits (15 pts):**
   - Verify desktop (`1280x720` / `1920x1080`) and mobile (`844x390`) captures via `scripts/verify_captures.py` and `LAYOUT_AUDIT` (`overlaps=0 clipped=0`, checking `.TextFits == true`, enforced by `scripts/escaped_defect_audit.py` Check 10 along with `R15AnimBank.luau` arm-angle bounds `abs(upperArm.rx) <= 75`, `upperArm.rx + lowerArm.rx <= 150`).
   - Verify Index/Drawer/Heroes/Summon `ViewportFrame`s via `scripts/character_verify_sheet.py check-viewports` (inner 70% core sampling; synchronous `<= 8` live budget with render-signature guard) AND enforce **framed character portrait windows (`ClipsDescendants = true`)** so zero characters, weapons, or auras ever spill outside their panel borders.
   - Verify crisp 2.5D HUD icons (`55–75%` top-peek `6–10px` over edge with zero text/panel overlap) via `scripts/anime_icon_sheet.py check`.
   - Verify cel-style `Highlight` outlines, vibrant anime `Atmosphere`/`Bloom`/`SunRays`, populated 3D `SurfaceGui` leaderboards/Weather Portals (zero blank dark slabs), staged sightline hub composition + 2× content richness, pens (`>= 24x38`), `>= 100`-tri Blender stepped-voxel landmarks, and 3-band hub richness via `scripts/map_quality_audit.py audit`.
6. **Layer 6 — Audio Normalization, Volume/Mute & Copyright Audit (10 pts):**
   - Verify copyright-free House Jazz / Jazz Rap / Boom Bap BGM (`-20 LUFS`) and warm deep thwoky UI/gameplay SFX (`-14 LUFS`, `peak < -1.0 dBTP`, zero `ES_`/Epidemic Sound assets) via `audio_suite_audit.py`, plus `SoundManager` mute/volume tests.
7. **Layer 7 — Launch Readiness (15 pts):**
   - Thumbnail and ad art (`05-ads.md`, owner 2026-12-14): 2 original `1920x1080` concepts + `512x512` icon, made from competitor thumbnails, a Studio screenshot of our own character and fan art; **Real IP Characters ONLY**, native character style, zero 3D dice in ads.
   - Zero-intro gameplay hover video passing `scripts/gameplay_video.py check` (`09-gameplay-video.md`).
   - Validated Discord server blueprint via `scripts/discord_server_provision.py --dry-run --blueprint docs/launch/discord-server-blueprint.json --state-out playbook/state/<game>.md --json` (`06-discord.md`).
   - Asset staging/parity (`stage_studio_assets.py --all --strict` / `scripts/release_parity.py`).

## Recursive Escaped-Defect Graduation Loop

Every time a defect escapes unit tests and surfaces during live `:99` Studio playtesting, do NOT merely patch the one game — graduate the fix permanently into Open-Ro:

1. **Name the Defect Class:** Record exact root cause and proof signal (e.g., `RigMotors=1` anchored server NPC freeze, `UiKitSlices` key typos, single-sided plaza `SurfaceGui`s, `UIScale`-broken `CanvasPosition.Y` culling, TopBar `Y < 46` click traps, card-vs-battlefield sprite swaps, banned `"rune"` / stale `"dice"` copy, symmetric stair-curb blockers).
2. **Graduate a Shared Python Gate:** Add or tighten a deterministic check in `open-ro/scripts/` (e.g., `escaped_defect_audit.py`, `blender_scene_grader.py`, `anim_filmstrip_check.py`, `character_verify_sheet.py`, `anime_icon_sheet.py`, `map_quality_audit.py`, `audio_suite_audit.py`, `discord_server_provision.py`) with pytest regression tests.
3. **Graduate a Reusable Luau Spec Assertion:** Add the corresponding assertion block to `scripts/test_suite_meta_audit.py scaffold` so every new or upgraded game automatically inherits the gate in `tests/meta_quality_gates.spec.luau`.
4. **Update Playbook & Vault:** Record the permanent rule in `playbook/workflows/` and compound the lesson into the vault so future runs start from the higher floor on Iteration 1.
5. **Pre-Owner Blind Persona Audit:** Run 15–20m blind cold-play persona sessions via `scripts/persona_playtest.py` (`21-synthetic-persona-playtest.md`, `playbook/personas/`) with `CaptureDebugHotkeys = OFF` AND log all 10 mandatory `audit` checks (`VISUAL_AUDIT_CHECKS`) with cited frames/evidence before `ready_for_owner=True`.
6. **Universal 4-Layer Reference:** Align cross-app testing suites with Fleet's `app-test-harness` skill and Vault `methods/testing-and-app-control.md` (Layer 1 deterministic control bridge, Layer 2 ground-truth geometry/TextFits/sightline introspection, Layer 3 24fps MP4 + 6-frame sheets, Layer 4 cold critic + blind playtest).

## Quick Commands

```sh
# Score a game's test suite & QA coverage (0-100 across 7 layers)
python3 scripts/test_suite_meta_audit.py audit --game-root /path/to/game --json

# Scaffold starter upgraded meta-quality Luau spec for any game
python3 scripts/test_suite_meta_audit.py scaffold \
    --game-root /path/to/game --game-slug my-game \
    --out /path/to/game/game/tests/meta_quality_gates.spec.luau
```
