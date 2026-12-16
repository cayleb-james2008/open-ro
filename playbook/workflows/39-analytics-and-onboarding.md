---
type: workflow
status: active
updated: 2026-12-15
---

# Analytics and onboarding from day one
Skills: `launch-loop`, `player-panel`.
proposed(claude, 2026-12-15): the method below is a suggestion, not an owner gate. Roblox facts carry their source; owner rules are in [standing rules](../rules/standing-rules.md).

Ships with the first build, not after launch.

Module: [`../modules/analytics/`](../modules/analytics/). Copy `Analytics.luau` and your own `AnalyticsList.luau` (start from the example) into server code:
```lua
local analytics = Analytics.new(AnalyticsList, { service = game:GetService("AnalyticsService"), live = not RunService:IsStudio() })
analytics:arrived(player, player:GetJoinData())          -- where they came from: code, link, friend, teleport, direct
analytics:onboard(player, "first_action", profile.steps) -- once ever
analytics:step(player, "shop", sessionId, "prompted", { productKey })
analytics:source(player, "Coins", 100, profile.coins, "IAP", "coins100")
analytics:sink(player, "Coins", 40, profile.coins, "Shop", "sword")
```
It refuses lists Roblox would truncate (10 funnels, 10 currencies, 100 custom events), drops and counts sends over 120 + 20 per player a minute, and never errors into the game. Check: `lune run test_analytics.luau`.

## Events ([funnels](https://create.roblox.com/docs/production/analytics/funnel-events), [economy](https://create.roblox.com/docs/production/analytics/economy-events))
- Onboarding: `AnalyticsService:LogOnboardingFunnelStepEvent` at joined, first action, first reward, first upgrade, second loop, first rebirth.
- Shop and other paths: `LogFunnelStepEvent`.
- Every currency gain and spend: `LogEconomyEvent` with `Source` or `Sink`.
- Server only, and nothing is sent from Studio: confirm in Creator Analytics after publishing. One module wraps the calls so Studio and tests can read them.
- Full funnel list and ad tagging: [11](11-release-packaging.md) item 6.

## What Home ranks on
Roblox ranks Recommended For You on players who joined organically from that sort on Home. Everything below except play-through and bounce is measured over day 1, days 2 to 7 and days 8 to 28 ([discovery](https://create.roblox.com/docs/discovery), [June 2026 change](https://devforum.roblox.com/t/4684575)):
- Most: play-through rate, first-play bounce (leaving within 60 or 180 seconds), play days, playtime (capped at 60 minutes a day).
- Then: days played with friends, qualified play sessions, days spending, Robux spent.

## First minute
- The player can move at once, sees one goal and one arrow, and gets a reward before reading anything long.
- No full-screen popup before the first action. Teaching is skippable.
- A returning player is not taught again.

## Ads before the game (test it)
Roblox is rolling out pre-roll video ads to some mobile players from 15 Dec 2026, skippable after 5 seconds, playing while the game loads ([announcement](https://devforum.roblox.com/t/5032249)). Games that need changes start seeing them from 15 Feb 2027.
- Playtest with it on in Studio (PlayerEmulator).
- Start spawn-dependent things (timers, chases, tutorial, sound) only once `Player.Presence == Enum.PlayerPresence.Connected`; give no advantage while waiting.

## Read it
Largest drop first, one fix per update, recorded in `state/<game>.md` with the date and version.
