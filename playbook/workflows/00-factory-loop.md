---
type: workflow
status: active
updated: 2026-12-15
---

# The factory loop: one closed loop from message to live game

owner(2026-12-15): "turning it into a fully closed loop toolset that gives an agent EVERYTHING they need to build high quality roblox games".

This is the map of the whole loop. The machine-readable copy is [factory.json](../factory.json); this page is how to use it. Start every run with `python3 scripts/factory.py doctor`, then `python3 scripts/factory.py next <game>`. `next` reads the evidence on disk (state note, gate report, publish log) and prints the next stage's workflows, skills, commands, evidence and done bar.

## The loop

| # | Stage | Workflows | Leaves behind | Done when |
|---|---|---|---|---|
| 1 | **intake** — what he sends gets built | [27](27-source-intake.md), [34](34-live-play-reference-scout.md), [17](17-own-edge-loop.md) | vault reference, ledger row, lesson filed | `python3 scripts/ledger_check.py` passes and the lesson is in a game with a picture |
| 2 | **plan** — economy, feature map, state, bar | [01](01-economy-and-balance.md) | `state/<game>.md`, feature map, bar contract, goal brief | every flow has a testable evidence line |
| 3 | **scaffold** — a repo that passes the gates | this page, `scripts/factory.py` | game repo from `playbook/templates/new-game`, `games.json` entry, state note | `factory.py gate <game>` exits 0 on the fresh scaffold |
| 4 | **build** — core gameplay and systems | [30](30-movement-feel.md), [31](31-achievements.md), [32](32-events.md), [14](14-vibe-coding-lessons.md) | server-authoritative Luau, Config registries, Lune specs | core loop plays in Studio; repo checks pass; zero Studio mocks on player paths |
| 5 | **art** — characters, UI, maps, VFX, animation, audio | [02](02-art-pipeline.md), [02b](02b-pixel-fast-path.md), [29](29-pixel-art-one-grid.md), [15](15-source-clip-pixelate.md), [28](28-video-mocap-animation.md), [22](22-object-modeling-and-vfx.md), [19](19-twinplayz-blender-model-method.md), [25](25-map-build.md), [13](13-ui-taste-and-presets.md), [18](18-forgegui-ropilot-methods.md), [16](16-community-methods.md) | assets beside their references, `assets.lock.json`, receipts | every asset passes its gate; zero placeholders shipped as final |
| 6 | **verify** — real captures, tests, playtests, bar | [03](03-qa-and-playtest.md), [03b](03b-polish-loop.md), [03b checklist](03b-polish-loop-checklist.md), [20](20-game-test-suite-meta-workflow.md), [21](21-synthetic-persona-playtest.md), [24](24-player-panel.md), [26](26-game-feel-gate.md), [33](33-comparable-bar-loop.md) | gate report JSON, desktop + phone captures, player panel `REPORT.md`, `bar_report.json` | gate stack and game checks pass, panel has zero blockers/majors, bar gate passes |
| 7 | **release** — build, publish, live parity | [35](35-release.md), [11](11-release-packaging.md), [09](09-gameplay-video.md), [23](23-update-run.md) | `game-runs.jsonl` line, state Run log line, live_diff parity | `game_run.py <game> --publish` published the saved build and live_diff matches |
| 8 | **live-ops** — updates, ads, Discord, launch loop | [04](04-weekly-update-and-liveops.md), [05](05-ads.md), [06](06-discord.md), [07](07-launch-loop.md), [08](08-ask-your-game.md), [10](10-update-cadence.md), [12](12-short-form-and-attribution.md), [23](23-update-run.md) | updated numbers in state, update-run log lines, ads/Discord/clips | every update ships through 23 with a state line and measured numbers |
| 9 | **learn** — write back and grow the factory | [17](17-own-edge-loop.md), [23](23-update-run.md) | state Run log line, new rule/check/workflow line | the next run starts further ahead |

## Commands

```sh
python3 scripts/factory.py doctor                 # env, tools, pack integrity, registry dirs
python3 scripts/factory.py status                 # active games: next stage + evidence (--all adds parked ones)
python3 scripts/factory.py next <game>            # the next stage brief for an agent
python3 scripts/factory.py gate <game>            # offline gate stack -> report JSON
python3 scripts/factory.py gate <game> --full     # + the game's own checks (--full)
python3 scripts/factory.py sweep [--full]         # every active game at once; one failure never hides another
python3 scripts/factory.py build <game>           # local release build + a proof folder keyed by its sha256
python3 scripts/roblox_analytics.py <game>        # real funnel and revenue from Roblox, stored for next/status
python3 scripts/factory.py measure <game> f.json  # or record a Creator Hub reading by hand
python3 scripts/factory.py route "burnout map"    # find the workflow/skill that owns a need
python3 scripts/factory.py scaffold ~/Desktop/Open-Ro/games/<slug> --name "<Game Name>" --register
python3 scripts/factory.py validate               # manifest + games.json + template agree
```

Every gate report is written to `~/Work/scratch/factory/gates/<game>/latest.json` (override with `FACTORY_HOME`). `next` reads that file, the state note and the release log `~/.local/share/openro/game-runs.jsonl` (publishes made elsewhere: `factory.py record-publish`); it never guesses. A gate report only counts for the exact inputs it checked: change a file, the registry entry or a gate and it reads as stale.

## Proof folder: what "verified" means

`factory.py build <game>` prints `~/Work/scratch/factory/proof/<game>/<sha256 of the build>/`. `next` moves past verify only when that folder holds, for this exact build: `panel-1/` and `panel-2/` from two complete [player panel](24-player-panel.md) runs (a blocker or major finding holds the build until it is fixed, or listed in `triage.json` as `{"dismissed": {"<the fix text>": "<what you checked>"}}` when a replay shows it was a harness mistake), `desktop.png` and `mobile.png` real captures, and `bar_report.json` from `bar_check.py --grade --json-out` scoring one of those captures. After publishing, `live.json` (`live_diff.py --version <published> --receipt`) proves the live scripts match.

## Measure, then pick the next patch

**The game's Roblox place.** `python3 scripts/roblox_new_experience.py "<name>" --group <id> --key <slug>_key` creates a private game under the group (or reuses the one with that name), makes a key that can only upload to it, and prints the `universeId`/`placeId` for `games.json`. Publishing to it stays private until someone makes the game public.

`roblox_analytics.py` reads Roblox's official Analytics Query API. It uses a read-only key if there is one: `python3 scripts/roblox_analytics_key.py "<experience name>"` makes it in the signed-in browser, writes it straight to `~/.config/openro-cloud/secrets/analytics_key` and never prints it (delete the file to make a new one with more experiences). Otherwise the game's Open Cloud key is used, which needs **universe-analytics > universe.analytics:read**. Roblox's API counts funnels differently from the Creator Hub page, so compare only windows from the same source. An account can only grant analytics for experiences it can manage (Chrono_H3X: Untitled, not Anime Pixel X, which belongs to the ResonanceGames group). A Creator Hub reading can be recorded by hand with `measure` (fields: game, version, source `Creator Hub`, start, end, funnel as `[[step, players], ...]`, optional earned_robux, note). Say in `note` when a window mixes versions, and never record modeled players here.

## Launching the same day
[45 Launch today](45-launch-today.md) is the whole run from idea to public, with the tool for each step.

## Start a new game

1. `python3 scripts/factory.py scaffold ~/Desktop/Open-Ro/games/<slug> --name "<Game Name>" --register` creates the repo from [playbook/templates/new-game/](../templates/new-game/), replaces the name placeholders, starts git, registers it in [games.json](../games.json), copies the state note and runs the gate stack on the fresh repo. A scaffold that does not pass the gates is not done.
2. Write the plan (stage 2): economy targets, feature map, bar contract, goal brief.
3. `python3 scripts/factory.py next <slug>` and follow the brief, stage by stage, until the release stage runs `game_run.py --publish`.
4. When the game gets a Roblox place, add `placeId` and `universeId` to both [games.json](../games.json) and its `assets.lock.json`, so the release check only lets it go to that place.

## What each stage must leave

- **A check that fails first** for every bug ([03](03-qa-and-playtest.md)); a gate or spec that would have caught it before it escaped.
- **Real evidence on disk**, not a sentence: gate report, verified captures, player panel report, bar report, run log line, state note.
- **The factory grows**: every run records what it used and what it added (`game_run.py --used ... --learned ...`) so the next run starts further ahead.
- **Authority stays in [standing-rules.md](../rules/standing-rules.md)**: drafting, local builds and tests never need a post; publishing, spending, prices, and posts need the yes the rules name.

## The map stays honest

`playbook/factory.json` lists each stage's workflows, skills, scripts, gates, evidence and commands. `python3 scripts/validate_pack.py` fails when a workflow is unmapped, a skill is unnamed, a script is unlisted, a gate path is missing, or `games.json` has duplicate keys or a missing note. `playbook/PARKED.md` explains what is not part of the loop (the retired desktop app).
