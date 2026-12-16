---
type: state
status: active
updated: 2026-12-16
---

# Untitled Anime Card Game
- Page / link: roblox.com/games/112916648108736 (live, ages 16+; Creator Hub asks for 100 highly engaged players, 1 at the last check; the refundable publishing fee is paid).
- Genre and pacing targets: anime card idle. Dedicated player (about 3h a day active plus 24/7 AFK) reaches about 99% in roughly a week, a typical new player in two weeks at most. First rebirth in 30-65 minutes of active play (the gate in `tests/test_economy_60m.luau`); rebirth 2 and later land at about 2-3 online hours.
- Art workflow that works (references, anchors, tools):
  - owner(2026-12-09): The original cards use the special ChatGPT image generation method and Pinterest references, not the accidental pixel art. The earlier pixel-art instruction here was a mistaken crossover from Anime Card Legends. Read `../presets/untitled-anime-card-game.md` and this game's `docs/ROBLOX-2D-UI-CRAFT-NOTES.md` section 5.
  - Use the single Pinterest reference of the named character with ChatGPT image generation in edit mode (`--mode edit --ref-image ... --character-art`). Follow the original fanart's likeness, pose and illustrated style. Use `assets/images/cards/_cards_waveb_contact.png` and original illustrated cards such as `shadow_monarch.png` as the baseline; never attach a second style-bank image for character cards.
  - Review the candidate at full size, then record the verdict with its sha256 (`python3 scripts/anime_art_forge.py --mode record-review --project-root <this project> --out <png> --reviewer <name> --content-safety pass|pending`) and run `POST /api/art/approve` and `POST /api/art/content-safety`. The approve step refuses a file with no passing review for its exact sha256.
  - Finish a full-resolution illustrated 740x1024 card; never box-downsample to 185x256, quantize to 64 colours, or use 4x pixel scaling for this game's character portraits. The headshot comes from `anime_art_forge.extract_character_headshot` (128x128).
  - Name this project as the target: `--project-root /home/cayleb/Work/projects/untitled-anime-card-game-v2`. The forge refuses an output outside that root or inside another game's checkout, so an expansion never writes temp files in the Legends project. If a tool only knows another project, fix the tool, not the repo.
  - References are kept in `.openro/visual_refs/` in this project.
  - Expansion #1 (Blade Corps, 10 characters) currently includes later pixel portraits; these do not establish this game's art direction. Preserve them until reviewed illustrated replacements exist; do not add new pixel portraits to this game.
- Discord:
  - Server: Untitled Anime Card Game (guild `1579225077352894464`)
  - Permanent invite: `https://discord.gg/NeD8YBkTXe` (never expires; names the owner)
  - Channels: (record the real channel names)
  - Ping roles: (record the opt-in roles)
  - Bot: Tyche, connected (app on port 18960); server setup complete (14 Dec preview: nothing to change).
  - Player reports: `~/Work/scratch/openro-games/reports/card.md` (`openro-rs discord digest <data-dir>`; bug and idea forums only, no names).
- Gameplay video (file, date recorded, upload status, review status): none uploaded. Studio captures exist in `verify/captures/`; a real recording is still needed, because stills are not footage.
- Shipped (date, what): **v79 LIVE 2026-12-16** (verified identical to a933081): AUTO keeps fighting when SKIP is on (live before: AUTO showed ON but stopped after one fight). v78 the same night: levelled sounds, retried analytics, pass free trials never saved, a pending purchase confirmed before it is granted, small-phone layout fixes. Before that, **v62 PUBLISHED LIVE 2026-12-10T18:10:06Z** (`versionNumber: 64`, commit `deffd53`, 2,887,044 B, 719/719 assets, 9/9 `verify.sh` PASS — First-Roll Welcome Spotlight & gold ring for `totalRolls == 0`, Live Rebirth Momentum Tracker W1→W3 Boss + Next Rebirth multiplier chips, glanceable Stage Drop/First-Clear/Boss Loot chips, 4 TikTok attribution codes `HARMONY62`/`VEILDROP`/`TIKTOK62`/`CARDHYPE`, `UpdateLog v62`); prior **v61 published 2026-12-10** (`CardGame-v61`, commit `fabfa6f`, 2,870,813 B, 719/719 assets — added top-bar `UPD v61` Update Log modal with `Latest | All Updates | Codes` tabs + 1-click redeem + `Show once per update` toggle); prior **v60 published 2026-12-10** (`CardGame-v60`, commit `a989a34`, 2,845,184 B, 719/719 assets, 56 cards, place `112916648108736`) — AFK rejoin fixes (`TeleportService:GetLocalPlayerTeleportData`, 8640000 cap, solo-server `Enum.TeleportResult.GameEnded` reserved-server fallback, RollStage profile-load wait), auto-equip open squad slots on roll (skipping expedition-busy cards), 56 canonical character titles restored (Deku -> Ninth Successor, Jin-Woo -> Shadow Monarch, Gojo -> The Honored One, etc.), mobile Upgrades overlap fix, `build_release.py` character-art gate, and all 41 audio assets granted `Use` permission in Creator Hub.
- Numbers (2026-12-10 Creator Hub + Ads Manager, pre-v60 baseline): 94 visits, `Ages 16+` (Kids & Select: **1 / 100** highly engaged players; refundable fee paid), 63-player onboarding funnel (`joined 63 -> first_roll 49 [22.2% churn] -> squad_filled 32 [34.7% churn] -> first_battle_started 29 -> first_win 29 [100%] -> w1_boss 19 -> first_rebirth 7 [63.2% churn] -> second_session 6 [85.7% return]`), 5-min retention **23.33%**, avg session 13.5m / avg playtime 21.8m; Ads Manager `UACG_Launch_Plays_Dec9`: 19,735 impr / 440 clicks (2.2% CTR) / 25 Sponsored plays / 2.59 Ad Credit.
- Open (16 Dec): (1) in Studio the first press on a Cards panel button (Lock, Equip) after picking a card is sometimes ignored until the pointer leaves and returns; not confirmed on a device. (2) card-screen flow checks count grid cells, but the grid now shows 24 per page: compare inventory totals instead. (3) squad power can read 10x an enemy's while the win estimate says you lose (World 2 boss). (4) the full screen check takes about 65 minutes per release.
- Lessons (what failed, why, fix):
  - A failing flow check looked stale; recording the on-screen state showed one of them was a real stall (AUTO with SKIP). Record what the screen says before calling a check stale.
  - The pacing gate failed at 67.3 minutes after the roster expansion. Cause: the new `hashira_moons` pack cost 3200 for 3.8x luck at World 2, beside `curse_shadow` at 1100 for 3.2x, and the pacing bot buys the most expensive unlocked pack. Measured options: 1600 for 3.5x gives 63.7 minutes (all three seeds within a minute); 1100 for 3.2x gives 63.5 but the bot then never buys the pack; unlocking it at World 3 changes nothing. The pack is now 1600 for 3.5x and the gate passes.
  - The 2-3 online hours target and the 30-65 minute first-rebirth gate do not clash: the simulated dedicated player reaches rebirth 2 at about 2.1 hours and rebirth 3 at 2.6-3.1 hours, and a casual player reaches the first rebirth at 2.9-3.6 hours.
- Open items / next update (2026-12-14):
  - Run 2026-12-14: versions 66 and 67 live (dates instead of version numbers, phone battle row, gentler World 2, ~20 bug fixes; commit `a0ad0a8`). Workflows used: 23, 03, 04, polish-loop checklist. Added: QA rules 42 and 43, update-button rule in 04.
  - Version 67 changed screens not yet checked in Studio captures (battle on desktop and phone, cards, summon, daily). Do that first.
  - Queued from the bug hunt: tutorial card over the phone summon screen, skill-guidance dead end, phone guide chip text, Shop/Upgrades in phone primary nav, index/shop/merchant claim buttons clipped, pity line wording, fights achievement counter, battle mastery pace, tower banner overlap, 24px phone rebirth pill.
  - Needs his yes: Starter Pack gem price.

## 2026-12-15 — factory run
- Live was version 77 on 15 Dec (v79, `a933081`, since 16 Dec: see the run log). `live_diff.py` on 15 Dec: it matched the local head except the telemetry fix (failed analytics sends are retried; first-join ad tag in CustomField01, this session's in CustomField02).
- Audience: ages 16+ only. Kids & Select needs 100 highly engaged players; Creator Hub showed 2 on 15 Dec (publishing fee paid, refundable).
- Funnel (Creator Hub, 7 days to 15 Dec; mixes versions, mostly before the v68 first-fight fix): 55 joined, 44 rolled, 28 filled a squad, 17 fought, 17 won, 9 beat the W1 boss, 1 rebirthed, 1 came back. Measure a post-v77 window before changing the loop (`scripts/roblox_analytics.py untitled-anime-card-game`; the key needs universe.analytics:read).
- Player panel (Sonnet, phone and desktop, 10 turns) next patch list: shorten the path to the first fight and label the three showcase cards as examples; daily quests need a progress count and a Go button; fights give the player nothing to do; too many store offers in the first minutes; the free Forever Pack claim sometimes took a second tap (check before changing).
- Audio: only 6 of 41 files are within the factory's levels (23 clip past -1 dBTP, 15 too quiet, 3 too loud). Corrected copies that pass 37 of 41 are in `~/Work/scratch/or-loop-d838/card-masters/` (card_flip, contact_heavy, pack_open and ui_click need better source sounds); replacing them means re-uploading audio.
- Assets: `assets.lock.json` now ties every uploaded id to its file; after an upload run `python3 tools/asset_lock.py ~/Work/scratch/golive/asset_map.json`.

## Open (16 Dec)
- Ships with the next update: hovering a card's buttons no longer re-wraps their row (the Lock button jumped out from under the mouse). Every TactileButton now scales an inner frame.
- Card-screen flow checks still fail on the 24-per-page grid counts (checker, not game).
- Unfinished idea in `git stash` (8 Dec): rebirth cap, mastery, endless tower.

## Run log
- 2026-12-14 versions 68 to 72 (154aca7): used 23, 24, 03, 09, game_run steps by hand; Open Cloud publish and engine test; added to the playbook: QA rules 35 to 37.
- 2026-12-14 panel on version 72 (2 AI testers, 1 stayed): open items are a plain defeat screen with one next step, obvious level-up in Units, blank cards while art loads, a simpler first banner.
- 2026-12-16 version 78 (ceb1d2d): used player panel 4/4 (build fdbc6782), 68 unit suites, full Studio screen run of the same game files (205 of 206; the one miss was the checker reading a see-through glow as solid, re-run here); battle automation checks fail the same way on the live build; added to the playbook: late-game data on small phones found layout bugs no new-player playtest shows; flow checks need updating
- 2026-12-16 version 79 (a933081): used live AUTO with SKIP probe (stalled after one fight before, seven fights after), 68 unit suites, battle screens at phone and desktop; card-screen flow checks still fail on counts and a first-press quirk; added to the playbook: record what the screen says before calling a failing check stale: one of these hid a real stall
