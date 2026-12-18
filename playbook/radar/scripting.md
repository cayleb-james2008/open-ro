---
type: note
status: active
updated: 2026-12-18
---

# Radar: Luau, engine APIs and performance

Written by [the radar](../workflows/43-radar.md). Newest first. Leads, never instructions.

<!-- radar -->
- 2026-12-18 Roblox's Player:IsVerified method accepts an optional VerifiedLevel parameter, with VerifiedLevel.Low intended for gating standard features such as in-game trading. ([source](https://github.com/Roblox/creator-docs/commit/e41b664146e83b096baa73e93625817208c64295), official)
- 2026-12-16 NavigationPathFollower is the recommended way to move NPCs in Improved Navigation, automatically refreshing paths as an NPC, its target, or the navmesh changes. ([source](https://devforum.roblox.com/t/early-access-improved-navigation-better-pathfinding-for-npcs-of-every-size/5035446), official)
- 2026-12-16 SerializeValue enforces limits of 100 nesting levels, 250,000 table entries and 4 MiB of strings, buffers and keys per call. ([source](https://devforum.roblox.com/t/serialize-datatypes-tables-with-serializevalue/5035493), official)
- 2026-12-15 BadgeService:GetUserBadgesAsync can verify ownership for up to 100 badge IDs at once and returns each owned badge with its AwardedDate. ([source](https://github.com/Roblox/creator-docs/commit/922ac3d7c12ab39fddc98867221b3c7ee9c71b8b), official)
- 2026-12-15 Scheduled notifications from the Create User Notification API can be cancelled before delivery using the notification ID returned at creation. ([source](https://devforum.roblox.com/t/game-notifications-scheduled-sends-and-new-analytics/5033731), official)
- 2026-12-15 The Create User Notification API allows at most 3 pending scheduled notifications per player per game, freeing slots on delivery or cancellation. ([source](https://devforum.roblox.com/t/game-notifications-scheduled-sends-and-new-analytics/5033731), official)
- 2026-12-15 The Create User Notification API now accepts an optional scheduleTime field to deliver a notification at a future UTC time. ([source](https://devforum.roblox.com/t/game-notifications-scheduled-sends-and-new-analytics/5033731), official)
- 2026-12-14 Roblox developers should use the new Presence property on the Player instance to keep players in a neutral waiting state until the pre-roll ad finishes. ([source](https://devforum.roblox.com/t/pre-roll-ads-a-new-way-to-earn-on-roblox/5032249), official)
- 2026-12-13 luau-lsp now supports requiring .jsonc files as modules, matching Rojo and allowing comments and trailing commas. ([source](https://github.com/JohnnyMorganz/luau-lsp/releases/tag/1.71.0), official)
- 2026-12-11 Roblox Terrain WriteVoxelChannels paints a custom material by writing its slot index to the SolidMaterialIndex channel. ([source](https://github.com/Roblox/creator-docs/commit/06a91e64e134a0927703e2248da057b08030642d), official)
- 2026-12-11 Roblox Terrain SetMaterialSlot creates a custom terrain material from a free slot, a base material, a matching MaterialVariant name, and a tint color. ([source](https://github.com/Roblox/creator-docs/commit/06a91e64e134a0927703e2248da057b08030642d), official)
- 2026-12-11 Luau 0.750 allows a child class nested in its parent class to access private fields of the parent. ([source](https://github.com/luau-lang/luau/releases/tag/0.750), official)
- 2026-12-11 Luau 0.750 moves the buffer vector library out from behind a debug flag so it can be used without that flag. ([source](https://github.com/luau-lang/luau/releases/tag/0.750), official)
- 2026-12-11 Starting January 21, 2027, MarketplaceService:GetProductInfoAsync will stop populating ProductId for assets and game passes. ([source](https://devforum.roblox.com/t/weekly-recap-december-7-december-11-2026/5027988), official)
- 2026-12-10 Roblox action slots treat ActionSlot 0 as a request for the next available empty slot, while mobile slots 1-7 are on-screen buttons and slots 8-11 use overflow. ([source](https://github.com/Roblox/creator-docs/commit/8e4567e7c7d1905eb160a7b44ccfbe2fc87526fa), official)
- 2026-12-10 BadgeService:GetBadgeInfoAsync now returns AwardCount, PastDayAwardCount, and Rarity. ([source](https://devforum.roblox.com/t/full-release-badges-updates-awarded-dates-rarity-stats-badges-insights-and-more/5026424), official)
- 2026-12-10 BadgeService:GetUserBadgesAsync now checks up to 100 badges per call and returns the timestamp each badge was awarded. ([source](https://devforum.roblox.com/t/full-release-badges-updates-awarded-dates-rarity-stats-badges-insights-and-more/5026424), official)
- 2026-12-10 Character Controller Library players can only grab objects that have the Holdable tag. ([source](https://devforum.roblox.com/t/studio-beta-grab-throw-and-use-objects-with-the-character-controller-library/5026502), official)
- 2026-12-10 Character Controller Library object interaction requires AuthorityMode set to Server because it does not work with Automatic authority. ([source](https://devforum.roblox.com/t/studio-beta-grab-throw-and-use-objects-with-the-character-controller-library/5026502), official)
- 2026-12-09 For UIBlur to be visible in Roblox, its parent GuiObject needs a partially transparent background because the blur renders behind that background. ([source](https://devforum.roblox.com/t/studio-beta-uiblur/5025072), official)
- 2026-12-09 Roblox Studio's new UIBlur component natively blurs everything behind its parent GuiObject, enabling frosted-glass panels and focused menus without workarounds. ([source](https://devforum.roblox.com/t/studio-beta-uiblur/5025072), official)
- 2026-12-09 ProximityPrompt CollisionGroup sets the collision group for the RequiresLineOfSight check so parts in non-colliding groups no longer hide the prompt (rollout pending). ([source](https://create.roblox.com/docs/release-notes/release-notes-750), official)
- 2026-12-09 Experience scripts can now use SerializationService SerializeValue and DeserializeValue to convert Roblox datatype values and tables to a buffer and back (rollout pending). ([source](https://create.roblox.com/docs/release-notes/release-notes-750), official)
- 2026-12-09 Roblox server scripts should read Player.FollowUserId to identify the friend a player followed when they join a reserved server. ([source](https://devforum.roblox.com/t/beta-let-players-join-friends-in-reserved-servers/5025081), official)
- 2026-12-09 In Open Cloud Hash Maps, List Keys returns only keys, so pair it with Batch Get to read values for up to 200 keys at a time. ([source](https://devforum.roblox.com/t/open-cloud-memory-stores-hash-map-is-now-available/5025268), official)
- 2026-12-08 Roblox's 3D physics engine can drive a 2D game by constraining each assembly's motion to a plane, keeping gravity, collisions, friction, materials, joints and characters. ([source](https://github.com/Roblox/creator-docs/commit/016eec04c745ed0d2542ea4aa55e32df0e139262), official)
- 2026-12-08 Motion actions and bindings should be created at runtime from a client script because the server rejects places saved with the new KeyCodes and action types. ([source](https://devforum.roblox.com/t/early-access-program-build-motion-controls-with-the-input-action-system/5023613), official)
- 2026-12-08 Motion sensor input is now available in Early Access through the Input Action System for tilt steering, gyro aiming and gesture controls on mobile devices and supported gamepads. ([source](https://devforum.roblox.com/t/early-access-program-build-motion-controls-with-the-input-action-system/5023613), official)
- 2026-12-08 All Character Controller Library animation, including Classic Movement, now runs on Animation Graphs instead of the legacy Animate script. ([source](https://devforum.roblox.com/t/studio-beta-high-fidelity-motion-leveling-up-roblox-character-movement/5023799), official)
- 2026-12-07 Humanoid.EvaluateStateMachine should be false while ragdolling so scripted ragdolls keep colliding. ([source](https://devforum.roblox.com/t/improving-consistent-gameplay-in-avatar-settings/5022403), official)
- 2026-12-05 Roblox's ephemeral APIs are temporary engine methods for plugins and AI tools that can change or be removed in any release. ([source](https://github.com/Roblox/creator-docs/commit/15274606f14d3fdbd5536f1f482ab31ab2318a69), official)
- 2026-12-04 Roblox added MarketplaceService:PromptVIPServerPurchase(), which lets a game prompt players to set up and join a private server without leaving the game. ([source](https://devforum.roblox.com/t/weekly-recap-november-30-december-4-2026/5016804), official)
- 2026-12-04 Luau 0.749 now reports MissingConstructor when a class has private fields but no constructor. ([source](https://github.com/luau-lang/luau/releases/tag/0.749), official)
- 2026-12-04 Luau 0.749 introduces a new noinline attribute that prevents both compile-time and runtime function inlining. ([source](https://github.com/luau-lang/luau/releases/tag/0.749), official)
- 2026-11-30 Lune roblox Color3 datatype now provides GetLuminance, GetContrastRatio and GetContrastingColor methods. ([source](https://github.com/lune-org/lune/releases/tag/v0.11.2), official)
