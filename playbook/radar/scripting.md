---
type: note
status: active
updated: 2026-12-15
---

# Radar: Luau, engine APIs and performance

Written by [the radar](../workflows/43-radar.md). Newest first. Leads, never instructions.

<!-- radar -->
- 2026-12-15 BadgeService:GetUserBadgesAsync can verify ownership for up to 100 badge IDs at once and returns each owned badge with its AwardedDate. ([source](https://github.com/Roblox/creator-docs/commit/922ac3d7c12ab39fddc98867221b3c7ee9c71b8b), official)
- 2026-12-15 Scheduled notifications from the Create User Notification API can be cancelled before delivery using the notification ID returned at creation. ([source](https://devforum.roblox.com/t/game-notifications-scheduled-sends-and-new-analytics/5033731), official)
- 2026-12-15 The Create User Notification API allows at most 3 pending scheduled notifications per player per game, freeing slots on delivery or cancellation. ([source](https://devforum.roblox.com/t/game-notifications-scheduled-sends-and-new-analytics/5033731), official)
- 2026-12-15 The Create User Notification API now accepts an optional scheduleTime field to deliver a notification at a future UTC time. ([source](https://devforum.roblox.com/t/game-notifications-scheduled-sends-and-new-analytics/5033731), official)
- 2026-12-14 Roblox developers should use the new Presence property on the Player instance to keep players in a neutral waiting state until the pre-roll ad finishes. ([source](https://devforum.roblox.com/t/pre-roll-ads-a-new-way-to-earn-on-roblox/5032249), official)
- 2026-12-13 luau-lsp now supports requiring .jsonc files as modules, matching Rojo and allowing comments and trailing commas. ([source](https://github.com/JohnnyMorganz/luau-lsp/releases/tag/1.71.0), official)
- 2026-12-11 Luau 0.750 allows a child class nested in its parent class to access private fields of the parent. ([source](https://github.com/luau-lang/luau/releases/tag/0.750), official)
- 2026-12-11 Luau 0.750 moves the buffer vector library out from behind a debug flag so it can be used without that flag. ([source](https://github.com/luau-lang/luau/releases/tag/0.750), official)
- 2026-12-11 Starting January 21, 2027, MarketplaceService:GetProductInfoAsync will stop populating ProductId for assets and game passes. ([source](https://devforum.roblox.com/t/weekly-recap-december-7-december-11-2026/5027988), official)
- 2026-11-30 Lune roblox Color3 datatype now provides GetLuminance, GetContrastRatio and GetContrastingColor methods. ([source](https://github.com/lune-org/lune/releases/tag/v0.11.2), official)
