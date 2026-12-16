---
type: workflow
status: active
updated: 2026-12-15
---

# Monetization
Skills: `monetization-and-pages`.
proposed(claude, 2026-12-15): the method below is a suggestion, not an owner gate. Roblox facts carry their source; owner rules are in [standing rules](../rules/standing-rules.md).

Prices and price changes need the owner's yes ([standing rules](../rules/standing-rules.md)). Server owns every grant.

## Create and price them
Keep the store in `products.json` beside the game: `{"universeId": N, "passes": [{"key", "name", "price", "description", "image"}], "products": [...]}`.
`python3 scripts/roblox_products.py plan products.json` shows the difference from Roblox; `apply --yes` (after the owner approves names and prices) creates and updates them, keeps ids in `products.ids.json`, and with `--luau src/shared/ProductIds.luau` writes the module the game requires. It never deletes. Open Cloud endpoints and scopes: [passes](https://create.roblox.com/docs/cloud/reference/features/game-passes), [products](https://create.roblox.com/docs/cloud/reference/features/developer-products) (`game-pass` and `developer-product` read/write).

## Developer products and receipts
- Set `MarketplaceService.ProcessReceipt` once, in one server script, for every product ([reference](https://create.roblox.com/docs/reference/engine/classes/MarketplaceService#ProcessReceipt)).
- Make it idempotent: keep granted `PurchaseId`s in the player's saved profile; grant and record together; return `PurchaseGranted` only after that save has succeeded (ProfileStore: `Profile.LastSavedData`). Otherwise `NotProcessedYet`.
- It can run on two servers for one purchase, and retries only on another purchase or a rejoin.
- Never grant from `PromptProductPurchaseFinished`.

## Passes and free trials
Since 2 Dec 2026 a player can try a pass for one game session ([announcement](https://devforum.roblox.com/t/4995943), [passes](https://create.roblox.com/docs/production/monetization/passes)).
- `UserOwnsGamePassAsync` returns true **during a trial**. Fine for temporary access.
- Permanent items, currency or saved data: only when `MarketplaceService:GetPassOwnershipAsync(player, passId).Owned` is true.
- Before a game calls `RedeemGamePassFreeTrial` (none does yet): give the perk for that visit only; keep the saved value and retry when the ownership call errors; when a purchase arrives while `Active` and not `Owned`, check again after a few seconds, because a trial-to-paid buy may not be recorded yet.
- `PromptGamePassPurchaseFinished` also fires with `true` when a trial starts.
- No event fires when a trial ends: re-check when it matters instead of caching for the session.
- New passes have trials off; turning them on is a Creator Hub setting. Test start, active and expiry in Studio first.

## Prices
- Show the live price from `GetProductInfoAsync`, asked on the client so the player sees their own price. Never type a number into UI or art.
- New items are enrolled in [Managed Pricing](https://devforum.roblox.com/t/4684738) automatically (regional prices and price tests), so players can see different prices.
- From 21 Jan 2027 `GetProductInfoAsync` returns `ProductId` 0 for assets and passes; use the id you passed in ([notice](https://devforum.roblox.com/t/5027794)). Developer products and receipts are unchanged.

## Paid random items
Anything random bought with Robux, or with currency that Robux can buy: eggs, spins, chests, luck boosts, pity, upgrade chances ([policy](https://create.roblox.com/docs/production/monetization/paid-random-items)).
- Before purchase show every outcome with its numeric percentage, totalling 100%. A long list can sit behind a button labelled "Details" or "Info"; an (i) icon alone is not enough.
- Boosts state their effect in numbers, and the shown odds update while active.
- Odds come from the same config the server rolls with.
- Call `PolicyService:GetPolicyInfoForPlayerAsync`; when `ArePaidRandomItemsRestricted` is true, do not let them buy it: hide it, block it with a message, or offer an unpaid earnable path or a direct purchase instead. If the call fails, treat the player as restricted and retry.

## Tests
Same receipt twice grants once; save failure returns `NotProcessedYet`; trial player gets access and nothing permanent; restricted player cannot roll with paid currency; prices render from the API.
