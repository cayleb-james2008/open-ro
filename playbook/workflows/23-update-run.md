---
type: workflow
status: active
updated: 2026-12-18
---
# Update run: a patch a day that also grows the factory

Skill: [game-update-run](../../skills/openro-quality/game-update-run/SKILL.md). Games and their commands: [games.json](../games.json).

Owner, 2026-12-14:
- "if it's a small like subtle bug fix change, automatically push it. Don't even ask."
- "it might be a full game debug plus polish plus update run ... we're gonna start going for one a day. It should be massive"
- "make sure that you're actually using our Open Row workflows and improving and expanding upon them as we are working. This is all for nothing if we're not actually building out a stronger Roblox game factory."

## 1. Before
1. Read `state/<game>.md`, the game's preset in `../presets/`, and the last lessons for it.
2. Run the [player panel](24-player-panel.md) on a fresh build. Then write one ranked list: what the owner said first, then what you see playing the live build in real Studio captures, `scripts/escaped_defect_audit.py`, `scripts/persona_playtest.py` and Community Server reports. Rank by what a player hits first.

## 2. Fix and add
3. Every bug gets a check that fails first, then the fix, then the pass ([03 QA](03-qa-and-playtest.md)).
4. Anything a player sees goes beside its reference before it counts ([33 Comparable bar loop](33-comparable-bar-loop.md), `scripts/bar_check.py ... --grade`, QA rules 37 and 38).
5. Use the factory's current methods: characters and art ([02](02-art-pipeline.md)), thumbnails ([05](05-ads.md)), effects (`vfx-model-pipeline`, not yet proven in Studio on 2026-12-14: see it render before shipping it), maps (`roblox-cube`).

- Every update adds its event and new goals: [32 Events](32-events.md) step 2 and [31 Achievements](31-achievements.md) (owner, 2026-12-14). A game without them yet gets them in its next update.
- **Major update store art refresh (owner, 2026-12-15):** Every major update ships **2 new update-relevant `1920x1080` thumbnails** + **1 new update-themed `512x512` game icon** featuring **blocky Roblox-esque characters** generated via **`chatgpt-imagegen`** (when ChatGPT quota is out, Nano Banana 3 with more references and a stricter review, [fallback](02-art-pipeline.md), owner, 16 Dec). Source posters ONLY by searching generic `movie poster` on Cayleb's signed-in Pinterest (`cdp_quiet_tab.py`, never specific film titles!); each thumbnail MUST pass `python3 scripts/poster_dedupe_check.py check --search-query "movie poster"` (`exit 0`, brand-new never-before-used Pinterest poster pin + sha256 against `~/Work/vault/references/used-thumbnail-posters.json`) and be logged via `poster_dedupe_check.py record`, with `150px` readability check, fresh content-safety receipts, and old icon archived ([05 Ads](05-ads.md), [04 Weekly update and live ops](04-weekly-update-and-liveops.md)).
- Run the [comparable bar loop](33-comparable-bar-loop.md) (`scripts/bar_check.py --grade`, `< 8.0` or any player-noticeable gap = FAIL) and the [game feel gate](26-game-feel-gate.md): every tap explains itself, big moments take the screen, prices are worked out (`proposed(claude, 2026-12-14)`).

## Play it before it is done (hard step)
owner(2026-12-14): "Not just automated checks. I want actual true playtesting checks done as well. Like playtesting workflows, having agents go in there, play the game itself, and improve on anything that it finds before I find it."
Run the [player panel](24-player-panel.md) on the build being shipped, plus real Studio captures of every screen the patch changed (phone and desktop). Fix what they find. No run is "done" without that play-through report; if a release goes out before it (a bug fix he asked for at once), the report says so and the play-through follows.

owner(2026-12-14): "that's going to be required before showing me updates or showing me the games. And that's also going
to be required to play through like a couple times so that you can really wean out all the bullshit."
At least two passes on the latest build: play, fix, build, play again. This covers anything he is about to look at.

Any active game, one line:

```sh
python3 ~/Work/projects/open-ro/scripts/player_panel.py run <game> --place <the build you are about to ship>
```

Open `panel.png` and the frames behind the top fixes before trusting them. Put the run folder in the run line.

## 3. Ship
6. `python3 scripts/game_run.py <game>` checks, playtests and builds. Nothing is sent.
7. `python3 scripts/game_run.py <game> --publish --used "23, 03, 02" --learned "QA rule 39"` releases and writes the run line into the game's state file. Publishing takes the one Studio seat ahead of every other job.
8. **Open Cloud first; Studio only for eyes and play** (proven 14 Dec 2026 on a private test copy of Seal an Anime). Before using Studio, do what you can without it:
   - `python3 scripts/roblox_cloud.py publish build.rbxlx` puts a build on the test copy; `python3 scripts/roblox_cloud.py run check.luau` runs code in it with the full engine (build the world, call server modules, assert). No player, no client UI, no screenshots, no sign-in.
   - Studio is for playing with a character, client UI, captures and video, and Studio MCP tools.
   - A script that calls `SavePlaceAsync` is live for players at once. A plain `publish` is only saved; `--live` releases it.
   - The key also reaches Anime Pixel X (`--universe 10787424314 --place 92175045901710`); owner(2026-12-14: "yes", to adding it and Seal an Anime, now parked). Download a backup of the place first. Releases still go through step 7. `--live` and `SavePlaceAsync` change what players get at once.
9. Any Studio job goes through `python3 scripts/studio_seat.py -- <command>`; a publish done another way uses `studio_seat.py --publish -- <command>` and you add the run line by hand.
10. Small, subtle bug fixes are published without asking. Announcements follow [10 Update cadence](10-update-cadence.md).

### Lanes, pass reuse and the Studio seat (2026-12-18)

The v86 UACG gate-fix loop spent ~109 of ~131 minutes re-running the 36-minute full Studio gate three times, plus ~13 minutes re-running `verify.sh`; SFP v11 also sat 35.6 minutes silently in the seat-2 queue. `game_run.py` now runs the same real checks, but not the same ones twice when nothing changed.

**Lane selection (`--lane auto|full|light`, default `auto`).** `game_run.py` compares the game's source paths against the last published commit from `game-runs.jsonl` (working tree included for non-publish runs). `auto` takes the light lane only when every changed source file matches the game's `light.ui` globs in `playbook/games.json` and a declared touched-spec group matches; anything else — gameplay, economy, server/shared logic, tools/assets/config, a mixed or empty diff, no known live commit, damaged log, or a first release — runs the full stack (`--lane full` also forces a fresh full stack). `--lane light` refuses a non-UI/unknown diff instead of falling back silently. A first release is never light and never reuses a pass.

| Game | Light lane runs (UI-only) | Full lane still runs |
| --- | --- | --- |
| `untitled-anime-card-game` | `light.ui` = `src/ui/screens/**`, `src/ui/components/**`, `src/ui/fx/**` (not `src/ui/state/**`). Always: `check_hygiene.py`, `stylua --check`, `selene`, `bash tools/build.sh`. Touched UI specs: UI navigation/polish/UX/instance-props/layout-scale/polish-contract/yen-icons/copy-hygiene, border-alignment, `tools/test_studio_verify.py`; FX specs for `src/ui/fx/**`; skill-tree honeycomb for SkillTree screens. Studio: one narrow `tools/studio_verify.py --place build/UntitledAnimeCardGame.rbxlx --launch --playtest --teardown --fast-release --shots <affected> --profiles <profile> --output verify/light_report.json` (≈88s measured for 9 shots at 1920x1080; default `cards`/`844x390`, pass `--light-shots/--light-profiles`). | All 12 `verify.sh` gates (hygiene, stylua, selene, rojo_sourcemap, luau_lsp, studio_pytest, all Luau tests, character_art, build, release_build, asset_lock_tool, capture_evidence), the full 4-profile Studio suite + all live flows, and the release build. |
| `snipe-for-packs` | `light.ui` = pure client presentation only (17 files): startup `Hud`, `Ui`, `LoadingScreen`, `Loading.client`, `ShootButton`; screens/modals `Panels`, `Evolve`, `HolidayUi`, `GoalsPanel`, `SettingsPanel`, `GunScope` (the scope view: "the verb owns input and aiming, this draws"); widgets/motion `UiMotion`, `RelicInfo`, `RelicIcon`, `RelicToast`, `ZoneTitle`, `Signs`. Always: active set `safe`, `stylua --check`, `selene`, `safe_publish_gate.py`, `pool_health.luau`, `build_safe.py` (compile check + safe build). Touched specs per file group: startup `ui`/`buttons`/`cards`/`loading`/`shootbutton`/`ui_aspect`/`uimotion`/`overlap`/`binder`; `Panels` `ui`/`modal`/`fits`/`binder`/`playtest_fixes`; `Evolve` `evolution`/`relics_ui`/`vfx`/`fits`/`playtest_fixes`; `HolidayUi` `holiday_ui`/`fits`/`playtest_fixes`; `Signs` `signs`/`launch_polish`; `GoalsPanel` `polish199`/`fits`; `SettingsPanel` `settingswindow`/`fits`; `UiMotion` `uimotion`/`polish199`; relics `relics_ui`/`relics`; `ZoneTitle` `zonetitle`/`ui_aspect`; `GunScope` `snipe`/`viewmodel`/`playtest_fixes`. Studio: `build_safe.py && studio_smoke.py` (startup first-screen capture, `PASS smoke:` required — the same Studio command the full lane runs; hidden screens are covered by Lune specs, SFP has no screen-specific capture in either lane). | Full `verify.sh` (format/lint, path hygiene, luau-lsp, all 56 specs under both licensed and safe sets, build), full `safe_publish_gate.py`, pool health, the full Studio smoke command. Gameplay/verbs (`Verbs/snipe.luau`), `GunView`, server/shared logic, `GalleryClient`/`SettingsClient`/`Main.client` and all other client files stay full-lane. |

**Pass reuse.** Each passing gate (`checks` and `studio`) is appended to `~/Work/scratch/gate-passes.jsonl` keyed by game + commit + SHA-256 of the `sources` tree (tracked Git blobs plus working-tree/uncommitted edits) + the gate's command/validation config. A later run on the same identity skips that gate and prints exactly:

```
REUSED <gate>: passed <YYYY-MM-DDTHH:MM:SS±ZZZZ> on <commit> (<source_hash>)
```

Rules: only a real exit-0 step counts; Studio also needs a fresh report with `"failures": []` (UACG `studio_report`, or `light.studio_report` for the narrow capture) or the declared pass marker (SFP `PASS smoke:`). Failures never record and never reuse. Any changed source file changes the source hash and refuses reuse. A light-lane pass never satisfies the full-stack gate (a later full run reruns everything); a full-stack pass on the same source identity does cover the light lane. `--lane full` ignores the cache and forces every check. First releases never reuse. Because build is fast and produces the artifact, the final `build` always re-runs.

**Studio seat: report the holder, fail fast.** A job that finds the seat busy immediately prints the holder PID, its `/proc/<pid>/cmdline`, how long it has held the seat, and the job's queue position (plus whether a publish is waiting). Jobs no longer sleep for hours by default: a busy seat exits 75 at once. Queue only when intended: `studio_seat.py --wait SEC` or `STUDIO_SEAT_WAIT=SEC` (player_panel already opts in with `--wait 14400`); `game_run.py --seat-wait SEC` / `GAME_RUN_SEAT_WAIT=SEC`. Seat-2 jobs no longer pass `--wait 21600`. A fast UI-fix publish is:

```sh
# verify + build without publishing (reuses cached gates automatically on rerun)
python3 scripts/game_run.py <game>
# ship on the light lane (auto picks light for UI-only; choose the affected screen/profile)
python3 scripts/game_run.py <game> --publish --light-shots <shot> --light-profiles <profile>
```

Prove what is live, before and after (14 Dec 2026, Anime Pixel X version 7): `python3 scripts/live_diff.py <build.rbxlx> --universe U --place P` compares every script in the place with a build, read only. Before publishing, give it a build of the commit you believe is live: anything it lists is newer work you would overwrite. After publishing, give it the build you sent: it must list nothing. The games API `updated` time only says something changed.

## 4. Grow the factory, every run
10. For each new trap: a test, an audit check or a QA rule. For each method that worked or failed: a line in its workflow or skill. If there is truly nothing, the run line says `nothing`.
11. Commit Open-Ro with the game, so the next run starts from it.


### Apply the owner's grade after every pass

owner(2026-12-17): "if I grade something a pass, a really good, that becomes the default workflow for completing whatever it is."

After each review, save the graded variant as the baseline for its own task type, write the repeatable choice into the owning workflow, and log what remains provisional. The next pass starts from the approved version and changes only what did not pass. This updates production defaults, not publish authorization or the verification bar. Give the owner the rendered comparison, not a technical handoff.

For the approved Snipe For Packs zone art direction, use one distinct landmark per zone, vary where it enters the player's view rather than reusing the same placement, and keep it off the travel and aim lines. For mocap and impact review, see [workflow 28](28-video-mocap-animation.md).
