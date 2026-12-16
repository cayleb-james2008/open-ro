---
type: state
status: active
updated: 2026-12-16
---

# Anime Pixel X (was Anime Card Legends)

## Now (16 Dec)
- Live is version 20 (`145de8d`) on ResonanceGames, place 92175045901710. Anything older below that names a HarmonyGames "LIVE" page or a 2,000 Robux ad plan is superseded (ad cap is 1,000, workflow 05; ask before any spend).
- Studio seat 1 (`null_rolls`).

## 2026-12-15 — factory run
- Live is place version 18 (published 15 Dec, 19:22); `live_diff.py` showed only our changed files differ.
- Fixed and published in v19: Claim All now also claims achievements (it lit up for them and answered "Nothing to claim"), and summon buttons say "1 FOR 50 GEMS" / "5 FOR 225 GEMS" (a tester read 225 as Robux).
- Player panel (Sonnet, phone and desktop) next patch list: replay the grey-haired Titan fight a returning player got annoyed at; vary early fights and give the player something to do in them; always show a reachable next goal (gems 450-3,000 gap, Journey quests all at 0); simplify the rewards popup; keep info popups off summon results.
- Free-model panels report working buttons as dead on phone (taps land below them); use `--models claude-agent/sonnet`.
- Analytics: the signed-in Creator Hub account has no access to this experience's analytics. `scripts/roblox_analytics.py anime-pixel-x` works once the Open Cloud key has universe.analytics:read.

## 2026-12-12 — W35 Launch Polish, Logo, Studio Proof & ResonanceGames Pre-Flight (Cold-Verified)
- **Active checkout / branch:** `/home/cayleb/Work/scratch/apx-int5` on `apx/launch-polish-20261212` (`25020fa`, based on `apx/integrate5` `26fd4ef`), clean working tree, **zero live uploads run**, Studio `:99` closed cleanly.
- **Fixes verified (`bc188bc`, `ea579b0`, `49a290d`, `ebe22a5`, `25020fa`, cold-verified `verifier` #51):** Removed Gojo cutout from `SUMMON` button; generated transparent ChatGPT pixel-art `ANIME PIXEL X` logo (`assets/ui/hudart/logo_anime_pixel_x.png`, `641x128`) wired above `220px` `LeftMenuGrid`, inside modal headers, and on the loading screen; fixed top-right HUD spacing gaps (`12px`), drawer-open background HUD hiding, `StagePreviewPopup` `UNDERPOWERED` badge clearance, `ForgeModal` `CrestTierDetail`, and `Rewards` `5-Day Login` fit; plus W34 boot/crash/pacing/collider fixes (`10` Studio confirmation captures in `W35-studio/captures_fixes/` across `1920x1080` and `844x390`).
- **Cold checks (`verifier` #51):** `VERIFY_NO_CACHE=1 bash tools/verify.sh` passes 14/15 gates (`stylua`, `selene` 0/0, `luau_lsp`, all Lune suites, art/fit/funnels/cutscene/build `sha256=9d1c959...`), exiting 1 solely on `character_art` for 5 held sheets; `review_receipts.py check` (`515` clean, `25` flagged, `0` missing; `722` valid receipts); ResonanceGames (`1073208210`) `--dry-run` `total: 557 assets, ready: 532, blocked: 25`.
- **Owner handoff ready:** `W35-studio/captures_fixes/` + `/home/cayleb/Work/scratch/apx-takeover-20261211/W35-safety/FLAGGED-REVIEW.md` (25 flagged sheets for `keep`/`regen`), then create ResonanceGames (`1073208210`, account `null_rolls`, NEVER banned `346985076`) experience & greenlight 3-asset upload pilot.

owner(2026-12-11): renamed to **Anime Pixel X**; repo, place and group keep the old names. Launch-feature sources: `~/Work/scratch/acl-takeover-x-20261211/docs/` (`desktop-note-gameplay.md` section 8, `funnels-and-ad-tags.md`, `HANDOFF-20261211.md`). The notes below name the old game and are kept as shipped history.

## Anime Pixel X launch bar (2026-12-11)
- **Titan boss waves (required).** Wave 3 of every stage is a titan 3 to 4x a hero's height on the drawn body at 844x390 (measure opaque alpha bounds with the game's `./scripts/gen_titan_fit.py --check`, never the sprite cell — see `workflows/02-art-pipeline.md`, takeover lessons 2026-12-11); top TITAN bar with boss name drains on each hit and zeroes on the kill; the kill shatters the titan into its own pixel squares once, then holds. Titans stay clear of the team, skill buttons, card hand and X button, at 30 fps or better on phone; Low-FX cuts pieces, shake, flash and sparks. Real-anime bosses only; optional original titan art slots `TITAN_SLOT_<boss id>`, rerun `gen_titan_shards.py` after new art.
- **X pairs (required).** Hero tags pair same element across different shows, never two from one show. X PAIR / CAN X tags; meter fills only while a pair is on the field, fires the shared X ultimate once and resets. Original X-of-light effect family, no show's signature technique. X button reads FOR TITAN on goon waves and fires on the first titan in the first minute.
- **Cutscene panels (optional to ship).** Skippable pair-up (1.1 s / 0.5 s Low-FX) and X ultimate (1.4 s / 0.7 s Low-FX, impact at 0.87 s) pop-up panels, 580x224 HUD units (~377x146 px at 844x390), gone before the X slash. ChatGPT reference images and a start/end frame sheet; Omni 1.2 for backgrounds only; empty slot falls back to the code-drawn X slash. Order: tutorial pair, five element clips, then per-pair.
- **Funnels + ad tags (required at launch).** Onboarding, StoryProgress (first 12 stages) and Shop funnels; six ads use launch data `{"c":"ad1"}` ... `{"c":"ad6"}` into CustomField01 (first join) / CustomField02 (this session) / CustomField03 (shop item). Published game only, never Studio.

## Studio QA lessons (2026-12-11 takeover)
- **Vinegar sandbox grant is per-run.** Studio under Vinegar cannot read arbitrary folders. The sanctioned launch is the game's `studio_verify.launch_vinegar_headless(place)`, which runs `flatpak run --filesystem=<place folder> org.vinegarhq.Vinegar <place>` for that one place folder — use it as is, do not widen the sandbox permanently or copy the place somewhere readable. When a display exists, close Studio with `WM_DELETE_WINDOW` and wait for it to flush (a hard kill drops the saved login); stop only processes the run started, by PID.
- **Test the current build, not a stale one.** Rebuild the place before capture and log the artifact's build time/hash next to the source commit. A stale-build capture during this takeover reported a mode-switch defect (realm 1 only) that was not in the new code — a capture against a place older than the source commit proves nothing; rebuild, recapture, then file the defect.

## Shipped history (Anime Card Legends, kept as-is)
- GitHub (2026-12-10): Anime Card Legends v1.4 committed and pushed to cayleb-james2008/anime-card-legends main (b645c52, private repo created for the push; 25 heroes/6 rarities, 297 HarmonyGames assets, boss-relic art, clearer forge). Studio server proof now PASSES on a local unpublished v1.4 copy (commits 418c85e, 73b7d2d, fdaa09f): crest compare, wear/remove and two-step salvage all pass on the running server's profile. Live place version still needs a Creator Hub read-back before the public flip. Ads and Discord launch post remain held until owner playtests.
- Page / link: **LIVE (ready to test)** — `https://www.roblox.com/games/75029224255864/Anime-Card-Legends` (`universeId: 10783836805`, `placeId: 75029224255864`, group `HarmonyGames` `346985076`, **last confirmed live read-back: v1.3 / `versionNumber: 9` (2026-12-10T18:12:45Z, commit `27841b8`); a later scratch release bar records a v1.4 publish but it was not re-verified in this pass** — **251/251 uploaded HarmonyGames assets** locked in `assets.lock.json` (incl. 17/17 layered anime SFX + BGM with universe `10783836805` `Use` permission granted, 32 unified single-ref pixel UI icons, 23 zero-jitter 12–16f `pixelfx` VFX/modal sheets, 5 bespoke backdrops & anime Cut-Ins, 12 chained living world flipbook sheets [Shibuya, Onigashima, Monarch's Gate via real Google Flow Omni 1.2 + Final Valley/Namek/Infinity Castle seamless loops]), clean Untitled-style left 2×3 side menu + bottom-left SUMMON + bottom-right Squad Deck, grounded feet (`0px` shadow gap) & 2.5D atmosphere, horizontal full-fill StagePreviewPopup with unique 5× summon rolls, 8-Boss Rush Colosseum, Paper-Doll Forge, fresh `ACL_Profiles_v2` onboarding + `RESET TEST SAVE`, fresh 15s hover video (`gameplay_acl.mp4`, 6.8 MB, PASS `gameplay_video.py check`). Kept in `Ready to test!`; ads (2,000 R$ / 3 days) and Discord launch post held until owner playtests v1.3.
- Genre and pacing targets: pixel card tower idle. Three waves per floor, a boss every 10th floor, a new realm every 50 floors. No waiting timers, AFK-able, claim-all.
- Art workflow that works (references, anchors, tools): image-generated pixel art, style-locked to the 12 heroes. Approved icon (512x512) and five 1280x720 thumbnails are in `~/Work/handoff/acl/m6-launch/`; they are not uploaded.
- Discord:
  - Server: Anime Card Legends (guild `1580263055445590108`)
  - Permanent invite: `https://discord.gg/vGZCJKhAah` (never expires; names the owner)
  - Expiring widget invite: `https://discord.gg/7apEHJtb` expires 2026-12-10 18:04 UTC (never treat it as permanent)
  - Channels: general, announcements, rules, update-log, codes, sneaks, faq, card-pulls, squads-and-strategy, help, bug-reports, suggestions (duplicates of faq/help/bug-reports exist)
  - Ping roles: (record the opt-in roles)
  - Bot: Iris, connected (app on port 18961, data `~/Work/scratch/openro-apx/data`); channels sit in their categories (14 Dec).
  - Player reports: `~/Work/scratch/openro-games/reports/anime-pixel-x.md` (`openro-rs discord digest <data-dir>`; bug and idea forums only, no names).
- TikTok (studio short-form channel): `@harmony.games.rblx` (signed in on shared Chromium CDP 9222; on-demand workflow via `playbook/workflows/12-short-form-and-attribution.md`, Flow credits greenlit 2026-12-10, not background-automated).
- Gameplay video (file, date recorded, upload status, review status): **recorded & verified 2026-12-10** from real 1920x1080 Studio playtest — `build/launch/gameplay_acl.mp4` (16.0s hover preview, 4.3 MB, h264, no audio, NO intro, live Boss combat -> 5x Summon -> 4x Chain Ultimate) and `build/launch/ad_acl_15s.mp4` (15.0s ad cut, Anime Pixel Legends pacing), both PASS `scripts/gameplay_video.py check`; not yet uploaded (needs experience + owner go). Icon (512x512) + **6 safety-clean (`flagged=0`) 1280x720 thumbnails** in `art/m6_launch_approved/` (including Pinterest-backed `acl_thumb_6_solar.png`).
- Shipped (date, what): **v1.0 published 2026-12-10** (`versionNumber: 2`, commit `e326951`, 843 KB, 144/144 HarmonyGames assets) — 17 real anime heroes (4pc Solar/Void/Flame), 4 real anime bosses (Beru/Frieza/Madara/Kaido), 4 dedicated 3-FX sheets + AAA fluid combat choreography, original HUD layout, top-bar `UPD v1.0` Update Log (`Latest | All Updates | Codes`), 512x512 icon + 6 thumbnails + Discord social link; currently in `Ready to test!` (private/collaborators) while owner playtests before Public flip + 2,000 R$ / 3-day ads.
- Numbers (date, CTR, bounce, D1, CCU, spend): none yet.
- Lessons (what failed, why, fix):
  - The server paid for any wave a client named, repeatedly. The server now owns the position (`towerFloor`/`towerWave`), pays once for the wave the profile is on, and refuses a claim that names no wave, a repeat, a stale wave or another floor.
  - A client could still claim clears it never fought. The server now checks the squad can beat the wave (`TowerSim.canBeatWave`) and drops it back a floor when it cannot; the client ends the fight when the front hero is ground down and reports `WaveFailed`.
  - A guard that skipped validation when the input was missing became an unlimited drain; a claim must name the wave.
- Local verification, 2026-12-10: `tools/verify.sh` passed 24 suites, art checks for the 12 active kits and the deterministic build. The three-hero element bonus and the character-relevant display titles were corrected; existing IDs and artwork were kept. Cross-server profile ownership, shutdown behavior and daily/shop paths have local tests; these are not live-server evidence.
- Pacing evidence, 2026-12-10: the corrected simulation models connected AFK separately from offline time. Its dedicated profile reached floor 250 on day 3 with its 10,000-fight daily cap reached; its typical profile reached floor 223 on day 14. Neither result establishes actual player pacing.
- Open items / next update:
  - Confirm profile locking, shutdown, rewards, purchases and floor limits in real Roblox playtests; local tests are not live production evidence.
  - Four matching Solar heroes are now formable: Symbol of Peace (All Might, MHA-ALLMIGHT-01, Solar Backline Mythic) was added 2026-12-10 from approved Pinterest pin 891290582479144896 (saved image + receipts in `art/references/pinterest/`, `.openro/art-manifest.json`, `.openro/art-reviews/`), style-locked 4x3 kit + portrait reviewed at game size and palette-quantized to the cast palette. `tools/verify.sh` OVERALL exit=0 with 13 active heroes (art gate passes only via receipts for the new hero, legacy baseline for the original 12). Still needs a real Studio playtest: 4pc resonance in actual play is unproven.
  - Validate and tune the 7/14-day pacing targets with real play; the bounded simulation does not prove them.
  - The authoritative 297-entry `rbxasset://acl/` map is now checked in as `asset_map.json`; `tools/build_release.py` defaults to it and a clean clone builds a Release with zero local URIs.
  - Desktop (`1920x1080`, 6 captures) and mobile (`844x390`, 3 captures) Studio playthroughs **PASSED 2026-12-10** (`verify_captures.py` 9/9 PASS; Cold Sentinel PASS 7/7; `tools/verify.sh` 7/7 gates / 25 suites / 13 heroes). WaveCleared RemoteEvent-vs-RemoteFunction race fixed (piggybacked through `TowerSim.checkBattleReport`), mobile top-left HUD clearance fixed (>=176px), dynamic summon odds, visible synergy badges, global `ClaimAllRewards`, and staggered summon reveal shipped locally on `main`.
  - Roblox group `HarmonyGames` (`id: 346985076`) confirmed owned by `Chrono_H3X` with 0 experiences yet. Ready for owner go-ahead on: creating & publishing the experience under `HarmonyGames`, uploading the 100 runtime assets + icon/6 thumbnails/gameplay video, Discord launch post (`https://discord.gg/vGZCJKhAah`), and 1,000 R$ Sponsored ad campaign.

## Flagship launch build (`be77456`, 2026-12-10)
- **Active roster (17 real anime heroes, 4pc Solar + 4pc Void + 4pc Flame formable)**: original 12 + 5 new Pinterest-receipted, safety-clean heroes: `MHA-ALLMIGHT-01` (*Symbol of Peace*, Solar), `NR-SASUKE-01` (*Shadow Avenger*, Void), `DS-RENGOKU-01` (*Flame Pillar*, Flame), `OP-ACE-01` (*Fire Fist*, Flame), `MHA-DEKU-01` (*Ninth Successor*, Gale).
- **Active enemies & bosses (4 real anime villains replacing offbrand Oni/Warden on all Tower waves & Daily Raids)**: `ENEMY-ANTKING-01` (*Ant King* / Beru), `ENEMY-FRIEZA-01` (*Galactic Emperor* / Frieza), `ENEMY-MADARA-01` (*Ghost of War* / Madara), `ENEMY-KAIDO-01` (*King of the Beasts* / Kaido) — all Pinterest-receipted and safety-clean.
- **Dedicated 3-Effect FX Sprite Sheets (12 frames: 4f Attack 1 + 4f Attack 2 + 4f Ultimate)**: wired on All Might, Sasuke, Rengoku, and Portgas D. Ace; combat engine upgraded with frontline flash-step + 3 tinted afterimages, ranged charge rings + 10 trail sparks, hit-stop, hit-flash, knockback, shockwave rings + slash lines + 12 radial sparks, and staggered multi-hit Ultimate barrages.
- **Original HUD layout (stylization untouched)**: open left hero flank & moonlit skyline, flush-right nav rail, top-left command cluster, bottom tactical deck + 4-card ult hand, bottom-left Summon portal. Verified at `1920x1080` and `844x390` (`verify_captures.py` 9/9 PASS, 0 console errors, 0 white boxes, 0 overlaps).
- **Verified videos & store art**: `build/launch/gameplay_acl.mp4` (16.5s hover preview, 6.0 MB, NO intro, live Frieza/Kaido/Beru/Madara combat -> 5x Summon -> Ultimate climax) and `build/launch/ad_acl_15s.mp4` (15.0s ad cut, 5.7 MB), both PASS `scripts/gameplay_video.py check`; 512x512 icon + 6 safety-clean 1280x720 thumbnails in `art/m6_launch_approved/`.
- **Gates**: `tools/verify.sh` 7/7 PASS (25 suites, 17-hero `character_art`, deterministic `build/AnimeCardLegends.rbxlx` 825 KB, 144 runtime `rbxasset://acl/` URIs).
- **Owner launch parameters (2026-12-10)**: Roblox group `HarmonyGames` (`346985076`), Sponsored ad campaign **2,000 R$ over 3 days** (~667 R$/day, rapid cadence), Discord launch post approved once live (`https://discord.gg/vGZCJKhAah`).

## 2026-12-10 — v1.4 Studio proof and clean-clone art gate
- GitHub `cayleb-james2008/anime-card-legends` `main`: `b645c52` (v1.4 source) + `418c85e` (server-profile probe fix), `73b7d2d` (art receipts + asset map), `fdaa09f` (Studio proof and fresh captures), `fbc1983` (status notes), `a6e5453` (Wally bootstrap for clean clones), `f8a7228` (Studio proof re-run on the final source-built Release). All pushed; `main` clean. Game-side status: `anime-card-legends/STATUS.md`; procedure and evidence: `verify/STUDIO-PROOF.md`.
- Root cause confirmed on a real Studio play session: the probe's `require(DataService)` ran in the MCP `execute_luau` module cache, so it saw a fresh empty profile (`profilePresent: false`) while the running server had the loaded profile (`profilePresent: true` via the new `AclStudioDebug` BindableFunction). Marker round-trip through the real client `GetProfile` proved the client path; no fallback profile was accepted as proof.
- `verify/studio-smoke/report.json`: `failures: []`, `mode: server`, `server_proof: true`, artifact `aff9b96ad8455b03fe6a9701db19dc9c4bfab53c27d5b7965d1441fabbcca52d` (matches `python3 tools/build_release.py` from final source; earlier diagnostic build was replaced). Crest compare showed `COMPARE COMMON CREST...`, `pure gain`, `WEAR ON WATER SLAYER` and did not equip on tap; wear/remove changed the server profile; salvage preview stayed non-destructive (`GET 0 ORE?`), closing cleared it (`SALVAGE SPARES`), confirming removed 3 spare crests (4 to 1) and kept equipped crests at the ore cap.
- Clean-clone art gate: the 13 heroes in the owner's truncated report were actually 17 (four legacy heroes also had a changed `_fx1.png` path). Committed `.openro/art-manifest.json`, 197 review receipts, 35 Pinterest reference JPGs and `asset_map.json`. A fresh clone direct from GitHub at `a6e5453` passes `character_art_release.py` 25/25, `bash tools/verify.sh` OVERALL exit 0 (7/7 gates, 29/29 suites, Wally packages restored), `tools/build_release.py` exit 0, and the 13 capture checks exit 0.
- Fresh UI proof: 13 new desktop/mobile PNGs in `verify/captures_v14/` (15:42–15:44 local, after the 15:13 v1.4 commit), `qa_v14_report.json` `failures: []`, `detailVersion: v1.4`; all pass `verify_captures.py`. Old captures archived in `~/Work/scratch/acl-v14-release-20261210/archive/`.
- Cleanup: Studio closed via WM_DELETE_WINDOW after accepting the scratch save prompt; Xvfb/xfwm4 started by the runs stopped by PID; no Vinegar/RobloxStudio/Xvfb :99 process remains. The smoke report's cleanup snapshot caught Studio mid-close (`remaining_vinegar_instances: 1`); `verify/studio-smoke/cleanup-followup.md` records the observed final teardown, and the harness now waits longer before that snapshot.

## 6-Ad Launch-Data Mapping (2+2+2, ResonanceGames `1073208210`, account `null_rolls`)

- Launch kit docs: `docs/launch/discord-server-blueprint.json` (incl. dedup plan for existing guild `1580263055445590108`), `docs/launch/DISCORD-POSTS.md`, `docs/launch/STORE-COPY.md`.
- Contact Sheet: `/home/cayleb/Work/scratch/ads/apx_ads_6sheet.png`

| Ad Slot | Launch Data | Bucket | Asset Path (`1920x1080`) | Concept |
| --- | --- | --- | --- | --- |
| `ad1` | `{"c":"ad1"}` | Pinterest Poster A | `assets/store/ads/ad01_poster_a.png` | Blade Runner 2049 (`pin 4601482681055219584`, `sha aab92fcda731`) in native 2D pixel sprite style |
| `ad2` | `{"c":"ad2"}` | Pinterest Poster B | `assets/store/ads/ad02_poster_b.png` | Spider-Verse (`pin 4599090097190301056`, `sha 9ca37a321d85`) in native 2D pixel sprite style |
| `ad3` | `{"c":"ad3"}` | Ref Simulator A | `assets/store/ads/ad03_ref_a.png` | `1 IN 1,000,000 SECRET!` neon Shibuya 3-card X-Ultimate burst |
| `ad4` | `{"c":"ad4"}` | Ref Simulator B | `assets/store/ads/ad04_ref_b.png` | 4-hero X-beam vs `NEW TITAN BOSS!` `999,999!` |
| `ad5` | `{"c":"ad5"}` | Fresh Concept A | `assets/store/ads/ad05_fresh_a.png` | Rooftop lone pixel swordsman vs colossal Shadow Titan X slash |
| `ad6` | `{"c":"ad6"}` | Fresh Concept B | `assets/store/ads/ad06_fresh_b.png` | `0.1% SECRET PULL!` X-sealed pixel booster supernova + X-Pair |

## Discord Mapping

- Server: Anime Pixel X (`1580263055445590108`)
- Permanent invite: https://discord.gg/vGZCJKhAah (expires: never)
- Channels (17): #welcome, #rules, #roles, #links, #announcements, #update-log, #codes, #sneaks, #polls, #general, #card-pulls, #squads-and-strategy, #off-topic, #faq, #help, #bug-reports, #suggestions
- Ping roles (opt-in only, never `@everyone`/`@here`): Update Ping, Code Ping, Event Ping, Sneak Ping, Poll Ping
- Bot: Open-Ro Launch Helper

| Category | Channel | Type | Read-Only | Topic |
| --- | --- | --- | --- | --- |
| START HERE | `#welcome` | text | yes | Welcome to Anime Pixel X. Grab opt-in ping roles and check official links. |
| START HERE | `#rules` | text | yes | Server rules and safety reminders. |
| START HERE | `#roles` | text | yes | Pick opt-in ping roles for updates, codes, events, sneaks, and polls. |
| START HERE | `#links` | text | yes | Official Anime Pixel X and ResonanceGames links only. |
| GAME NEWS | `#announcements` | announcement | yes | Launch news, major updates, and live events. |
| GAME NEWS | `#update-log` | text | yes | Patch notes, new pixel heroes, Titan tuning, and bug fixes. |
| GAME NEWS | `#codes` | text | yes | Live-tested Anime Pixel X codes only. |
| GAME NEWS | `#sneaks` | text | yes | Upcoming pixel heroes, X-Pair ultimates, realms, and Titan bosses. |
| GAME NEWS | `#polls` | text | yes | Vote on next anime heroes, bosses, and updates. |
| COMMUNITY | `#general` | text | no | Hang out and talk Anime Pixel X. |
| COMMUNITY | `#card-pulls` | text | no | Show off Secret pulls, Shiny heroes, and 5x summon luck. |
| COMMUNITY | `#squads-and-strategy` | text | no | X-Pair squad builds, crest forging, Boss Rush clears, and Tower runs. |
| COMMUNITY | `#off-topic` | text | no | Anime talk, memes, and everything else. |
| SUPPORT | `#faq` | text | yes | How summoning, X-Pairs, Titan waves, Forge crests, and offline paydays work. |
| SUPPORT | `#help` | text | no | Ask gameplay questions here. |
| SUPPORT | `#bug-reports` | text | no | Report bugs with your device, stage or mode, and what happened. |
| SUPPORT | `#suggestions` | text | no | Pitch new pixel heroes, X-Pairs, and game modes. |

| Seed Post | Channel | Length |
| --- | --- | --- |
| `welcome` | `#welcome` | 253 chars |
| `rules` | `#rules` | 453 chars |
| `faq` | `#faq` | 700 chars |
| `codes` | `#codes` | 241 chars |
| `launch` | `#announcements` | 539 chars |

## Run log
- 2026-12-14 version 7 (3e81ac3): used 23, 24; added to the playbook: scripts/live_diff.py (prove what is live), scripts/studio_drive.py (check a panel claim), player panel now waits for the screen to redraw
- 2026-12-15 version 19 (386f118): used factory loop, player panel 4/4 (build 80e003a8), cold review of f75a5c0, capture suite with no failures, live_diff v18 clean; added to the playbook: capture expectations read the current game version; the seat closes leftover build windows
- 2026-12-16 version 20 (145de8d): used server safety audit, new pass-trial test, Studio phone check of the long toast, full verify; added to the playbook: money and save safety audit; panel reports game script errors
