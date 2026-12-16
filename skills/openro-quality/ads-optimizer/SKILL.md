---
name: ads-optimizer
description: Run and tune a game's Roblox ads day to day in Ads Manager: read plays, pause weak thumbnails, brief new ones. Read before touching ads or when the owner asks how ads are doing.
---

# Ads optimizer

Art, spend and posters: [05 Ads](../../../playbook/workflows/05-ads.md). Starting, raising or resuming spend is the owner's yes. Never buy Robux or ad credit. No open-ended campaigns (every campaign has an end date).

## Every day (or when asked how ads are doing)
1. Plays per thumbnail are not in Roblox's API. Open Ads Manager in the owner's signed-in browser (a quiet background tab), pick a range ending 2 or more days ago (plays arrive up to 48 hours late), and read per thumbnail: impressions, clicks, plays, spend, playtime.
2. Log the table and the decision in `state/<game>.md`.
3. Decide:
   - Weak click-to-play: the page, first screen or load time leaks. Check the game page has a gameplay video and fix the game; add no thumbnails or budget.
   - Weak click rate: new thumbnails, one change per variant, made as in [05](../../../playbook/workflows/05-ads.md), content-safety checked.
   - Budget raise: only after day 7 with a clear leader and good retention, and only on the owner's yes.
4. Tell him in two lines what changed and what is next.

## Pause rule (our default, not a Roblox rule)
Judge from day 4 of serving, never in Roblox's learning phase, on whole days at least 48 hours old, with at least three thumbnails serving, one pause a day. Pause a thumbnail whose rate is under the best divided by 1.5 with a two-proportion z of 2.58 or more. Do not compare objectives on cost per click alone.

## Gameplay trailer and icon defaults
- Icon: title art centred at the bottom, about 72 to 80% of the width, clear of the face, with a soft scrim.
- Capture real gameplay on the GPU at 20 or more unique frames a second (never 5 fps Xvfb).
- Give the logo headroom, use human-made music and SFX that match the motion, and upload on Creator Hub's Videos page before paid ads.
