---
type: state
status: active
updated: 2026-12-19
---

# Snipe For Packs

## Now
- **PRIVATE playtest build (kept Private per owner 2026-12-17/18; ads & public launch PAUSED)** (`https://www.roblox.com/games/134477062755701/Snipe-For-Packs`). Place `134477062755701`, Universe `10788778102`, HarmonyGames, Studio Seat 2.
- **Content Rule (owner 2026-12-17 22:59 EST):** Licensed character set permanently retired (`CharacterSet.active = "safe"`). Game is pure original voxel collectibles (mythical creatures, animals, and expandable theme packs such as **Planet Packs, Element Packs, AI Packs**), built **Card Art First -> Matching `Motor6D`-Rigged Stepped-Voxel 3D Model**.
- **Discord Server:** `Snipe For Packs` (`guild 1582773409241374751`), invite `https://discord.gg/gd4wrnaB2B` (never expires), bot alias `Artemis` running live on `127.0.0.1:60189` (`~/Work/scratch/openro-games/snipe-for-packs`), AutoMod v5, `icon.png` + 8 custom `900x300` card banners live. Pending owner UI click in Discord: Enable Community + server DMs default Off.
- Code: `~/Desktop/Open-Ro/games/creature-heist` (commit `cdf435d` on `main`, published Private version `4`). Checks: `bash tools/verify.sh` + `tools/build_safe.py` (`swap == safe`).

## Status
- **2026-12-19 SFP v2 bright Roblox-native card-pull UI (`card-pull-ui-1219` / `2cd9fd7`, cold-verified PASS `@verifier` #56, landing to `main`, NO place publish — stays strictly Private):**
  - Dropped dark medieval metal plaques; kept 6 bright Nano Banana PNGs (`ArtIds 271/271`, zero `0` IDs): `CardBack=131386663168565`, `CardBackRaid=70900501696424`, `CardBackChristmas=84490528343785`, `RevealGradeSSS=102051992421442`, `RevealNewBadge=84014967452313`, `RevealSkipAll=131164606156855`.
  - Split cleanly into `PackPullArtKeys.luau` (153L), `PackPullArt.luau` (292L), `PackCrestAnim.luau` (152L) wired into `PackStage.luau` + `Reveal.luau`: floating per-rarity `Enum.Font` + vibrant gradients + `#141824` stroke + glow, floating `★ FINISH ★`, angled bright `SSS GRADE` crown stamp, candy-bevel card-face `Grade` badges, no-box `Kind` subtitle, 5 distinct entrance/idle animations (ReducedMotion / Fx Off safe), and themed card backs with zone foil rim tint (preserving Secret decoy).
  - Wired both approved `-20 LUFS` BGM IDs: `bgm_hub_lofi=137483435624788` (`0.42`, `-37.9 LUFS` effective) and `bgm_xmas_lofi=100271043564619` (`0.57`, `-35.3 LUFS` effective) in `VillageConfig.luau`, `Village.client.luau`, `tests/audio.spec.luau`, `docs/AUDIO.md`.
  - **Checks:** `VERIFY_V2_RC=0` (`pool_health` 0/0, `safe_publish_gate` PASS, `SWAP=safe`, 201 scripts compiled 0 failed, `.rbxlx sha256 cbf4e8ec7450144403b0e2e63afd3dfb4f432c8433616003420ecbad57dab37c`); `capture_v2.log` + `SUMMARY.json`: `total_blanks=0` across 12/12 pulls, 8 before-vs-after pairs + themed backs + 5 contact sheets + 3 stills verified in `review/card-pull-ui-v2/`. Listing: `nothing stops it going public` (3 passes + 21 products ready).
- **2026-12-19 `takeover-1219` (`ef7ce44`) — Cold-verified PASS, landed on `main` (NO place publish; Place `134477062755701` / Universe `10788778102` stays strictly Private):**
  - Merged `run-1219b` polish (`dea7f4f`) + one-swipe TCG Pocket pack opening (`2d0b48c`), keeping `BuilderSansExtraBold`, XMAS chrome/snowman/glint clear of `!`, phone goal strip, `WorldLabelGuard`, `RarityPlaque`, live `RevealPreload`, `Audio` SoundGroups/ducking, and `UiConfig.Rip.slashes = 1`.
  - **Defect A (hollow outlines + right-edge lane pack):** Proved live on Seat 2 that `SnipePacks.*.Glow` (`src/server/Verbs/snipe.luau:252`) and `RarePackGlow` (`src/client/VfxWorld.client.luau:304`) omitted `DepthMode` (default `AlwaysOnTop`). Set `Enum.HighlightDepthMode.Occluded`, hid `gateLabels()` in `WorldLabelGuard` when quiet, and hid `SnipePacks` parts/GUIs/Highlights during reveal in `PackStreamView`.
  - **Defect B (`split_blank_frames == 0`):** Pre-warmed `PackArtPreload` + `PackStage:warmHalves` + 1-frame split overlap; `SUMMARY.json` measured `split_blank_frames_total = 0` across all 8/8 pulls (phone + desktop).
  - **Defect C (card top clip):** `PackShow.rip.out = 0.22`, `bodyShift = 0.14`, deterministic `tests/packshow.spec.luau` proves worst projected card top `< 0.48 U` across all 5 show levels.
  - **Defect D (BGM upload / mix safety):** Remastered `-19.9/-20.0 LUFS` uploads returned `403 PERMISSION_DENIED` on Group `346985076` (missing asset write scope for `G346985076`). Reverted `VillageConfig.luau` to `volume = 0.28` / `hubVolume = 0.22` (live `-14.4/-13.8 LUFS` IDs -> `-35.3/-38.0 LUFS` effective, never +6 dB hot); updated `tests/audio.spec.luau` + `docs/AUDIO.md`.
  - **Verification (`@verifier` PASS):** `bash tools/verify.sh` `VERIFY_RC=0`, `safe_publish_gate.py` `GATE_RC=0` (198 scripts, 0 failed), `pool_health` 0/0, `swap_characters.py --get == safe`, `.rbxlx sha256 df40f4d267e447c5153ab5b11ff5711c1f663ed4266aba27c2a73ea7b23c8879`; fresh Seat 2 captures in `review/takeover-1219/` (8 contact sheets, 3 Rare-vs-Legendary pairs, 56 stills, HUD + single `JINGLE PEAKS` scope stills).
- **2026-12-18 Private Playtest Build Published (`cdf435d`, Version `4`, SHA-256 `c69c22cef8a1d1280381c453e69378439857d37ae88acfe1566f71484321a2a7`):**
  - `game_run.py snipe-for-packs --publish` ran full `bash tools/verify.sh` (stylua, selene `0/0`, path hygiene, `luau-lsp clean`, all 56 specs x2 `licensed` + `safe` incl. `playtest_fixes` 51 checks), `swap_characters.py --get == safe`, `safe_publish_gate.py`, `pool_health.luau` (`0` failures, `0` warnings), Studio Seat 2 `studio_smoke.py` (`PASS`), rebuilt `build/creature-heist-safe.rbxlx` (191 compiled scripts, `0` failed, `0` IP card IDs), and published Version `4` to Place `134477062755701`.
  - `roblox_listing.py status 10788778102`: `[ ] open to players (now Private)`, 8/8 pre-public requirements `[x]`. Ads & public blast remain **PAUSED** awaiting owner live playtest.
  - **2-Pass Player Panel (`build/creature-heist-safe.rbxlx`, modeled AI bots):**
    - Pass 1 (`verify/panel_pass1/`): `0` script errors across 3 personas; caught `LeaveButton` trap on pack carry & over `GunPanel`, non-closing `ModalScrim`, trimmed title, and `45s` ground drop timeout.
    - Pass 2 (`verify/panel_pass2/`): `0` script errors across all 3 personas; `first_reward_turn` dropped to `4` for personas `01` & `07` (`0` LeaveButton/modal traps), modeled stayed/return `0/3` (bot pathing stalled past `1.5K Wild Pack` with 25 coins).
  - **Cold Verification (`opencode-go/muse-ember-1.1`):** Read-only audit across `Hud`, `GunScope`, `Verbs/snipe`, `Carry`, `Panels`, `Ui`, `Shrine`, `Plots`, `CastBuilder`, `CharacterSet`, and `panel_pass2/*/result.json` passed (`ocrun_6b2506b3_f47e2368`, `ocrun_6b25071e_ee807c87`; `opencode run` headless mode restricts shell/`external_directory`, so all runnable suites were executed directly in workspace shell). Note: `live_diff.py` returns 403 (`Scope not authorized`) on this universe.

## Next
- Wait for `sfp-lead` to finish landing `card-pull-ui-1219` (`2cd9fd7`, verified PASS #56) onto `main`, then owner reviews & approves live publish / opening Private Place `https://www.roblox.com/games/134477062755701/Snipe-For-Packs` (listing ready: `nothing stops it going public`, 3 passes + 21 products; keep strictly Private until Cayleb says go). Hold `roblox_listing.py public`, TikTok clips, Discord launch blast, and Roblox ads (leftover credits saved for SFP launch targeting **All Players**, never Kids/Select).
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
- 2026-12-19 takeover-1219 (`ef7ce44`, verified PASS, landed on `main`, no publish): used 03,26,51; added to the playbook: `Highlight.DepthMode.Occluded`, hide `SnipePacks`+gate labels during reveal, live `PackArtPreload`+`warmHalves`+1-frame overlap (`split_blank_frames == 0`), projected `< 0.48 U` bounds spec, revert BGM volumes on upload `403` (`G346985076`)
- 2026-12-19 card-pull-ui-1219 (`2cd9fd7`, verified PASS #56, landing to `main`, no publish): used 02,13,26; added to the playbook: match bright voxel/simulator games with vibrant Roblox display fonts + gradients + thick ink strokes + bright toy card backs (drop dark metallic fantasy plaques); uploaded approved BGM IDs via `opencloud_api_key_chrono` (`137483435624788` @ `0.42`, `100271043564619` @ `0.57`)
