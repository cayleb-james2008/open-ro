---
type: workflow
status: active
updated: 2026-12-15
---

# Open-Ro Playbook

How to finish, grow and run a Roblox game, for an agent (Antigravity swarm, Claude desktop, anything that can read files). First drafts come from Roblox Build and Studio's own agents. This playbook starts after that: balance, art, QA, updates, ads, Discord, retention. Discovery on Roblox is retention-ranked, so a game that keeps players is the goal, not a first draft.

**Launcher (paste to any agent):**
`Read playbook/PLAYBOOK.md in the open-ro repo and follow it to finish and grow <game name>.`

## Start here (owner, 16 Dec)
Work on **Untitled Anime Card Game**, **Anime Pixel X** and the new game, **Steal and Smith** (`"whatever this new game will be"`: confirm with him before starting a different one). Everything else is parked.

| Game | Preset | State | Studio |
|---|---|---|---|
| Steal and Smith (new, private) | `presets/steal-and-smith.md` | `state/steal-and-smith.md` | seat 2: `Chrono_H3X`, HarmonyGames |
| Untitled Anime Card Game (live) | `presets/untitled-anime-card-game.md` | `state/untitled-anime-card-game.md` | seat 2: `Chrono_H3X` |
| Anime Pixel X (live; files say `anime-card-legends`) | `presets/anime-card-legends.md` | `state/anime-card-legends.md` | seat 1: `null_rolls`, ResonanceGames; never publish it to HarmonyGames |

1. `python3 scripts/factory.py status`, then `python3 scripts/factory.py next <game>`; pick the workflow below. `status` also lists each game's private player report.
2. Before calling anything visual done: read the game's `docs/ART_BIBLE.md` (none exists yet; writing one with his yes and no pictures is the first taste job), use the `roblox-art-director` skill, and have someone who did not build it compare it side by side with the reference. Characters (owner, 14 Dec): a spec per character before sourcing or building, a reviewer must name each from a game-distance render, and he approves a lineup before it ships. Taste is the open problem.
3. Before calling a loop done: play it with real input (walk, press E, click). Steal passed every gate while it had teleports and a Mine prompt that never showed.
4. No tool yet for: creating passes or products (workflow 37 by hand), making audio (`audio_suite_audit.py` only checks it), analytics (the key lacks `universe.analytics:read`, his yes to change).
5. Helpers: Sonnet 5.5 through claude agent, Muse Ember 1.1 free, or DeepSeek V4.1 Flash 1214 through OpenCode Go. Never the paid Anthropic API.

## Before anything
Read the game's file in `presets/` first and include it in every worker brief. The preset selects the target, art method and release authority for that game.
1. Read every file in `rules/`. They are standing rules, not suggestions. The core one for any number (speed, memory, grader score, retention, cost, throughput) is `rules/delusional-goals.md`: an extreme target, prove the floor, never touch tests or graders, measure before and after, checked by `scripts/goal_report.py`.
2. Read the existing `state/<game>.md` first and keep it current (what shipped, numbers, lessons, open items). Only copy `state/GAME-TEMPLATE.md` when no game state exists; never overwrite existing notes.
3. When you pick a workflow, load the skills it names for real (Skill tool, or open the SKILL.md and follow it). Naming one in words doesn't count. Every hand-off to another agent names its skills and tells it to load them itself.

## Pick the workflow
| Need | File |
|---|---|
| Where a game is and what to do next (`python3 scripts/factory.py next <game>`), new game, measure, sweep | `workflows/00-factory-loop.md` |
| Bug, new mechanic, matching a reference screen, lag, a hard choice (read with the matching row below) | `pstack` skill (P-Stack playbooks) |
| Economy, pacing, balance | `workflows/01-economy-and-balance.md` |
| Core loop: 30 seconds, one session, one day; sinks, sources, rebirth, collection, friends | `workflows/38-core-loop-design.md` |
| Remotes, anti-exploit tests, saves, session locks, migrations | `workflows/36-server-authority-and-saves.md` |
| Passes, products, receipts, free trials, prices, paid random items | `workflows/37-monetization.md` |
| Funnels, economy events and the first minute | `workflows/39-analytics-and-onboarding.md` |
| Phone UI and performance budgets | `workflows/40-mobile-ui-and-performance.md` |
| Flags, rollback, save compatibility, dated Roblox changes | `workflows/41-live-ops-safety.md` |
| Something new Roblox shipped, or a factory tool to build (`factory.py status` lists dated changes and open ideas) | `radar/backlog.md`, `workflows/43-radar.md` |
| Text filtering, maturity, trading safety, translation | `workflows/42-policy-moderation-localization.md` |
| Icons, UI, characters, thumbnails, pixel art | `workflows/02-art-pipeline.md` |
| Pixel fast path: pin to in-game still without takeover detours | `workflows/02b-pixel-fast-path.md` |
| Pixel characters and animations without image generation, at scale | `../skills/openro-quality/code-sprites/SKILL.md` |
| Test before shipping (Studio, playtest, 10-gate ship bar) | `workflows/03-qa-and-playtest.md` |
| Game basically done: prove baseline (`03b-polish-loop-checklist.md`), then polish loop | `workflows/03b-polish-loop.md` |
| Weekly update and live ops (cadence overview: `10`, daily patch loop: `23`) | `workflows/04-weekly-update-and-liveops.md` |
| Ads | `workflows/05-ads.md` |
| Discord (announcements & templates: `discord-announcement-templates.md`) | `workflows/06-discord.md` |
| Scout, measure, kill or grow | `workflows/07-launch-loop.md` |
| Ask the game a question, run one test | `workflows/08-ask-your-game.md` |
| Gameplay video for Home and the game page | `workflows/09-gameplay-video.md` |
| Update cadence and rollout (daily / 3-day / weekly rhythm) | `workflows/10-update-cadence.md` |
| Release packaging and asset parity | `workflows/11-release-packaging.md` |
| Release: checks, build, publish authority, live parity, run line | `workflows/35-release.md` |
| Short-form clips & per-video tracking codes | `workflows/12-short-form-and-attribution.md` |
| UI taste, layout presets, readability floors, polish bar | `workflows/13-ui-taste-and-presets.md` |
| Vibe-coding lessons from xQc's Roblox series (kept + rejected) | `workflows/14-vibe-coding-lessons.md` |
| Source-clip pixelate: ultimates and X-pairs from animated clips | `workflows/15-source-clip-pixelate.md` |
| Community methods (kel's vault defaults) | `workflows/16-community-methods.md` |
| Own edge loop (measure vs public defaults) | `workflows/17-own-edge-loop.md` |
| ForgeGUI + RoPilot + 8-Piece UI Kit | `workflows/18-forgegui-ropilot-methods.md` |
| Blender model & 100% voxel map workflow | `workflows/19-twinplayz-blender-model-method.md` |
| Game test-suite meta-workflow (7-layer pyramid & recursive graduation) | `workflows/20-game-test-suite-meta-workflow.md` |
| Synthetic player persona playtest (15–20m single-player blind cold-play audit) | `workflows/21-synthetic-persona-playtest.md` |
| Stylized 3D object modeling (`object-modeling`) & SOTA Roblox VFX | `workflows/22-object-modeling-and-vfx.md` |
| Update run: execute one daily patch, publish, and record factory lessons | `workflows/23-update-run.md` |
| Player panel: pre-publish multi-persona panel report | `workflows/24-player-panel.md` |
| Map build: plan, gray boxes, pieces, edges | `workflows/25-map-build.md` |
| Game feel: does every tap explain itself, do tiers and prices read right | `workflows/26-game-feel-gate.md` |
| He sent a video, repo or tip, or a game run starts: what still has to land | `workflows/27-source-intake.md` |
| Video mocap to R15: AI/found/Kimodo reference video, capture, Studio rig check, bank, game landing and licences | `workflows/28-video-mocap-animation.md` |
| Pixel game art: one pixel size, live-capture probe, grid gate, fixing tools | `workflows/29-pixel-art-one-grid.md` |
| Movement: how players and NPCs run, walk, idle and jump | `workflows/30-movement-feel.md` |
| Achievements: the list, saved progress, rewards, badges | `workflows/31-achievements.md` |
| Events: each update's event, weekly automatic admin events, the owner's manual trigger | `workflows/32-events.md` |
| Comparable bar loop: 6-dimension parity gate against niche leaders | `workflows/33-comparable-bar-loop.md` |
| Live-play reference scout: full-game isolated Sober capture, breakdown & moment clips | `workflows/34-live-play-reference-scout.md` |
| Make models, maps, icons, thumbnails, effects or screens: one fresh session per asset | `../skills/openro-quality/asset-jobs/SKILL.md` |
| Turn a video of a real movement into an R6 animation | `../skills/openro-quality/video-to-r6/SKILL.md` |
| Environment, landscape or scenery (Roblox Cube, owner 14 Dec) | `../skills/openro-quality/roblox-cube/SKILL.md` |

## Notes
- Skills live in `skills/openro-quality/`, one folder each (`roblox-voxel-forge` and `roblox-ui-kit-forge` are also symlinked into `~/.agents/skills/` for global Claude/Codex/Antigravity/OpenCode access). Workflows link to them; nothing is duplicated.
- The retired desktop app is not part of Open-Ro. Skills may still name old app tools (`launch_loop`, `ads_propose`, `project_publish`, `asset_forge_auto`...); use the documented workflow or QA script instead and record what could not be verified. The 2026-12-09 retirement is history in `PARKED.md`.
- Release, upload and announcement authority is centralized in `rules/standing-rules.md`; the selected game preset supplies its game-specific details. A workflow or old note cannot expand that authority.
- Prove a build with `python3 scripts/factory.py gate <game> --full`, Studio captures through `scripts/verify_captures.py check`, and `scripts/player_panel.py run <game>`.
- `checks/` lists the gates a build must pass before it ships.
- Old custom 2026-12-12 voxel experiments (sheet-carve, hunyuan-voxel, three.js previewer) were archived at tag `archive/voxel-methods-20261212` (`docs/voxel-methods-removed-20261212.md`) and replaced on 2026-12-13 with the TwinPlayz-grounded Blender stepped-voxel skill `skills/openro-quality/roblox-voxel-forge/SKILL.md` (`scripts/voxel_forge_blender.py`).
