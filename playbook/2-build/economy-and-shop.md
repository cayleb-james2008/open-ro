# Economy and shop

**Open this when** you tune prices/rewards, balance luck drops, or add Robux passes and products.
**Done when** you know when players reach each upgrade (in minutes), every Robux item delivers reliably on the server, there are zero first-minute popups, and the game is complete without paying.

## 1. Pace from time, not guesses

| Milestone | Target time |
| --- | --- |
| First purchase | ~30 seconds |
| Second purchase | ~2 minutes |
| Third purchase | ~4 minutes |
| Next upgrades | ~1.5x the step before |
| First big unlock / rebirth | 1 visit |
| End of current content | several days |

Write a tiny simulation test in `tests/` that plays with real prices (20m/day casual and 3h/day keen, 200 runs if random) and prints progress at 5m, 30m, 1d and 3d. Label it as a plan, not real player data.

- Keep a source (in) and sink (out) for every currency. Always leave a way to earn from zero.
- First sale pays **at least** the cost of the first tutorial purchase (read prices from `GameConfig`, never hardcode in copy).
- Make multipliers carefully (2×2×2 = 8); prefer additive bonuses. Cheaper updates are safe; raising prices angers players.
- Offline rewards: cap (e.g. 8 hours) and display clearly on return. Missing a daily gift day pauses, never resets.

## 2. Server-trusted rewards & 2027 API note

Cooldowns between rewards must match the fastest honest player (test max upgrades + spam requests for 30s).

> **2027 API deadline (`GetProductInfoAsync`):** Starting **January 21, 2027**, `GetProductInfoAsync` returns `ProductId = 0` for assets and passes. Keep the ID you passed in instead of reading `.ProductId` from the response. (`ProcessReceipt`'s `receiptInfo.ProductId` is unaffected.) `./ro check` flags this automatically.

## 3. What to sell (fair shop)

- **Passes** (buy once, keep forever): checks `session.passes.<name>` every time — **never** save pass ownership (players may have free trials or refunds).
- **Products** (repeatable): coins, boosts, server helpers — grant immediately via server `ProcessReceipt` handler in `src/server/Game`.

Typical starter shop: **3 fair items** (e.g., 49, 99, 199 Robux). Never paywall progression, never use fake countdowns, and **never show a purchase popup in the first minute**. Show contextual offers once (e.g., full bag -> bigger bag). Always display live Roblox prices via `ui.shop` (prices vary by region).

High-performing repeatable offers (keep progression completable free):
- **Starter Pack (min 3+ items):** One-time bundle combining at least 3 distinct rewards (e.g., currency, useful tool/pet, short boost) priced cleanly for a first buyer. Show once after the onboarding loop, never in minute 1.
- **Forever Pack:** Alternating free + paid linear reward track where each free tier introduces the next paid tier. Save track index additively; never reset progress unexpectedly.
- **Server-Wide Gift Buff:** Developer product that buffs everyone in the server for a timed window (use `core.growth.grantBuff(name, multiplier, seconds, buyerName)`). Extending an active timer rewards repeat gifters without stacking unbounded multipliers.
- **Friend boost & experiments:** Use `core.growth.friendBoost(session)` for social retention bonuses, and `core.growth.experiment(session, key, default)` (`ConfigService:GetConfigForPlayerAsync`) to test prices or reward pacing with a safe fallback default.

```sh
./ro sell add pass --name "Fast Shoes" --price 99 --description "You walk 30% faster, forever." --icon shoes.png
./ro sell add product --name "500 Coins" --price 49 --description "500 coins, right away."
./ro sell list
```

## 4. Paid random items (`random = true` odds)

If players buy eggs/chests/wheels with Robux (or with coins bought with Robux):
- Show **every possible result and exact percentage** adding up to 100% **before** purchase (plain button `"Details"`, never just a tiny `(i)`).
- UI and server roll read the **exact same table** (including temporary luck boosts).
- Gate behind `not session.noLuck` so restricted countries never see paid random items ([Roblox paid random items rules](https://create.roblox.com/docs/production/monetization/paid-random-items)).
- Test luck odds with 200+ random trials (and add pity caps where appropriate). Earning eggs by play and selling specific pets directly is simpler and friendlier for young players.
