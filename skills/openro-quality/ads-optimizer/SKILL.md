---
name: ads-optimizer
description: Run and tune a game's Roblox ads day to day: adopt the campaign, read plays from Ads Manager, pause weak thumbnails, brief new ones. Read before touching ads or when the owner asks how ads are doing.
---

# Ads optimizer

Open-Ro watches an approved campaign every 15 minutes and keeps a decision log. It may only pause. Anything that starts or raises spend is the owner's click, and the owner's spending cap is never exceeded. You never buy Robux or ad credit.

## One-time: put the campaign under watch
- Campaign made in Ads Manager: `ads_campaigns {universe_id}` to find it, then `ads_propose {request: {action: "adopt", campaign_id}}`. Nothing starts or changes; the owner approves it in the Growth panel, and it counts against the cap.
- Campaign made by Open-Ro: `ads_propose {request: {action: "create", spec}}` (needs a grown bet, a cap and the owner's click).
- Open-ended campaigns (no end date) are never accepted. Ask the owner to set one.

## First thumbnails and every new one
New thumbnails come from the owner's saved art workflow, never free prompts. `art_workflow {action: list}`: if a `thumbnail` workflow is saved, attach exactly the inputs it names. If the owner describes how they like their thumbnails made, save it with `art_workflow {action: save, workflow}` the first time you hear it (preset `poster-character-swap`: a stylized poster as the base, whose style wins; the base Roblox character's 3D model sheet; and the character's card art, used only for the character's design, so the poster's human figure becomes a Roblox-model version of that character. The card art's own rendering style stays on card art only). Also attach the earlier accepted thumbnails of the set as style anchors, so each new one is based on them. Same no-blood, no-gore, no real franchise names rules.

## Every day (or when asked how ads are doing)
1. Plays per thumbnail are not in Roblox's API. Open Ads Manager in the owner's signed-in browser (reuse an open Chrome; launch one if needed; never ask the owner to open it), open the campaign, pick a date range that ends 2 or more days ago, and read the asset table: impressions, clicks, plays, spend, playtime per thumbnail. Plays arrive up to 48 hours late, so newer days are not final.
2. `ads_report {campaign_id, through: "YYYY-MM-DD", ads: [{asset_id, impressions, clicks, plays, spend_usd, playtime_secs}]}`. With a fresh report the optimiser judges thumbnails by plays per view instead of clicks.
3. `ads_review {campaign_id}`: scores each thumbnail (leader, keep watching, loser, too early), cost per play, click-to-play share, what to do next, and the latest logged decisions.
4. Act on `next`:
   - A weak click-to-play share means the page, first screen or load time leaks. Check the game page has a gameplay video, then fix the game; do not add thumbnails or budget.
   - A weak click rate means new thumbnails. Follow `creative_brief`: attach the leader and the accepted set as style anchors plus outside references, change one thing per variant, no blood, gore or substances, no real franchise names on the image, run the content-safety check, `ads_upload_creative`, add it in Ads Manager, then `ads_propose {request: {action: "resume_ad", campaign_id, ad_id}}`. A new thumbnail serves only after the owner approves it.
   - Budget raises are never automatic: `ads_propose {increase_budget}` only after day 7 with a clear leader and good retention, and the owner decides.
5. Tell the owner in two lines: what changed since yesterday and what is next. Read the log with `ads_status` (`recent_decisions`).

## Pause rules (so you can predict them)
Judged only from day 4 of serving, never during Roblox's learning phase, on whole days at least 48 hours old, at least three thumbnails serving, one pause per day. A thumbnail is paused when its rate is under the best divided by 1.5 with a two-proportion z of 2.58 or more. These are Open-Ro defaults, not Roblox rules.

## Do not
- Do not pause by hand to hurry a test; the log should show the optimiser's reason.
- Do not compare objectives on cost per click alone.
- Do not run the same data twice; one report per day is enough.

## Gameplay trailer & game icon craft defaults
- **Game icon (profile picture):** Default to **bottom-centered title art** sized generously (`~72–80%` of icon width, clear of the character's face, with a subtle bottom contrast scrim and drop shadow) rather than tucked small in a corner.
- Capture authentic gameplay via GPU-accelerated headless Sway/Xwayland (`/dev/dri/renderD128`, `>= 20` unique FPS — never 5 FPS Xvfb).
- Assemble in OpenMotion with generous top headroom for the game logo, pair real human-composed music (e.g., DOVA-SYNDROME / OpenTracks cued at its drop) with silence-trimmed contextual motion-graphics SFX (zero barebones AI SFX packs, zero random metallic clanks), and upload via Creator Hub's `/videos` page (3 free uploads/month) before running paid ads.
