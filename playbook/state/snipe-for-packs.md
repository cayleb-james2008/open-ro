---
type: state
status: active
updated: 2026-12-18
---

# Snipe For Packs

## Now
- **PRIVATE playtest build (kept Private per owner 2026-12-17/18; ads & public launch PAUSED)** (`https://www.roblox.com/games/134477062755701/Snipe-For-Packs`). Place `134477062755701`, Universe `10788778102`, HarmonyGames, Studio Seat 2.
- **Content Rule (owner 2026-12-17 22:59 EST):** Licensed character set permanently retired (`CharacterSet.active = "safe"`). Game is pure original voxel collectibles (mythical creatures, animals, and expandable theme packs such as **Planet Packs, Element Packs, AI Packs**), built **Card Art First -> Matching `Motor6D`-Rigged Stepped-Voxel 3D Model**.
- **Discord Server:** `Snipe For Packs` (`guild 1582773409241374751`), invite `https://discord.gg/gd4wrnaB2B` (never expires), bot alias `Artemis` running live on `127.0.0.1:60189` (`~/Work/scratch/openro-games/snipe-for-packs`), AutoMod v5, `icon.png` + 8 custom `900x300` card banners live. Pending owner UI click in Discord: Enable Community + server DMs default Off.
- Code: `~/Desktop/Open-Ro/games/creature-heist` (commit `cdf435d` on `main`, published Private version `4`). Checks: `bash tools/verify.sh` + `tools/build_safe.py` (`swap == safe`).

## Status
- **2026-12-18 Private Playtest Build Published (`cdf435d`, Version `4`, SHA-256 `c69c22cef8a1d1280381c453e69378439857d37ae88acfe1566f71484321a2a7`):**
  - `game_run.py snipe-for-packs --publish` ran full `bash tools/verify.sh` (stylua, selene `0/0`, path hygiene, `luau-lsp clean`, all 56 specs x2 `licensed` + `safe` incl. `playtest_fixes` 51 checks), `swap_characters.py --get == safe`, `safe_publish_gate.py`, `pool_health.luau` (`0` failures, `0` warnings), Studio Seat 2 `studio_smoke.py` (`PASS`), rebuilt `build/creature-heist-safe.rbxlx` (191 compiled scripts, `0` failed, `0` IP card IDs), and published Version `4` to Place `134477062755701`.
  - `roblox_listing.py status 10788778102`: `[ ] open to players (now Private)`, 8/8 pre-public requirements `[x]`. Ads & public blast remain **PAUSED** awaiting owner live playtest.
  - **2-Pass Player Panel (`build/creature-heist-safe.rbxlx`, modeled AI bots):**
    - Pass 1 (`verify/panel_pass1/`): `0` script errors across 3 personas; caught `LeaveButton` trap on pack carry & over `GunPanel`, non-closing `ModalScrim`, trimmed title, and `45s` ground drop timeout.
    - Pass 2 (`verify/panel_pass2/`): `0` script errors across all 3 personas; `first_reward_turn` dropped to `4` for personas `01` & `07` (`0` LeaveButton/modal traps), modeled stayed/return `0/3` (bot pathing stalled past `1.5K Wild Pack` with 25 coins).
  - **Cold Verification (`opencode-go/muse-ember-1.1`):** Read-only audit across `Hud`, `GunScope`, `Verbs/snipe`, `Carry`, `Panels`, `Ui`, `Shrine`, `Plots`, `CastBuilder`, `CharacterSet`, and `panel_pass2/*/result.json` passed (`ocrun_6b2506b3_f47e2368`, `ocrun_6b25071e_ee807c87`; `opencode run` headless mode restricts shell/`external_directory`, so all runnable suites were executed directly in workspace shell). Note: `live_diff.py` returns 403 (`Scope not authorized`) on this universe.

## Next
- Owner live playtest on Private Place `https://www.roblox.com/games/134477062755701/Snipe-For-Packs` (Version `4`, commit `cdf435d`). Hold `roblox_listing.py public`, TikTok clips, Discord launch blast, and Roblox ad unpause until Cayleb plays and signs off.
- Post-playtest queued work: address any playtest feedback, generate card art first -> `Motor6D` voxel rigs for new theme packs (Planet / Element / AI packs) once Cayleb shares fan-art style references.

## Run log
- 2026-12-17 (`50763fc`): 106/106 NB3 voxel creature roster, 8 zone landmarks (`0` non-voxel violations), `#199` + `#231` HUD/emoji/perf fixes, `63/63` specs PASS, Studio Seat 2 visual proof (`0` errors), `@verifier-sfp` cold PASS (`#239`), safe build generated cleanly (`swap == safe`, private).
- 2026-12-17 version 2 (79aaaf6): used playbook 45 launch-today, safe-set publish gate, player panel (DeepSeek via Go), two cold reviews (DeepSeek verifier), Studio smoke and hands-on drives on the safe build; added to the playbook: build_safe must protect Roblox engine names (SourceSansBold), comments are scrubbed and every built script is compile-checked, a panel playthrough of the shipped file finds what specs and gates cannot
- 2026-12-18 version 4 (cdf435d): used 03,23,24,26,33,45,51; added to the playbook: Hologram 2D podiums with Motor6D roaming creature pens, full-bleed single-icon binder cards, category flat-cel plaques, and hiding competing sky packs during fetch/carry
- 2026-12-18 version 5 (4704807): used build-and-verify, roblox-art-director, app-test-harness, studio_seat; added to the playbook: Dual-sided SurfaceGui HoloCardGui over translucent Neon frame displays crisp 2D creature card art in 3D shrine stands without Neon bloom washout
- 2026-12-18 version 6 (0ef7186): used not recorded; added to the playbook: nothing
- 2026-12-18 version 7 (f6475aa): used not recorded; added to the playbook: nothing
- 2026-12-18 version 8 (607bf8d): used not recorded; added to the playbook: nothing
- 2026-12-18 version 9 (77a53c4): used not recorded; added to the playbook: nothing
- 2026-12-18 version 10 (375978d): used not recorded; added to the playbook: nothing
- 2026-12-18 version 11 (36c3910): used not recorded; added to the playbook: nothing
- 2026-12-18 version 12 (56e52db): used not recorded; added to the playbook: nothing
