---
name: watch-and-map
description: Watch-only competitive research for Roblox games. Uses gameplay video, public wikis, update logs and storefront metadata to map loop, shop, monetization, progression, retention and cadence, following the owner's selected references.
---

# Watch and Map (Strict Watch-Only Research)

> Tool names here such as `studio_stage_content`, `asset_forge_*`, `terrain_sculpt`, `world_kit` or `/api/...` belong to the parked desktop app and are not available. Build with the current skills (`roblox-voxel-forge`, `object-modeling`, `roblox-cube`) and verify with `scripts/factory.py gate <game> --full`, `scripts/verify_captures.py check` and `scripts/player_panel.py run <game>`.

Use this skill and the `watch_and_map` tool (or CLI `openro-rs watch-map`) whenever you study top Roblox games in a genre before designing or tuning your own game.

## 1. Strict Watch-Only & Clean-Room Rules

1. **Watch-Only Only**: Gather evidence strictly from public gameplay videos (transcripts + extracted keyframes), public wikis, update logs, public Discord/group announcements, and public Roblox storefront metadata (GamePasses, badges, live stats).
2. **Never Automate or Bot-Play Roblox**: Do not launch a Roblox player/Sober client to bot-play, macro, scrape memory, or interact with peer games. `watch_and_map` rejects any input tagged with `bot_play`, `client_automation`, `live_player`, or `sober`.
3. **Map the chosen references**: Record observed mechanics, UI, art direction, progression and update cadence; distinguish observations from inferences and follow the owner's game-specific reference and production preset.
4. **Respect project choices**: Preserve the owner's selected characters and names; follow the current game preset for public labels.

## 2. How to Run a Watch-and-Map Pass

1. **Pick 3 Peer Games**: Pick the breakout leader plus 2 adjacent top games in the same loop/aesthetic niche.
2. **Collect Watch-Only Inputs per Game**:
   - **Video transcripts**: Gameplay/beginner/endgame YouTube guide transcripts (`video_transcripts`).
   - **Frame observations**: Inspect 2–3 keyframes per game (`frame_observations`: `screen_role`, `hud_density`, `observed_mechanics`, `visual_notes`).
   - **Wikis & Update Logs**: Public wiki pages (`wiki_pages`) and versioned changelogs (`update_logs`).
   - **Public Announcements & Storefront**: Active/milestone codes (`public_announcements`) and public GamePass prices/effects (`game_passes`).
3. **Synthesize with `watch_and_map`**:
   - **Agent tool**: `{"tool": "watch_and_map", "args": {"action": "map", "slug": "...", "title": "...", "target_game": {...}, "games": [...]}}`
     - Writes `refs/watch-maps/<slug>.json`, `refs/watch-maps/<slug>.md`, `refs/watch-maps/latest.json`, and canonical `observed` evidence in `.openro/investigation/evidence.jsonl`.
     - Retrieve saved maps via `watch_and_map {action: "list"}` or `watch_and_map {action: "get", slug: "..."}`.
   - **HTTP API**: `POST /api/projects/:id/watch-map` and `GET /api/projects/:id/watch-map[?slug=...]`.
   - **CLI**: `openro-rs watch-map --input <bundle.json> --out-json <out.json> --out-md <out.md>`.

## 3. Required 6-Pillar Output

Every mapped game and the cross-game synthesis must cover all six pillars:
1. **`loop`**: Core action rhythm, squad/climb/combat loop, AFK & QoL toggles, inspected frame roles.
2. **`shop`**: Shop surfaces, currencies, upgrade/reroll sinks, auto-sell or inventory management.
3. **`monetization`**: GamePass classification, observed Robux price band (min/median/max), 49–399 R$ convenience sweet spot vs high-ticket tiers, gifting, anti-P2W checks.
4. **`progression`**: Ordered depth ladder (rarity tiers, awakening, gear/ore, traits/crests, pets, raids, World Boss, guilds, Infinite endgame, trading/auction gates).
5. **`retention`**: Offline rewards, daily login/chests, code gating (level-gated CCU milestones vs group-gated vs open), alt-farming risks, seasonal events.
6. **`cadence`**: Update rhythm (weekly UPD / world expansions / hotfixes), announcement channels, and typical content drop size.
