# Ads optimizer

Open-Ro tunes a game's Roblox ads from its analytics. The owner sets the spending cap and clicks approve; everything else is automatic.

## What Roblox lets us read (researched Dec 2026)
- API (`/ads-management/v1`, Analytics Query): campaigns, one ad per thumbnail, pause per ad, impressions, clicks and spend per ad. No plays, no bidding control (auto-bidding), no way to buy ad credit.
- Ads Manager page only: plays, playtime and cost per play per thumbnail (impressions and clicks live, plays up to 48 hours late). Up to 10 thumbnails per campaign, served evenly.
- So the agent reads plays from the owner's signed-in browser once a day and hands them to Open-Ro (`ads_report`).

## Loop
1. **Adopt**: a campaign made in Ads Manager is put under watch by one owner approval (`adopt`). Nothing starts; it counts against the cap.
2. **Read** (daily, agent): Ads Manager asset table, range ending 2+ days ago, sent with `ads_report`.
3. **Judge** (every 15 minutes, in the app): per thumbnail, plays per view when a fresh report exists, else click rate. Pause a thumbnail only when it is clearly worse (rate under best / 1.5, z at least 2.58), from day 4, outside Roblox's learning phase, on 48-hour-old whole days, one pause a day, at least two keep serving.
4. **Shift budget**: pausing a loser sends its share to the winners inside the same campaign, with no budget change.
5. **Propose**: `ads_review` scores each thumbnail, says whether the thumbnail or the game is leaking (click rate vs click-to-play share), and briefs up to 3 new thumbnails (leader as style anchor, one change each, no blood or gore). New thumbnails and any budget raise wait for the owner's click.
6. **Log**: every pause, hold reason change, report and approval is written with its numbers to `<data dir>/ads/decisions.jsonl` (last 1,000), shown in `ads_status`.

## Hard rules (unchanged, tested)
Nothing spends without the owner's click; total approved spend never exceeds the cap; the optimizer can only send PAUSED; it never buys Robux or ad credit; a plays report only accepts the campaign's approved thumbnails and can only cause pauses.

## Not built
Targeting experiments (a second New Players campaign) are a suggestion for the agent, not automated. Plays still come from the browser, so a day without the agent reading them falls back to click rates.
