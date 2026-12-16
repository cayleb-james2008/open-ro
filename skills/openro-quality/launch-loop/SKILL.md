---
name: launch-loop
description: Scout, ship small, measure, then kill or grow each game, and learn from every publish. Read before picking what to build, before publishing, and after a game goes live.
---

# Launch loop

Picking what to build and shipping small bets is the edge. Publishing and spending follow [standing rules](../../../playbook/rules/standing-rules.md); nothing here widens them.

## 1. Scout
- Look at what is growing this week, not only what is biggest.
- Name 3 games growing on the same idea, follow the owner's references, and write which combination you are testing into `state/<game>.md`.
- Adults are a large share of spending; do not aim only at young kids.

## 2. Ship small
Build the smallest version that shows the idea ([38 Core loop](../../../playbook/workflows/38-core-loop-design.md)), with funnels in from day one ([39](../../../playbook/workflows/39-analytics-and-onboarding.md)). Polish what players stick with.

## 3. Publish, then prove it
`python3 scripts/game_run.py <game> --publish --used "<workflows>" --learned "<lesson>"`, then confirm with `scripts/live_diff.py` ([35 Release](../../../playbook/workflows/35-release.md)). A custom thumbnail must be up, or Home will not show the game. Two failed publishes in a row: stop and tell the owner what went wrong.

## 4. After-action review
Four short lines in the state note: meant to go live, what went live, why they differ, what to do differently. A lesson seen twice becomes a check that runs before the next publish.

## 5. Measure
Pull numbers with `scripts/roblox_analytics.py <game>` or Creator Analytics and record them with `python3 scripts/factory.py measure <game> <file>`. In order:
1. Do players click (play-through rate)?
2. Do they stay past the first minute (first play bounce)?
3. Do they come back (play days, playtime over 28 days)?

Answer: hold (too few views), fix (one named problem), kill (missed again after two fixes) or grow. Ads do not fix a game people leave.

## 6. Grow
A hit is a brand: updates, events, Discord, characters worth showing. Lessons feed the next scout.
