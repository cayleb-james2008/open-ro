---
type: workflow
status: active
updated: 2026-12-15
---

# Release: checks, build, publish authority, live parity, run line

One path from a saved build to a live version. Update runs ([23](23-update-run.md)) call this for step 3 and step 4; packaging ([11](11-release-packaging.md)), gameplay video ([09](09-gameplay-video.md)) and cadence ([10](10-update-cadence.md)) feed it.

## 1. Before anything
- Run `python3 scripts/factory.py next <game>`: it names the first missing piece of evidence for the current inputs.
- Run `python3 scripts/factory.py gate <game> --full`: the offline gate stack and the game's own checks must pass on the exact commit being released.
- Run the [player panel](24-player-panel.md) and the comparable bar gate ([33](33-comparable-bar-loop.md)); zero blockers/majors; captures at desktop 1920x1080 and phone 844x390.
- Content safety gate on every uploaded image, release-builder parity, audio permissions (see [checks/README.md](../checks/README.md)).
- The game folder is saved: `game_run.py` refuses uncommitted changes in the build sources, refuses an older copy over what is live, and refuses a second build without a Studio playtest.

## 2. Build through the front door
```sh
python3 scripts/game_run.py <game>            # checks, Studio playtest, build, no publish
python3 scripts/game_run.py <game> --publish --used "<workflows/skills>" --learned "<what the factory gained>"
```
`game_run.py` reads `playbook/games.json` (dir, checks, studio, build, out, universeId, placeId, sources). It holds the one Studio seat (`scripts/studio_seat.py`), deletes any leftover `out`, runs the Studio playtest, rebuilds, re-checks the tree, then publishes with the Open Cloud key and records `game-runs.jsonl`.

## 3. Authority
Publishing follows [standing-rules.md](../rules/standing-rules.md) and the game's preset: tested updates to any game may be published (owner, 14 Dec). Money, price changes, ads, Discord posts and first public releases still need his yes.
Before publishing run the checks in [41 Live-ops safety](41-live-ops-safety.md), including its dated Roblox changes, and confirm a custom thumbnail is up ([05](05-ads.md)).

## 4. After publish
- Confirm the version and live parity: `python3 scripts/live_diff.py <build> --universe U --place P --version <published> --receipt <proof folder>/live.json` compares the live place's scripts with the built `.rbxlx` and leaves the receipt `factory.py next` reads.
- After a day of play, measure the new version ([00](00-factory-loop.md) "Measure") and record the result in `state/<game>.md`.
- Re-check the Creator Hub Error Report for audio permission errors and script errors on the new version.
- For a store-launch clip, `python3 scripts/gameplay_video.py check <file>` must pass.
- Rollback, if needed, is Creator Hub → Version History (never delete the newer version record).

## 5. Record what the run added
`--used` and `--learned` write the run line into `playbook/state/<game>.md`. An empty `added to the playbook: nothing` is visible on purpose: every run should add a check, a rule or a workflow line that would have caught what the run fixed. Anything claimed with a number carries `python3 scripts/goal_report.py check report.json --repo <checkout> --base main`.
