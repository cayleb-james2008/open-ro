# <img src="docs/logo.svg" alt="" width="28" height="28" align="absmiddle" /> Open-Ro

**An open-source Roblox game-shipping playbook, 25-skill quality pack, and deterministic QA toolchain for coding agents.**

[playbook](playbook/PLAYBOOK.md) &nbsp;·&nbsp; [QA gates](playbook/checks/README.md) &nbsp;·&nbsp; [skills](skills/openro-quality/) &nbsp;·&nbsp; [docs](https://cayleb-james2008.github.io/open-ro/) &nbsp;·&nbsp; [releases](https://github.com/cayleb-james2008/open-ro/releases) &nbsp;·&nbsp; MIT

Roblox Build and Studio's own agents can generate a first playable draft for free. Open-Ro picks up after that draft: economy tuning, reference-backed art and UI, real desktop and mobile Studio playtesting, deterministic Luau quality checks, asset upload parity, gameplay preview videos, live ops, ads, and Discord setup. Publishing, prices, ad spend, and public posts remain gated on explicit owner approval ([`playbook/rules/standing-rules.md`](playbook/rules/standing-rules.md)).

## Quick start

Paste this one-line launcher into any agent that can read repository files (OpenCode, Claude Code, Codex, Antigravity):

```text
Read playbook/PLAYBOOK.md in the open-ro repo and follow it to finish and grow <game name>.
```

The agent reads [`playbook/PLAYBOOK.md`](playbook/PLAYBOOK.md), loads the standing rules and game state, pulls the exact skill folders named on each workflow, and verifies builds against the deterministic gates below before asking for approval to ship.

## Workflows

| Focus | Workflow |
| --- | --- |
| Economy, pacing, and balance | [`playbook/workflows/01-economy-and-balance.md`](playbook/workflows/01-economy-and-balance.md) |
| Icons, UI, character art, thumbnails, pixel sprites | [`playbook/workflows/02-art-pipeline.md`](playbook/workflows/02-art-pipeline.md) |
| Studio playtest, mock audits, and UI checks | [`playbook/workflows/03-qa-and-playtest.md`](playbook/workflows/03-qa-and-playtest.md) |
| Weekly update and live ops | [`playbook/workflows/04-weekly-update-and-liveops.md`](playbook/workflows/04-weekly-update-and-liveops.md) |
| Ads planning and pacing | [`playbook/workflows/05-ads.md`](playbook/workflows/05-ads.md) |
| Discord community setup and updates | [`playbook/workflows/06-discord.md`](playbook/workflows/06-discord.md) |
| Launch loop: scout, measure, grow or kill | [`playbook/workflows/07-launch-loop.md`](playbook/workflows/07-launch-loop.md) |
| Single-question game diagnostics | [`playbook/workflows/08-ask-your-game.md`](playbook/workflows/08-ask-your-game.md) |
| Gameplay preview video (Home & game page) | [`playbook/workflows/09-gameplay-video.md`](playbook/workflows/09-gameplay-video.md) |
| Update cadence and rollout (daily / 3-day / weekly) | [`playbook/workflows/10-update-cadence.md`](playbook/workflows/10-update-cadence.md) |
| Release packaging and asset parity | [`playbook/workflows/11-release-packaging.md`](playbook/workflows/11-release-packaging.md) |
| Short-form organic clips and attribution codes | [`playbook/workflows/12-short-form-and-attribution.md`](playbook/workflows/12-short-form-and-attribution.md) |
| Game test-suite meta-workflow (7-layer pyramid & recursive graduation) | [`playbook/workflows/20-game-test-suite-meta-workflow.md`](playbook/workflows/20-game-test-suite-meta-workflow.md) |
| Player panel (several player types play, one ranked report) | [`playbook/workflows/24-player-panel.md`](playbook/workflows/24-player-panel.md) |
| Synthetic player persona playtest (6 "Steal a ___" blind profiles) | [`playbook/workflows/21-synthetic-persona-playtest.md`](playbook/workflows/21-synthetic-persona-playtest.md) |
| Stylized 3D object modeling & SOTA Roblox VFX | [`playbook/workflows/22-object-modeling-and-vfx.md`](playbook/workflows/22-object-modeling-and-vfx.md) |

QA templates: [`e2e-walkthrough-matrix.md`](playbook/workflows/templates/e2e-walkthrough-matrix.md) and [`game-feature-map.md`](playbook/workflows/templates/game-feature-map.md) (user-POV feature map covering Core Summon/Roll, Battle/Tower, AFK Rejoin, Update Log/Codes, and Shop/Progression at `1920x1080` and `844x390`).

## Deterministic checks and QA toolchain

All ship gates live under [`playbook/checks/`](playbook/checks/README.md) and [`scripts/`](scripts/):

| Check | Path | What it catches |
| --- | --- | --- |
| `NameGate` | [`playbook/checks/name-gate/NameGate.luau`](playbook/checks/name-gate/NameGate.luau) | Scans Luau string literals (skipping comments) against project-configured copy terms while preserving internal save IDs ([guide](playbook/checks/name-gate/README.md)) |
| `verify_captures.py` | [`scripts/verify_captures.py`](scripts/verify_captures.py) | Validates real Studio screenshots: PNG signature, chunk CRCs, pixel variance (rejects blank/flat frames), and exact desktop (`1920x1080`) or mobile (`844x390`, `844x448`) viewports |
| `anim_filmstrip_check.py` | [`scripts/anim_filmstrip_check.py`](scripts/anim_filmstrip_check.py) | Verifies animation/cutscene frames (`stddev >= 2.0`), computes pairwise MAD & `% changed pixels` (full frame or `--roi`), stitches labeled `t0..tN` filmstrips, and fails non-zero on `BLANK_FRAME` or `STATIC_ANIMATION` (`< 0.35` MAD) |
| `character_verify_sheet.py` | [`scripts/character_verify_sheet.py`](scripts/character_verify_sheet.py) | Samples inner 70% core of `ViewportFrame` ROIs in Index/Drawer captures (`check-viewports`, failing empty/solid slots by index) and stitches labeled Reference vs In-Game character sheets (`compare`) |
| `anime_icon_sheet.py` | [`scripts/anime_icon_sheet.py`](scripts/anime_icon_sheet.py) | Slices `3x3` icon sheets into centered `256x256` RGBA PNGs via corner-seeded flood-fill + soft edge feathering (`slice`, preserving dark comic outlines) and validates RGBA/transparency/stddev/border clipping (`check`) |
| `map_quality_audit.py` | [`scripts/map_quality_audit.py`](scripts/map_quality_audit.py) | Audits `WorldBuilder.luau` pen dimensions (`>= 24x38`), counts nontrivial `>= 100`-tri/voxel landmark `.luau` meshes (`>= 6`), and scores hub capture richness across 3 horizontal bands |
| `test_suite_meta_audit.py` | [`scripts/test_suite_meta_audit.py`](scripts/test_suite_meta_audit.py) | Scores any Roblox game repo `0-100` across the 7-Layer Verification Pyramid (`audit`) and scaffolds upgraded Lune `.spec.luau` escaped-defect gates (`scaffold`: Weather, SoundManager, R15 Motor6Ds, Dice cascades, 2.5D icons) |
| `discord_server_provision.py` | [`scripts/discord_server_provision.py`](scripts/discord_server_provision.py) | Validates `discord-server-blueprint.json` (unique channels, opt-in ping roles only, zero `@everyone`/`@here`, 5 seed posts, permanent invite schema), renders `state/<game>.md`, and supports fail-closed `--apply --token-env` |
| `persona_playtest.py` | [`scripts/persona_playtest.py`](scripts/persona_playtest.py) | Live headless `:99` X11/XTest blind playtest driver (`start`/`look`/`act`/`note`/`report`/`stop`) running 6 grounded `"Steal a ___"` personas (`playbook/personas/`) with `CaptureDebugHotkeys = OFF`, `REPORT.md`, `summary.json`, and `highlights_sheet.png` |
| `luau_slop_audit.py` | [`scripts/luau_slop_audit.py`](scripts/luau_slop_audit.py) | Read-only Trust Pyramid audit for Luau repos: >1,000-line non-test files, production `RunService:IsStudio()` mocks, legacy `wait()` / tiny or clustered `task.wait()` hacks, `--!nocheck` / `luacheck: ignore` / `:: any` bypasses, workaround comments, duplicate entry scripts/remote handlers, and missing user-POV feature maps ([guide](playbook/checks/luau-quality/README.md)) |
| `release_parity.py` | [`scripts/release_parity.py`](scripts/release_parity.py) | Proves `assets.lock.json`, local asset files (SHA-256 and byte size), and uploaded `rbxassetid://` mappings match before publish |
| `gameplay_video.py` | [`scripts/gameplay_video.py`](scripts/gameplay_video.py) | Records, trims, and verifies real gameplay preview clips so static stills or slow intro cards never ship as video |
| `pixel_frames.py` | [`scripts/pixel_frames.py`](scripts/pixel_frames.py) | Pixel animation cleanup and look checks for model-drawn frames: in-between canvases for ChatGPT edit, big-pixel grid sampling, key and fringe removal with palette snap, foot-line registration, effect split, checks for key residue, off-palette, soft alpha, holes, foot line, size drift and copied frames, PNG contact sheets, and 24 fps timelines with holds |
| `tiktok_machine.py` + `flow_omni_video.py` | [`scripts/tiktok_machine.py`](scripts/tiktok_machine.py) | On-demand 4–6 post Roblox TikTok batch workflow (ChatGPT Image Gen keyframes + Google Flow Omni 1.2 Flash 9:16 clips + FFmpeg CTA end-cards + per-video attribution codes + fail-closed account & credit guards) |
| `validate_pack.py` | [`scripts/validate_pack.py`](scripts/validate_pack.py) | CI integrity gate checking playbook workflow links, the 25-folder skill registry, referenced script paths, and the parked-tool baseline |

### Run checks and tests

```sh
# Validate playbook links, skill registry, and script paths
python3 scripts/validate_pack.py

# Run the full Python check test suite
pytest -q scripts/

# Audit a Roblox/Luau game repo (human-readable Trust Pyramid report or --json)
python3 scripts/luau_slop_audit.py /path/to/roblox-game
python3 scripts/luau_slop_audit.py /path/to/roblox-game --json

# Verify desktop and mobile Studio playtest screenshots
python3 scripts/verify_captures.py check capture-desktop.png --viewport desktop
python3 scripts/verify_captures.py check capture-mobile.png --viewport mobile

# Verify animation filmstrip motion, Index ViewportFrames, custom icons, and map quality
python3 scripts/anim_filmstrip_check.py check --dir captures/idle --out strip.png --json
python3 scripts/character_verify_sheet.py check-viewports --image index.png --grid 4,2,80,140,160,180,16,16 --json
python3 scripts/anime_icon_sheet.py check --dir art/ui --json
python3 scripts/map_quality_audit.py audit --world-luau game/src/Server/WorldBuilder.luau --meshes-dir game/src/Shared/Meshes --hub-image hub.png --json
python3 scripts/test_suite_meta_audit.py audit --game-root /path/to/roblox-game --json
python3 scripts/discord_server_provision.py --dry-run --blueprint docs/launch/discord-server-blueprint.json --json

# Verify release asset lockfile and uploaded Roblox asset mapping
python3 scripts/release_parity.py check --lock assets.lock.json --root /path/to/roblox-game
```

## Quality skill pack

[`skills/openro-quality/`](skills/openro-quality/) contains 24 focused skill folders loaded directly by workflows:

- **Art and UI:** `reference-first-craft`, `anime-art-forge`, `pixel-sprite-forge`, `pixel-animate-from-chatgpt`, `pixel-animate-local`, `pixel-keyframe`, `animated-ui-forge`, `icon-craft-bar`, `polished-hud`, `ui-style-lock`, `ui-style-recipes`, `ui-critic-rubric`, `placeholder-art-slots`, `content-safety`
- **3D modeling and world craft:** `reference-to-roblox-model`, `forma-modeling`, `hero-forge-quality`, `vfx-model-pipeline`, `world-craft-bar`
- **Gameplay and QA:** `roblox-craft-bar`, `aaa-roblox-workflows`, `studio-pipeline`, `game-feel-juice`, `trending-simulator-systems`
- **Growth and live ops:** `launch-loop`, `ads-optimizer`, `monetization-and-pages`, `watch-and-map`

## Links & license

[Releases](https://github.com/cayleb-james2008/open-ro/releases) &nbsp;·&nbsp; [Changelog](CHANGELOG.md) &nbsp;·&nbsp; [Security](SECURITY.md) &nbsp;·&nbsp; [Contributing](CONTRIBUTING.md) &nbsp;·&nbsp; [Code of Conduct](CODE_OF_CONDUCT.md) &nbsp;·&nbsp; [API notes](docs/API-V011.md)

[MIT](LICENSE). Use it, fork it, ship it.