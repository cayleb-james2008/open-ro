---
type: state
status: archived
updated: 2026-12-16
---

# Fly Anime into Space

**Parked (owner, 15 Dec: "weve dropped seal an anime and fly an anime"). Do not work on or publish this game unless he asks.** The notes below are history.

- Page / link: none yet (pre-launch). Account: `null_rolls` | Roblox group: **ResonanceGames** (`1073208210`). Uploads and publishing wait for Cayleb's approval.
- Genre and pacing targets: Co-op anime altitude launch & collector simulator (8 Training Weights -> 6 Anime Sky Mounts up to Azure Celestial Dragon x150 -> Timing Bar PERFECT x1.5 -> 5 stacked 3D Space Altitude Zones up to 50,000m Nebula Void -> 5 Space Mutations up to Void Matter x40 across 16 anime partners -> fenced pen `$/s` + Rebirths +50% + offline earnings up to 8 hours).
- Launch kit docs: `docs/launch/discord-server-blueprint.json`, `docs/launch/DISCORD-POSTS.md`, `docs/launch/STORE-COPY.md`.

## 6-Ad Launch-Data Mapping (2+2+2, ResonanceGames `1073208210`)

- Game Icon (`512x512`): `/home/cayleb/Work/projects/fly-anime-into-space/art/store/game_icon_512.png`
- Contact Sheet: `/home/cayleb/Work/scratch/ads/fly_ads_6sheet.png`

| Ad Slot | Launch Data | Bucket | Asset Path (`1920x1080`) | Concept |
| --- | --- | --- | --- | --- |
| `ad1` | `{"c":"ad1"}` | Pinterest Poster A | `art/store/ads/ad01_poster_a.png` | Interstellar Tesseract (`pin 901001469216831198`, `sha a3a2d5b52a84`) in blocky R15+UGC style |
| `ad2` | `{"c":"ad2"}` | Pinterest Poster B | `art/store/ads/ad02_poster_b.png` | E.T. Full Moon (`pin 4603101135342894208`, `sha 97a30fe1040a`) in blocky R15+UGC style |
| `ad3` | `{"c":"ad3"}` | Ref Simulator A | `art/store/ads/ad03_ref_a.png` | `1 IN 1,000,000 VOID MATTER!` x40 Dragon sunburst reveal |
| `ad4` | `{"c":"ad4"}` | Ref Simulator B | `art/store/ads/ad04_ref_b.png` | LV 1 (50m) to MAX (50,000m x150!) progression split |
| `ad5` | `{"c":"ad5"}` | Fresh Concept A | `art/store/ads/ad05_fresh_a.png` | Vertical Azure Sky Dragon blast-off through clouds to Nebula |
| `ad6` | `{"c":"ad6"}` | Fresh Concept B | `art/store/ads/ad06_fresh_b.png` | 4-hero co-op Sky Mount squad racing to Lunar Crater |

## Discord Mapping

**Delete requested (owner, 16 Dec: "also delete those games discord servers that are no longer active").** Discord asks for the owner's two-factor code; the delete box was left open for him. Once the server is gone, turn off its helper (`systemctl --user disable --now openro-fly`) and drop `discord` from this game in `playbook/games.json`.

- Server: Fly Anime into Space (guild `1582131995520143362`, created 14 Dec with his yes)
- Permanent invite: NEEDS-OWNER (expires: never)
- Channels (17): #welcome, #rules, #roles, #links, #announcements, #update-log, #codes, #sneaks, #polls, #general, #rare-pulls, #builds-and-tips, #off-topic, #faq, #help, #bug-reports, #suggestions
- Ping roles (opt-in only, never `@everyone`/`@here`): Update Ping, Code Ping, Event Ping, Sneak Ping, Poll Ping
- Bot: Astraea, connected (service `openro-fly`, port 18963, data `~/Work/scratch/openro-games/fly`, wording in its `discord/game.json`). Built 14 Dec; Community on, so announcements, bug and idea forums, welcome screen and onboarding are live.
- Player reports: `~/Work/scratch/openro-games/reports/fly.md` (daily 9am, `openro-digest.timer`).

| Category | Channel | Type | Read-Only | Topic |
| --- | --- | --- | --- | --- |
| START HERE | `#welcome` | text | yes | Welcome to Fly Anime into Space. Grab ping roles and check official links. |
| START HERE | `#rules` | text | yes | Server rules and safety reminders. |
| START HERE | `#roles` | text | yes | Pick opt-in ping roles for updates, codes, events, sneaks, and polls. |
| START HERE | `#links` | text | yes | Official Roblox experience and ResonanceGames group links only. |
| GAME NEWS | `#announcements` | announcement | yes | Launch news, big milestones, and live events. |
| GAME NEWS | `#update-log` | text | yes | Patch notes, balance changes, and bug fixes. |
| GAME NEWS | `#codes` | text | yes | Live-tested in-game codes only. |
| GAME NEWS | `#sneaks` | text | yes | Upcoming sky mounts, space zones, weights, and co-op partners. |
| GAME NEWS | `#polls` | text | yes | Vote on next anime co-op partners, mounts, and weather events. |
| COMMUNITY | `#general` | text | no | Hang out and talk Fly Anime into Space. |
| COMMUNITY | `#rare-pulls` | text | no | Show off Void Matter x40 mutations, Secret partners, and 50,000m Nebula runs. |
| COMMUNITY | `#builds-and-tips` | text | no | Rebirth timing, mount upgrades, pen layouts, and altitude records. |
| COMMUNITY | `#off-topic` | text | no | Anime talk, memes, and everything else. |
| SUPPORT | `#faq` | text | yes | How training, sky mounts, dice mutations, rebirths, and offline cash work. |
| SUPPORT | `#help` | text | no | Ask gameplay questions here. |
| SUPPORT | `#bug-reports` | text | no | Report bugs with your device, what you clicked, and a screenshot if you have one. |
| SUPPORT | `#suggestions` | text | no | Pitch new anime mounts, weights, zones, and features. |

| Seed Post | Channel | Length |
| --- | --- | --- |
| `welcome` | `#welcome` | 263 chars |
| `rules` | `#rules` | 451 chars |
| `faq` | `#faq` | 837 chars |
| `codes` | `#codes` | 183 chars |
| `launch` | `#announcements` | 558 chars |

## Update runs

- 2026-12-14, pre-launch build, not yet published or seen in Studio: saving and Robux purchases (ids 0), Snipe-style screens, flight camera/sky/guide path, launch-spam and full-server fixes. Used: 23, 03. Learned: QA rules 40 and 41. Publish needs server size 6 and Cayleb's yes (first public release, Robux prices).
- 2026-12-14, private release on HarmonyGames (universe 10787682768, place 132144676075467), method `~/Work/vault/methods/harmony-publishing.md`: 174 art permissions, six shop items at his approved prices with managed pricing off, server size 6, new icon. Public only after his playtest.
