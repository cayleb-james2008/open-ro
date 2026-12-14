---
type: workflow
status: active
updated: 2026-12-12
---

# Open-Ro Playbook

How to finish, grow and run a Roblox game, for an agent (Antigravity swarm, Claude desktop, anything that can read files). First drafts come from Roblox Build and Studio's own agents. This playbook starts after that: balance, art, QA, updates, ads, Discord, retention. Discovery on Roblox is retention-ranked, so a game that keeps players is the goal, not a first draft.

**Launcher (paste to any agent):**
`Read playbook/PLAYBOOK.md in the open-ro repo and follow it to finish and grow <game name>.`

## Before anything
For Untitled Anime Card Game or Anime Card Legends, read its matching file in `presets/` first and include it in every worker brief. The preset selects the target, art method and release authority for that game.
1. Read every file in `rules/`. They are standing rules, not suggestions. The core one for any number (speed, memory, grader score, retention, cost, throughput) is `rules/delusional-goals.md`: an extreme target, prove the floor, never touch tests or graders, measure before and after, checked by `scripts/goal_report.py`.
2. Read the existing `state/<game>.md` first and keep it current (what shipped, numbers, lessons, open items). Only copy `state/GAME-TEMPLATE.md` when no game state exists; never overwrite existing notes.
3. When you pick a workflow, load the skills it names for real (Skill tool, or open the SKILL.md and follow it). Naming one in words doesn't count. Every hand-off to another agent names its skills and tells it to load them itself.

## Pick the workflow
| Need | File |
|---|---|
| Economy, pacing, balance | `workflows/01-economy-and-balance.md` |
| Icons, UI, characters, thumbnails, pixel art | `workflows/02-art-pipeline.md` |
| Test before shipping (Studio, playtest) | `workflows/03-qa-and-playtest.md` |
| Game basically done: prove the baseline, then polish loop | `workflows/03-polish-loop.md` |
| Weekly update and live ops | `workflows/04-weekly-update-and-liveops.md` |
| Update cadence and rollout (daily / 3-day / weekly) | `workflows/10-update-cadence.md` |
| Ads | `workflows/05-ads.md` |
| Short-form clips & per-video tracking codes | `workflows/12-short-form-and-attribution.md` |
| Discord | `workflows/06-discord.md` |
| Scout, measure, kill or grow | `workflows/07-launch-loop.md` |
| Gameplay video for Home and the game page | `workflows/09-gameplay-video.md` |
| Release packaging and asset parity | `workflows/11-release-packaging.md` |
| UI taste, layout presets, readability floors | `workflows/13-ui-taste-and-presets.md` |
| Vibe-coding lessons from xQc's Roblox series (kept + rejected) | `workflows/14-vibe-coding-lessons.md` |
| Ask the game a question, run one test | `workflows/08-ask-your-game.md` |
| Card character art: Claude leaves slots, a second agent fills them (`cast-map.md`) | `workflows/18-art-slots.md` |

## Notes
- Skills live in `skills/openro-quality/`, one folder each. Workflows link to them; nothing is duplicated.
- The retired desktop app is not part of Open-Ro. Skills may still name old app tools (`launch_loop`, `ads_propose`, `project_publish`, `asset_forge_auto`...); use the documented workflow or QA script instead and record what could not be verified. The 2026-12-09 retirement is history in `PARKED.md`.
- Release, upload and announcement authority is centralized in `rules/standing-rules.md`; the selected game preset supplies its game-specific details. A workflow or old note cannot expand that authority.
- `checks/` lists the gates a build must pass before it ships.
- The voxel 3D methods (sheet-carve pipeline, code-built voxels, image-to-3D bridge, base-body kit) were removed on 2026-12-12 as unfinished and underperforming. Archive: git tag `archive/voxel-methods-20261212`; what was learned is in `docs/voxel-methods-removed-20261212.md`.
