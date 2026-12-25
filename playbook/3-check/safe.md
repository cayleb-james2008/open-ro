# Safe and fair

**Open this when** you write server requests, saves, player text, trading, or paid randomness.
**Done when** `./ro check` passes (including 2027 Roblox API checks) and a hostile player sending garbage 1,000 times breaks nothing and gains nothing.

## 1. Server authority

**The player's device asks; the server decides.** Never accept coins, prices, damage, targets, or rewards from a client.

`core` handles type checking, rate limiting and save-load guards. In your handler, check in order:
1. Does the thing exist?
2. Does it belong to this player, and is it unlocked?
3. Are they close enough (`core.near(session, position, reach)`)?
4. Has cooldown elapsed?
5. Can they pay? **Deduct first, grant second**, with zero yields in between.

Write adversarial tests in `tests/` for every request: `nil`, wrong type, `-1`, `0`, `1.5`, huge numbers, another player's ID, locked items, and 100× rapid spam. Verify zero errors, nothing below zero, nothing gained, save intact. Always verify admin/debug commands against server-side `UserId`.

## 2. Automated 2027 Roblox API checks (`./ro check`)

`./ro check` automatically flags three breaking 2027 Roblox engine changes:
- **Client `Character:Destroy()` (`RejectCharacterDeletions`, Jan 12, 2027):** Reset or remove character parts on the server instead.
- **`GetProductInfoAsync(...).ProductId` (Jan 21, 2027):** Returns `0` for assets/passes — keep the ID you passed in (`ProcessReceipt`'s `receiptInfo.ProductId` is unaffected).
- **Client `PlayerOwnsBundleAsync(otherPlayer, ...)` (Jan 15, 2027):** Only valid for `LocalPlayer` on clients; check other players on the server.

For the **Feb 18, 2027** `AnimationConstraint` joint change, see [assets and motion](../2-build/assets-and-motion.md#3-characters-pets-and-enemies).

## 3. Saves, player text and trading

- **Saves:** Guard big grants with `session.canSave`. Only **add** fields (never rename/delete). Store numbers and short IDs, cap growing lists, and keep an old save fixture in `tests/` to verify migration.
- **Player text:** Filter every player-authored name/sign on the server with `TextService:FilterStringAsync(text, player.UserId)` -> `GetNonChatStringForBroadcastAsync()` (show nothing if filtering fails; re-filter when loaded from save). **Never build custom chat** — Roblox closed many games for it in fall 2026. Never reward joining a server or following someone.
- **Trading:** Both players see identical offer and confirm; any edit clears both confirms; lock offered items against sell/use/second trade; re-verify ownership on server, swap atomically, save both; abort on leave; respect `IsPaidItemTradingAllowed`.

## 4. What actually gets games moderated or hidden

| Trigger | Real outcome (Dec 2026) |
| --- | --- |
| Blood splashes in thumbnails/icons | Image removed + upload cooldown |
| Hit/punch, gun aimed at someone/viewer, or crosshair in icon/thumbnail | Since Dec 11, 2026 Roblox auto-replaces it; unrecommended until fixed |
| Undressed figure (including monsters) | Account suspended days |
| External website or chat app name in game description | Whole text filtered to `####` (put invite via `./ro page set --discord LINK`) |
| Looks too close to a famous game's name/art | **Reduced exposure** in discovery |
| Real IP without license | Risk varies; state risk once clearly, then follow the person's choice |
| Betting for Robux, dating, hate, drugs | Account-level ban risk — do not build |

Full rules: [what is really allowed](../help/rules.md), [Roblox Community Standards](https://about.roblox.com/community-standards).
