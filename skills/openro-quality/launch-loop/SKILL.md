---
name: launch-loop
description: Scout, ship small, measure, then kill or grow each game, and learn from every publish. Read before picking what to build, before publishing, and after a game goes live.
---

# Launch loop

Building is cheap. Picking what to build and shipping many small bets is the edge. Drive the loop with the `launch_loop` tool. It never goes live or spends money by itself: follow `playbook/rules/standing-rules.md` for the owner's current publishing and spending authorization.

## 1. Scout (`launch_loop {action: "scout", idea, refs, twist}`)
- Look at what is growing this week, not what is biggest (`market_taste_refresh`, up-and-coming chart). The biggest already rode a trend that passed.
- Find 3 new games growing on the same idea and name them in `refs`.
- Follow the owner's chosen game references and identify the combination or update being tested.
- Think about who plays: adults (18+) are the fastest-growing, highest-spending players, so do not aim only at young kids.

## 2. Ship small
- Smallest first version that shows the idea. Do not polish before anyone has played it; polish what players stick with.
- Then `advance {bet, stage: "built"}`.

## 3. Publish, then prove it
- `project_publish` as usual. A bet is only live when you call `advance {bet, stage: "live", place, version, playtest}` with the version number the publish returned and what the passing playtest showed. Open-Ro checks that version against its own publish record.
- If publishing fails twice in a row, Open-Ro stops pushes for an hour. Do not retry: tell the owner what went wrong.

## 4. After-action review (`review`)
Four short lines: what was meant to go live, what actually went live, why they differ, what to do differently. If nothing differs, `no_gap: true`. A gap needs a short `lesson` name (reuse the same words for the same problem, so repeats are counted).
- Every agent reads the top lessons before it builds or pushes.
- A lesson seen twice is a HARD CHECK: `project_publish` is refused until you check it and call `verify {lesson, evidence}`.

## 5. Measure (`measure {bet, impressions, clicks, first_minute_exit_pct, d1_retention_pct}`)
Get the numbers from `liveops_analytics_get` and `liveops_telemetry_summary`. The gates, in order:
1. Do players click? Icon and title must get clicks (thumbnail autopilot and `icon_audit` fix this).
2. Do they stay past the first minute?
3. Do they come back the next day?
The answer is hold (too few views), fix (one named problem), kill (missed again after two fixes), or grow. Only a grown bet may get ad spend: `ads_propose` is refused for it before that. Ads do not fix a game people leave.

## 6. Grow
A hit is a brand, not one game: its own Discord, updates, merch-worthy characters. Launch lessons feed the next scout.
