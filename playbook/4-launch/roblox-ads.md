# Roblox ads

**Open this when** players already stay and return, and the person wants to spend real money on a small ad test.
**Done when** one capped test has finished and the person knows exact spend, plays, cost-per-play, and retention.

## Key terms (explain first)

- **Ad credit:** Prepaid ad balance on Roblox bought with Robux (`1 ad credit = $1` of ads). It never renews automatically — when used up, ads stop.
- **Spending limit:** The hard cap Open-Ro enforces across all campaigns after the person explicitly approves a plan on `./ro allow`.

## 1. Cash vs. ad credit warning ($20 -> ~$7)

**Tell the person before they buy anything:** **$20 in cash does NOT buy $20 of ads through Robux ad credit.**

1. Open-Ro spends **ad credit** only (never saves a card). Cash becomes Robux first (`roblox.com` gives up to 25% more than mobile apps).
2. Turning Robux into ad credit is **irreversible**. At Dec 2026 rates (~2,000 Robux for $19.99, ~263 Robux per ad credit), **$20 cash becomes only ~$7 of ad credit** — too small for a real test. Always trust the live rate shown by Roblox before clicking Buy.
3. **Want full dollar-for-dollar value?** They can pay by card directly on [create.roblox.com/advertise](https://create.roblox.com/advertise) (turn auto-reload off). Note: Open-Ro's spending limit and automated checks do not cover card-funded campaigns created directly on Roblox.

## 2. Is it worth paying yet?

```sh
./ro ads ready
```

Ads only bring players to the door. If they leave in minute 1, you pay for bounces — fix [updates and numbers](../5-grow/updates-and-numbers.md) and try free [gameplay videos](videos.md) **first**.

Tell the person honestly before they approve anything:
> *An ad is a test, and you can lose all of it. Do not count on earning it back. Pick an amount you would not miss.*

Typical test: **7 days at $5/day ($35 ad credit)**, or a quick 3-day $15 check for clicks only. `./ro ads plan` reports the real minimum Roblox requires for this game.

## 3. Safe order (never spend early)

1. **Connect (free):** `./ro connect roblox-ads` — local page for API key (cannot buy credit).
2. **Plan (free):** `./ro ads plan --budget 15 --days 3` (or add `--goal long-plays` for `LONG_PLAYS` when optimizing for players who stay, instead of raw `PLAYS`). Shows duration, cap, Robux cost, Roblox's estimate, and any approved `PREVIEW_VIDEO` asset found in the ads library.
3. **Approve:** Person approves exact plan + 18+ tick on `./ro allow`. Open-Ro never exceeds this cap.
4. **Buy credit (only after yes):** `./ro clicks roblox-credit` — buy exact planned amount, do not save a card.
5. **Start:** `./ro ads start` — launches the exact approved plan (plans expire after 7 days). Stops automatically when time or credit runs out.

## 4. Creative rules & monitoring

Use 4–5 **distinct** wide pictures of real gameplay (see [store page](store-page.md)) — no red arrows, no fake `"!"`, nothing missing from the game. If an approved `PREVIEW_VIDEO` asset is in your Roblox ads library, `./ro ads plan` attaches it conditionally; otherwise it runs image creatives only.

```sh
./ro ads check
```

Let a new campaign run untouched for **3 days** (early numbers are noise; pausing resets Roblox's learning phase). Only pause (`./ro ads pause`) or stop (`./ro ads stop`) when something is broken.

## 5. Measure cost-per-play, not just clicks

| Signal | Meaning | Fix |
| --- | --- | --- |
| High views, low clicks | Weak thumbnail idea | New wide picture concepts |
| High clicks, low plays | Store page mismatch / slow load | [Store page](store-page.md) |
| High plays, quick exit | Weak start | [First minute](../2-build/first-minute.md) |
| Plays + returns | Working | Report **cost-per-play**, ask before spending more |

Always judge winners by **lowest cost-per-play**, never highest click rate. `./ro ads check` reports click-to-play conversion % when `SponsoredAdsPlays` is available and warns whenever conversion drops below **25%** (high-CTR bait or store-page mismatch). Report real spend, plays, and stay time in three plain sentences.
