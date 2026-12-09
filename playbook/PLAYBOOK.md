# Open-Ro Playbook

How to finish, grow and run a Roblox game, for an agent (Antigravity swarm, Claude desktop, anything that can read files). First drafts come from Roblox Build and Studio's own agents. This playbook starts after that: balance, art, QA, updates, ads, Discord, retention. Discovery on Roblox is retention-ranked, so a game that keeps players is the goal, not a first draft.

**Launcher (paste to any agent):**
`Read playbook/PLAYBOOK.md in the open-ro repo and follow it to finish and grow <game name>.`

## Before anything
1. Read every file in `rules/`. They are standing rules, not suggestions.
2. Copy `state/GAME-TEMPLATE.md` to `state/<game>.md` and keep it current (what shipped, numbers, lessons, open items). Read it first on every return.
3. When you pick a workflow, load the skills it names for real (Skill tool, or open the SKILL.md and follow it). Naming one in words doesn't count. Every hand-off to another agent names its skills and tells it to load them itself.

## Pick the workflow
| Need | File |
|---|---|
| Economy, pacing, balance | `workflows/01-economy-and-balance.md` |
| Icons, UI, characters, thumbnails, pixel art | `workflows/02-art-pipeline.md` |
| Test before shipping (Studio, playtest) | `workflows/03-qa-and-playtest.md` |
| Weekly update and live ops | `workflows/04-weekly-update-and-liveops.md` |
| Update cadence and rollout (daily / 3-day / weekly) | `workflows/10-update-cadence.md` |
| Ads | `workflows/05-ads.md` |
| Discord | `workflows/06-discord.md` |
| Scout, measure, kill or grow | `workflows/07-launch-loop.md` |
| Gameplay video for Home and the game page | `workflows/09-gameplay-video.md` |
| Release packaging and asset parity | `workflows/11-release-packaging.md` |
| Ask the game a question, run one test | `workflows/08-ask-your-game.md` |

## Notes
- Skills live in `skills/openro-quality/`, one folder each. Workflows link to them; nothing is duplicated.
- Some skills mention app tools (`launch_loop`, `ads_propose`, `project_publish`, `asset_forge_auto`...). Those belong to the parked Open-Ro app (see `PARKED.md`). Without the app, do the same step by hand in the browser, Studio or files, and record the result in `state/<game>.md`. The rules still hold.
- `checks/` lists the gates a build must pass before it ships.
