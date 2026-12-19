---
type: state
status: active
updated: 2026-12-17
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
- **2026-12-17 v81 LIVE** (`03cf227`, build `sha256: 841b9e316e5e7c...`, `live_diff --version 81`: `234 scripts the same, 0 differ`; follow-up `fup-untitled-anime-card-game-v81` scheduled `2026-12-18T22:56:30+00:00`):
  - **Winter Solstice / Christmas Update 1**: Retired Crimson Veil (`Events.CURSED_SHIBUYA active=false, retired=true`) while keeping legacy `cursedEnergy`/`shibuyaPity`/14 JJK cards backwards-compatible. Added 8 limited Christmas Anime Cards (`ChatGPT ImageGen` ONLY, C2PA-verified), 3 Winter Potions + 3 Winter Relics, snow snowfall ambience & Winter backdrop FX.
  - **New Mode (`Frost Gauntlet`)**: Push-your-luck endless winter wave tower with 12 Frost Boons and `1.0x–5.0x` Cash-Out Chest (`tests/test_frost_gauntlet.luau` 265 assertions PASS).
  - **Visual UI Overhaul & Quality Gate**: Fixed `AnimatedCounter` `1920x1080` clipping, Desktop World-1 `MoreNavPanel` routing, Quests overlap, and `studio_verify.py` `DraftUnlockModal` timing. `verify.sh` 12/12 PASS (75/75 suites), `studio_verify.py` 46/46 PASS (`failures: []`), `roblox_cloud.py test` 123/123 `1 of 1 passed`, Cold Sentinel `verifier-uacg` PASS, calibrated `game_quality_audit` `9.45/10` (`10/11` pillars).
  - **Store Page, Video, Ads & Discord**:
    - Creator Hub listing updated live: title `[🎄 CHRISTMAS] Untitled Anime Card Game`, Christmas description with `XMAS2026`/`SNOWFALL`/`HOLIDAYLUCK`/`WINTERRAID`, Christmas 512x512 icon saved (`icon_christmas_2026.png`), 2 Christmas poster thumbnails added (`10/10` Detail Page, `4/4` Home Page). (`roblox_listing.py` applied text/API flags and noted group-only icon/thumb API limit on `creatorType == "User"`.)
    - Creator Hub Videos (`Place 112916648108736`): existing approved video `109600012429367` active; `0 of 3` monthly uploads left until **Jan 8, 2027, 7:30 AM**. Silent Update 1 preview `out/ads/uacg_christmas_preview_16x9.mp4` (`1920x1080` 60fps, `47.78` unique FPS, `12.2 MB`) staged for Jan 8.
    - Ads Manager (`Chrono_H3X` & `HarmonyGames`): prior `UACG_Launch_Plays_Dec9` completed (`3.80 Ad Credit`, `26,314` impressions, `2.3%` CTR, `617` clicks, `79` plays, `9.0h` playtime, `6.8m` avg session). Currently **`0.00` Ad Credit balance** on both personal & group accounts (`We couldn't find a Roblox Wallet`). Owner (2026-12-17) keeps even-spend strategy on Update 1 (scratched 500 Robux demo tier) with a 1,000 Robux cap once credits are funded; 6 fresh `2+2+2` ads staged in `assets/store/ads_222/` and 3 ready-to-post 9:16 TikTok/Reels masters staged in `out/ads/`.
    - Live `Tyche` Discord (`1579225077352894464`): updated `banner:codes` (`discord_christmas_banner.png`), posted announcements (`Update Ping` + Wed/Sat event surge), `update-log`, and `codes` (`Code Ping`) with zero `@everyone`/`@here`.

- Shipped (date, what): **v79 LIVE 2026-12-16** (verified identical to a933081): AUTO keeps fighting when SKIP is on (live before: AUTO showed ON but stopped after one fight). v78 the same night: levelled sounds, retried analytics, pass free trials never saved, a pending purchase confirmed before it is granted, small-phone layout fixes. Older versions: [history](history/untitled-anime-card-game.md).
- Open (16 Dec): (1) in Studio the first press on a Cards panel button (Lock, Equip) after picking a card is sometimes ignored until the pointer leaves and returns; not confirmed on a device. (2) card-screen flow checks count grid cells, but the grid now shows 24 per page: compare inventory totals instead. (3) squad power can read 10x an enemy's while the win estimate says you lose (World 2 boss). (4) the full screen check takes about 65 minutes per release.
- Lessons (what failed, why, fix):
  - A failing flow check looked stale; recording the on-screen state showed one of them was a real stall (AUTO with SKIP). Record what the screen says before calling a check stale.
  - The pacing gate failed at 67.3 minutes after the roster expansion. Cause: the new `hashira_moons` pack cost 3200 for 3.8x luck at World 2, beside `curse_shadow` at 1100 for 3.2x, and the pacing bot buys the most expensive unlocked pack. Measured options: 1600 for 3.5x gives 63.7 minutes (all three seeds within a minute); 1100 for 3.2x gives 63.5 but the bot then never buys the pack; unlocking it at World 3 changes nothing. The pack is now 1600 for 3.5x and the gate passes.
  - The 2-3 online hours target and the 30-65 minute first-rebirth gate do not clash: the simulated dedicated player reaches rebirth 2 at about 2.1 hours and rebirth 3 at 2.6-3.1 hours, and a casual player reaches the first rebirth at 2.9-3.6 hours.
- Queued from the 14 Dec bug hunt and not rechecked: tutorial card over the phone summon screen, skill-guidance dead end, clipped claim buttons, pity line wording, 24px phone rebirth pill. Starter Pack gem price needs his yes.

## 2026-12-15 — factory run
- Live was version 77 on 15 Dec (v79, `a933081`, since 16 Dec: see the run log). `live_diff.py` on 15 Dec: it matched the local head except the telemetry fix (failed analytics sends are retried; first-join ad tag in CustomField01, this session's in CustomField02).
- Audience: ages 16+ only. Kids & Select needs 100 highly engaged players; Creator Hub showed 2 on 15 Dec (publishing fee paid, refundable).
- Funnel (Creator Hub, 7 days to 15 Dec; mixes versions, mostly before the v68 first-fight fix): 55 joined, 44 rolled, 28 filled a squad, 17 fought, 17 won, 9 beat the W1 boss, 1 rebirthed, 1 came back. Measure a post-v77 window before changing the loop (`scripts/roblox_analytics.py untitled-anime-card-game`; the key needs universe.analytics:read).
- Player panel (Sonnet, phone and desktop, 10 turns) next patch list: shorten the path to the first fight and label the three showcase cards as examples; daily quests need a progress count and a Go button; fights give the player nothing to do; too many store offers in the first minutes; the free Forever Pack claim sometimes took a second tap (check before changing).
- Audio: only 6 of 41 files are within the factory's levels (23 clip past -1 dBTP, 15 too quiet, 3 too loud). Corrected copies that pass 37 of 41 are in `~/Work/scratch/or-loop-d838/card-masters/` (card_flip, contact_heavy, pack_open and ui_click need better source sounds); replacing them means re-uploading audio.
- Assets: `assets.lock.json` now ties every uploaded id to its file; after an upload run `python3 tools/asset_lock.py ~/Work/scratch/golive/asset_map.json`.

## Open (16 Dec)
- v80 live 16 Dec (`1d79038`). Open: panel list (battles give nothing to do; victory popup first tap unclear; draft text small; close buttons small; "Yen" vs "coins"); card-screen flow checks still fail on the 24-per-page counts; measure v80 after a day (minute 1, World 1 boss, D1, pass prompt).
- Card-screen flow checks still fail on the 24-per-page grid counts (checker, not game).
- Unfinished idea in `git stash` (8 Dec): rebirth cap, mastery, endless tower.

## Run log
- 2026-12-14 versions 68 to 72 (154aca7): used 23, 24, 03, 09, game_run steps by hand; Open Cloud publish and engine test; added to the playbook: QA rules 35 to 37.
- 2026-12-14 panel on version 72 (2 AI testers, 1 stayed): open items are a plain defeat screen with one next step, obvious level-up in Units, blank cards while art loads, a simpler first banner.
- 2026-12-16 version 78 (ceb1d2d): used player panel 4/4 (build fdbc6782), 68 unit suites, full Studio screen run of the same game files (205 of 206; the one miss was the checker reading a see-through glow as solid, re-run here); battle automation checks fail the same way on the live build; added to the playbook: late-game data on small phones found layout bugs no new-player playtest shows; flow checks need updating
- 2026-12-16 version 79 (a933081): used live AUTO with SKIP probe (stalled after one fight before, seven fights after), 68 unit suites, battle screens at phone and desktop; card-screen flow checks still fail on counts and a first-press quirk; added to the playbook: record what the screen says before calling a failing check stale: one of these hid a real stall
- 2026-12-16 version 80 (1d79038): used 23, 24, 35-release, verifier; added to the playbook: check a cold-review "close the popup then claim" path for every claim button; Studio pass-offer captures must clear the tester's owned passes (VerifySeed "wall"), because the creator account owns them and the offer hides.
- 2026-12-17 version 81 (03cf227): Winter Solstice + Frost Gauntlet + Visual UI Overhaul live; Creator Hub icon/thumbs & live Tyche Discord updated; added to the playbook: `roblox_listing.py` icon/thumb Open Cloud upload only handles `creatorType == "Group"` right now so user-owned games (`Chrono_H3X`) upload media via Creator Hub background browser tab.

## 2026-12-18 v86 gate-fix + republish loop — minutes per step (release-path speedup)

Measured from log birth/mtime (`~/Work/scratch/uacg-v86/*.log`), `studio-seat.log` waited/held lines, `game-runs.jsonl`, and the repos' git log. No estimates.

### BEFORE (last run: 18:59:56 → 21:06:25 EST, ~126 min wall clock)

| Attempt / step | Start → end | Seen by owner | Evidence |
| --- | --- | --- | --- |
| publish_2 `verify.sh` (commit `64cfa13`) | 18:59:56 → 19:03:10 (3m14s) | full gate PASS | `publish_2.log` birth, seat job started 19:03:10 (19:38:56 − held 2146s) |
| publish_2 Studio Seat 2 full playtest | 19:03:10 → 19:38:56 (35m46s) | failed 5 lines (skills-preview button, patch-fuse flow) | `studio-seat.log`: waited 0s held 2146s |
| publish_3 `verify.sh` (same commit `64cfa13`, no code change) | 19:39:31 → 19:43:40 (4m09s) | full gate PASS | `publish_3.log` birth, Studio start 19:43:40 |
| publish_3 Studio Seat 2 full playtest | 19:43:40 → 20:20:30 (36m50s) | failed 1 line (ULT READY pill occluded) | `studio-seat.log`: waited 0s held 2210s |
| narrow one-shot capture (`narrow.log`) | launched 19:57:01; queued 20:00:04 → 20:20:31 (**20m27s silent wait**); ran 20:20:31 → 20:21:59 (**1m28s**) | wall 24m58s for 88s of work | `studio-seat.log`: waited 1227s held 88s |
| narrow flows-only (`narrow_flows.log`) | 20:25:08 → 20:29:51 (4m43s; waited 6s, ran 4m37s) | failed 5 battle-auto-4x lines | `studio-seat.log`: waited 6s held 277s |
| `verify_main.log` `verify.sh` PASS (before publish_5) | 20:26:48 → 20:29:38 (2m50s) | full gate PASS | log birth/mtime |
| publish_5 `verify.sh` (commit `a25e750`) | 20:27:01 → 20:29:49 (2m48s) | full gate PASS | `publish_5.log` birth; seat requested 20:29:49 |
| publish_5 seat wait behind `job_audit_fix.py` | 20:29:49 → 20:33:55 (4m06s) | silent queue | seat log 20:33:55 waited 176s held 243s; publish_5 seat started 20:33:55 |
| publish_5 Studio Seat 2 full playtest | 20:33:55 → 21:06:22 (**32m26s**) | PASS (`failures: []`), published v86 at 21:06:25 | `studio-seat.log`: waited 246s held 1946s; `publish_5.log` mtime 21:06:25 |
| SFP v11 checks+build (same window) | 18:52:03 → 19:03:18 (11m15s) | offline checks PASS | `sfp-gunshop-publish.log` birth; seat wait begin 19:03:18 |
| SFP v11 seat-2 queue | 19:03:18 → 19:38:57 (**35m39s silent wait**) | sat behind UACG gate | `studio-seat.log` 19:41:29 waited 2139s held 152s |
| SFP v11 Studio + publish | 19:38:57 → 19:41:34 (2m37s, seat 2m32s) | published v11 | `game-runs.jsonl` 19:41:34 |

**Where the hour went:** three full Studio gates = 35m46s + 36m50s + 32m26s = **105m02s of 126m29s (~83%)**; four `verify.sh` runs = 3m14s + 4m09s + 2m50s + 2m48s = **13m01s (~10%)**; actual narrow Studio reproductions were only **1m28s + 4m37s = 6m05s (~5%)** but took 24m58s / 4m43s of wall clock because the queue was silent (20m27s for narrow and 35m39s for SFP behind the full gates; publish_5 also waited 4m06s behind `job_audit_fix.py`). publish_3 re-ran the whole 41-minute gate on the unchanged `64cfa13` commit; publish_4.log was 0 bytes (no gate run).

### AFTER (real light-lane release through `game_run.py`)

Pending: the real UI-only fix to ship through the light lane has not been handed over yet; this section gets the measured AFTER table from that run (no estimated numbers). Ready command:

```sh
python3 ~/Work/projects/open-ro/scripts/game_run.py untitled-anime-card-game --publish --lane auto --light-shots <affected-shot> --light-profiles <profile>
```

Expected path once the real fix is pointed at: checks = ~4 lightweight gates + touched UI specs, Studio = 1 narrow capture (~1.5 min measured), no full 36-minute gate, no silent seat sleep.
- 2026-12-18 version 86 (a25e750): used not recorded; added to the playbook: nothing

## 2026-12-19 — pack rip (TCG Pocket feel) capture run

- Branch `claude/project-thread-8jpy0s` (from `a9aad87`): `fcdaadb` new finger-driven pack rip (idle tilt, finger-driven tear across the top, strip flies off, cards slide out, pack falls away, stack lands on card 1), `review/pack-rip/CRAFT.md`, `src/shared/sim/PackRipTune.luau` / `PackRipBeats.luau` / `PackRipTells.luau`, `src/ui/fx/PackRipSlices.luau` / `PackRipStack.luau` / `PackRipStage.luau`, `PackOpenScreen.luau`, `tests/test_pack_rip.luau` (363 checks).
- Fix from this run: `7f7b4c6` dropped the unused `local T` in `PackRipTune.luau` flagged by selene. Full `bash tools/verify.sh`: 12/12 gates exit 0 (hygiene, stylua, selene, rojo_sourcemap, luau_lsp, studio_pytest, test 79 suites, character_art, build, release_build, asset_lock_tool, capture_evidence); safe build `build/UntitledAnimeCardGame.rbxlx` rebuilt.
- Capture run (`b1ed176`, review/pack-rip/captures/): 6 clips at 60 fps with real X11 pointer input + contact sheets + frames at 0/+45/+120/+250/+450/+700 ms after the cut + `captures.json` (clip, viewport, sha256, frame times, issues). Phone 844x390: `phone_swipe_secret.mp4`, `phone_partial_resume.mp4`, `phone_tap_low.mp4`, `phone_skip_mid_open.mp4`, `phone_reduced_tap.mp4`; desktop 1920x1080: `desktop_swipe_secret.mp4`. Partial tear stayed open (39.7%, guide hidden) and resumed; low pull auto-cut 302 ms, no rim/hold; reduced motion toggled via Settings modal.
- Captured issues (honest, in captures.json): pointer tap during the open does NOT skip (`PackOpenScreen.endPress` only calls `primaryAction` for idle/stack/telegraph/reveal, so a pointer tap in `tearing` is ignored; phase stack still started at cut+698 ms); cut tip trails the finger on a fast ~0.3 s swipe (2.5 w/s tip cap vs ~5.1 w/s swipe; partial-resume swipe is clean); reduced-motion stack holds at 0.86 telegraph rect then card pops to 1.0 (~17% step); CRAFT "what to look for" list otherwise passes (partial resume, strip leaves in swipe direction, cards rise before pack falls, no card under header, stack lands on telegraph rect, rim only Mythic+, nothing in front of HUD). Nothing published/uploaded.
