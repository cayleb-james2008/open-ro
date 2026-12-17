---
type: state
status: active
updated: 2026-12-16
---

# Anime Pixel X (was Anime Card Legends)

## Now (17 Dec — LIVE v23)
- Live is version 23 (`4ab22fd` on `main`, build sha256 `4290285a3796d3d018580c546aa910a117a34989c94df19cbaa1fa8e9150c217`), ResonanceGames place `92175045901710`, `live_diff.py` = `198 scripts the same, 0 differ`.
- Landed 11-pillar P0/P1 overhaul (`game_quality_audit.py`: `7.95 -> 9.27/10`, `10/11` pillars): server-wide + cross-server `SocialFlex` Mythic/Secret/Shiny ticker + `TextChatService` + `OrderedDataStore` `LeaderboardTab`, `RpcThrottle`, unified `TactileButton` (`0.94` press-squash + `ui_hover`/`ui_click` SFX, faded loading + Back.Out drawers), `AnimatedCounter` roll-up counters + rarity result sparkles + localized `FinisherBloom`, `PAIR FREE` / `SKIP (PASS)` / `FREE GEMS` / locked-day countdown + `CONTINUE FIGHT`, `>=15–17px` mobile text floor + cleaner right rail, interactive clickable `ArenaShrineLayer`, and `RewardsDrawer`/`ShopDrawer` split out of `TowerBattlefield.luau` (`10,104 -> 8,284 LOC`).
- Cold-verified (`verifier-apx2`): `VERIFY_NO_CACHE=1 bash tools/verify.sh` 17/17 PASS (`101` Luau suites incl. `test_apx_polish_pass.luau` `296` checks), `verify/studio_capture_qa.py` Desktop `1920x1080` + Mobile `844x390` `failures: []`.
- Combat numbers are display-scaled x1157 (`Shared/Config/CombatNumbers.luau`); any new damage, HP or power text must use it. Currency is not scaled.
- Open: no analytics key access yet (`scripts/roblox_analytics.py anime-pixel-x` awaits `universe.analytics:read`).

## 2026-12-15 — factory run
- Live is place version 18 (published 15 Dec, 19:22); `live_diff.py` showed only our changed files differ.
- Fixed and published in v19: Claim All now also claims achievements (it lit up for them and answered "Nothing to claim"), and summon buttons say "1 FOR 50 GEMS" / "5 FOR 225 GEMS" (a tester read 225 as Robux).
- Player panel (Sonnet, phone and desktop) next patch list: replay the grey-haired Titan fight a returning player got annoyed at; vary early fights and give the player something to do in them; always show a reachable next goal (gems 450-3,000 gap, Journey quests all at 0); simplify the rewards popup; keep info popups off summon results.
- Free-model panels report working buttons as dead on phone (taps land below them); use `--models claude-agent/sonnet`.
- Analytics: the signed-in Creator Hub account has no access to this experience's analytics. `scripts/roblox_analytics.py anime-pixel-x` works once the Open Cloud key has universe.analytics:read.

## Carried over
- Discord: guild `1580263055445590108`, invite `https://discord.gg/vGZCJKhAah`, bot Iris (data `~/Work/scratch/openro-apx/data`), reports `~/Work/scratch/openro-games/reports/anime-pixel-x.md`.
- Studio: launch only through the game's `studio_verify.launch_vinegar_headless(place)`; rebuild before every capture, since a stale build proves nothing.
- Not yet proven with real players: pacing, profile locking, purchases, four-hero resonance.
- Older notes, launch builds, ad-slot mapping and channel tables: [history](history/anime-card-legends.md).

## Run log
- 2026-12-14 version 7 (3e81ac3): used 23, 24; added to the playbook: scripts/live_diff.py (prove what is live), scripts/studio_drive.py (check a panel claim), player panel now waits for the screen to redraw
- 2026-12-15 version 19 (386f118): used factory loop, player panel 4/4 (build 80e003a8), cold review of f75a5c0, capture suite with no failures, live_diff v18 clean; added to the playbook: capture expectations read the current game version; the seat closes leftover build windows
- 2026-12-16 version 20 (145de8d): used server safety audit, new pass-trial test, Studio phone check of the long toast, full verify; added to the playbook: money and save safety audit; panel reports game script errors
- 2026-12-16 version 21 (3278d0a): used build-and-verify, 24-player-panel, 35-release; added to the playbook: recommended-power claims are checked against the auto-fight loop with many team mixes, not one sample team
- 2026-12-17 version 22 (bfcdec0): used build-and-verify,23-update-run,24-player-panel,35-release,05-ads,36-server-authority-and-saves; added to the playbook: Raids server authority + Journey DrawerKind CTAs + DefeatNextStepCard top dock raised Sonnet retention to 3/4
- 2026-12-17 version 23 (4ab22fd): used 11-pillar quality rubric, verifier-apx2 cold review, studio_capture_qa, live_diff; audited 7.95 -> 9.27/10 across SocialFlex, Leaderboards, unified TactileButton, AnimatedCounter, ArenaShrineLayer, RewardsDrawer/ShopDrawer split (-1,820 LOC) with 0 live diffs
