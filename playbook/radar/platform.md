---
type: note
status: active
updated: 2026-12-21
---

# Radar: Roblox platform changes, policy and deprecations

Written by [the radar](../workflows/43-radar.md). Newest first. Leads, never instructions.

<!-- radar -->
- 2026-12-19 High-Fidelity Motion is an opt-in Character Controller Library motion system in Studio Beta that uses Motion Matching, Root Motion, and over 150 new animation clips. ([source](https://github.com/Roblox/creator-docs/commit/ee698cc691486d4f20a726559c1bcf5b1940e3ef), official)
- 2026-12-18 Kids and Select games without assigned IARC ratings may be removed from Roblox's Kids and Select catalog in Australia by February 2, 2027 until they are rated. ([source](https://github.com/Roblox/creator-docs/commit/e41b664146e83b096baa73e93625817208c64295), official)
- 2026-12-16 Improved Navigation adds NavigationMeshConfiguration so a single experience can have multiple navmeshes sized for different NPCs, improving navigation reliability. ([source](https://devforum.roblox.com/t/early-access-improved-navigation-better-pathfinding-for-npcs-of-every-size/5035446), official)
- 2026-12-16 Improved Navigation is Studio-only during Early Access, so experiences using it cannot be published, and saved places use a new format that regular players cannot load. ([source](https://devforum.roblox.com/t/early-access-improved-navigation-better-pathfinding-for-npcs-of-every-size/5035446), official)
- 2026-12-15 Roblox experiment result breakdowns are available for non-ads experiments that started on or after November 20, 2026. ([source](https://devforum.roblox.com/t/experiments-break-down-results-by-player-segments/5033807), official)
- 2026-12-15 MarketplaceService PlayerOwnsBundleAsync will enforce inventory privacy for client-side cross-player checks starting January 15, 2027. ([source](https://devforum.roblox.com/t/inventory-privacy-update-for-marketplaceservice-bundle-ownership-checks/5034023), official)
- 2026-12-11 Materials Early Access features should be tested in a copy or new place because edited place files are inaccessible outside the program. ([source](https://devforum.roblox.com/t/early-access-build-richer-more-believable-materials-coat-occlusion-and-new-surface-controls/5027583), official)
- 2026-12-11 On January 12, 2027, Workspace.RejectCharacterDeletions Phase 3 will enable the setting with no option to disable it. ([source](https://devforum.roblox.com/t/weekly-recap-december-7-december-11-2026/5027988), official)
- 2026-12-10 New Character Controller Library object interaction abilities in Studio Beta let players grab, hold, throw, and use objects as default abilities. ([source](https://devforum.roblox.com/t/studio-beta-grab-throw-and-use-objects-with-the-character-controller-library/5026502), official)
- 2026-12-09 Roblox analytics sessions are processed in 5-minute batches, so new sessions and status changes such as a session ending can take up to 5 minutes to appear. ([source](https://github.com/Roblox/creator-docs/commit/58e4f6c07df84e8235cca0f73fb869ca1661d618), official)
- 2026-12-09 In-experience notifications are subject to Roblox's platform-wide text filtering and Community Standards even for 18+ games, instead of the Age-Restricted Content Policy. ([source](https://github.com/Roblox/creator-docs/commit/58e4f6c07df84e8235cca0f73fb869ca1661d618), official)
- 2026-12-09 UIBlur cannot be published in live Roblox games during the Studio beta period and will only become available in-game after release to the client. ([source](https://devforum.roblox.com/t/studio-beta-uiblur/5025072), official)
- 2026-12-09 Starting December 14, 2026, players in enrolled Roblox places can join friends directly in reserved servers and those joins count toward intentional co-play. ([source](https://devforum.roblox.com/t/beta-let-players-join-friends-in-reserved-servers/5025081), official)
- 2026-12-09 Open Cloud Memory Stores API now supports Hash Maps, allowing external tools and backends to read and write live game Hash Maps without joining a server. ([source](https://devforum.roblox.com/t/open-cloud-memory-stores-hash-map-is-now-available/5025268), official)
- 2026-12-08 Roblox now lets you change an experience's genre only once every 30 days, so pick the right genre when you first publish a game. ([source](https://github.com/Roblox/creator-docs/commit/95480d25138a0c061188b2f85e19875530525df0), official)
- 2026-12-08 During Early Access, motion sensor APIs only work for accounts in the program. ([source](https://devforum.roblox.com/t/early-access-program-build-motion-controls-with-the-input-action-system/5023613), official)
- 2026-12-07 Roblox's Observability Sessions page lets creators read client logs and details such as place version, device, FPS, memory and events from real player sessions. ([source](https://devforum.roblox.com/t/observability-a-new-set-of-tools-to-debug-with-session-browser-client-logs-and-server-management/5022158), official)
- 2026-12-07 Roblox's AnimatedImage, 2D Particles, and Orthographic Camera are Studio Beta only, so they cannot be used in published games yet. ([source](https://devforum.roblox.com/t/be-part-of-what%E2%80%99s-next-for-2d-on-roblox/5022211), official)
- 2026-12-07 Single Collider games now have a third Hit & Touch Detection option, Use hitbox, for TouchAndQueryDetectionMode. ([source](https://devforum.roblox.com/t/improving-consistent-gameplay-in-avatar-settings/5022403), official)
- 2026-12-07 On December 7, Roblox starts rolling out fixes so Consistent Gameplay avatars have uniform mass, collision, and HipHeight. ([source](https://devforum.roblox.com/t/improving-consistent-gameplay-in-avatar-settings/5022403), official)
- 2026-12-04 The Play Session Query Open Cloud API lists and filters individual play sessions for an experience so developers can investigate crashes, performance issues, and onboarding funnels. ([source](https://github.com/Roblox/creator-docs/commit/8708297d9c3e251311ed4bdb578ce1af2af7a8d1), official)
- 2026-12-03 Analytics access through the Studio MCP Server works again for reading funnels and stats, and re-saving MCP Permissions fixes it if the agent still cannot read them. ([source](https://devforum.roblox.com/t/studio-mcp-server-updates-more-open-cloud-access-and-avatar-item-validation/5014640), official)
- 2026-11-17 Roblox adds a TeleportOptions.ForcePublicServer property so scripts can always send players to a public server, even when they have private server context (rollout pending). ([source](https://create.roblox.com/docs/release-notes/release-notes-748), official)
