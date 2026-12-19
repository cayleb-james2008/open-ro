---
type: workflow
status: active
updated: 2026-12-16
---

# Open-Ro Playbook

Finish, grow and run a Roblox game. Roblox Build makes the first draft; this starts after it. Keeping players is the goal.

Launcher: `Read playbook/PLAYBOOK.md in the open-ro repo and follow it to finish and grow <game name>.`

Every change to this repository (code, notes, docs, scripts) follows the [repository standard](../AGENTS.md#repository-standard).

## Start here (owner, 16 Dec)
Work on **Untitled Anime Card Game**, **Anime Pixel X** and the new game, **Snipe For Packs** (owner, 16 Dec: picked from three concepts; Steal and Smith is harvested for parts). Everything else is parked.

| Game (`<game>` in commands) | Preset | State | Studio |
|---|---|---|---|
| `snipe-for-packs` (new, launching) | `presets/snipe-for-packs.md` | `state/snipe-for-packs.md` | seat 2: `Chrono_H3X`, HarmonyGames |
| `untitled-anime-card-game` (live) | `presets/untitled-anime-card-game.md` | `state/untitled-anime-card-game.md` | seat 2: `Chrono_H3X` |
| `anime-pixel-x` (live; files say `anime-card-legends`) | `presets/anime-card-legends.md` | `state/anime-card-legends.md` | seat 1: `null_rolls`, ResonanceGames; never publish it to HarmonyGames |

Depth, launch framing, reveals, effects, characters and store art defaults: [game taste](rules/game-taste.md) (owner, 16 Dec) and the 11-pillar measurable bar in [game quality rubric](rules/game-quality-rubric.md) (`python3 scripts/game_quality_audit.py --game-root <game> --json`).

Before work, read your game's preset and state note and every file in `rules/`, and put the preset in every worker brief. Keep the state note current; copy `state/GAME-TEMPLATE.md` only when a game has none.

## The loop
```sh
python3 scripts/factory.py next <game>        # what is missing now
python3 scripts/factory.py gate <game> --full # verify: offline checks and the game's own
python3 scripts/factory.py build <game>       # release build and its proof folder
python3 scripts/player_panel.py run <game> --place <built file> --models claude-agent/sonnet  # playtest
python3 scripts/game_run.py <game>            # checks, Studio playtest, build
python3 scripts/game_run.py <game> --publish --used "..." --learned "..."   # release (authority: rules/)
python3 scripts/roblox_analytics.py <game>    # measure
```
- Always pass `--models` to the panel: the free default taps small phone buttons too low and reports working ones as dead.
- **Visual work** (owner, 14 Dec: compare it to the bar before turning it in): run `workflows/44-taste-gate.md` against the game's `docs/ART_BIBLE.md`. No game has one yet; writing it is the first taste job. Characters (owner, 14 Dec): a spec per character before sourcing or building, a reviewer names each from a game-distance render, and he approves a lineup before it ships.
- **Every UI rebuild or polish pass is mock-up-first** (owner, 2026-12-18): render desktop 1920x1080 + phone 844x390 mock-ups from the game's real assets first (3 real options + owner's pick for a new direction), image-generate hero art on flat magenta and chroma-key it, build to the mock-up's geometry, capture every screen at both sizes and clear the defect list, then a fresh image-capable reviewer verdict — passing specs is never a visual pass: [52](workflows/52-mock-up-first-ui-rebuild.md).
- **A loop is done** only after you play it with real input (walk, press E, click). Steal passed every gate with teleports and a Mine prompt that never showed.
- **Passes and products:** `scripts/roblox_products.py` ([37](workflows/37-monetization.md)). **No tool yet:** making audio (`audio_suite_audit.py` only checks it). The analytics key reads Untitled Anime Card Game only (checked 16 Dec); `roblox_analytics_key.py` makes one for another game.
- **Helpers:** Sonnet 5.5 through claude agent, Muse Ember 1.1 free, or DeepSeek V4.1 Flash 1214 through OpenCode Go. Never the paid Anthropic API.
- Numbers (speed, score, retention) follow `rules/delusional-goals.md`.
- A workflow's skills are loaded for real (Skill tool, or read the SKILL.md), and every hand-off names them.

## Pick the workflow
Files are in `workflows/`. `python3 scripts/factory.py route "a need"` searches them.

| Need | File |
|---|---|
| Factory loop, new game | `00-factory-loop.md` |
| A new game from idea to public in one day; today's charts and how crowded an idea is | `45-launch-today.md` |
| Bug, new mechanic, matching a screen, lag, a hard choice | `pstack` skill, plus the row below that fits |
| Core loop / economy | `38-core-loop-design.md`, `01-economy-and-balance.md` |
| Saves, remotes, exploits / money | `36-server-authority-and-saves.md`, `37-monetization.md` |
| First minute, funnels / phone UI and speed | `39-analytics-and-onboarding.md`, `40-mobile-ui-and-performance.md` |
| Flags, rollback / policy, translation | `41-live-ops-safety.md`, `42-policy-moderation-localization.md` |
| Taste check / art (icons, UI, characters, pixel) | `44-taste-gate.md`, `02-art-pipeline.md` |
| UI rebuild / polish pass (any screen) | `52-mock-up-first-ui-rebuild.md` |
| Pixel: fast pin, one grid, from clips | `02b-pixel-fast-path.md`, `29-pixel-art-one-grid.md`, `15-source-clip-pixelate.md` |
| UI layout / 3D models, VFX, maps | `13-ui-taste-and-presets.md`, `18-forgegui-ropilot-methods.md`; `22-object-modeling-and-vfx.md`, `19-twinplayz-blender-model-method.md`, `25-map-build.md` |
| Character auras (any character, from words) | `46-character-auras.md` |
| Animation / movement | `28-video-mocap-animation.md`, `30-movement-feel.md` |
| Achievements / events | `31-achievements.md`, `32-events.md` |
| QA / game feel / compare moving moments | `03-qa-and-playtest.md`, `26-game-feel-gate.md`, `33-comparable-bar-loop.md` |
| Whole-game audit: cold pass, verdict + ranked fix list | `53-game-audit.md`, `game-audit-quick.md` (companion: `game-audit-keywords.md`, `game-audit-items.csv`) |
| Players: panel / one deep audit / test suite | `24-player-panel.md`, `21-synthetic-persona-playtest.md`, `20-game-test-suite-meta-workflow.md` |
| Game basically done | `03b-polish-loop.md` with `03b-polish-loop-checklist.md` |
| Update run / release / packaging | `23-update-run.md`, `35-release.md`, `11-release-packaging.md` |
| Weekly live ops, cadence | `04-weekly-update-and-liveops.md`, `10-update-cadence.md` |
| Which icon or thumbnail works best (test on real players) | `47-art-testing.md` |
| Ads / video / shorts / Discord | `05-ads.md`, `09-gameplay-video.md`, `12-short-form-and-attribution.md`, `06-discord.md`, `discord-announcement-templates.md` |
| Launch and measure / ask the game | `07-launch-loop.md`, `08-ask-your-game.md` |
| Sources he sends / live-play scout / own edge | `27-source-intake.md`, `34-live-play-reference-scout.md`, `17-own-edge-loop.md` |
| Community and vibe-coding methods | `14-vibe-coding-lessons.md`, `16-community-methods.md` |
| New Roblox features, tools to build | `43-radar.md`, `radar/backlog.md` |
| One asset per session; video to R6; scenery | skills `asset-jobs`, `video-to-r6`, `roblox-cube` |

Skills live in [skills/openro-quality/](../skills/openro-quality/). Some still name the retired app's tools (`launch_loop`, `ads_propose`, `project_publish`, `asset_forge_auto`): use the workflow or script instead. The retired app is history ([PARKED.md](PARKED.md)). Release and announcement authority is only in [standing rules](rules/standing-rules.md) plus the preset; a workflow or old note cannot expand it.
