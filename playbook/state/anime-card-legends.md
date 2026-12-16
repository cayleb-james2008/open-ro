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

## Carried over
- Discord: guild `1580263055445590108`, invite `https://discord.gg/vGZCJKhAah`, bot Iris (data `~/Work/scratch/openro-apx/data`), reports `~/Work/scratch/openro-games/reports/anime-pixel-x.md`.
- Studio: launch only through the game's `studio_verify.launch_vinegar_headless(place)`; rebuild before every capture, since a stale build proves nothing.
- Not yet proven with real players: pacing, profile locking, purchases, four-hero resonance.
- Older notes, launch builds, ad-slot mapping and channel tables: [history](history/anime-card-legends.md).

## Run log
- 2026-12-14 version 7 (3e81ac3): used 23, 24; added to the playbook: scripts/live_diff.py (prove what is live), scripts/studio_drive.py (check a panel claim), player panel now waits for the screen to redraw
- 2026-12-15 version 19 (386f118): used factory loop, player panel 4/4 (build 80e003a8), cold review of f75a5c0, capture suite with no failures, live_diff v18 clean; added to the playbook: capture expectations read the current game version; the seat closes leftover build windows
- 2026-12-16 version 20 (145de8d): used server safety audit, new pass-trial test, Studio phone check of the long toast, full verify; added to the playbook: money and save safety audit; panel reports game script errors
