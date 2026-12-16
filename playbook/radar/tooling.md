---
type: note
status: active
updated: 2026-12-16
---

# Radar: Project tools: Rojo, Lune, Wally, Luau LSP, linters, Studio plugins

Written by [the radar](../workflows/43-radar.md). Newest first. Leads, never instructions.

<!-- radar -->
- 2026-12-16 Rojo upload no longer requires the universe ID to be specified. ([source](https://github.com/rojo-rbx/rojo/releases/tag/v7.8.0), official)
- 2026-12-15 The revamped OBJ Exporter in Roblox Studio is now an opt-out Studio Beta with improved stability, progress tracking, and cancellation for exports. ([source](https://devforum.roblox.com/t/studio-beta-export-large-scenes-to-obj-with-the-revamped-exporter/5033771), official)
- 2026-12-15 Roblox Creator Hub Experiments now lets you break down results by player segments including age bracket, gender, and new versus returning players. ([source](https://devforum.roblox.com/t/experiments-break-down-results-by-player-segments/5033807), official)
- 2026-12-14 rbx-headless mcp runs a local stdio MCP server with 16 tools so coding agents can join players, run Luau as one client, simulate remote calls and restore snapshots. ([source](https://github.com/Intelfy-Co/rbx-headless), [second](https://github.com/Intelfy-Co/rbx-headless), community, 2 sources)
- 2026-12-11 The Roblox Creator Hub BadgeService observability dashboard shows real-time requests by API method, response status, request source, and place. ([source](https://github.com/Roblox/creator-docs/commit/06a91e64e134a0927703e2248da057b08030642d), official)
- 2026-12-11 Roblox Archives are built on ZIP and JSON Lines (JSONL), so tools can be built around them using existing libraries. ([source](https://devforum.roblox.com/t/introducing-roblox-archives-rbx/5027517), official)
- 2026-12-11 Roblox Studio will save places to the cloud as Roblox Archives (.rbx) by default starting in mid-January, and will extend archive support to models in January and February. ([source](https://devforum.roblox.com/t/introducing-roblox-archives-rbx/5027517), official)
- 2026-12-11 Studio Audio Activity Monitor lists every playing audio instance with live volume bars and pause lookback for debugging. ([source](https://devforum.roblox.com/t/new-visual-audio-debugging-tools-in-studio/5027755), official)
- 2026-12-11 Studio Audio Viewport Visualizations show audio source icons colored by volume with rolloff ranges on selection. ([source](https://devforum.roblox.com/t/new-visual-audio-debugging-tools-in-studio/5027755), official)
- 2026-12-08 The Open Cloud Snapshot Data Stores API takes a snapshot of all data stores in a game once a day; take one before publishing updates that change storage logic. ([source](https://github.com/Roblox/creator-docs/commit/016eec04c745ed0d2542ea4aa55e32df0e139262), official)
- 2026-12-08 The Roblox Open Cloud Assets API can upload an asset as a draft when a Create Asset or Update Asset request sets published to false. ([source](https://github.com/Roblox/creator-docs/commit/a98a0b134b52249fe64ec156ec6fe849253f5fc7), official)
- 2026-12-08 Asset versioning for meshes and images arrives in late January 2027, so plugins and tools that read asset URIs should be updated before then. ([source](https://devforum.roblox.com/t/studio-beta-draft-status-keep-building-with-fewer-interruptions/5023769), official)
- 2026-12-08 Studio draft status is now in beta and warns creators of potential minor violations on uploaded assets rather than stopping their work, leaving creators in control of when assets go live. ([source](https://devforum.roblox.com/t/studio-beta-draft-status-keep-building-with-fewer-interruptions/5023769), official)
- 2026-12-07 Roblox's Open Cloud APIs for client and server logs let you read logs from your own scripts, dashboards or AI tools via MCP, and a Play Session Query API can pull sessions by metadata. ([source](https://devforum.roblox.com/t/observability-a-new-set-of-tools-to-debug-with-session-browser-client-logs-and-server-management/5022158), official)
- 2026-12-04 Luau 0.749 adds autocomplete support for the types library. ([source](https://github.com/luau-lang/luau/releases/tag/0.749), official)
- 2026-11-30 Selene 0.33.0 now supports Luau while local and while const bindings. ([source](https://github.com/Kampfkarren/selene/releases/tag/0.33.0), official)
