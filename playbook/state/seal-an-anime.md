---
type: state
status: archived
updated: 2026-12-16
---

# Seal an Anime

**Parked (owner, 15 Dec: "weve dropped seal an anime and fly an anime"). Do not work on or publish this game unless he asks.** The notes below are history.
- Page / link: private experience on HarmonyGames (universe 10787641817, place 105005519751200), server size 6. Images and meshes are owned by ResonanceGames and granted to that experience. Public only after the owner's playtest. The older experience 10787592136 is not the live target.
- Genre and pacing targets: Hybrid anime capture simulator (Timing-Bar Seal Cube throws down a visible studded multi-biome canyon + Signature Dodges + optional Guardian-patrolled Direct-Seal runs -> 4-beat Signature Wrap / Dice / Cube Burst / 3D Sunburst reveal -> fenced pen `$/s` + offline earnings + 5-seal Lucky Streak + 8 milestone Achievements). 10 Signature Technique Seals (`Paper Talisman` .. `Celestial Eclipse`). First seal < 60 s, first paid cube 63.3 s (< 120 s), max cube gap 765.1 s (< 900 s).
- Core loop reference: *Throw Food For Animals* (`120219252362013`), *Steal An Egg* (`107778070777162`), *Snipe For Animals* (`refs/snipe-for-animals/01..09`), pure PvE default.
- Art workflow that works: Pinterest pin + image-tool sheets + `kel-vault` Blender voxel accessories mounted on official beveled Roblox R6 bodies (`R6Bevel_*` + `body_atlas.png`, `LocalAccessoryBuilder`), client-side `EditableMesh` attachment, curated `art/ui/` icons + studded voxel surfaces (`stud_tile.png`), verified headless in Studio across Desktop (`1920x1080`), Phone (`844x390`), and Tablet (`1024x768`).
- Shipped: nothing (pre-launch).
- Status / Next: Version 1 playable vertical slice + studded voxel & anime shrine map + cartoon-arcade UI overhaul **COLD-VERIFIED PASS** (`e9737a5`, `verifier` #55; `overlaps=0 clipped=0` across all views, `1151/1151` Lune tests, `verify sim/names/character` ok, `selene 0/0`, `stylua` ok, `12` PNGs in `verify/p2-seal/01..12`). Next: owner grade of `verify/p2-seal/` + `verify/p1-nami/`, then expand multi-unit P3/P4 cast art & Zone 2/3 gameplay.

- Launch kit docs: `docs/launch/discord-server-blueprint.json`, `docs/launch/DISCORD-POSTS.md`, `docs/launch/STORE-COPY.md`.

## 6-Ad Launch-Data Mapping (2+2+2, ResonanceGames `1073208210`)

- Game Icon (`512x512`): `/home/cayleb/Work/projects/seal-an-anime/art/store/game_icon_512.png`
- Contact Sheet: `/home/cayleb/Work/scratch/ads/seal_ads_6sheet.png`

| Ad Slot | Launch Data | Bucket | Asset Path (`1920x1080`) | Concept |
| --- | --- | --- | --- | --- |
| `ad1` | `{"c":"ad1"}` | Pinterest Poster A | `art/store/ads/ad01_poster_a.png` | Kill Bill (`pin 591027151131981321`, `sha 014a45b95138`) lone blocky R15+UGC hunter |
| `ad2` | `{"c":"ad2"}` | Pinterest Poster B | `art/store/ads/ad02_poster_b.png` | Godzilla Minus One (`pin 4606408453716085376`, `sha 87a9d00b7122`) lone blocky R15+UGC sealer vs Titan |
| `ad3` | `{"c":"ad3"}` | Ref Simulator A | `art/store/ads/ad03_ref_a.png` | `COLOSSAL RAINBOW SECRET!` +$400M/s x80 sunburst reveal |
| `ad4` | `{"c":"ad4"}` | Ref Simulator B | `art/store/ads/ad04_ref_b.png` | `1 IN 1,000,000 SECRET SEAL!` canyon + 6 Diamond Dice |
| `ad5` | `{"c":"ad5"}` | Fresh Concept A | `art/store/ads/ad05_fresh_a.png` | Crimson Cursed Prison Cube talisman ribbon action throw |
| `ad6` | `{"c":"ad6"}` | Fresh Concept B | `art/store/ads/ad06_fresh_b.png` | `JACKPOT 6-6-6!` Diamond Dice explosion over treasure pen |

## Discord Mapping

**Delete requested (owner, 16 Dec: "also delete those games discord servers that are no longer active").** Discord asks for the owner's two-factor code; the delete box was left open for him. Once the server is gone, turn off its helper (`systemctl --user disable --now openro-seal`) and drop `discord` from this game in `playbook/games.json`.

- Server: Seal an Anime (guild `1582131449039954105`, created 14 Dec with his yes)
- Permanent invite: NEEDS-OWNER (expires: never)
- Channels (17): #welcome, #rules, #roles, #links, #announcements, #update-log, #codes, #sneaks, #polls, #general, #rare-seals, #seal-strategy, #off-topic, #faq, #help, #bug-reports, #suggestions
- Ping roles (opt-in only, never `@everyone`/`@here`): Update Ping, Code Ping, Event Ping, Sneak Ping, Poll Ping
- Bot: Thetis, connected (service `openro-seal`, port 18962, data `~/Work/scratch/openro-games/seal`, wording in its `discord/game.json`). Built 14 Dec; Community on, so announcements, bug and idea forums, welcome screen and onboarding are live.
- Player reports: `~/Work/scratch/openro-games/reports/seal.md` (daily 9am, `openro-digest.timer`).

| Category | Channel | Type | Read-Only | Topic |
| --- | --- | --- | --- | --- |
| START HERE | `#welcome` | text | yes | Welcome to Seal an Anime. Grab ping roles and check official links. |
| START HERE | `#rules` | text | yes | Server rules and safety reminders. |
| START HERE | `#roles` | text | yes | Pick opt-in ping roles for updates, codes, events, sneaks, and polls. |
| START HERE | `#links` | text | yes | Official Roblox experience and ResonanceGames group links only. |
| GAME NEWS | `#announcements` | announcement | yes | Launch news, big milestones, and live weather or luck events. |
| GAME NEWS | `#update-log` | text | yes | Patch notes, seal cube tuning, and bug fixes. |
| GAME NEWS | `#codes` | text | yes | Live-tested in-game codes only. |
| GAME NEWS | `#sneaks` | text | yes | Upcoming Seal Cubes, shrine biomes, and voxel anime characters. |
| GAME NEWS | `#polls` | text | yes | Vote on new anime characters, seal techniques, and events. |
| COMMUNITY | `#general` | text | no | Hang out and talk Seal an Anime. |
| COMMUNITY | `#rare-seals` | text | no | Show off Colossal Rainbow Secrets, 6-dice jackpots, and massive $/s pens. |
| COMMUNITY | `#seal-strategy` | text | no | Seal Cube progression, Signature Dodge timing, Lucky Streak tips, and pen upgrades. |
| COMMUNITY | `#off-topic` | text | no | Anime talk, memes, and everything else. |
| SUPPORT | `#faq` | text | yes | How Seal Cubes, weighted dice, Size/Material tiers, and pens work. |
| SUPPORT | `#help` | text | no | Ask gameplay questions here. |
| SUPPORT | `#bug-reports` | text | no | Report bugs with your device, what you did, and a screenshot if you have one. |
| SUPPORT | `#suggestions` | text | no | Suggest new anime characters, seal cubes, and shrine zones. |

| Seed Post | Channel | Length |
| --- | --- | --- |
| `welcome` | `#welcome` | 260 chars |
| `rules` | `#rules` | 446 chars |
| `faq` | `#faq` | 784 chars |
| `codes` | `#codes` | 160 chars |
| `launch` | `#announcements` | 674 chars |

## Update runs

- 2026-12-14, private game version 8: money fix (five lucky minutes median $415K, was $147M), spawn lane, button tap area, standard movement. Player panel 01 and 07 stayed 30 turns. Used: 23, 03, 24, 30. Learned: QA rules 44 and the button and walk rules. Not public.
